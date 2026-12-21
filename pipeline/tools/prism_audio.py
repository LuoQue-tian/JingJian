"""Procedural score and foley for the D4 timeline film ``translucent``.

The single public entry point is :func:`render`.  It takes a 48 kHz, 16-bit
mono WAV voice track and an event list, and writes four equally long 48 kHz,
16-bit stereo WAV files to the output directory:

``voice.wav``
    Centred, high-passed, gently de-essed and presence-shaped English voice,
    normalised to a clear foreground level.
``music.wav``
    An original, restrained ambient score: a warm four-chord pad cycle, a low
    drone and sparse glass harmonics over a reverb that widens from clear to
    diffuse across the film.  The score ducks under voice and fades out.
``sfx.wav``
    Procedural foley for ``wing``, ``glass``, ``glow`` and ``chime`` events,
    plus a quiet frosted-air bed that becomes airier and wider over time.
``master.wav``
    The exact integer sample sum of the three stems, kept below 0.96 peak.

The voice file's frame count defines the film length; there is no fixed
duration.  Events are ``{"sample": int, "kind": str}`` with ``kind`` one of
``wing``, ``glass``, ``glow`` or ``chime``; sample indices outside the voice
length are rejected.  Synthesis is deterministic and offline (numpy/scipy/wave
only), and the returned metadata is JSON-serialisable with ``cost: 0``.
"""

from __future__ import annotations

import hashlib
import math
import numbers
import os
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, fftconvolve, sosfilt

SAMPLE_RATE = 48000
CHANNELS = 2
SAMPLE_WIDTH = 2
SEED = 0x4D4F5448  # "MOTH"
KINDS = ("wing", "glass", "glow", "chime")
KIND_CODES = {"wing": 1, "glass": 2, "glow": 3, "chime": 4}

HEADROOM_TARGET = 0.94
DUCK_DEPTH = 0.48
VOICE_TARGET_RMS = 0.15

BAR_SECONDS = 8.0
# Original modal cycle in D Dorian, voiced as open, translucent add-nine shapes.
PROGRESSION = (
    {"bass": 38, "pad": (50, 57, 64, 65), "motif": (74, 81, 76, 77)},
    {"bass": 34, "pad": (46, 53, 57, 60, 62), "motif": (70, 77, 81, 84)},
    {"bass": 41, "pad": (48, 55, 57, 64, 67), "motif": (77, 72, 79, 76)},
    {"bass": 36, "pad": (48, 55, 62, 64, 67), "motif": (72, 79, 76, 84)},
)
MOTIF_OFFSETS = (0.86, 2.72, 5.06, 6.78)
MOTIF_PANS = (0.28, -0.24, 0.16, -0.30)
PAD_PANS = (-0.32, 0.22, -0.12, 0.30, 0.05)

__all__ = ["render"]


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


@lru_cache(maxsize=128)
def _sos(kind: str, cutoff, order: int = 2) -> np.ndarray:
    return butter(order, cutoff, btype=kind, fs=SAMPLE_RATE, output="sos")


def _filt(x: np.ndarray, kind: str, cutoff, order: int = 2) -> np.ndarray:
    return sosfilt(_sos(kind, cutoff, order), x, axis=0)


def _hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((float(midi) - 69.0) / 12.0)


def _smoothstep(x):
    clipped = np.clip(x, 0.0, 1.0)
    return clipped * clipped * (3.0 - 2.0 * clipped)


def _unit_rms(x: np.ndarray) -> np.ndarray:
    if x.size == 0:
        return x
    value = float(np.sqrt(np.mean(x * x)))
    if value < 1e-12:
        return np.zeros_like(x)
    return x / value


def _edge_envelope(
    n: int, fade_in_samples: int, fade_out_samples: int, max_fraction: float
) -> np.ndarray:
    """Smooth zero-to-one-to-zero edge envelope for any positive length."""
    limit = max(1, int(max_fraction * n))
    fade_in = max(1, min(int(fade_in_samples), limit))
    fade_out = max(1, min(int(fade_out_samples), limit))
    t = np.arange(n, dtype=np.float64)
    head = _smoothstep(t / fade_in)
    tail = _smoothstep(((n - 1) - t) / fade_out)
    return head * tail


