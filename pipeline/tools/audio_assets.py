"""D5 small reusable internal-preview audio asset library.

``build(output)`` writes exactly six 48 kHz / 16-bit PCM WAV files directly
under ``output`` and returns six JSON-serialisable metadata entries:

``sfx.wing@1`` .. ``sfx.chime@1``
    Four stereo procedural foley previews rendered offline through the
    independent event synthesisers in ``pipeline/tools/prism_audio.py`` with a
    fixed seed.  Trailing silence is trimmed while keeping a short natural
    tail, and short smooth edge fades prevent clicks.
``voice.kokoro@1``, ``voice.zira@1``
    The same three complete narration lines (source lines 21-23, the exact
    window 56.22-64.39 s) extracted from the existing dry voice takes
    ``pipeline/Kokoro.wav`` and ``pipeline/Zira.wav``.  No TTS is run and no
    voice is cloned; the pinned source hashes and line activity spans are
    checked before extraction.

Only ``output`` is written.  Synthesis is deterministic and offline, and the
module never changes the process working directory.
"""

from __future__ import annotations

import hashlib
import io
import math
import os
import tempfile
import wave
from pathlib import Path

import numpy as np

try:  # Package import (python -m pipeline.tools.audio_assets)
    from . import prism_audio
except ImportError:  # Direct module import with pipeline/tools on sys.path
    import prism_audio

__all__ = ["build"]

SAMPLE_RATE = 48000
CHANNELS_STEREO = 2
CHANNELS_MONO = 1
SAMPLE_WIDTH = 2
BITS = 16

REPO_ROOT = Path(__file__).resolve().parents[2]
PRISM_SOURCE = "pipeline/tools/prism_audio.py"
KOKORO_SOURCE = "pipeline/Kokoro.wav"
ZIRA_SOURCE = "pipeline/Zira.wav"

# Event RNG tag used by prism_audio._render_sfx for per-event generators.
_EVENT_TAG = 0x45564E54
# Extra headroom for the trimmed buffer before foley events are rendered.
_SFX_SEED_INDEX = 0
_SFX_SEED_SAMPLE = 0
SFX_PEAK_TARGET = 0.89
TRIM_DB = -60.0
TAIL_MARGIN_SECONDS = 0.06

_ACTIVE_THRESHOLD = 0.002  # -54 dBFS, used to locate audible speech/foley
_ACTIVE_INT_THRESHOLD = int(_ACTIVE_THRESHOLD * 32768)
_BOUNDARY_GUARD_SECONDS = 0.02
_LINE_EDGE_GUARD_SECONDS = 0.01

# ---------------------------------------------------------------------------
# Pinned source facts for the four foley previews
# ---------------------------------------------------------------------------

