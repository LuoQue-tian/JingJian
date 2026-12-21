"""Focused tests for pipeline.tools.audio_assets.

Run from the repository root:

    python -B -m unittest pipeline.tools.test_audio_assets -v

All outputs are written to temporary directories and removed afterwards; the
existing Kokoro.wav, Zira.wav and prism_audio.py are only read.
"""

import hashlib
import json
import math
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_assets
import prism_audio

SR = 48000
EXPECTED_IDS = [
    "sfx.wing@1",
    "sfx.glass@1",
    "sfx.glow@1",
    "sfx.chime@1",
    "voice.kokoro@1",
    "voice.zira@1",
]
SFX_IDS = EXPECTED_IDS[:4]
VOICE_IDS = EXPECTED_IDS[4:]
SFX_FILES = {
    "sfx.wing@1": "sfx_wing.wav",
    "sfx.glass@1": "sfx_glass.wav",
    "sfx.glow@1": "sfx_glow.wav",
    "sfx.chime@1": "sfx_chime.wav",
}
VOICE_FILES = {
    "voice.kokoro@1": "voice_kokoro.wav",
    "voice.zira@1": "voice_zira.wav",
}


def read_wav(path: Path):
    with wave.open(str(path), "rb") as wav:
        info = {
            "channels": wav.getnchannels(),
            "width": wav.getsampwidth(),
            "rate": wav.getframerate(),
            "frames": wav.getnframes(),
            "comptype": wav.getcomptype(),
        }
        raw = wav.readframes(info["frames"])
    pcm = np.frombuffer(raw, dtype="<i2").reshape(-1, info["channels"])
    return info, pcm


def rms(values: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.asarray(values, dtype=np.float64) ** 2)))


class AudioAssetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="audio-assets-test-")
        cls.root = Path(cls._tmp.name)
        cls.out_a = cls.root / "build-a"
        cls.out_b = cls.root / "nested" / "build-b"
        cls.cwd = Path.cwd()
        cls.assets = audio_assets.build(cls.out_a)
        cls.assets_b = audio_assets.build(cls.out_b)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def by_id(self, assets=None):
        assets = self.assets if assets is None else assets
        return {entry["id"]: entry for entry in assets}

    def test_contract_six_entries_and_files(self):
        self.assertEqual(Path.cwd(), self.cwd)
        self.assertEqual(len(self.assets), 6)
        self.assertEqual([entry["id"] for entry in self.assets], EXPECTED_IDS)
        self.assertEqual(len({entry["id"] for entry in self.assets}), 6)
        self.assertEqual(
            sorted(p.name for p in self.out_a.iterdir()),
            sorted(SFX_FILES.values()) + sorted(VOICE_FILES.values()),
        )
        entries = self.by_id()
        for entry in self.assets:
            with self.subTest(id=entry["id"]):
                self.assertEqual(
                    set(entry),
                    {
                        "id",
                        "kind",
                        "title",
                        "tags",
                        "file",
                        "sha256",
                        "source",
                        "scope",
                        "recipe",
                        "duration",
                    },
                )
                expected_kind = "sfx" if entry["id"].startswith("sfx.") else "voice"
                self.assertEqual(entry["kind"], expected_kind)
                self.assertIn(entry["kind"], ("sfx", "voice"))
                self.assertTrue(entry["title"].strip())
                self.assertTrue(any("\u4e00" <= ch <= "\u9fff" for ch in entry["title"]))
                self.assertIsInstance(entry["tags"], list)
                self.assertGreater(len(entry["tags"]), 0)
                for tag in entry["tags"]:
                    self.assertIsInstance(tag, str)
                    self.assertTrue(tag.strip())
                    self.assertTrue(
                        any("\u4e00" <= ch <= "\u9fff" for ch in tag),
                        f"tag should be Chinese: {tag!r}",
                    )
                self.assertEqual(entry["file"], Path(entry["file"]).name)
                self.assertNotIn("/", entry["file"])
                self.assertNotIn("\\", entry["file"])
                self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
                self.assertEqual(
                    entry["sha256"],
                    hashlib.sha256((self.out_a / entry["file"]).read_bytes()).hexdigest(),
                )
                self.assertEqual(entry["scope"], "internal-preview")
                self.assertIsInstance(entry["source"], str)
                self.assertFalse(Path(entry["source"]).is_absolute())
                self.assertTrue(
                    (audio_assets.REPO_ROOT / entry["source"]).is_file(),
                    "source must be a project-relative existing file",
                )
                self.assertIsInstance(entry["recipe"], dict)
                self.assertGreater(entry["duration"], 0.0)
                self.assertTrue(math.isfinite(entry["duration"]))
                self.assertEqual(
                    json.loads(json.dumps(entry, ensure_ascii=False, allow_nan=False)),
                    entry,
                    "metadata must stay JSON-serialisable without numpy types",
                )
        expected_files = dict(SFX_FILES, **VOICE_FILES)
        for entry in self.assets:
            self.assertEqual(entry["file"], expected_files[entry["id"]])
        for sfx_id in SFX_IDS:
            self.assertEqual(entries[sfx_id]["source"], audio_assets.PRISM_SOURCE)
        for voice_id, source in (
            ("voice.kokoro@1", audio_assets.KOKORO_SOURCE),
            ("voice.zira@1", audio_assets.ZIRA_SOURCE),
        ):
            self.assertEqual(entries[voice_id]["source"], source)

    def test_wavs_are_usable_48k_16bit_with_clean_edges(self):
        entries = self.by_id()
        for entry in self.assets:
            path = self.out_a / entry["file"]
            with self.subTest(id=entry["id"]):
                info, pcm = read_wav(path)
                expected_channels = 2 if entry["kind"] == "sfx" else 1
                self.assertEqual(
                    (info["channels"], info["width"], info["rate"], info["comptype"]),
                    (expected_channels, 2, SR, "NONE"),
                )
                self.assertGreater(info["frames"], SR // 4)
                self.assertEqual(pcm.dtype, np.dtype("<i2"))
                self.assertEqual(info["frames"], round(entry["duration"] * SR))
                self.assertAlmostEqual(
                    entry["duration"], info["frames"] / SR, places=12
                )
                self.assertGreater(int(np.max(np.abs(pcm))), 2000)
                self.assertLess(int(np.max(np.abs(pcm))), 32767)
                self.assertGreater(rms(pcm), 50.0)
                self.assertTrue(np.array_equal(pcm[0], np.zeros(expected_channels, dtype="<i2")))
                self.assertTrue(np.array_equal(pcm[-1], np.zeros(expected_channels, dtype="<i2")))
                if entry["kind"] == "sfx":
                    self.assertFalse(
                        np.array_equal(pcm[:, 0], pcm[:, 1]),
                        "stereo foley should retain panning difference",
                    )

        # Each foley file is trail-trimmed relative to its raw prism buffer,
        # keeps a ~60 ms natural tail, and ends in real silence.
        entries = self.by_id()
        for spec in audio_assets._SFX_SPECS:
            entry = entries[spec["id"]]
            recipe = entry["recipe"]
            with self.subTest(id=entry["id"]):
                info, pcm = read_wav(self.out_a / entry["file"])
                raw_frames = round(spec["buffer_seconds"] * SR)
                self.assertLess(info["frames"], raw_frames)
                self.assertGreater(info["frames"], round(0.25 * SR))

                buffer = np.zeros((raw_frames, 2), dtype=np.float64)
                rng = np.random.default_rng(recipe["rng_seed_components"])
                getattr(prism_audio, spec["func"])(buffer, 0, rng)
                raw_peak = float(np.max(np.abs(buffer)))
                threshold = max(raw_peak * 10.0 ** (audio_assets.TRIM_DB / 20.0), 1.0 / 32768.0)
                active = np.flatnonzero(np.max(np.abs(buffer), axis=1) > threshold)
                last_active = int(active[-1])
                tail_margin = int(round(audio_assets.TAIL_MARGIN_SECONDS * SR))
                self.assertEqual(info["frames"], last_active + 1 + tail_margin)
                self.assertGreater(
                    info["frames"], last_active + 1 + round(0.03 * SR)
                )

                float_pcm = pcm.astype(np.float64) / 32768.0
                trailing_window = float_pcm[-int(0.005 * SR):]
                self.assertLess(rms(trailing_window), 0.0005)
                body = float_pcm[: int(0.2 * SR)]
                self.assertGreater(rms(body), 5.0 * rms(trailing_window) + 1e-6)
                self.assertAlmostEqual(
                    float(np.max(np.abs(float_pcm))),
                    audio_assets.SFX_PEAK_TARGET,
                    delta=0.002,
                )

    def test_sfx_recipes_are_reproducible_and_distinct(self):
        entries = self.by_id()
        prism_hash = hashlib.sha256(
            (audio_assets.REPO_ROOT / audio_assets.PRISM_SOURCE).read_bytes()
        ).hexdigest()
        self.assertEqual(len({entries[i]["sha256"] for i in SFX_IDS}), 4)
        func_names = {
            "wing": "_add_wing",
            "glass": "_add_glass",
            "glow": "_add_glow",
            "chime": "_add_chime",
        }
        for sfx_id in SFX_IDS:
            entry = entries[sfx_id]
            recipe = entry["recipe"]
            kind = sfx_id.split(".")[1].split("@")[0]
            with self.subTest(id=sfx_id):
                self.assertEqual(recipe["method"], "procedural_foley")
                self.assertEqual(
                    recipe["generator"],
                    f"{audio_assets.PRISM_SOURCE}:{func_names[kind]}",
                )
                self.assertEqual(recipe["seed"], prism_audio.SEED)
                self.assertEqual(recipe["prism_audio_sha256"], prism_hash)
                self.assertEqual(
                    recipe["rng_seed_components"],
                    [
                        prism_audio.SEED,
                        0x45564E54,
                        0,
                        0,
                        prism_audio.KIND_CODES[kind],
                    ],
                )
                self.assertEqual(
                    recipe["event"], {"index": 0, "sample": 0, "kind": kind}
                )
                self.assertEqual(recipe["sample"]["rate"], SR)
                self.assertEqual(recipe["sample"]["bits"], 16)
                self.assertEqual(recipe["sample"]["channels"], 2)
                self.assertEqual(recipe["sample"]["encoding"], "PCM")
                self.assertEqual(recipe["postprocess"]["trim_db_relative_peak"], -60.0)
                self.assertEqual(recipe["postprocess"]["tail_margin_seconds"], 0.06)
                self.assertGreater(recipe["postprocess"]["peak_gain"], 1.0)
                self.assertIn("source_summary", recipe)
                self.assertIn("params", recipe)
                self.assertGreater(len(recipe["params"]), 0)

    def test_voice_pair_is_same_complete_three_line_window(self):
        entries = self.by_id()
        kokoro = entries["voice.kokoro@1"]
        zira = entries["voice.zira@1"]
        self.assertEqual(kokoro["duration"], 8.17)
        self.assertEqual(zira["duration"], 8.17)
        self.assertAlmostEqual(
            kokoro["duration"], audio_assets._VOICE_WINDOW_END - audio_assets._VOICE_WINDOW_START
        )
        self.assertEqual(kokoro["duration"], zira["duration"])
        self.assertEqual(
            (audio_assets._VOICE_END_FRAME - audio_assets._VOICE_START_FRAME) / SR,
            kokoro["duration"],
        )
        self.assertNotEqual(kokoro["sha256"], zira["sha256"])

        for entry, info_key in ((kokoro, "kokoro"), (zira, "zira")):
            recipe = entry["recipe"]
            source_path = audio_assets.REPO_ROOT / entry["source"]
            with self.subTest(id=entry["id"]):
                self.assertEqual(
                    recipe["source_sha256"],
                    hashlib.sha256(source_path.read_bytes()).hexdigest(),
                )
                self.assertEqual(recipe["window_seconds"], [56.22, 64.39])
                self.assertEqual(
                    [line["id"] for line in recipe["lines"]], [21, 22, 23]
                )
                self.assertEqual(
                    [line["text_en"] for line in recipe["lines"]],
                    [
                        "One root. Two ways to look.",
                        "Which word means to look closely?",
                        "Inspect.",
                    ],
                )
                verification = recipe["verification"]
                self.assertTrue(verification["source_sha256_match"])
                self.assertTrue(verification["content_confirmed"])
                self.assertTrue(verification["timing_confirmed"])
                self.assertEqual(verification["lines_checked"], [21, 22, 23])
                ranges = verification["active_ranges_seconds"]
                self.assertEqual(len(ranges), 3)
                for start, stop in ranges:
                    self.assertGreaterEqual(start, 56.22)
                    self.assertLessEqual(stop, 64.39)
                    self.assertLess(start, stop)
                self.assertLess(ranges[0][1], ranges[1][0])
                self.assertLess(ranges[1][1], ranges[2][0])
                self.assertEqual(recipe["cloned"], False)
                self.assertEqual(recipe["new_tts"], False)
                self.assertIn("不是克隆", recipe["voice"]["description"])
                self.assertEqual(recipe["sample"]["channels"], 1)
                self.assertEqual(recipe["sample"]["rate"], SR)
                self.assertEqual(recipe["line_parameters"][0]["id"], 21)
                self.assertEqual(
                    [p["speed"] for p in recipe["line_parameters"]],
                    [1.01, 1.03, 0.91],
                )
                self.assertFalse(recipe["extract"]["resampled"])
                self.assertEqual(recipe["extract"]["gain"], 1.0)

                info, pcm = read_wav(self.out_a / entry["file"])
                self.assertEqual((info["channels"], info["width"], info["rate"]), (1, 2, SR))
                self.assertEqual(
                    info["frames"],
                    audio_assets._VOICE_END_FRAME - audio_assets._VOICE_START_FRAME,
                )
                source_info, source_pcm = read_wav(source_path)
                self.assertEqual(source_info, {"channels": 1, "width": 2, "rate": SR, "frames": 75 * SR, "comptype": "NONE"})
                expected = source_pcm[
                    audio_assets._VOICE_START_FRAME : audio_assets._VOICE_END_FRAME
                ]
                # Interior is bit-exact to the source take; only 5 ms edges fade.
                edge = int(0.005 * SR) + 1
                self.assertTrue(np.array_equal(pcm[edge:-edge], expected[edge:-edge]))
                self.assertTrue(np.array_equal(pcm[0], np.zeros(1, dtype="<i2")))
                self.assertTrue(np.array_equal(pcm[-1], np.zeros(1, dtype="<i2")))

        self.assertEqual(kokoro["recipe"]["voice"]["provider"], "kokoro")
        self.assertEqual(
            kokoro["recipe"]["voice"]["voice_blend"],
            {"af_heart": 0.82, "af_bella": 0.18},
        )
        self.assertEqual(kokoro["recipe"]["line_parameters"][0]["ipa"], "wˈʌn ɹˈuːt. tˈuː wˈeɪz tə lˈʊk.")
        self.assertEqual(zira["recipe"]["voice"]["provider"], "sapi")
        self.assertEqual(
            zira["recipe"]["voice"]["voice"], "Microsoft Zira Desktop"
        )
        self.assertEqual(
            [p["sapi_rate"] for p in zira["recipe"]["line_parameters"]],
            [0, 0, -1],
        )
        self.assertNotEqual(
            kokoro["recipe"]["voice"]["description"],
            zira["recipe"]["voice"]["description"],
        )

    def test_repeated_builds_are_identical_and_write_only_six_files(self):
        self.assertEqual(self.assets, self.assets_b)
        self.assertEqual(
            sorted(p.name for p in self.out_b.iterdir()),
            sorted(entry["file"] for entry in self.assets_b),
        )
        for entry in self.assets:
            data_a = (self.out_a / entry["file"]).read_bytes()
            data_b = (self.out_b / entry["file"]).read_bytes()
            self.assertEqual(data_a, data_b, f"{entry['file']} is not byte-reproducible")
            self.assertEqual(hashlib.sha256(data_a).hexdigest(), entry["sha256"])
            self.assertFalse(
                (self.out_a / f".{Path(entry['file']).stem}.wav").exists()
            )

    def test_rejects_bad_output_and_unpinned_sources(self):
        existing = self.root / "existing-file"
        existing.write_text("keep me", encoding="utf8")
        with self.assertRaises(ValueError):
            audio_assets.build(existing)
        self.assertEqual(existing.read_text(encoding="utf8"), "keep me")
        for bad in (None, True, 123):
            with self.subTest(output=bad):
                with self.assertRaises(TypeError):
                    audio_assets.build(bad)
        self.assertFalse((self.root / "None").exists())

        spec = dict(audio_assets._VOICE_SPECS["kokoro"])
        wrong = self.root / "wrong.wav"
        wrong.write_bytes(b"not a wav")
        with self.assertRaises(ValueError):
            audio_assets._load_voice(wrong, spec)
        with self.assertRaises(ValueError):
            audio_assets._load_voice(self.root / "missing.wav", spec)
        bad_hash_spec = dict(spec, expected_sha256="0" * 64)
        with self.assertRaises(ValueError):
            audio_assets._load_voice(
                audio_assets.REPO_ROOT / audio_assets.KOKORO_SOURCE, bad_hash_spec
            )


if __name__ == "__main__":
    unittest.main()
