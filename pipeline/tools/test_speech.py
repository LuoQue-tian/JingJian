"""Focused tests for the shared local speech entry point.

Run from the repository root:

    python -m unittest pipeline.tools.test_speech -v
"""

import hashlib
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import speech


def wav_info(path: Path) -> dict:
    with wave.open(str(path), "rb") as wav:
        return {
            "channels": wav.getnchannels(),
            "width": wav.getsampwidth(),
            "rate": wav.getframerate(),
            "frames": wav.getnframes(),
        }


class SynthesisContractTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="speech-test-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def assert_contract(self, result: dict, path: Path, provider: str) -> None:
        self.assertEqual(
            set(result),
            {"provider", "sha256", "duration_samples", "sample_rate", "cost"},
        )
        self.assertEqual(result["provider"], provider)
        self.assertEqual(result["sample_rate"], 48000)
        self.assertEqual(result["cost"], 0)
        self.assertEqual(result["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())

        info = wav_info(path)
        self.assertEqual(info["channels"], 1)
        self.assertEqual(info["width"], 2)
        self.assertEqual(info["rate"], 48000)
        self.assertEqual(info["frames"], result["duration_samples"])
        self.assertGreater(result["duration_samples"], 0)

    def test_kokoro_writes_48k_pcm(self):
        out = self.tmp / "kokoro" / "hello.wav"
        result = speech.synthesize(
            {
                "provider": "kokoro",
                "text": "Hello world.",
                "ipa": "həˈloʊ wˈɜːld.",
                "speed": 1.0,
            },
            out,
        )
        self.assert_contract(result, out, "kokoro")
        self.assertGreater(result["duration_samples"], 4800)  # at least 100 ms

    def test_sapi_zira_writes_48k_pcm(self):
        out = self.tmp / "sapi.wav"
        result = speech.synthesize(
            {
                "provider": "sapi",
                "text": "The quick brown fox jumps over the lazy dog.",
                "speed": 1.0,
            },
            out,
        )
        self.assert_contract(result, out, "sapi")
        self.assertGreater(result["duration_samples"], 4800)

    def test_sapi_treats_text_as_plain_text(self):
        # If SAPI parsed this as XML or as a command it would fail; it must be
        # spoken literally and still produce a normal file.
        out = self.tmp / "plain.wav"
        result = speech.synthesize(
            {
                "provider": "sapi",
                "text": "A < B and C > D, plus & E. $(not a command)",
                "speed": 1.0,
            },
            out,
        )
        self.assert_contract(result, out, "sapi")

    def test_sapi_speed_multiplier_changes_duration(self):
        text = "The quick brown fox jumps over the lazy dog."
        slow = speech.synthesize(
            {"provider": "sapi", "text": text, "speed": 0.5},
            self.tmp / "slow.wav",
        )
        fast = speech.synthesize(
            {"provider": "sapi", "text": text, "speed": 2.0},
            self.tmp / "fast.wav",
        )
        self.assertGreater(
            slow["duration_samples"],
            fast["duration_samples"] * 2,
        )


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="speech-test-")
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "never.wav"

    def test_kokoro_requires_ipa(self):
        with self.assertRaises(ValueError):
            speech.synthesize(
                {"provider": "kokoro", "text": "Hello.", "speed": 1.0},
                self.out,
            )
        self.assertFalse(self.out.exists())

    def test_kokoro_rejects_unknown_ipa_characters(self):
        with self.assertRaises(ValueError):
            speech.synthesize(
                {
                    "provider": "kokoro",
                    "text": "Hello.",
                    "ipa": "həˈloʊ 漢",
                    "speed": 1.0,
                },
                self.out,
            )
        self.assertFalse(self.out.exists())

    def test_rejects_unknown_provider(self):
        with self.assertRaises(ValueError):
            speech.synthesize(
                {"provider": "bogus", "text": "Hello.", "speed": 1.0},
                self.out,
            )

    def test_rejects_empty_text(self):
        with self.assertRaises(ValueError):
            speech.synthesize(
                {"provider": "sapi", "text": "   ", "speed": 1.0},
                self.out,
            )

    def test_rejects_invalid_speed(self):
        for speed in (0, -1, float("nan"), "fast"):
            with self.subTest(speed=speed), self.assertRaises(ValueError):
                speech.synthesize(
                    {"provider": "sapi", "text": "Hello.", "speed": speed},
                    self.out,
                )

    def test_rejects_non_dict_request(self):
        with self.assertRaises(TypeError):
            speech.synthesize(["provider", "sapi"], self.out)


if __name__ == "__main__":
    unittest.main()