_SFX_SPECS = (
    {
        "kind": "wing",
        "id": "sfx.wing@1",
        "title": "飞蛾振翅",
        "tags": ["拟音", "振翅", "纸翼", "空气感", "立体声"],
        "file": "sfx_wing.wav",
        "func": "_add_wing",
        "buffer_seconds": 0.80,
        "fade_in_ms": 2.0,
        "fade_out_ms": 20.0,
        "params": {
            "stroke_offsets_s": [0.0, 0.095, 0.215],
            "stroke_levels": [1.0, 0.72, 0.44],
            "stroke_pan_offsets": [-0.10, 0.12, -0.03],
            "stroke_window_s": 0.18,
            "body_band_hz": [220.0, 1250.0],
            "silk_band_hz": [1400.0, 3600.0],
            "pitch_range": [0.88, 1.12],
            "base_pan_range": [-0.38, 0.38],
            "thump_base_hz": 105.0,
        },
    },
    {
        "kind": "glass",
        "id": "sfx.glass@1",
        "title": "磨砂玻璃轻触",
        "tags": ["拟音", "玻璃", "轻触", "磨砂", "立体声"],
        "file": "sfx_glass.wav",
        "func": "_add_glass",
        "buffer_seconds": 1.40,
        "fade_in_ms": 2.0,
        "fade_out_ms": 20.0,
        "params": {
            "life_s": 0.95,
            "note_choices_midi": [74, 76, 77, 81],
            "partials_ratio_weight_decay": [
                [1.0, 1.0, 0.26],
                [1.59, 0.32, 0.19],
                [2.14, 0.16, 0.14],
                [2.83, 0.065, 0.10],
            ],
            "contact_band_hz": [750.0, 4300.0],
            "frost_band_hz": [230.0, 900.0],
            "lowpass_hz": 3800.0,
            "base_pan_range": [-0.34, 0.34],
            "echo_delay_s": 0.045,
            "echo_gain": 0.35,
        },
    },
    {
        "kind": "glow",
        "id": "sfx.glow@1",
        "title": "暖光渐亮",
        "tags": ["拟音", "暖光", "和声", "渐亮", "立体声"],
        "file": "sfx_glow.wav",
        "func": "_add_glow",
        "buffer_seconds": 3.40,
        "fade_in_ms": 2.0,
        "fade_out_ms": 25.0,
        "params": {
            "life_s": 2.9,
            "chord_midi": [50, 57, 64, 71],
            "voice_amps": [0.036, 0.028, 0.023, 0.016],
            "voice_pans": [-0.38, 0.30, -0.18, 0.42],
            "attack_s": 0.55,
            "release_s": 1.55,
            "detune_range": [-0.0020, 0.0020],
            "bloom_hz": 1.7,
            "fog_band_hz": [1300.0, 3800.0],
            "fog_gain": 0.0055,
        },
    },
    {
        "kind": "chime",
        "id": "sfx.chime@1",
        "title": "玻璃清铃",
        "tags": ["拟音", "清铃", "玻璃", "回声", "立体声"],
        "file": "sfx_chime.wav",
        "func": "_add_chime",
        "buffer_seconds": 3.80,
        "fade_in_ms": 2.0,
        "fade_out_ms": 25.0,
        "params": {
            "life_s": 2.8,
            "note_choices_midi": [74, 77, 81, 83, 86],
            "partials_ratio_weight_decay": [
                [1.0, 1.0, 1.30],
                [2.01, 0.32, 0.95],
                [2.76, 0.17, 0.72],
                [4.08, 0.07, 0.48],
                [5.43, 0.028, 0.32],
            ],
            "lowpass_hz": 6500.0,
            "base_pan_range": [-0.32, 0.32],
            "echoes_delay_gain_pan": [
                [0.15, 0.32, 0.20],
                [0.33, 0.17, -0.18],
            ],
        },
    },
)

# ---------------------------------------------------------------------------
# Pinned source facts for the comparable narration audition
# ---------------------------------------------------------------------------

_SOURCE_FRAMES = 75 * SAMPLE_RATE
_VOICE_WINDOW_START = 56.22
_VOICE_WINDOW_END = 64.39
_VOICE_START_FRAME = int(round(_VOICE_WINDOW_START * SAMPLE_RATE))
_VOICE_END_FRAME = int(round(_VOICE_WINDOW_END * SAMPLE_RATE))

# Lines 21-23 of production/fine/story.json and the matching 26-row plans in
# pipeline/work/jobs.  Each slot ends where the next line's slot starts.
_VOICE_LINES = (
    {
        "id": 21,
        "start": 56.22,
        "end": 59.27,
        "start_frame": int(round(56.22 * SAMPLE_RATE)),
        "end_frame": int(round(59.27 * SAMPLE_RATE)),
        "text_en": "One root. Two ways to look.",
        "text_zh": "一个词根，两种「看」。",
        "ipa": "wˈʌn ɹˈuːt. tˈuː wˈeɪz tə lˈʊk.",
        "speed": 1.01,
    },
    {
        "id": 22,
        "start": 59.27,
        "end": 62.69,
        "start_frame": int(round(59.27 * SAMPLE_RATE)),
        "end_frame": int(round(62.69 * SAMPLE_RATE)),
        "text_en": "Which word means to look closely?",
        "text_zh": "哪个词表示仔细查看？",
        "ipa": "wɪʧ wˈɜːɹd miːnz tə lˈʊk klˈoʊsli?",
        "speed": 1.03,
    },
    {
        "id": 23,
        "start": 62.69,
        "end": 64.39,
        "start_frame": int(round(62.69 * SAMPLE_RATE)),
        "end_frame": int(round(64.39 * SAMPLE_RATE)),
        "text_en": "Inspect.",
        "text_zh": "仔细检查。",
        "ipa": "ɪnspˈɛkt.",
        "speed": 0.91,
    },
)

