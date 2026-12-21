from pathlib import Path
import shutil, tempfile, unittest
from unittest.mock import patch
from .quick_edit import Draft, ag, wf


class Edits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = ag.ROOT
        cls.run_id = wf.read(cls.fixture / 'demo.json')['run']
        cls.work = tempfile.TemporaryDirectory()
        cls.root = Path(cls.work.name)
        for part in ('runs', 'deliveries'):
            dest = cls.root / part / cls.run_id
            shutil.copytree(cls.fixture / part / cls.run_id, dest)

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def setUp(self):
        self.d = Draft(self.root, self.run_id)
        self.rev = self.d.rollback(self.d.version['revision'])

    def test_reopen_and_undo(self):
        old = self.d.timeline()
        v = self.d.edit('s02', '云遮蔽了月亮。', self.rev)
        other = Draft(self.root, self.run_id)
        self.assertEqual(other.shot('s02')['zh'], '云遮蔽了月亮。')
        other.rollback(v)
        self.assertEqual(old, Draft(self.root, self.run_id).timeline())

    def test_conflicting_edit(self):
        other = Draft(self.root, self.run_id)
        self.d.edit('s02', '月亮不见了。', self.rev)
        for action in (other.rollback, other.export):
            with self.assertRaises(ValueError):
                action(self.rev)

    def test_invalid_edits(self):
        for text in ('', ' ', '一'*21, '\n', r'{\pos(0,0)}', '一'*20, None):
            with self.assertRaises(ValueError):
                self.d.edit('s01', text, self.rev)
        self.assertEqual(self.d.version['revision'], self.rev)

    def test_guards(self):
        with self.assertRaises(ValueError):
            Draft(self.root, '../')
        with self.assertRaises(ValueError):
            self.d.edit('../s02', '改', self.rev)
        with self.assertRaises(ValueError):
            ag.run(wf.read(wf.HOME/'agent-examples.json')[0], self.root, locked={})

    def test_wrong_frame_rejected(self):
        with patch.object(wf, 'digest', return_value='drift'):
            with self.assertRaises(ValueError):
                self.d.preview('s01')
            with self.assertRaises(ValueError):
                Draft(self.root, self.run_id)

    def test_original_is_read_only(self):
        baseline = wf.digest(self.d.package / 'Chinese.srt')
        self.d.edit('s01', '云飘过去。', self.rev)
        a, b = self.d.compare('s01')
        self.assertEqual(b.size, (1080,1920))
        self.assertNotEqual(a.tobytes(), b.tobytes())
        self.assertEqual(wf.digest(self.d.package / 'Chinese.srt'), baseline)
        self.assertEqual(a.crop((0,0,1080,1600)).tobytes(), b.crop((0,0,1080,1600)).tobytes())

    def test_corruption_and_failed_save(self):
        before = self.d.head.read_bytes()
        with patch.object(wf, 'atomic', side_effect=OSError('full')), self.assertRaises(OSError):
            self.d.edit('s02', '云。', self.rev)
        self.assertEqual(self.d.head.read_bytes(), before)
        try:
            wf.atomic(self.d.head, dict(self.d.version, checksum='invalid'))
            with self.assertRaises(ValueError):
                Draft(self.root, self.run_id)
        finally:
            self.d.head.write_bytes(before)