def _local_tail_fade(signal: np.ndarray, fade_samples: int) -> np.ndarray:
    """Short fade at the end of an event buffer to avoid truncation clicks."""
    n = signal.size
    if n == 0:
        return signal
    k = min(max(1, int(fade_samples)), n)
    signal[-k:] *= np.linspace(1.0, 0.0, k) if k > 1 else 0.0
    return signal


def _add_panned(
    dst: np.ndarray,
    start: int,
    mono: np.ndarray,
    pan: float = 0.0,
    gain: float = 1.0,
) -> None:
    """Add a mono buffer to a stereo destination with clipped, balance pan."""
    n = dst.shape[0]
    a = int(start)
    if mono.size == 0 or a >= n:
        return
    if a < 0:
        mono = mono[-a:]
        a = 0
    count = min(mono.size, n - a)
    if count <= 0:
        return
    pan = float(np.clip(pan, -1.0, 1.0))
    left = 1.0 - max(pan, 0.0)
    right = 1.0 + min(pan, 0.0)
    segment = mono[:count] * gain
    dst[a : a + count, 0] += segment * left
    dst[a : a + count, 1] += segment * right


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Input validation and WAV I/O
# ---------------------------------------------------------------------------


def _input_path(value, label: str) -> Path:
    if isinstance(value, bool) or not isinstance(value, (str, os.PathLike)):
        raise TypeError(f"{label} must be a file path")
    path = Path(value)
    if not path.is_file():
        raise ValueError(f"{label} must be an existing WAV file")
    return path


def _output_dir(value) -> Path:
    if isinstance(value, bool) or not isinstance(value, (str, os.PathLike)):
        raise TypeError("output must be a directory path")
    path = Path(value)
    if path.exists() and not path.is_dir():
        raise ValueError("output must be a directory path")
    return path


def _read_voice(path: Path) -> np.ndarray:
    try:
        with wave.open(str(path), "rb") as wav:
            params = (
                wav.getnchannels(),
                wav.getsampwidth(),
                wav.getframerate(),
                wav.getcomptype(),
            )
            if params != (1, SAMPLE_WIDTH, SAMPLE_RATE, "NONE"):
                raise ValueError("voice must be mono 48 kHz 16-bit PCM WAV")
            frames = int(wav.getnframes())
            if frames <= 0:
                raise ValueError("voice must contain at least one sample")
            raw = wav.readframes(frames)
    except ValueError:
        raise
    except (wave.Error, OSError, EOFError) as exc:
        raise ValueError("voice is not a valid PCM WAV file") from exc
    if len(raw) != frames * SAMPLE_WIDTH:
        raise ValueError("voice is truncated")
    pcm = np.frombuffer(raw, dtype="<i2").reshape(-1)
    return pcm.astype(np.float64) / 32768.0


def _validate_events(events, frames: int) -> list[tuple[int, str]]:
    if not isinstance(events, list):
        raise TypeError("events must be a list of dicts")
    cleaned: list[tuple[int, str]] = []
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise TypeError(f"event {index} must be a dict")
        if "sample" not in event or "kind" not in event:
            raise ValueError(f"event {index} must contain sample and kind")
        sample = event["sample"]
        if isinstance(sample, bool) or not isinstance(sample, numbers.Integral):
            raise ValueError(f"event {index} sample must be an integer")
        sample = int(sample)
        if not 0 <= sample < frames:
            raise ValueError(
                f"event {index} sample {sample} is outside 0..{frames - 1}"
            )
        kind = event["kind"]
        if not isinstance(kind, str) or kind not in KINDS:
            raise ValueError(
                f"event {index} kind must be one of {', '.join(KINDS)}"
            )
        cleaned.append((sample, kind))
    return cleaned


