"""Focused tests for pipeline.tools.soundtrack.

Run from the repository root:

    python -B -m unittest pipeline.tools.test_soundtrack -v

The full 75 s score is synthesized only once per test run; mix tests use tiny
synthetic 75 s PCM inputs so they stay fast and independent of the score.
"""

import hashlib
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soundtrack

SR = 48000
N = SR * 75
SCORE_SHA256 = "51599508e74244a2c5968ff785143f2bb00b6ea942e8b7c55a11e15a17b9f934"
SFX_SHA256 = "d43b35d31ab6ae51563eeb10f776164e6f01966b81eb0235d0ca32257d32ac20"


def write_pcm(path: Path, data: np.ndarray, channels: int, rate: int = SR, width: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.setcomptype("NONE", "NONE")
        wav.writeframes(data.tobytes())


def read_stereo(path: Path) -> tuple[tuple[int, int, int, int], np.ndarray]:
    with wave.open(str(path), "rb") as wav:
        info = (
            wav.getnchannels(),
            wav.getsampwidth(),
            wav.getframerate(),
            wav.getnframes(),
        )
        raw = wav.readframes(info[3])
    data = np.frombuffer(raw, dtype="<i2").reshape(-1, info[0])
    return info, data


def rms(values: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.asarray(values, dtype=np.float64) ** 2)))


def tone_ratio(values: np.ndarray, high: float, low: float) -> float:
    t = np.arange(len(values), dtype=np.float64) / SR
    hi = abs(np.sum(values * np.exp(-2j * np.pi * high * t)))
    lo = abs(np.sum(values * np.exp(-2j * np.pi * low * t)))
    return float(hi / lo)


class ScoreTests(unittest.TestCase):
    def test_score_writes_reproducible_stems(self):
        cwd = Path.cwd()
        with tempfile.TemporaryDirectory(prefix="soundtrack-score-") as tmp:
            out = Path(tmp) / "nested" / "out"
            result = soundtrack.score(out)

            self.assertEqual(Path.cwd(), cwd)
            self.assertEqual(result["cost"], 0)
            self.assertEqual(result["sample_rate"], SR)
            self.assertEqual(result["channels"], 2)
            self.assertEqual(result["sample_width"], 2)
            self.assertEqual(result["frames"], N)
            self.assertEqual(result["duration"], 75)
            self.assertEqual(result["files"]["score"], str(out / "score.wav"))
            self.assertEqual(result["files"]["sfx"], str(out / "sfx.wav"))
            self.assertEqual(result["sha256"]["score.wav"], SCORE_SHA256)
            self.assertEqual(result["sha256"]["sfx.wav"], SFX_SHA256)

            for name in ("score", "sfx"):
                path = out / f"{name}.wav"
                info, pcm = read_stereo(path)
                self.assertEqual(info, (2, 2, SR, N))
                self.assertEqual(
                    hashlib.sha256(path.read_bytes()).hexdigest(),
                    result["sha256"][f"{name}.wav"],
                )
                self.assertGreater(int(np.max(np.abs(pcm))), 0)
                self.assertLess(int(np.max(np.abs(pcm))), int(0.99 * 32768))

    def test_score_rejects_invalid_output(self):
        with tempfile.TemporaryDirectory(prefix="soundtrack-score-bad-") as tmp:
            root = Path(tmp)
            existing = root / "existing-file"
            existing.write_text("not a directory", encoding="utf8")
            with self.assertRaises(ValueError):
                soundtrack.score(existing)
            with self.assertRaises((TypeError, ValueError)):
                soundtrack.score(None)


class MixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="soundtrack-mix-")
        cls.root = Path(cls._tmp.name)
        t = np.arange(N, dtype=np.float64) / SR

        score_mono = np.round(0.25 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2")
        cls.score_path = cls.root / "score.wav"
        write_pcm(cls.score_path, np.column_stack([score_mono, score_mono]), 2)

        sfx_mono = np.round(0.15 * np.sin(2 * np.pi * 1000 * t) * 32767).astype("<i2")
        cls.sfx_path = cls.root / "sfx.wav"
        write_pcm(cls.sfx_path, np.column_stack([sfx_mono, sfx_mono]), 2)

        voice = np.zeros(N, dtype="<i2")
        cls.cues = [
            {"id": 1, "start": 48000, "stop": 144000, "slot_end": 144000},
            {"id": 2, "start": 240000, "stop": 336000, "slot_end": 336000},
        ]
        for cue in cls.cues:
            a, b = cue["start"], cue["stop"]
            tt = np.arange(b - a, dtype=np.float64) / SR
            signal = 12000 * np.sin(2 * np.pi * 200 * tt) + 24000 * np.sin(
                2 * np.pi * 8000 * tt
            )
            voice[a:b] = np.round(signal).astype("<i2")
        cls.voice_path = cls.root / "voice.wav"
        write_pcm(cls.voice_path, voice, 1)

        cls.bad = cls.root / "bad"
        cls.bad.mkdir()
        (cls.bad / "notwav.wav").write_bytes(b"this is not a wav file")
        write_pcm(cls.bad / "rate.wav", np.zeros(0, dtype="<i2"), 1, rate=44100)
        write_pcm(cls.bad / "channels.wav", np.zeros((0, 2), dtype="<i2"), 2)
        write_pcm(cls.bad / "short_mono.wav", np.zeros(10, dtype="<i2"), 1)
        write_pcm(cls.bad / "short_stereo.wav", np.zeros((10, 2), dtype="<i2"), 2)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def make_out(self, name: str) -> Path:
        return self.root / f"out-{name}"

    def test_mix_contract_levels_ducking_and_reconstruction(self):
        out = self.make_out("main")
        cwd = Path.cwd()
        result = soundtrack.mix(
            self.voice_path,
            self.score_path,
            self.sfx_path,
            self.cues,
            out,
            music_db=-6.0,
            sfx_db=-3.0,
        )
        self.assertEqual(Path.cwd(), cwd)
        self.assertEqual(result["cost"], 0)
        self.assertEqual(result["sample_rate"], SR)
        self.assertEqual(result["channels"], 2)
        self.assertEqual(result["sample_width"], 2)
        self.assertEqual(result["frames"], N)
        self.assertEqual(result["music_db"], -6.0)
        self.assertEqual(result["sfx_db"], -3.0)
        self.assertEqual(result["headroom_gain"], 1.0)
        self.assertEqual(set(result["files"]), {"voice", "music", "sfx", "master"})
        self.assertEqual(set(result["sha256"]), {"voice.wav", "music.wav", "sfx.wav", "master.wav"})

        tracks = {}
        for name in ("voice", "music", "sfx", "master"):
            path = out / f"{name}.wav"
            self.assertEqual(result["files"][name], str(path))
            info, pcm = read_stereo(path)
            self.assertEqual(info, (2, 2, SR, N))
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                result["sha256"][f"{name}.wav"],
            )
            tracks[name] = pcm
            self.assertLess(int(np.max(np.abs(pcm))), 32767)

        summed = (
            tracks["voice"].astype(np.int32)
            + tracks["music"].astype(np.int32)
            + tracks["sfx"].astype(np.int32)
        )
        self.assertTrue(np.array_equal(tracks["master"].astype(np.int32), summed))
        self.assertLess(result["peak"], 1.0)

        _, source_score = read_stereo(self.score_path)
        _, source_sfx = read_stereo(self.sfx_path)
        _, source_voice = read_stereo(self.voice_path)
        # Fix the mono source shape for the read_stereo helper.
        source_voice = source_voice[:, 0]

        outside = slice(4800, 36000)  # before the first duck lead-in
        cue = self.cues[0]
        middle = slice(cue["start"] + 24000, cue["stop"] - 24000)

        score_float = source_score.astype(np.float64) / 32768.0
        music_float = tracks["music"].astype(np.float64) / 32768.0
        gain_music = 10.0 ** (-6.0 / 20.0)
        self.assertAlmostEqual(
            rms(music_float[outside, 0]) / rms(score_float[outside, 0]),
            gain_music,
            delta=0.01,
        )
        self.assertAlmostEqual(
            rms(music_float[middle, 0]) / rms(score_float[middle, 0]),
            gain_music * 0.55,
            delta=0.01,
        )

        sfx_float = tracks["sfx"].astype(np.float64) / 32768.0
        source_sfx_float = source_sfx.astype(np.float64) / 32768.0
        gain_sfx = 10.0 ** (-3.0 / 20.0)
        self.assertAlmostEqual(
            rms(sfx_float[outside, 0]) / rms(source_sfx_float[outside, 0]),
            gain_sfx,
            delta=0.01,
        )
        self.assertAlmostEqual(
            rms(sfx_float[middle, 0]) / rms(source_sfx_float[middle, 0]),
            gain_sfx,
            delta=0.01,
        )

        voice_float = tracks["voice"].astype(np.float64) / 32768.0
        self.assertTrue(np.array_equal(tracks["voice"][:, 0], tracks["voice"][:, 1]))
        self.assertEqual(int(np.max(np.abs(voice_float[outside]))), 0)
        normalized_rms = rms(voice_float[cue["start"] + 24000 : cue["start"] + 72000, 0])
        self.assertGreater(normalized_rms, 0.12)
        self.assertLess(normalized_rms, 0.16)
        # De-essing must reduce the 8 kHz component relative to the 200 Hz body.
        src = source_voice[cue["start"] + 24000 : cue["start"] + 72000].astype(np.float64)
        dst = voice_float[cue["start"] + 24000 : cue["start"] + 72000, 0]
        self.assertLess(tone_ratio(dst, 8000, 200), 0.85 * tone_ratio(src, 8000, 200))

    def test_mix_headroom_prevents_clipping(self):
        out = self.make_out("loud")
        result = soundtrack.mix(
            self.voice_path,
            self.score_path,
            self.sfx_path,
            self.cues,
            out,
            music_db=40.0,
            sfx_db=40.0,
        )
        self.assertEqual(result["cost"], 0)
        self.assertLess(result["headroom_gain"], 1.0)
        tracks = {}
        for name in ("voice", "music", "sfx", "master"):
            info, pcm = read_stereo(out / f"{name}.wav")
            self.assertEqual(info, (2, 2, SR, N))
            tracks[name] = pcm
        self.assertLessEqual(int(np.max(np.abs(tracks["master"]))), 32767)
        self.assertLessEqual(result["peak"], 0.981)
        summed = (
            tracks["voice"].astype(np.int32)
            + tracks["music"].astype(np.int32)
            + tracks["sfx"].astype(np.int32)
        )
        self.assertTrue(np.array_equal(tracks["master"].astype(np.int32), summed))

    def assert_rejected(self, name, *args, **kwargs):
        out = self.make_out(name)
        self.assertFalse(out.exists())
        with self.assertRaises((TypeError, ValueError)):
            soundtrack.mix(*args, output=out, **kwargs)
        self.assertFalse(out.exists())

    def test_rejects_invalid_wav_inputs(self):
        bad = self.bad
        valid = (self.voice_path, self.score_path, self.sfx_path)
        missing = self.root / "missing.wav"
        cases = {
            "voice-missing": (missing, valid[1], valid[2]),
            "voice-corrupt": (bad / "notwav.wav", valid[1], valid[2]),
            "voice-rate": (bad / "rate.wav", valid[1], valid[2]),
            "voice-channels": (bad / "channels.wav", valid[1], valid[2]),
            "voice-short": (bad / "short_mono.wav", valid[1], valid[2]),
            "score-mono": (valid[0], bad / "short_mono.wav", valid[2]),
            "score-channels": (valid[0], valid[0], valid[2]),
            "score-short": (valid[0], bad / "short_stereo.wav", valid[2]),
            "score-corrupt": (valid[0], bad / "notwav.wav", valid[2]),
            "sfx-channels": (valid[0], valid[1], valid[0]),
            "sfx-short": (valid[0], valid[1], bad / "short_stereo.wav"),
            "sfx-rate": (valid[0], valid[1], bad / "rate.wav"),
        }
        for name, paths in cases.items():
            with self.subTest(case=name):
                self.assert_rejected(name, *paths, self.cues)

    def test_rejects_invalid_cues(self):
        cases = {
            "not-list": (self.cues[0],),
            "dict": {"start": 0, "stop": 100},
            "item-not-dict": [123],
            "missing-stop": [{"start": 0}],
            "missing-start": [{"stop": 100}],
            "bool-start": [{"start": False, "stop": 100}],
            "float-start": [{"start": 0.0, "stop": 100}],
            "negative": [{"start": -1, "stop": 100}],
            "empty-span": [{"start": 100, "stop": 100}],
            "reversed": [{"start": 200, "stop": 100}],
            "too-long": [{"start": N - 1, "stop": N + 1}],
            "overlap": [
                {"start": 0, "stop": 200},
                {"start": 100, "stop": 300},
            ],
            "out-of-order": [
                {"start": 200, "stop": 300},
                {"start": 0, "stop": 100},
            ],
        }
        for name, cues in cases.items():
            with self.subTest(case=name):
                self.assert_rejected(
                    f"cues-{name}",
                    self.voice_path,
                    self.score_path,
                    self.sfx_path,
                    cues,
                )

    def test_rejects_invalid_db_gains(self):
        for key in ("music_db", "sfx_db"):
            for value in (float("nan"), float("inf"), float("-inf"), "0", True, None):
                with self.subTest(key=key, value=value):
                    self.assert_rejected(
                        f"db-{key}-{type(value).__name__}",
                        self.voice_path,
                        self.score_path,
                        self.sfx_path,
                        self.cues,
                        **{key: value},
                    )

    def test_rejects_bad_output_and_path_types(self):
        existing = self.root / "existing-output-file"
        existing.write_text("x", encoding="utf8")
        with self.assertRaises(ValueError):
            soundtrack.mix(
                self.voice_path,
                self.score_path,
                self.sfx_path,
                self.cues,
                existing,
            )
        with self.assertRaises((TypeError, ValueError)):
            soundtrack.mix(None, self.score_path, self.sfx_path, self.cues, self.make_out("none"))
        self.assertFalse(self.make_out("none").exists())


if __name__ == "__main__":
    unittest.main()
