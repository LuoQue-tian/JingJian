"""Offline score/SFX synthesis and voice-driven final mix.

The two public functions are deliberately free of import-time side effects and
never change the process working directory:

``score(output)``
    Extract the native music and sound effects from ``production/fine/mix.py``
    into reproducible 75 s, 48 kHz, stereo, 16-bit PCM files
    ``output/score.wav`` and ``output/sfx.wav``.  The original loudness
    coefficients and final fade are kept, but the voice-driven music duck is
    intentionally omitted.

``mix(voice, score, sfx, cues, output, ...)``
    Process per-cue voice (de-ess, normalize), duck music under the voice,
    apply the requested track gains, and write ``voice.wav``, ``music.wav``,
    ``sfx.wav`` and ``master.wav`` to ``output``.  All files are 75 s, 48 kHz,
    stereo, 16-bit PCM.  Stems are scaled together only when needed to avoid
    clipping, and the master is the exact integer sum of the written stems.
"""

from __future__ import annotations

import hashlib
import math
import numbers
import os
import tempfile
import wave
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import butter, fftconvolve, sosfilt

SAMPLE_RATE = 48000
DURATION = 75
FRAMES = SAMPLE_RATE * DURATION
CHANNELS = 2
SAMPLE_WIDTH = 2
SEED = 2631
HEADROOM_TARGET = 0.98
DUCK_LEVEL = 0.55

_REPO_ROOT = Path(__file__).resolve().parents[2]
_RAIL_SFX = (
    _REPO_ROOT
    / "production"
    / "spect"
    / "runs"
    / "7225320cfd84"
    / "sfx.wav"
)


def _output_dir(value, label="output") -> Path:
    if isinstance(value, bool) or not isinstance(value, (str, os.PathLike)):
        raise TypeError(f"{label} must be a directory path")
    path = Path(value)
    if path.exists() and not path.is_dir():
        raise ValueError(f"{label} must be a directory path")
    return path


def _input_path(value, label) -> Path:
    if isinstance(value, bool) or not isinstance(value, (str, os.PathLike)):
        raise TypeError(f"{label} must be a file path")
    path = Path(value)
    if not path.is_file():
        raise ValueError(f"{label} must be an existing WAV file")
    return path


def _read_pcm16(path: Path, channels: int, label: str) -> np.ndarray:
    """Read a WAV that must be exactly 75 s, 48 kHz, 16-bit PCM."""
    path = _input_path(path, label)
    try:
        with wave.open(str(path), "rb") as wav:
            params = (
                wav.getnchannels(),
                wav.getsampwidth(),
                wav.getframerate(),
                wav.getcomptype(),
            )
            if params != (channels, SAMPLE_WIDTH, SAMPLE_RATE, "NONE"):
                raise ValueError(
                    f"{label} must be {channels}-channel 48 kHz 16-bit PCM WAV"
                )
            frames = wav.getnframes()
            if frames != FRAMES:
                raise ValueError(
                    f"{label} must contain exactly {DURATION} seconds "
                    f"({FRAMES} frames), got {frames}"
                )
            raw = wav.readframes(frames)
    except (wave.Error, OSError, EOFError) as exc:
        raise ValueError(f"{label} is not a valid PCM WAV file") from exc
    expected = FRAMES * channels * SAMPLE_WIDTH
    if len(raw) != expected:
        raise ValueError(f"{label} has truncated audio data")
    return np.frombuffer(raw, dtype="<i2").reshape(FRAMES, channels)


def _read_reference_sfx() -> np.ndarray:
    if not _RAIL_SFX.is_file():
        raise ValueError(f"Reference SFX asset not found: {_RAIL_SFX}")
    try:
        with wave.open(str(_RAIL_SFX), "rb") as wav:
            params = (
                wav.getnchannels(),
                wav.getsampwidth(),
                wav.getframerate(),
                wav.getcomptype(),
            )
            if params != (CHANNELS, SAMPLE_WIDTH, SAMPLE_RATE, "NONE"):
                raise ValueError("Reference SFX must be stereo 48 kHz 16-bit PCM")
            if wav.getnframes() != FRAMES:
                raise ValueError("Reference SFX must contain exactly 75 seconds")
            raw = wav.readframes(SAMPLE_RATE * 17)
    except (wave.Error, OSError, EOFError) as exc:
        raise ValueError("Reference SFX is not a valid PCM WAV") from exc
    expected = SAMPLE_RATE * 17 * CHANNELS * SAMPLE_WIDTH
    if len(raw) != expected:
        raise ValueError("Reference SFX has truncated audio data")
    rail = np.frombuffer(raw, dtype="<i2").reshape(-1, CHANNELS)
    return rail.astype(np.float64) / 32768.0 * 0.74