def _write_wav_atomic(path: Path, pcm: np.ndarray) -> None:
    if (
        pcm.dtype != np.dtype("<i2")
        or pcm.ndim != 2
        or pcm.shape[1] != CHANNELS
    ):
        raise ValueError("WAV data must be stereo int16 PCM")
    handle, tmp_name = tempfile.mkstemp(
        prefix=f".{path.stem}-", suffix=".wav", dir=str(path.parent)
    )
    os.close(handle)
    tmp_path = Path(tmp_name)
    try:
        with wave.open(str(tmp_path), "wb") as wav:
            wav.setnchannels(CHANNELS)
            wav.setsampwidth(SAMPLE_WIDTH)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(pcm.tobytes())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


# ---------------------------------------------------------------------------
# Voice chain and side-chain ducking
# ---------------------------------------------------------------------------


def _process_voice(mono: np.ndarray) -> np.ndarray:
    """Clean and centre the voice: high-pass, EQ, de-ess, normalise, soften."""
    n = mono.size
    x = _filt(mono, "highpass", 72.0)
    # Gently reduce low-mid boxiness and lift the intelligibility band.
    mud = sosfilt(_sos("bandpass", (160.0, 420.0)), x)
    x = x - 0.10 * mud
    presence = sosfilt(_sos("bandpass", (1800.0, 4600.0)), x)
    x = x + 0.30 * presence

    # Linked, envelope-based de-esser in the sibilance band.
    sibilance = sosfilt(_sos("bandpass", (5600.0, 11000.0)), x)
    window = 720  # 15 ms
    hi_rms = np.sqrt(
        np.maximum(0.0, uniform_filter1d(sibilance * sibilance, window, mode="nearest"))
    )
    full_rms = (
        np.sqrt(np.maximum(0.0, uniform_filter1d(x * x, window, mode="nearest")))
        + 1e-6
    )
    excess = np.clip((hi_rms / full_rms - 0.28) * 3.0, 0.0, 1.0)
    x = x - 0.38 * sibilance * excess

    # Normalise active speech, not pauses, to a clear foreground level.
    env = np.sqrt(
        np.maximum(0.0, uniform_filter1d(x * x, 960, mode="nearest"))
    )
    top = float(np.max(env)) if n else 0.0
    if not math.isfinite(top) or top < 1e-5:
        return np.zeros(n, dtype=np.float64)
    active = env[env >= max(2e-4, top * 0.08)]
    active_rms = float(np.sqrt(np.mean(active * active))) if active.size else top
    if active_rms < 1e-9:
        return np.zeros(n, dtype=np.float64)
    gain = float(np.clip(VOICE_TARGET_RMS / active_rms, 0.1, 32.0))
    x = 0.82 * np.tanh(x * gain / 0.82)
    x *= _edge_envelope(n, 240, 240, 0.1)
    return x


def _duck_gain(voice: np.ndarray) -> np.ndarray:
    """Smooth voice activity envelope translated to music gain (max -5.7 dB)."""
    n = voice.size
    if n == 0 or float(np.max(np.abs(voice))) < 1e-6:
        return np.ones(n, dtype=np.float64)
    window = max(1, min(960, n))
    rms = np.sqrt(
        np.maximum(0.0, uniform_filter1d(voice * voice, window, mode="nearest"))
    )
    top = float(np.max(rms))
    if top < 1e-5:
        return np.ones(n, dtype=np.float64)
    active = rms[rms > 0.15 * top]
    level = float(np.sqrt(np.mean(active * active))) if active.size else top
    level = max(level, 1e-5)
    raw = _smoothstep(np.clip((rms - 0.07 * level) / (0.25 * level), 0.0, 1.0))
    smooth = max(1, min(int(0.16 * SAMPLE_RATE), n))
    envelope = uniform_filter1d(raw, smooth, mode="nearest")
    envelope = uniform_filter1d(envelope, smooth, mode="nearest")
    return 1.0 - DUCK_DEPTH * np.clip(envelope, 0.0, 1.0)


# ---------------------------------------------------------------------------
# Music: an original clear-to-diffuse ambient cycle
# ---------------------------------------------------------------------------


