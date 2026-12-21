import json
import unittest
from unittest.mock import patch
from . import paths, runtime_check as checks


class RuntimeTests(unittest.TestCase):
    def test_no_secrets_no_requests(self):
        fake = 'sk-' + 'x' * 20
        with patch.object(checks.deepseek_text,'saved_key',return_value=fake), \
             patch.object(checks.deepseek_text,'request_json',side_effect=AssertionError):
            result = checks.credential()
            self.assertTrue(result[0])
            self.assertNotIn(fake,json.dumps(result))

    def test_local_path_only(self):
        for value in ('..',r'\\server\tools'):
            with patch.dict(paths.CONFIG, sample=value):
                with self.assertRaises(ValueError):
                    paths.location('sample',paths.DATA)

    def test_unavailable_programs_are_optional(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory, patch.object(paths,'TOOLS',paths.Path(directory)), \
             patch.object(checks.shutil,'which',return_value=None):
            self.assertFalse(checks.blender()[0])
            self.assertFalse(checks.web()[0])

    def test_missing_speech_files(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory, patch.object(paths,'PYTHON_LIBS',paths.Path(directory)):
            self.assertFalse(checks.speech('tts')[0])
            self.assertFalse(checks.speech('asr')[0])