def _quantize(track: np.ndarray) -> np.ndarray:
    return np.round(np.clip(track, -1.0, 1.0) * 32767.0).astype("<i2")


def _write_wav_atomic(path: Path, pcm: np.ndarray) -> None:
    if pcm.dtype != np.dtype("<i2") or pcm.ndim != 2 or pcm.shape[1] != 2:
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


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _validate_db(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ValueError(f"{label} must be a finite number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{label} must be a finite number")
    try:
        gain = 10.0 ** (number / 20.0)
    except OverflowError as exc:
        raise ValueError(f"{label} is out of range") from exc
    if not math.isfinite(gain):
        raise ValueError(f"{label} is out of range")
    return number


def _validate_cues(cues) -> list[tuple[int, int]]:
    if not isinstance(cues, list):
        raise TypeError("cues must be a list of dicts")
    spans: list[tuple[int, int]] = []
    previous_stop = 0
    for index, cue in enumerate(cues):
        if not isinstance(cue, dict):
            raise TypeError(f"cue {index} must be a dict")
        if "start" not in cue or "stop" not in cue:
            raise ValueError(f"cue {index} must contain start and stop")
        start, stop = cue["start"], cue["stop"]
        for name, value in (("start", start), ("stop", stop)):
            if (
                isinstance(value, bool)
                or not isinstance(value, numbers.Integral)
            ):
                raise ValueError(f"cue {index} {name} must be an integer sample")
        start, stop = int(start), int(stop)
        if not (0 <= start < stop <= FRAMES):
            raise ValueError(
                f"cue {index} must satisfy 0 <= start < stop <= {FRAMES}"
            )
        if start < previous_stop:
            raise ValueError(
                f"cue {index} overlaps or is out of order with the previous cue"
            )
        spans.append((start, stop))
        previous_stop = stop
    return spans


def _filt(x: np.ndarray, low: float, high: float) -> np.ndarray:
    return sosfilt(
        butter(2, [low, high], btype="bandpass", fs=SAMPLE_RATE, output="sos"),
        x,
    )


def score(output: Path) -> dict:
    """Write the native score and SFX stems into ``output``.

    The synthesis mirrors ``production/fine/mix.py`` (same seed, note events,
    SFX layers, loudness coefficients and final fade) without applying the
    voice-timing music duck.  Returns metadata including ``cost: 0``.
    """
    out_dir = _output_dir(output)
    rail = _read_reference_sfx()

    sr = SAMPLE_RATE
    n_total = FRAMES
    rng = np.random.default_rng(SEED)
    music = np.zeros((n_total, 2), dtype=np.float64)
    sfx = np.zeros((n_total, 2), dtype=np.float64)

    def add(dst, at, s, p=0.5):
        a = round(sr * at)
        n = min(len(s), n_total - a)
        if n <= 0:
            return
        dst[a : a + n, 0] += s[:n] * np.sqrt(2 * (1 - p))
        dst[a : a + n, 1] += s[:n] * np.sqrt(2 * p)

    def note(at, m, amp, life=3, p=0.5, kind="felt", dst=music):
        h = 440 * 2 ** ((m - 69) / 12)
        t = np.arange(round(life * sr)) / sr
        phase = t * 2 * np.pi * h
        s = 0
        if kind == "bow":
            for r in (1, 2, 3, 4, 5):
                s = s + (1 / r**1.63) * np.sin(
                    r * (phase + 0.044 * np.sin(27 * t)) + 0.12 * r
                )
            s *= np.sin(np.pi * t / life) ** 1.75
        else:
            weights = (
                [1, 0.41, 0.21, 0.093, 0.055, 0.025]
                if kind == "felt"
                else [1, 0.4, 0.25, 0.11]
            )
            for k, weight in enumerate(weights):
                r = (
                    (k + 1) * (1 + 0.00015 * k * k)
                    if kind == "felt"
                    else (1, 2.71, 4.03, 5.69)[k]
                )
                s += weight * np.exp(-(4 + 1.9 * k) * t / life) * np.sin(r * phase)
            s += 0.22 * np.exp(-5 * t / life) * np.sin(phase * 1.0014)
            s *= np.minimum(1, t / 0.008) * np.clip((life - t) / 0.09, 0, 1)
        add(dst, at, s * amp, p)

    def brush(at, life, amp, low, high, p=0.5):
        t = np.arange(round(life * sr)) / sr
        s = _filt(rng.normal(size=len(t)), low, high)
        s *= amp * np.sin(np.pi * t / life) ** 2
        add(sfx, at, s, p)

    def tap(at, amp=0.07):
        t = np.arange(6800) / sr
        s = np.sin(6.283 * (150 * t - 220 * t * t)) * 0.7 * np.exp(
            -40 * t
        ) + _filt(rng.normal(size=len(t)), 330, 5100) * np.exp(-75 * t)
        add(sfx, at, amp * s)

    # Seven-bar journey, warmer variation at the desk, then rests under the quiz.
    chords = [
        [38, 57, 64, 65],
        [34, 53, 60, 62],
        [41, 57, 60, 67],
        [36, 55, 62, 64],
        [34, 53, 60, 62],
        [38, 57, 64, 65],
        [33, 52, 59, 61],
        [38, 57, 64, 65],
        [41, 57, 60, 67],
        [34, 53, 60, 62],
        [36, 55, 62, 64],
        [38, 53, 57, 64],
        [34, 53, 60, 62],
        [33, 52, 58, 61],
        [38, 57, 64, 65],
        [34, 53, 60, 62],
        [41, 57, 60, 67],
        [36, 55, 62, 64],
        [38, 57, 62, 65],
    ]
    for bar, chord in enumerate(chords):
        for i, m in enumerate(chord):
            note(4 * bar + i * 0.065, m, 0.042 if not i else 0.026, 5.55, 0.28 + 0.14 * i)
        if bar not in [4, 5, 15, 16]:
            note(4 * bar, chord[0] + 12, 0.016, 5.8, 0.38, "bow")
            note(4 * bar + 0.27, chord[1], 0.010, 4.8, 0.64, "bow")
        if bar in [4, 15, 16]:
            continue
        for j in range(3):
            t = 4 * bar + [0.32, 1.83, 2.88][j]
            note(
                t,
                chord[[3, 2, 1][j]] + 12,
                0.025 if j == 0 else 0.018,
                2.4,
                0.32 + j * 0.18,
                "bell" if 7 <= bar < 14 else "felt",
            )
    for a, m in [
        (0.1, 81),
        (0.61, 77),
        (1.1, 76),
        (4.33, 74),
        (13.61, 72),
        (13.93, 76),
        (14.16, 81),
        (25.37, 76),
        (26.66, 73),
        (33.85, 77),
        (34.23, 81),
        (44.03, 76),
        (47.57, 77),
        (55.81, 81),
        (56.11, 77),
        (56.45, 76),
        (73.14, 69),
        (73.41, 74),
        (73.7, 81),
    ]:
        note(a, m, 0.029, 2.4, 0.49)
    # Stereo early reflections and a short, diffuse tail for the instruments only.
    for ch in [0, 1]:
        impulse = rng.normal(size=72000) * np.exp(-np.arange(72000) / 12600)
        impulse[:880] = 0
        impulse *= 0.23 / np.linalg.norm(impulse)
        music[:, ch] += fftconvolve(music[:, ch], impulse)[:n_total]

    # Reuse wheel rhythm from the original. Add depth, tactile cloth, stamp and needle.
    sfx[: sr * 17] = rail
    sfx[16 * sr : 17 * sr] *= np.linspace(1, 0, sr)[:, None]
    for start, dur in [(0.08, 5.43), (9.8, 4.57)]:
        brush(start, dur, 0.055, 65, 300, 0.46)
        brush(start + 0.2, dur - 0.5, 0.025, 390, 2380, 0.61)
        for f in [0.43, 0.63]:
            brush(start + dur * f - 0.17, 0.36, 0.045, 80, 1300, 0.48)
    for at in [17.42, 25.22, 27.62, 31.13, 33.64, 46.64, 51.13, 55.63, 59.03, 64.27, 69.89]:
        for j in range(2):
            brush(at + 0.14 * j, 0.44, 0.038, 170, 3500, 0.28 + 0.43 * j)
    for at in [
        6.02,
        8.03,
        17.95,
        19.92,
        20.75,
        21.59,
        24.14,
        31.65,
        36.24,
        39.19,
        41.63,
        44.14,
        53.35,
        61.36,
        61.92,
        62.46,
        66.61,
        67.22,
        67.74,
    ]:
        tap(at, 0.18 if at in [24.14, 53.35] else 0.055)
        if at in [24.14, 53.35]:
            tap(at + 0.06, 0.058)
    for s in [34, 39, 41.5, 44.1, 70.75]:
        for j in range(6):
            brush(s + 0.13 * j, 0.097, 0.028, 1200, 6400, 0.3 + 0.068 * j)
            tap(s + 0.13 * j, 0.025)
    for s in [4.36, 14.14, 21.96, 28.01, 34.12, 47.54, 49.28, 62.66, 67.98, 73.55]:
        for j, m in enumerate([76, 81]):
            note(s + 0.105 * j, m, 0.041, 1.45, 0.31 + j * 0.36, "bell", sfx)
    # Soft rain on the studio window and the last, short train on the return ticket.
    for p in [0.22, 0.78]:
        brush(28, 26, 0.005, 650, 10500, p)
        brush(0, 26, 0.012, 98, 1450, p)
    for i in range(9):
        tap(64.9 + 0.208 * i, 0.038 * (1 - i / 14))

    fade = np.clip((DURATION - np.arange(n_total) / sr) / 0.83, 0, 1)[:, None]
    music_track = music * 0.92
    sfx_track = sfx * 0.88
    music_track *= fade
    sfx_track *= fade
    if np.max(np.abs(music_track)) >= 0.99 or np.max(np.abs(sfx_track)) >= 0.99:
        raise RuntimeError("Synthesized score exceeds safe peak level")

    score_pcm = _quantize(music_track)
    sfx_pcm = _quantize(sfx_track)

    out_dir.mkdir(parents=True, exist_ok=True)
    score_path = out_dir / "score.wav"
    sfx_path = out_dir / "sfx.wav"
    _write_wav_atomic(score_path, score_pcm)
    _write_wav_atomic(sfx_path, sfx_pcm)

    return {
        "cost": 0,
        "sample_rate": SAMPLE_RATE,
        "channels": CHANNELS,
        "sample_width": SAMPLE_WIDTH,
        "frames": FRAMES,
        "duration": DURATION,
        "files": {"score": str(score_path), "sfx": str(sfx_path)},
        "sha256": {
            "score.wav": _sha256(score_path),
            "sfx.wav": _sha256(sfx_path),
        },
    }


def mix(
    voice: Path,
    score: Path,
    sfx: Path,
    cues: list[dict],
    output: Path,
    *,
    music_db: float = 0.0,
    sfx_db: float = 0.0,
) -> dict:
    """De-ess/normalize voice and mix it with score and SFX into four stems.

    Inputs must be the 75 s, 48 kHz, 16-bit PCM files described in the module
    docstring; cues carry ``start``/``stop`` in 48 kHz samples.  Output stems
    are stereo 48 kHz 16-bit PCM, jointly attenuated only if the mix would
    otherwise exceed headroom, and ``master.wav`` is the exact sample sum of
    the other three stems.  Returns metadata including ``cost: 0``.
    """
    out_dir = _output_dir(output)
    music_db = _validate_db(music_db, "music_db")
    sfx_db = _validate_db(sfx_db, "sfx_db")
    spans = _validate_cues(cues)

    voice_pcm = _read_pcm16(voice, 1, "voice")[:, 0]
    music_pcm = _read_pcm16(score, 2, "score")
    sfx_pcm = _read_pcm16(sfx, 2, "sfx")

    sr = SAMPLE_RATE
    n_total = FRAMES

    # Per-cue voice chain matching production/fine/mix.py: high-pass, linked
    # RMS de-esser, normalize, soft clip, and short edge fades.
    voice_track = voice_pcm.astype(np.float64) / 32768.0
    for start, stop in spans:
        x = voice_pcm[start:stop].astype(np.float64)
        x = sosfilt(butter(2, 78, fs=sr, btype="highpass", output="sos"), x)
        top = _filt(x, 5500, 11400)
        ratio = np.sqrt(
            np.maximum(0, uniform_filter1d(top**2, 720))
        ) / (np.sqrt(np.maximum(0, uniform_filter1d(x**2, 720))) + 0.001)
        x -= 0.28 * top * np.clip((ratio - 0.46) * 3, 0, 1)
        rms = np.sqrt(np.mean(x * x))
        if rms > 0:
            x *= 0.141 / rms
            x = 0.73 * np.tanh(x / 0.73)
        else:
            x = np.zeros_like(x)
        n = len(x)
        if n >= 360:
            x[:360] *= np.linspace(0, 1, 360)
        else:
            x *= np.linspace(0, 1, n)
        if n >= 720:
            x[-720:] *= np.linspace(1, 0, 720)
        else:
            x *= np.linspace(1, 0, n)
        voice_track[start:stop] = x

    # Voice-triggered music duck (same lead/plateau/tail as the original mix).
    env = np.ones(n_total, dtype=np.float64)
    for start, stop in spans:
        at = start / sr
        end = stop / sr
        t = np.arange(max(0, start - 12000), min(stop + 23800, n_total))
        env[t] = np.minimum(
            env[t],
            np.interp(
                t / sr,
                [at - 0.235, at, end + 0.035, end + 0.475],
                [1.0, DUCK_LEVEL, DUCK_LEVEL, 1.0],
            ),
        )

    # The score/SFX files already contain the original final fade.
    music_track = music_pcm.astype(np.float64) / 32768.0
    music_track *= env[:, None]
    music_track *= 10.0 ** (music_db / 20.0)
    sfx_track = sfx_pcm.astype(np.float64) / 32768.0
    sfx_track *= 10.0 ** (sfx_db / 20.0)

    # Voice received the same end fade as the dry track in the original mix.
    fade = np.clip((DURATION - np.arange(n_total) / sr) / 0.83, 0, 1)
    voice_track *= fade
    voice_stereo = np.column_stack([voice_track, voice_track])

    master_sum = voice_stereo + music_track + sfx_track
    peak = float(np.max(np.abs(master_sum)))
    headroom_gain = 1.0
    if peak > HEADROOM_TARGET:
        headroom_gain = HEADROOM_TARGET / peak
        voice_stereo *= headroom_gain
        music_track *= headroom_gain
        sfx_track *= headroom_gain

    voice_q = _quantize(voice_stereo)
    music_q = _quantize(music_track)
    sfx_q = _quantize(sfx_track)
    master_q = (
        voice_q.astype(np.int32)
        + music_q.astype(np.int32)
        + sfx_q.astype(np.int32)
    )
    if np.max(np.abs(master_q)) > 32767:
        raise RuntimeError("Mixed master would clip")
    master_pcm = master_q.astype("<i2")

    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "voice": out_dir / "voice.wav",
        "music": out_dir / "music.wav",
        "sfx": out_dir / "sfx.wav",
        "master": out_dir / "master.wav",
    }
    _write_wav_atomic(paths["voice"], voice_q)
    _write_wav_atomic(paths["music"], music_q)
    _write_wav_atomic(paths["sfx"], sfx_q)
    _write_wav_atomic(paths["master"], master_pcm)

    return {
        "cost": 0,
        "sample_rate": SAMPLE_RATE,
        "channels": CHANNELS,
        "sample_width": SAMPLE_WIDTH,
        "frames": FRAMES,
        "duration": DURATION,
        "music_db": music_db,
        "sfx_db": sfx_db,
        "headroom_gain": headroom_gain,
        "peak": float(np.max(np.abs(master_q))) / 32767.0,
        "files": {name: str(path) for name, path in paths.items()},
        "sha256": {name + ".wav": _sha256(path) for name, path in paths.items()},
    }