def _pad_note(
    music: np.ndarray,
    start: int,
    note: int,
    pan: float,
    progress: float,
    remain: int,
    phase: float,
) -> None:
    life = 11.4
    count = min(int(round(life * SAMPLE_RATE)), remain)
    if count <= 0:
        return
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    hz = _hz(note)
    env = _smoothstep(t / 2.3) * _smoothstep((life - t) / 3.4)
    if count == int(round(life * SAMPLE_RATE)):
        env[-1] = 0.0
    lfo = 1.0 + 0.08 * np.sin(2.0 * math.pi * 0.083 * t + phase)
    amp = 0.029

    w = 2.0 * math.pi * hz
    clear = (
        np.sin(w * t + phase)
        + 0.20 * np.sin(2.0 * w * t + 0.7 + phase * 0.3)
        + 0.055 * np.sin(3.0 * w * t + 1.3 + phase * 0.5)
    ) * env * lfo
    _add_panned(music, start, clear, pan * 0.45, amp * (1.0 - 0.22 * progress))

    # Two slowly detuned voices spread to opposite sides as the light scatters.
    diffuse_amp = amp * (0.10 + 0.22 * progress)
    for detune, side, offset in ((1.0014, -0.35, 0.3), (0.9987, 0.35, 1.1)):
        wd = w * detune
        copy = (
            np.sin(wd * t + phase + offset)
            + 0.22 * np.sin(2.0 * wd * t + 1.0 + offset * 0.4)
            + 0.07 * np.sin(3.0 * wd * t + 0.2 + offset * 0.6)
        ) * env * lfo
        _add_panned(music, start, copy, pan + side, diffuse_amp)


def _bass_note(
    music: np.ndarray, start: int, note: int, remain: int, phase: float
) -> None:
    life = 10.0
    count = min(int(round(life * SAMPLE_RATE)), remain)
    if count <= 0:
        return
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    env = _smoothstep(t / 1.4) * _smoothstep((life - t) / 2.5)
    if count == int(round(life * SAMPLE_RATE)):
        env[-1] = 0.0
    w = 2.0 * math.pi * _hz(note)
    wave = (
        np.sin(w * t + phase)
        + 0.16 * np.sin(2.0 * w * t + 0.4)
        + 0.045 * np.sin(3.0 * w * t + 0.9)
    )
    lfo = 1.0 + 0.06 * np.sin(2.0 * math.pi * 0.11 * t + phase * 0.5)
    _add_panned(music, start, wave * env * lfo, 0.0, 0.050)


def _glass_motif_note(
    music: np.ndarray,
    start: int,
    note: int,
    pan: float,
    progress: float,
    remain: int,
) -> None:
    life = 3.4
    count = min(int(round(life * SAMPLE_RATE)), remain)
    if count <= 0:
        return
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    hz = _hz(note)
    attack = 1.0 - np.exp(-t / 0.006)
    release = _smoothstep((life - t) / 0.35)
    if count == int(round(life * SAMPLE_RATE)):
        release[-1] = 0.0
    partials = (
        (1.0, 1.0, 1.10, 0.0),
        (2.0, 0.26, 1.90, 0.7),
        (2.76, 0.11, 2.80, 1.3),
        (4.08, 0.045, 3.80, 0.4),
    )
    sig = np.zeros(count, dtype=np.float64)
    for ratio, weight, decay, phase in partials:
        sig += (
            weight
            * np.exp(-t / decay)
            * np.sin(2.0 * math.pi * hz * ratio * t + phase)
        )
    sig *= attack * release * 0.031

    # Early bars sit near the centre; later bars let a soft detuned halo spread.
    width = 0.35 + 0.65 * progress
    _add_panned(music, start, sig, pan * width, 1.0)
    wd = 2.0 * math.pi * hz * 1.0022
    halo = (
        np.sin(wd * t + 0.4) + 0.20 * np.sin(2.0 * wd * t + 1.1)
    ) * np.exp(-t / 1.3) * attack * release
    _add_panned(
        music, start, halo, -pan * (0.6 + 0.4 * progress), 0.031 * (0.04 + 0.16 * progress)
    )


