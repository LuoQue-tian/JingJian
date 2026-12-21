"""Offline English speech synthesis for the video pipeline.

Two local providers share one entry point:

``kokoro``
    Local Kokoro v1.0 int8 ONNX model.  The model directory and the
    af_heart/af_bella blend are the same ones used by
    ``production/fine/voice.py``.  ``ipa`` is required because the model
    speaks phonemes; ``text`` is still part of the request contract.

``sapi``
    Windows SAPI5 voice ``Microsoft Zira Desktop`` rendered into an
    ``SpFileStream``.  Audio is written only to the file stream, never to the
    default speaker.  The text is passed with ``SVSFIsNotXML`` so it is spoken
    as plain text: it is never parsed as XML and never used as a command.

``synthesize`` writes one 48 kHz, mono, 16-bit PCM WAV to the requested path
and returns provider metadata.  It deliberately does no caching, retrying or
billing; those stay with the caller.
"""

import hashlib
import json
import math
import os
import sys
import tempfile
import threading
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

SAMPLE_RATE = 48000
KOKORO_SAMPLE_RATE = 24000
if __package__ and '.' in __package__:
    from ..paths import KOKORO
else:
    KOKORO = Path(os.getenv('JINGJIAN_TOOLS', 'D:/DevelopmentTools/JingJian'))/'Kokoro'
DEFAULT_MODEL_DIR = str(KOKORO)
VOICE_BLEND = (("af_heart", 0.82), ("af_bella", 0.18))

SAPI_LANGUAGE = "Language=409"
SAPI_VOICE_PREFIX = "Microsoft Zira"
SVSF_IS_NOT_XML = 16
SAFT_48KHZ_16BIT_MONO = 38
SSFM_CREATE_FOR_WRITE = 3

_kokoro_lock = threading.Lock()
_kokoro_state = None