_VOICE_SPECS = {
    "kokoro": {
        "id": "voice.kokoro@1",
        "title": "Kokoro 旁白试听",
        "tags": ["旁白", "试听", "科科罗声线", "英语", "原片对照"],
        "file": "voice_kokoro.wav",
        "source": KOKORO_SOURCE,
        "source_job": "75dfff2c65f2552895843f63f0b5a092c73cf308540fca92c3852c7cb6cd44b0",
        "expected_sha256": "0c5d720753a7b258c993d6ccefd037e7c8f7d48c9aee22bd774422e1c3efd6e1",
        "voice": {
            "provider": "kokoro",
            "model": "kokoro-v1.0.int8.onnx",
            "voice_blend": {"af_heart": 0.82, "af_bella": 0.18},
            "runtime": "onnxruntime CPUExecutionProvider; Python 3.11.0; numpy 2.4.6",
            "mode": "existing_dry_take",
            "description": (
                "本地 Kokoro v1.0 int8 英语女声，af_heart 0.82 与 af_bella 0.18 "
                "预置音色混合，按 IPA 音素与逐句 speed 合成；沿用原片干声，不是克隆"
            ),
        },
        "model_hashes": {
            "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
            "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
            "kokoro_onnx/config.json": "5599150688395308ef8a56a2649446a9337755204c80c17265abd82a000bc14b",
        },
    },
    "zira": {
        "id": "voice.zira@1",
        "title": "Zira 旁白试听",
        "tags": ["旁白", "试听", "泽拉声线", "英语", "原片对照"],
        "file": "voice_zira.wav",
        "source": ZIRA_SOURCE,
        "source_job": "1ec4bd55a63a9d85cc4411c2f7ceb636b16af04bf399461c4ff52327387e9c3d",
        "expected_sha256": "67fdb99484137552ff92fa0ddc38b7cd3e055d8b320cbccd08f54905b13e3de1",
        "voice": {
            "provider": "sapi",
            "engine": "Windows SAPI5 SpVoice / SpFileStream",
            "voice": "Microsoft Zira Desktop",
            "language": "Language=409",
            "os_build": "26300",
            "runtime": "pywin32; Python 3.11.0; numpy 2.4.6",
            "mode": "existing_dry_take",
            "source_note": (
                "原片 Zira 第 1 句曾单独用 speed=1.37 重配以消除超时；"
                "本窗口为第 21–23 句，直接取自已核验干声，未重新合成"
            ),
            "description": (
                "Windows 本机 SAPI5 英语女声 Microsoft Zira，经 SpFileStream "
                "离线写入 48 kHz 单声道干声，逐句 speed 换算为整数 SAPI Rate"
                "（速度换算为近似值）；沿用原片干声，不是克隆"
            ),
        },
        "model_hashes": {},
    },
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _project_path(relative: str) -> Path:
    return REPO_ROOT / Path(relative)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _to_pcm16(samples: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")


def _output_dir(value) -> Path:
    if isinstance(value, bool) or not isinstance(value, (str, os.PathLike)):
        raise TypeError("output must be a directory path")
    path = Path(value)
    if path.exists() and not path.is_dir():
        raise ValueError("output must be a directory path")
    return path


def _write_wav_atomic(path: Path, pcm: np.ndarray, channels: int) -> None:
    """Write interleaved int16 PCM as a canonical 48 kHz/16-bit WAV."""
    if pcm.dtype != np.dtype("<i2") or pcm.ndim != 2 or pcm.shape[1] != channels:
        raise ValueError("WAV data must be int16 PCM with the expected channels")
    handle, tmp_name = tempfile.mkstemp(
        prefix=f".{path.stem}-", suffix=".wav", dir=str(path.parent)
    )
    os.close(handle)
    tmp_path = Path(tmp_name)
    try:
        with wave.open(str(tmp_path), "wb") as wav:
            wav.setnchannels(channels)
            wav.setsampwidth(SAMPLE_WIDTH)
            wav.setframerate(SAMPLE_RATE)
            wav.setcomptype("NONE", "NONE")
            wav.writeframes(pcm.tobytes())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def _sapi_rate(speed: float) -> int:
    """Same approximation as ``pipeline.tools.speech._sapi_rate``."""
    if speed == 1.0:
        return 0
    return max(-10, min(10, int(round(math.log(speed) / 0.106))))


# ---------------------------------------------------------------------------
# Procedural foley previews (prism_audio independent event synthesisers)
# ---------------------------------------------------------------------------


def _render_foley(spec: dict) -> tuple[np.ndarray, dict]:
    kind = spec["kind"]
    sr = prism_audio.SAMPLE_RATE
    if sr != SAMPLE_RATE or prism_audio.CHANNELS != CHANNELS_STEREO:
        raise RuntimeError("prism_audio format is incompatible with the asset library")
    if kind not in prism_audio.KIND_CODES:
        raise ValueError(f"unsupported foley kind: {kind}")

    buffer_frames = int(round(spec["buffer_seconds"] * sr))
    stereo = np.zeros((buffer_frames, CHANNELS_STEREO), dtype=np.float64)
    seed_components = [
        int(prism_audio.SEED),
        _EVENT_TAG,
        _SFX_SEED_INDEX,
        _SFX_SEED_SAMPLE,
        int(prism_audio.KIND_CODES[kind]),
    ]
    rng = np.random.default_rng(seed_components)
    renderers = {
        "wing": prism_audio._add_wing,
        "glass": prism_audio._add_glass,
        "glow": prism_audio._add_glow,
        "chime": prism_audio._add_chime,
    }
    renderers[kind](stereo, 0, rng)

    raw_peak = float(np.max(np.abs(stereo)))
    if not math.isfinite(raw_peak) or raw_peak <= 0.0:
        raise RuntimeError(f"foley {kind} rendered silence")

    # Trim trailing silence relative to the event peak, keeping a natural tail.
    threshold = max(raw_peak * 10.0 ** (TRIM_DB / 20.0), 1.0 / 32768.0)
    active = np.flatnonzero(np.max(np.abs(stereo), axis=1) > threshold)
    if active.size == 0:
        raise RuntimeError(f"foley {kind} has no active region")
    last_active = int(active[-1])
    tail_margin = int(round(TAIL_MARGIN_SECONDS * sr))
    keep = min(buffer_frames, last_active + 1 + tail_margin)
    stereo = stereo[:keep].copy()

    fade_in = int(round(spec["fade_in_ms"] * sr / 1000.0))
    fade_out = int(round(spec["fade_out_ms"] * sr / 1000.0))
    stereo *= prism_audio._edge_envelope(keep, fade_in, fade_out, 0.25)[:, None]

    peak = float(np.max(np.abs(stereo)))
    if not math.isfinite(peak) or peak <= 0.0:
        raise RuntimeError(f"foley {kind} has no peak after processing")
    peak_gain = SFX_PEAK_TARGET / peak
    stereo *= peak_gain
    pcm = _to_pcm16(stereo)
    pcm[0, :] = 0
    pcm[-1, :] = 0

    recipe = {
        "source_summary": (
            f"由 {PRISM_SOURCE} 的独立拟音函数 {spec['func']} 离线合成；"
            "固定种子，不含环境底噪或混响；按 -60 dB（相对峰值）裁去尾部静音，"
            f"保留 {int(round(TAIL_MARGIN_SECONDS * 1000))} ms 自然尾音；"
            "首尾平滑淡化防爆音；仅做峰值归一化，不改变波形形状"
        ),
        "generator": f"{PRISM_SOURCE}:{spec['func']}",
        "prism_audio_sha256": _sha256_file(_project_path(PRISM_SOURCE)),
        "method": "procedural_foley",
        "seed": int(prism_audio.SEED),
        "rng": "numpy.random.default_rng(seed_components)",
        "rng_seed_components": seed_components,
        "event": {"index": _SFX_SEED_INDEX, "sample": _SFX_SEED_SAMPLE, "kind": kind},
        "params": spec["params"],
        "sample": {
            "rate": SAMPLE_RATE,
            "bits": BITS,
            "sample_width": SAMPLE_WIDTH,
            "channels": CHANNELS_STEREO,
            "encoding": "PCM",
        },
        "postprocess": {
            "raw_buffer_seconds": spec["buffer_seconds"],
            "trim_db_relative_peak": TRIM_DB,
            "tail_margin_seconds": TAIL_MARGIN_SECONDS,
            "trimmed_seconds": round(keep / sr, 6),
            "fade_in_ms": spec["fade_in_ms"],
            "fade_out_ms": spec["fade_out_ms"],
            "fade_shape": "smoothstep",
            "peak_target": SFX_PEAK_TARGET,
            "peak_gain": round(float(peak_gain), 9),
        },
    }
    return pcm, recipe


# ---------------------------------------------------------------------------
# Voice audition extraction from the existing dry takes
# ---------------------------------------------------------------------------


def _load_voice(path: Path, spec: dict) -> tuple[np.ndarray, dict]:
    """Verify a pinned dry voice take and slice the shared audition window."""
    if not isinstance(path, (str, os.PathLike)):
        raise TypeError("voice source must be a file path")
    path = Path(path)
    if not path.is_file():
        raise ValueError(f"voice source not found: {spec['source']}")
    data = path.read_bytes()
    actual_sha256 = _sha256_bytes(data)
    if actual_sha256 != spec["expected_sha256"]:
        raise ValueError(
            f"voice source sha256 mismatch for {spec['source']}: "
            f"expected {spec['expected_sha256']}, got {actual_sha256}"
        )

    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            params = (
                wav.getnchannels(),
                wav.getsampwidth(),
                wav.getframerate(),
                wav.getcomptype(),
            )
            if params != (CHANNELS_MONO, SAMPLE_WIDTH, SAMPLE_RATE, "NONE"):
                raise ValueError("voice source must be mono 48 kHz 16-bit PCM WAV")
            frames = int(wav.getnframes())
            raw = wav.readframes(frames)
    except ValueError:
        raise
    except (wave.Error, OSError, EOFError) as exc:
        raise ValueError("voice source is not a valid PCM WAV file") from exc
    if len(raw) != frames * SAMPLE_WIDTH:
        raise ValueError("voice source is truncated")
    if frames != _SOURCE_FRAMES:
        raise ValueError(
            f"voice source must contain exactly 75 seconds, got {frames} frames"
        )

    pcm = np.frombuffer(raw, dtype="<i2").reshape(-1).astype(np.int32)

    # Verify title/sentence timing against the original slot plan: every line
    # slot must contain audible speech that starts and ends inside its slot,
    # and the three lines must be separated rather than one continuous block.
    active_ranges: list[list[float]] = []
    slot_rms: list[float] = []
    edge_guard = int(round(_LINE_EDGE_GUARD_SECONDS * SAMPLE_RATE))
    for line in _VOICE_LINES:
        a, b = line["start_frame"], line["end_frame"]
        segment = pcm[a:b]
        active = np.flatnonzero(np.abs(segment) > _ACTIVE_INT_THRESHOLD)
        if active.size == 0:
            raise ValueError(f"line {line['id']} has no audible speech in its slot")
        first, last = int(active[0]), int(active[-1])
        if first < edge_guard or (segment.size - 1 - last) < edge_guard:
            raise ValueError(
                f"line {line['id']} speech touches its slot boundary; "
                "cannot confirm complete sentence timing"
            )
        level = float(
            np.sqrt(np.mean((segment.astype(np.float64) / 32768.0) ** 2))
        )
        if level < 0.02:
            raise ValueError(f"line {line['id']} is unexpectedly quiet")
        active_ranges.append(
            [round((a + first) / SAMPLE_RATE, 3), round((a + last) / SAMPLE_RATE, 3)]
        )
        slot_rms.append(round(level, 6))
    for previous, current in zip(active_ranges, active_ranges[1:]):
        if previous[1] >= current[0]:
            raise ValueError("speech lines overlap; line timing is not separable")

    # The audition window must open and close in silence so neither take is cut.
    guard = int(round(_BOUNDARY_GUARD_SECONDS * SAMPLE_RATE))
    window = pcm[_VOICE_START_FRAME:_VOICE_END_FRAME]
    if window.size <= 2 * guard:
        raise ValueError("audition window is too short")
    if int(np.max(np.abs(window[:guard]))) > _ACTIVE_INT_THRESHOLD:
        raise ValueError("audition window does not start in silence")
    if int(np.max(np.abs(window[-guard:]))) > _ACTIVE_INT_THRESHOLD:
        raise ValueError("audition window does not end in silence")

    # Slice on integer samples, fade only the (silent) edges, and keep the
    # interior samples bit-exact so the two voices remain directly comparable.
    fade = int(round(0.005 * SAMPLE_RATE))
    envelope = prism_audio._edge_envelope(window.size, fade, fade, 0.05)
    faded = np.rint(window.astype(np.float64) * envelope).astype(np.int64)
    out = np.clip(faded, -32768, 32767).astype("<i2").reshape(-1, CHANNELS_MONO)

    verification = {
        "source_sha256_match": True,
        "content_confirmed": True,
        "timing_confirmed": True,
        "lines_checked": [line["id"] for line in _VOICE_LINES],
        "active_ranges_seconds": active_ranges,
        "slot_rms": slot_rms,
        "boundary_silence_ms": int(round(_BOUNDARY_GUARD_SECONDS * 1000)),
        "active_threshold": _ACTIVE_THRESHOLD,
    }
    return out, verification


def _voice_recipe(spec: dict, verification: dict) -> dict:
    provider = spec["voice"]["provider"]
    line_parameters = []
    lines = []
    for line in _VOICE_LINES:
        lines.append(
            {
                "id": line["id"],
                "start": line["start"],
                "end": line["end"],
                "text_en": line["text_en"],
                "text_zh": line["text_zh"],
            }
        )
        parameters = {"id": line["id"], "speed": line["speed"]}
        if provider == "kokoro":
            parameters["ipa"] = line["ipa"]
        else:
            parameters["sapi_rate"] = _sapi_rate(line["speed"])
        line_parameters.append(parameters)

    other_source = ZIRA_SOURCE if provider == "kokoro" else KOKORO_SOURCE
    frames = _VOICE_END_FRAME - _VOICE_START_FRAME
    recipe = {
        "source_summary": (
            f"从 {spec['source']} 提取原片第 21–23 句（共 3 句完整旁白）的干声，"
            f"与 {other_source} 使用完全相同的 {_VOICE_WINDOW_START:.2f}–"
            f"{_VOICE_WINDOW_END:.2f} s 时间窗；源文件哈希、句内语音活动与"
            "时标已核对；未新增 TTS，未克隆声线；只做切片与 5 ms 边缘淡化"
        ),
        "source_job": spec["source_job"],
        "source_sha256": spec["expected_sha256"],
        "window_seconds": [_VOICE_WINDOW_START, _VOICE_WINDOW_END],
        "lines": lines,
        "voice": dict(spec["voice"]),
        "line_parameters": line_parameters,
        "model_hashes": dict(spec["model_hashes"]),
        "sample": {
            "rate": SAMPLE_RATE,
            "bits": BITS,
            "sample_width": SAMPLE_WIDTH,
            "channels": CHANNELS_MONO,
            "encoding": "PCM",
        },
        "extract": {
            "start_frame": _VOICE_START_FRAME,
            "end_frame": _VOICE_END_FRAME,
            "frames": frames,
            "duration": frames / SAMPLE_RATE,
            "gain": 1.0,
            "resampled": False,
            "fade_in_ms": 5.0,
            "fade_out_ms": 5.0,
            "fade_shape": "smoothstep",
        },
        "verification": verification,
        "cloned": False,
        "new_tts": False,
    }
    return recipe


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def build(output: Path) -> list[dict]:
    """Write six WAV assets under ``output`` and return six metadata entries.

    The four ``sfx.*`` files are deterministic 48 kHz/16-bit stereo procedural
    foley previews; the two ``voice.*`` files are mono slices of the same
    three-line narration window from the existing Kokoro and Zira dry takes.
    No file outside ``output`` is written and no TTS engine is invoked.
    """
    out_dir = _output_dir(output)

    rendered: list[tuple[dict, np.ndarray, int, dict]] = []
    for spec in _SFX_SPECS:
        pcm, recipe = _render_foley(spec)
        rendered.append((spec, pcm, CHANNELS_STEREO, recipe))

    for key in ("kokoro", "zira"):
        spec = _VOICE_SPECS[key]
        pcm, verification = _load_voice(_project_path(spec["source"]), spec)
        recipe = _voice_recipe(spec, verification)
        rendered.append((spec, pcm, CHANNELS_MONO, recipe))

    out_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []
    for spec, pcm, channels, recipe in rendered:
        path = out_dir / spec["file"]
        _write_wav_atomic(path, pcm, channels)
        entries.append(
            {
                "id": spec["id"],
                "kind": "sfx" if spec["file"].startswith("sfx") else "voice",
                "title": spec["title"],
                "tags": list(spec["tags"]),
                "file": spec["file"],
                "sha256": _sha256_file(path),
                "source": spec["source"]
                if "source" in spec
                else _project_path(PRISM_SOURCE).relative_to(REPO_ROOT).as_posix(),
                "scope": "internal-preview",
                "recipe": recipe,
                "duration": float(pcm.shape[0]) / SAMPLE_RATE,
            }
        )
    return entries


if __name__ == "__main__":  # pragma: no cover - manual smoke helper
    import json
    import sys

    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("audio-assets")
    print(json.dumps(build(target), ensure_ascii=False, indent=2))