def _reverb_ir(length: int, channel: int) -> np.ndarray:
    rng = np.random.default_rng([SEED, 0x5245, channel])
    t = np.arange(length, dtype=np.float64) / SAMPLE_RATE
    noise = rng.standard_normal(length)
    noise = sosfilt(_sos("highpass", 190.0), noise)
    noise = sosfilt(_sos("lowpass", 4200.0), noise)
    envelope = (1.0 - np.exp(-t / 0.018)) * np.exp(-t / 0.92)
    pre = min(int(0.021 * SAMPLE_RATE), max(0, length // 4))
    ir = np.zeros(length, dtype=np.float64)
    if pre < length:
        ir[pre:] = noise[: length - pre] * envelope[: length - pre]
    norm = float(np.sqrt(np.sum(ir * ir)))
    if norm > 1e-12:
        ir /= norm
    return ir


def _render_music(n: int) -> np.ndarray:
    music = np.zeros((n, CHANNELS), dtype=np.float64)
    total_seconds = n / SAMPLE_RATE
    bar_index = 0
    while True:
        start_t = bar_index * BAR_SECONDS
        start = int(round(start_t * SAMPLE_RATE))
        if start >= n:
            break
        chord = PROGRESSION[bar_index % len(PROGRESSION)]
        remain = n - start
        progress = min(1.0, max(0.0, start_t / total_seconds)) if total_seconds > 0 else 0.0

        _bass_note(music, start, chord["bass"], remain, 0.35 * bar_index)
        for i, note in enumerate(chord["pad"]):
            _pad_note(
                music,
                start,
                note,
                PAD_PANS[i % len(PAD_PANS)],
                progress,
                remain,
                0.61 * i + 0.07 * bar_index,
            )
        for j, offset in enumerate(MOTIF_OFFSETS):
            note_start_t = start_t + offset
            note_start = int(round(note_start_t * SAMPLE_RATE))
            if note_start >= n:
                continue
            note_progress = min(1.0, max(0.0, note_start_t / total_seconds))
            _glass_motif_note(
                music,
                note_start,
                chord["motif"][j],
                MOTIF_PANS[j],
                note_progress,
                n - note_start,
            )
        bar_index += 1

    # Keep the low end clean before the shared reverb.
    music = _filt(music, "highpass", 32.0)

    ir_len = min(int(3.2 * SAMPLE_RATE), n + int(0.35 * SAMPLE_RATE))
    wet = np.zeros_like(music)
    for ch in range(CHANNELS):
        impulse = _reverb_ir(ir_len, ch)
        wet[:, ch] = fftconvolve(music[:, ch], impulse, mode="full")[:n]

    progress = np.linspace(0.0, 1.0, n, dtype=np.float64) if n > 1 else np.zeros(1)
    # Clear, near-dry opening gradually opens into a wider, more scattered halo.
    music = music * (1.0 - 0.08 * progress)[:, None] + wet * (0.22 + 0.20 * progress)[:, None]
    fade = _edge_envelope(n, int(1.25 * SAMPLE_RATE), int(4.2 * SAMPLE_RATE), 0.18)
    return music * fade[:, None]


# ---------------------------------------------------------------------------
# Foley events and frosted-air bed
# ---------------------------------------------------------------------------


def _add_wing(sfx: np.ndarray, start: int, rng: np.random.Generator) -> None:
    """Three soft, papery wing strokes: airy band noise over a tiny low body."""
    n = sfx.shape[0]
    base_pan = float(rng.uniform(-0.38, 0.38))
    pitch = float(rng.uniform(0.88, 1.12))
    strokes = ((0.0, 1.0, -0.10), (0.095, 0.72, 0.12), (0.215, 0.44, -0.03))
    for offset, level, pan_offset in strokes:
        a = start + int(round(offset * SAMPLE_RATE))
        if a >= n:
            break
        count = min(int(round(0.18 * SAMPLE_RATE)), n - a)
        if count <= 0:
            continue
        t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
        body = _unit_rms(
            sosfilt(_sos("bandpass", (220.0, 1250.0)), rng.standard_normal(count))
        )
        silk = _unit_rms(
            sosfilt(_sos("bandpass", (1400.0, 3600.0)), rng.standard_normal(count))
        )
        env = (1.0 - np.exp(-t / 0.009)) * np.exp(-t / 0.043)
        env[-1] = 0.0
        f0 = 105.0 * pitch
        thump_phase = 2.0 * math.pi * (
            f0 * t - 0.5 * f0 * 0.22 / 0.18 * t * t + 0.1
        )
        thump = (
            np.sin(thump_phase)
            * np.exp(-t / 0.05)
            * (1.0 - np.exp(-t / 0.006))
        )
        sig = ((body * 0.72 + silk * 0.24) * env + 0.34 * thump) * (0.072 * level)
        _local_tail_fade(sig, 480)
        _add_panned(sfx, a, sig, base_pan + pan_offset)


def _add_glass(sfx: np.ndarray, start: int, rng: np.random.Generator) -> None:
    """A muted contact tap and frosted, low-passed glass resonance."""
    n = sfx.shape[0]
    remain = n - start
    if remain <= 0:
        return
    base_pan = float(rng.uniform(-0.34, 0.34))
    note = int(rng.choice((74, 76, 77, 81)))
    hz = _hz(note)
    life = 0.95
    count = min(int(round(life * SAMPLE_RATE)), remain)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE

    contact_noise = _unit_rms(
        sosfilt(_sos("bandpass", (750.0, 4300.0)), rng.standard_normal(count))
    )
    contact = (
        contact_noise
        * (1.0 - np.exp(-t / 0.0025))
        * np.exp(-t / 0.032)
        * 0.030
    )
    frost_noise = _unit_rms(
        sosfilt(_sos("bandpass", (230.0, 900.0)), rng.standard_normal(count))
    )
    frost = (
        frost_noise
        * (1.0 - np.exp(-t / 0.008))
        * np.exp(-t / 0.048)
        * 0.020
    )

    body = np.zeros(count, dtype=np.float64)
    for ratio, weight, decay, phase in (
        (1.0, 1.0, 0.26, 0.2),
        (1.59, 0.32, 0.19, 0.8),
        (2.14, 0.16, 0.14, 1.3),
        (2.83, 0.065, 0.10, 0.5),
    ):
        body += (
            weight
            * np.exp(-t / decay)
            * np.sin(2.0 * math.pi * hz * ratio * t + phase)
        )
    body *= (
        (1.0 - np.exp(-t / 0.004))
        * _smoothstep((life - t) / 0.18)
        * 0.038
    )
    body = sosfilt(_sos("lowpass", 3800.0), body)
    sig = _local_tail_fade(contact + frost + body, 240)
    _add_panned(sfx, start, sig, base_pan, 0.92)
    if remain > int(0.055 * SAMPLE_RATE):
        _add_panned(
            sfx,
            start + int(0.045 * SAMPLE_RATE),
            body,
            -base_pan,
            0.35,
        )


def _add_glow(sfx: np.ndarray, start: int, rng: np.random.Generator) -> None:
    """Warm amber D-A-E-B swell with slow detuned bloom and a breath of air."""
    n = sfx.shape[0]
    remain = n - start
    if remain <= 0:
        return
    life = 2.9
    count = min(int(round(life * SAMPLE_RATE)), remain)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    env = _smoothstep(t / 0.55) * _smoothstep((life - t) / 1.55)
    if count == int(round(life * SAMPLE_RATE)):
        env[-1] = 0.0
    pan_base = float(rng.uniform(-0.22, 0.22))
    voices = (
        (50, 0.036, -0.38),
        (57, 0.028, 0.30),
        (64, 0.023, -0.18),
        (71, 0.016, 0.42),
    )
    for note, amp, pan in voices:
        hz = _hz(note)
        phase = float(rng.uniform(0.0, 2.0 * math.pi))
        detune = float(rng.uniform(-0.0020, 0.0020))
        w1 = 2.0 * math.pi * hz * (1.0 + detune)
        w2 = 2.0 * math.pi * hz * (1.0 - 0.8 * detune)
        bloom = 1.0 + 0.07 * np.sin(2.0 * math.pi * 1.7 * t + phase + note * 0.1)
        one = (
            np.sin(w1 * t + phase)
            + 0.16 * np.sin(2.0 * w1 * t + phase * 0.7 + 0.3)
        ) * env * bloom
        two = (
            np.sin(w2 * t + phase + 0.9)
            + 0.13 * np.sin(2.0 * w2 * t + phase * 0.5 + 1.1)
        ) * env * bloom
        _add_panned(sfx, start, one, pan_base + pan + 0.12, amp)
        _add_panned(sfx, start, two, pan_base + pan - 0.16, amp * 0.55)

    fog = _unit_rms(
        sosfilt(_sos("bandpass", (1300.0, 3800.0)), rng.standard_normal(count))
    )
    fog_env = _smoothstep(t / 0.8) * _smoothstep((life - t) / 1.6)
    _add_panned(sfx, start, fog * fog_env, pan_base, 0.0055)


def _add_chime(sfx: np.ndarray, start: int, rng: np.random.Generator) -> None:
    """A translucent, inharmonic glass chime with two widening echoes."""
    n = sfx.shape[0]
    remain = n - start
    if remain <= 0:
        return
    life = 2.8
    count = min(int(round(life * SAMPLE_RATE)), remain)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    note = int(rng.choice((74, 77, 81, 83, 86)))
    hz = _hz(note)
    sig = np.zeros(count, dtype=np.float64)
    for ratio, weight, decay, phase in (
        (1.0, 1.0, 1.30, 0.0),
        (2.01, 0.32, 0.95, 0.4),
        (2.76, 0.17, 0.72, 0.9),
        (4.08, 0.07, 0.48, 1.2),
        (5.43, 0.028, 0.32, 0.2),
    ):
        sig += (
            weight
            * np.exp(-t / decay)
            * np.sin(2.0 * math.pi * hz * ratio * t + phase)
        )
    sig *= (
        (1.0 - np.exp(-t / 0.004))
        * _smoothstep((life - t) / 0.55)
        * 0.042
    )
    sig = sosfilt(_sos("lowpass", 6500.0), sig)
    _local_tail_fade(sig, 480)

    base_pan = float(rng.uniform(-0.32, 0.32))
    _add_panned(sfx, start, sig, base_pan, 1.0)
    for delay, gain, pan_offset in ((0.15, 0.32, 0.20), (0.33, 0.17, -0.18)):
        _add_panned(
            sfx,
            start + int(round(delay * SAMPLE_RATE)),
            sig,
            float(np.clip(base_pan + pan_offset, -1.0, 1.0)),
            gain,
        )


def _render_sfx(n: int, events: list[tuple[int, str]]) -> np.ndarray:
    sfx = np.zeros((n, CHANNELS), dtype=np.float64)
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    progress = np.linspace(0.0, 1.0, n, dtype=np.float64) if n > 1 else np.zeros(1)
    rng = np.random.default_rng([SEED, 0x424544])  # "BED"

    # Quiet frosted-room air; its higher, wider layer grows as light scatters.
    bed = np.zeros_like(sfx)
    for ch in range(CHANNELS):
        low = _unit_rms(
            sosfilt(_sos("bandpass", (170.0, 2100.0)), rng.standard_normal(n))
        )
        low_am = 0.72 + 0.28 * np.sin(2.0 * math.pi * 0.067 * t + ch * 1.3 + 0.6)
        bed[:, ch] += low * low_am * 0.0105
        high = _unit_rms(
            sosfilt(_sos("bandpass", (1900.0, 6500.0)), rng.standard_normal(n))
        )
        high_am = 0.55 + 0.45 * np.sin(
            2.0 * math.pi * 0.19 * t + ch * 2.1 + 0.2
        ) ** 2
        bed[:, ch] += (
            high * high_am * (0.0065 * (0.04 + 0.96 * progress ** 1.35))
        )
    bed_env = _edge_envelope(n, int(0.35 * SAMPLE_RATE), int(0.55 * SAMPLE_RATE), 0.15)
    sfx += bed * bed_env[:, None]

    for index, (sample, kind) in enumerate(events):
        event_rng = np.random.default_rng(
            [SEED, 0x45564E54, index, sample, KIND_CODES[kind]]
        )
        if kind == "wing":
            _add_wing(sfx, sample, event_rng)
        elif kind == "glass":
            _add_glass(sfx, sample, event_rng)
        elif kind == "glow":
            _add_glow(sfx, sample, event_rng)
        else:
            _add_chime(sfx, sample, event_rng)

    # Tiny click-protection fade; individual foley events keep their own tails.
    sfx *= _edge_envelope(n, 24, 240, 0.02)[:, None]
    return sfx


# ---------------------------------------------------------------------------
# Headroom-safe quantisation and public entry point
# ---------------------------------------------------------------------------


def _quantize_stems(
    voice: np.ndarray, music: np.ndarray, sfx: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, float]:
    total = voice + music + sfx
    peak = float(
        max(
            np.max(np.abs(total)),
            np.max(np.abs(voice)),
            np.max(np.abs(music)),
            np.max(np.abs(sfx)),
        )
    )
    if not math.isfinite(peak):
        raise RuntimeError("Synthesized audio contains non-finite samples")

    headroom_gain = 1.0
    if peak > HEADROOM_TARGET:
        headroom_gain = HEADROOM_TARGET / peak
        voice = voice * headroom_gain
        music = music * headroom_gain
        sfx = sfx * headroom_gain

    def to_pcm16(track: np.ndarray) -> np.ndarray:
        return np.rint(np.clip(track, -1.0, 1.0) * 32767.0).astype("<i2")

    voice_q = to_pcm16(voice)
    music_q = to_pcm16(music)
    sfx_q = to_pcm16(sfx)
    master_i = (
        voice_q.astype(np.int32)
        + music_q.astype(np.int32)
        + sfx_q.astype(np.int32)
    )
    peak_int = int(np.max(np.abs(master_i))) if master_i.size else 0
    peak_value = peak_int / 32767.0
    if peak_value >= 0.96 or peak_int > 32767:
        raise RuntimeError("Mixed master exceeds the strict peak ceiling")
    master_q = master_i.astype("<i2")
    return voice_q, music_q, sfx_q, master_q, headroom_gain, peak_value


def render(voice: Path, events: list[dict], output: Path) -> dict:
    """Render ``voice.wav``, ``music.wav``, ``sfx.wav`` and ``master.wav``.

    ``voice`` must be a mono, 48 kHz, 16-bit PCM WAV; its frame count is the
    film length.  ``events`` holds ``{"sample": int, "kind": ...}`` cues with
    in-bounds sample indices.  Returns JSON-serialisable metadata including
    ``cost: 0``.
    """
    source = _input_path(voice, "voice")
    out_dir = _output_dir(output)
    mono = _read_voice(source)
    frames = int(mono.size)
    cues = _validate_events(events, frames)

    voice_track = _process_voice(mono)
    music_track = _render_music(frames)
    sfx_track = _render_sfx(frames, cues)

    duck = _duck_gain(voice_track)
    music_track = music_track * duck[:, None]
    voice_stereo = np.column_stack((voice_track, voice_track))

    voice_q, music_q, sfx_q, master_q, headroom_gain, peak = _quantize_stems(
        voice_stereo, music_track, sfx_track
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    stems = {
        "voice": voice_q,
        "music": music_q,
        "sfx": sfx_q,
        "master": master_q,
    }
    paths = {name: out_dir / f"{name}.wav" for name in stems}
    for name, path in paths.items():
        _write_wav_atomic(path, stems[name])

    counts = {kind: 0 for kind in KINDS}
    for _, kind in cues:
        counts[kind] += 1
    return {
        "cost": 0,
        "sample_rate": SAMPLE_RATE,
        "channels": CHANNELS,
        "sample_width": SAMPLE_WIDTH,
        "frames": frames,
        "duration": frames / SAMPLE_RATE,
        "event_count": len(cues),
        "kind_counts": counts,
        "headroom_gain": float(headroom_gain),
        "peak": float(peak),
        "files": {name: str(path) for name, path in paths.items()},
        "sha256": {f"{name}.wav": _sha256(path) for name, path in paths.items()},
    }
