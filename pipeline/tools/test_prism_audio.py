"""Focused tests for pipeline.tools.prism_audio.

Run from the repository root:

    python -B -m unittest pipeline.tools.test_prism_audio -v

All inputs and rendered stems live in temporary directories and are removed
after the test class finishes.
"""

import hashlib
import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prism_audio

SR = 48000
STEMS = ("voice", "music", "sfx", "master")


def write_wav(
    path: Path,
    data: np.ndarray,
    channels: int = 1,
    rate: int = SR,
    width: int = 2,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.setcomptype("NONE", "NONE")
        wav.writeframes(np.asarray(data).tobytes())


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


def as_float(pcm: np.ndarray) -> np.ndarray:
    return pcm.astype(np.float64) / 32768.0


def rms(values: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.asarray(values, dtype=np.float64) ** 2)))


def tone_magnitude(values: np.ndarray, frequency: float) -> float:
    t = np.arange(len(values), dtype=np.float64) / SR
    return float(
        abs(np.sum(np.asarray(values, dtype=np.float64) * np.exp(-2j * np.pi * frequency * t)))
    )


class PrismAudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="prism-audio-test-")
        cls.root = Path(cls._tmp.name)
        cls.frames = int(round(7.2 * SR))
        cls.voice = np.zeros(cls.frames, dtype=np.float64)
        # Two English-like voiced spans with a control tone, presence band and
        # a strong sibilance component, separated by an intentional pause.
        for start_s, stop_s in ((0.85, 2.65), (4.10, 5.90)):
            a, b = int(start_s * SR), int(stop_s * SR)
            t = np.arange(b - a, dtype=np.float64) / SR
            cls.voice[a:b] = (
                0.08 * np.sin(2 * np.pi * 200.0 * t)
                + 0.015 * np.sin(2 * np.pi * 2400.0 * t)
                + 0.05 * np.sin(2 * np.pi * 7500.0 * t)
            )
        cls.voice_path = cls.root / "voice.wav"
        write_wav(cls.voice_path, np.rint(cls.voice * 32767.0).astype("<i2"))
        cls.silent_path = cls.root / "silent.wav"
        write_wav(cls.silent_path, np.zeros(cls.frames, dtype="<i2"))
        cls.events = [
            {"sample": int(0.20 * SR), "kind": "wing"},
            {"sample": int(0.70 * SR), "kind": "glow"},
            {"sample": int(3.15 * SR), "kind": "glass"},
            {"sample": int(3.60 * SR), "kind": "chime"},
        ]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def assert_rendered_files(
        self, path: Path, result: dict, frames: int, expected_events: int | None = None
    ) -> dict[str, np.ndarray]:
        self.assertEqual(result["cost"], 0)
        self.assertEqual(result["sample_rate"], SR)
        self.assertEqual(result["channels"], 2)
        self.assertEqual(result["sample_width"], 2)
        self.assertEqual(result["frames"], frames)
        self.assertAlmostEqual(result["duration"], frames / SR, places=9)
        if expected_events is not None:
            self.assertEqual(result["event_count"], expected_events)
        self.assertEqual(
            json.loads(json.dumps(result)),
            result,
            "metadata must round-trip through JSON without numpy values",
        )
        self.assertEqual(set(result["files"]), set(STEMS))
        self.assertEqual(
            set(result["sha256"]), {f"{name}.wav" for name in STEMS}
        )
        self.assertGreater(result["headroom_gain"], 0.0)
        self.assertLessEqual(result["headroom_gain"], 1.0)

        tracks: dict[str, np.ndarray] = {}
        for name in STEMS:
            wav_path = path / f"{name}.wav"
            self.assertEqual(result["files"][name], str(wav_path))
            self.assertTrue(wav_path.is_file())
            info, pcm = read_stereo(wav_path)
            self.assertEqual(info, (2, 2, SR, frames))
            self.assertEqual(
                result["sha256"][f"{name}.wav"],
                hashlib.sha256(wav_path.read_bytes()).hexdigest(),
            )
            self.assertEqual(pcm.dtype, np.dtype("<i2"))
            tracks[name] = pcm

        summed = (
            tracks["voice"].astype(np.int32)
            + tracks["music"].astype(np.int32)
            + tracks["sfx"].astype(np.int32)
        )
        self.assertTrue(
            np.array_equal(tracks["master"].astype(np.int32), summed),
            "master.wav must be the exact integer sum of the three stems",
        )
        master_peak = int(np.max(np.abs(tracks["master"])))
        self.assertLess(master_peak / 32767.0, 0.96)
        self.assertLess(master_peak, int(0.96 * 32768))
        self.assertAlmostEqual(result["peak"], master_peak / 32767.0, places=9)
        for name in STEMS:
            self.assertLess(int(np.max(np.abs(tracks[name]))), 32767)
        return tracks

    def test_contract_voice_clarity_ducking_foley_and_fade(self):
        main_out = self.root / "main-out"
        silent_out = self.root / "silent-out"
        bare_out = self.root / "bare-out"
        cwd = Path.cwd()

        result = prism_audio.render(self.voice_path, self.events, main_out)
        silent_result = prism_audio.render(self.silent_path, self.events, silent_out)
        bare_result = prism_audio.render(self.silent_path, [], bare_out)
        self.assertEqual(Path.cwd(), cwd)

        tracks = self.assert_rendered_files(main_out, result, self.frames, 4)
        self.assert_rendered_files(silent_out, silent_result, self.frames, 4)
        self.assert_rendered_files(bare_out, bare_result, self.frames, 0)
        self.assertEqual(result["kind_counts"], {"wing": 1, "glass": 1, "glow": 1, "chime": 1})
        self.assertEqual(result["sha256"]["sfx.wav"], silent_result["sha256"]["sfx.wav"])

        voice = tracks["voice"]
        self.assertTrue(np.array_equal(voice[:, 0], voice[:, 1]))
        silent_tracks = {name: read_stereo(silent_out / f"{name}.wav")[1] for name in STEMS}
        bare_sfx = read_stereo(bare_out / "sfx.wav")[1]
        self.assertGreater(rms(as_float(bare_sfx)), 0.003)

        speech = slice(int(1.3 * SR), int(2.4 * SR))
        quiet = slice(int(3.25 * SR), int(3.55 * SR))
        pre = slice(int(0.20 * SR), int(0.50 * SR))
        voice_float = as_float(voice)
        music_main = as_float(tracks["music"])
        music_silent = as_float(silent_tracks["music"])
        sfx_main = as_float(tracks["sfx"])
        sfx_silent = as_float(silent_tracks["sfx"])

        # Voice is normalised to a foreground level and centred.
        voice_rms = rms(voice_float[speech, 0])
        self.assertGreater(voice_rms, 0.11)
        self.assertLess(voice_rms, 0.19)
        self.assertGreater(
            voice_rms,
            3.0 * rms(music_main[speech, 0]),
            "voice must sit clearly above ducked music",
        )
        self.assertGreater(
            voice_rms,
            2.5 * rms(sfx_main[speech, 0]),
            "voice must sit clearly above the foley bed",
        )

        # Side-chain ducking: about -5.7 dB only while voice is active.
        duck_ratio = rms(music_main[speech, 0]) / rms(music_silent[speech, 0])
        self.assertAlmostEqual(duck_ratio, 1.0 - prism_audio.DUCK_DEPTH, delta=0.025)
        for window in (pre, quiet):
            self.assertAlmostEqual(
                rms(music_main[window, 0]) / rms(music_silent[window, 0]),
                1.0,
                delta=0.02,
            )

        # Moderate EQ: presence lift around 2.4 kHz and de-essing around 7.5 kHz.
        source = self.voice[speech]
        processed = voice_float[speech, 0]
        presence_change = (
            tone_magnitude(processed, 2400.0) / tone_magnitude(processed, 200.0)
        ) / (tone_magnitude(source, 2400.0) / tone_magnitude(source, 200.0))
        sibilance_change = (
            tone_magnitude(processed, 7500.0) / tone_magnitude(processed, 200.0)
        ) / (tone_magnitude(source, 7500.0) / tone_magnitude(source, 200.0))
        self.assertGreater(presence_change, 1.15)
        self.assertLess(sibilance_change, 0.90)

        # Each foley kind contributes distinct audible energy over the ambient bed.
        for event in self.events:
            start = event["sample"]
            window = slice(start, min(self.frames, start + int(0.35 * SR)))
            delta = sfx_silent[window] - as_float(bare_sfx)[window]
            with self.subTest(kind=event["kind"]):
                self.assertGreater(rms(delta), 0.008)
                self.assertGreater(float(np.max(np.abs(delta))), 0.03)
        # SFX is independent of the voice track, so its content matches the silent take.
        self.assertTrue(np.array_equal(tracks["sfx"], silent_tracks["sfx"]))

        # The music ends in a real silent fade and the last sample is exactly zero.
        self.assertTrue(np.array_equal(silent_tracks["music"][-1], np.zeros(2, dtype="<i2")))
        earlier = slice(int(4.3 * SR), int(5.3 * SR))
        final = slice(self.frames - int(0.5 * SR), self.frames)
        self.assertLess(rms(music_silent[final]), 0.5 * rms(music_silent[earlier]))

    def test_variable_durations_short_and_beyond_75_seconds(self):
        # A sub-second film proves the length is not padded to any fixed duration.
        short_frames = int(round(0.43 * SR))
        t = np.arange(short_frames, dtype=np.float64) / SR
        short_voice = self.root / "short-voice.wav"
        write_wav(
            short_voice,
            np.rint(0.06 * np.sin(2 * np.pi * 300.0 * t) * 32767.0).astype("<i2"),
        )
        short_events = [
            {"sample": int(0.05 * SR), "kind": "wing"},
            {"sample": short_frames - 200, "kind": "glass"},
        ]
        short_out = self.root / "short-out"
        short_result = prism_audio.render(short_voice, short_events, short_out)
        short_tracks = self.assert_rendered_files(
            short_out, short_result, short_frames, 2
        )
        self.assertEqual(short_result["kind_counts"]["wing"], 1)
        self.assertEqual(short_result["kind_counts"]["glass"], 1)
        self.assertGreater(int(np.max(np.abs(short_tracks["music"]))), 0)
        self.assertGreater(int(np.max(np.abs(short_tracks["sfx"]))), 0)
        self.assertTrue(np.array_equal(short_tracks["music"][-1], np.zeros(2, dtype="<i2")))

        # A film longer than 75 s keeps every sample and fades the long score out.
        long_frames = int(round(76.25 * SR))
        long_voice = np.zeros(long_frames, dtype="<i2")
        a, b = int(0.8 * SR), int(1.8 * SR)
        tt = np.arange(b - a, dtype=np.float64) / SR
        long_voice[a:b] = np.rint(0.07 * np.sin(2 * np.pi * 180.0 * tt) * 32767.0).astype("<i2")
        long_voice_path = self.root / "long-voice.wav"
        write_wav(long_voice_path, long_voice)
        long_events = [
            {"sample": int(0.5 * SR), "kind": "glow"},
            {"sample": int(35.0 * SR), "kind": "chime"},
            {"sample": long_frames - 100, "kind": "wing"},
        ]
        long_out = self.root / "long-out"
        cwd = Path.cwd()
        long_result = prism_audio.render(long_voice_path, long_events, long_out)
        self.assertEqual(Path.cwd(), cwd)
        long_tracks = self.assert_rendered_files(
            long_out, long_result, long_frames, 3
        )
        self.assertEqual(long_result["duration"], 76.25)
        self.assertEqual(
            long_result["kind_counts"], {"wing": 1, "glass": 0, "glow": 1, "chime": 1}
        )
        long_music = as_float(long_tracks["music"])
        self.assertTrue(np.array_equal(long_tracks["music"][-1], np.zeros(2, dtype="<i2")))
        before_fade = slice(long_frames - 7 * SR, long_frames - 5 * SR)
        final_second = slice(long_frames - SR, long_frames)
        self.assertGreater(rms(long_music[before_fade]), 0.005)
        self.assertLess(rms(long_music[final_second]), 0.35 * rms(long_music[before_fade]))

    def test_reproducible_outputs_and_hashes(self):
        out_a = self.root / "repro-a"
        out_b = self.root / "repro-b" / "nested"
        result_a = prism_audio.render(self.voice_path, self.events, out_a)
        result_b = prism_audio.render(self.voice_path, self.events, out_b)

        self.assertEqual(result_a["sha256"], result_b["sha256"])
        for key in result_a:
            if key != "files":
                self.assertEqual(result_a[key], result_b[key], f"metadata differs at {key}")
        for name in STEMS:
            data_a = (out_a / f"{name}.wav").read_bytes()
            data_b = (out_b / f"{name}.wav").read_bytes()
            self.assertEqual(data_a, data_b, f"{name}.wav is not byte-reproducible")
            self.assertEqual(
                hashlib.sha256(data_a).hexdigest(),
                result_a["sha256"][f"{name}.wav"],
            )

    def test_rejects_out_of_bounds_and_invalid_events(self):
        n = self.frames
        cases = {
            "negative": [{"sample": -1, "kind": "wing"}],
            "at-end": [{"sample": n, "kind": "glass"}],
            "beyond-end": [{"sample": n + SR, "kind": "chime"}],
            "bool-sample": [{"sample": True, "kind": "wing"}],
            "float-sample": [{"sample": 12.5, "kind": "wing"}],
            "string-sample": [{"sample": "12", "kind": "wing"}],
            "bad-kind": [{"sample": 100, "kind": "spark"}],
            "uppercase-kind": [{"sample": 100, "kind": "WING"}],
            "missing-sample": [{"kind": "wing"}],
            "missing-kind": [{"sample": 100}],
            "non-dict-item": [42],
            "not-a-list": ({"sample": 0, "kind": "wing"},),
            "none-events": None,
        }
        for name, events in cases.items():
            out = self.root / f"bad-events-{name}"
            with self.subTest(case=name):
                self.assertFalse(out.exists())
                with self.assertRaises((TypeError, ValueError)):
                    prism_audio.render(self.voice_path, events, out)
                self.assertFalse(out.exists())

        # Both inclusive boundaries remain valid cues.
        boundary_out = self.root / "valid-boundaries"
        result = prism_audio.render(
            self.voice_path,
            [{"sample": 0, "kind": "wing"}, {"sample": n - 1, "kind": "chime"}],
            boundary_out,
        )
        self.assert_rendered_files(boundary_out, result, n, 2)

    def test_rejects_invalid_voice_and_output(self):
        bad = self.root / "bad-inputs"
        bad.mkdir()
        write_wav(bad / "rate.wav", np.zeros(100, dtype="<i2"), rate=44100)
        write_wav(bad / "stereo.wav", np.zeros((100, 2), dtype="<i2"), channels=2)
        write_wav(bad / "empty.wav", np.zeros(0, dtype="<i2"))
        write_wav(bad / "eight-bit.wav", np.full(100, 128, dtype=np.uint8), width=1)
        write_wav(bad / "twentyfour-bit.wav", np.zeros(300, dtype=np.uint8), width=3)
        (bad / "corrupt.wav").write_bytes(b"this is not a wav file")
        write_wav(bad / "truncated.wav", np.zeros(100, dtype="<i2"))
        truncated = bad / "truncated.wav"
        raw_bytes = truncated.read_bytes()
        truncated.write_bytes(raw_bytes[:-20])

        cases = {
            "missing": bad / "missing.wav",
            "corrupt": bad / "corrupt.wav",
            "rate": bad / "rate.wav",
            "stereo": bad / "stereo.wav",
            "empty": bad / "empty.wav",
            "eight-bit": bad / "eight-bit.wav",
            "twentyfour-bit": bad / "twentyfour-bit.wav",
            "truncated": truncated,
            "none-path": None,
            "bool-path": True,
        }
        for name, path in cases.items():
            out = self.root / f"bad-voice-{name}"
            with self.subTest(case=name):
                self.assertFalse(out.exists())
                with self.assertRaises((TypeError, ValueError)):
                    prism_audio.render(path, [], out)
                self.assertFalse(out.exists())

        existing = self.root / "existing-output-file"
        existing.write_text("keep me", encoding="utf8")
        with self.assertRaises(ValueError):
            prism_audio.render(self.voice_path, self.events, existing)
        self.assertEqual(existing.read_text(encoding="utf8"), "keep me")
        with self.assertRaises(TypeError):
            prism_audio.render(self.voice_path, self.events, None)
        self.assertFalse((self.root / "bad-voice-none-path").exists())


if __name__ == "__main__":
    unittest.main()