def _read_speed(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("'speed' must be a positive number")
    speed = float(value)
    if not math.isfinite(speed) or speed <= 0.0:
        raise ValueError("'speed' must be a positive number")
    return speed


def _resample(samples: np.ndarray, source_rate: int) -> np.ndarray:
    if source_rate == SAMPLE_RATE:
        return samples
    divisor = math.gcd(source_rate, SAMPLE_RATE)
    return resample_poly(
        samples,
        SAMPLE_RATE // divisor,
        source_rate // divisor,
    )


def _to_pcm16(samples: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2")


def _write_wav(path: Path, samples: np.ndarray) -> None:
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(samples.tobytes())


def _load_kokoro() -> dict:
    global _kokoro_state
    with _kokoro_lock:
        if _kokoro_state is not None:
            return _kokoro_state

        model_dir = Path(os.environ.get("SPECT_MODELS", DEFAULT_MODEL_DIR))
        onnx_path = model_dir / "kokoro-v1.0.int8.onnx"
        voices_path = model_dir / "voices-v1.0.bin"
        config_path = model_dir / "kokoro_onnx" / "config.json"
        missing = [str(p) for p in (onnx_path, voices_path, config_path) if not p.is_file()]
        if missing:
            raise RuntimeError("Kokoro model files not found: " + ", ".join(missing))

        if str(model_dir) not in sys.path:
            sys.path.insert(0, str(model_dir))
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - environment problem
            raise RuntimeError(
                f"onnxruntime is required for the kokoro provider (looked in {model_dir})"
            ) from exc

        options = ort.SessionOptions()
        options.intra_op_num_threads = 5
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(
            str(onnx_path),
            options,
            providers=["CPUExecutionProvider"],
        )

        with np.load(voices_path, allow_pickle=False) as pack:
            pack_bella = pack["af_bella"]
            style = np.zeros_like(pack["af_heart"])
            for name, weight in VOICE_BLEND:
                style = style + weight * pack[name]

        vocab = json.loads(config_path.read_text("utf-8"))["vocab"]
        _kokoro_state = {"session": session, "style": style, "bella": pack_bella, "vocab": vocab}
        return _kokoro_state


def _synthesize_kokoro(ipa: str, speed: float, tone="style") -> np.ndarray:
    state = _load_kokoro()
    vocab = state["vocab"]

    unsupported = sorted({ch for ch in ipa if ch not in vocab})
    if unsupported:
        raise ValueError(
            "ipa contains characters outside the Kokoro vocabulary: "
            + " ".join(repr(ch) for ch in unsupported)
        )

    tokens = [vocab[ch] for ch in ipa]
    style = state[tone]
    if len(tokens) >= style.shape[0]:
        raise ValueError(
            f"ipa is too long for the Kokoro style table ({len(tokens)} >= {style.shape[0]})"
        )

    audio = state["session"].run(
        None,
        {
            "tokens": np.array([[0, *tokens, 0]], dtype=np.int64),
            "style": style[len(tokens)],
            "speed": np.array([speed], dtype=np.float32),
        },
    )[0].reshape(-1).astype(np.float32, copy=False)

    active = np.flatnonzero(np.abs(audio) > 0.004)
    if active.size:
        audio = audio[max(0, int(active[0]) - 1200) : int(active[-1]) + 2200]
    if audio.size == 0 or not np.any(np.abs(audio) > 0.004):
        raise RuntimeError("Kokoro produced no usable audio")

    return _resample(audio, KOKORO_SAMPLE_RATE)


def _sapi_rate(speed: float) -> int:
    # SAPI Rate is an integer -10..10.  On Zira one step changes duration by
    # roughly exp(0.106), so pick the closest step and clamp at the ends.
    if speed == 1.0:
        return 0
    return max(-10, min(10, int(round(math.log(speed) / 0.106))))


def _render_sapi(text: str, rate: int, path: Path, *, language=SAPI_LANGUAGE,
                 prefix=SAPI_VOICE_PREFIX) -> None:
    from win32com.client import dynamic

    voice = dynamic.Dispatch("SAPI.SpVoice")
    available = voice.GetVoices(language) or []
    candidates = [
        item
        for item in available
        if item.GetDescription().startswith(prefix)
    ]
    if len(candidates) != 1:
        raise RuntimeError(
            f"SAPI needs exactly one voice starting with {prefix!r}, "
            f"found {len(candidates)}"
        )
    voice.Voice = candidates[0]
    voice.Rate = rate

    stream = dynamic.Dispatch("SAPI.SpFileStream")
    try:
        # Must be set before Open.  SAFT48kHz16BitMono gives a native 48 kHz
        # file; if an engine rejects it we resample the default format instead.
        stream.Format.Type = SAFT_48KHZ_16BIT_MONO
    except Exception:
        pass

    stream.Open(str(path), SSFM_CREATE_FOR_WRITE, False)
    try:
        # Point the voice at the file stream before speaking.  With an
        # explicit AudioOutputStream SAPI never touches a speaker.
        voice.AudioOutputStream = stream
        # SVSFIsNotXML: speak the string literally instead of parsing XML.
        voice.Speak(text, SVSF_IS_NOT_XML)
    finally:
        stream.Close()


def _read_wav_mono(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wav:
        channels = wav.getnchannels()
        width = wav.getsampwidth()
        rate = wav.getframerate()
        raw = wav.readframes(wav.getnframes())

    if width == 2:
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        audio = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise RuntimeError(f"unsupported SAPI sample width: {width} bytes")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio, rate


def _synthesize_sapi(text: str, speed: float) -> np.ndarray:
    try:
        import pythoncom
    except ImportError as exc:  # pragma: no cover - environment problem
        raise RuntimeError("the sapi provider requires pywin32 (win32com)") from exc

    with tempfile.TemporaryDirectory(prefix="speech-sapi-") as tmp:
        rendered = Path(tmp) / "zira.wav"
        pythoncom.CoInitialize()
        try:
            _render_sapi(text, _sapi_rate(speed), rendered)
        finally:
            pythoncom.CoUninitialize()
        audio, rate = _read_wav_mono(rendered)

    if audio.size == 0:
        raise RuntimeError("SAPI produced no audio")
    return _resample(audio, rate)


def synthesize(request: dict, output: Path) -> dict:
    """Render one request to ``output`` and return metadata.

    ``request`` keys: ``provider`` (``"kokoro"`` or ``"sapi"``), ``text``,
    optional ``ipa`` (required for kokoro) and optional ``speed`` (default
    1.0, a multiplier where values above 1 are faster).

    The written file is always 48 kHz, mono, 16-bit PCM.  The returned dict
    contains ``provider``, ``sha256`` (of the file), ``duration_samples``,
    ``sample_rate`` and ``cost`` (always 0).
    """
    if not isinstance(request, dict):
        raise TypeError("request must be a dict")

    provider = request.get("provider")
    text = request.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("'text' must be a non-empty string")
    speed = _read_speed(request.get("speed", 1.0))

    if provider == "kokoro":
        ipa = request.get("ipa")
        if not isinstance(ipa, str) or not ipa.strip():
            raise ValueError("'ipa' is required for the kokoro provider")
        tone = request.get("tone", "style")
        if tone not in ("style", "bella"):
            raise ValueError("Unknown Kokoro voice")
        audio = _synthesize_kokoro(ipa, speed, tone)
    elif provider == "sapi":
        audio = _synthesize_sapi(text, speed)
    else:
        raise ValueError(f"unsupported provider: {provider!r}")

    pcm = _to_pcm16(audio)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)

    handle, tmp_name = tempfile.mkstemp(
        prefix=target.stem + "-",
        suffix=".wav",
        dir=str(target.parent),
    )
    os.close(handle)
    tmp_path = Path(tmp_name)
    try:
        _write_wav(tmp_path, pcm)
        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()

    return {
        "provider": provider,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "duration_samples": int(pcm.size),
        "sample_rate": SAMPLE_RATE,
        "cost": 0,
    }
