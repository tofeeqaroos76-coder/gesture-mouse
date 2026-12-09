"""Release checks without a camera, private recordings or real input."""
import hashlib
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import tempfile
from io import BytesIO

ROOT=Path(__file__).resolve().parents[1]/'app'


class ReleaseTests(unittest.TestCase):
    def test_all_six_deployed_heads_load(self):
        from learned_contact import load as contact
        from contact_candidate import load as correction
        from thumb_scroll.detector import load as thumb
        from v29_engine import load as extra
        self.assertIsNotNone(contact());self.assertIsNotNone(thumb())
        self.assertEqual(set(correction()),{36,72})
        self.assertEqual(set(extra()),{'v','zoom'})

    def test_runtime_does_not_reference_sibling_projects(self):
        for name in ('app.py','extra_capture.py','native_control.py'):
            source=(ROOT/name).read_text('utf8')
            self.assertNotIn("ROOT.parent/'gesture-mediapipe-preview",source)
            self.assertNotIn(".parent.parent / 'gesture-mediapipe-preview",source)

    def downloader(self):
        spec=importlib.util.spec_from_file_location('download_test',ROOT.parent/'tools/download_landmarker.py')
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

    def test_downloader_checks_hash_before_installing(self):
        mod=self.downloader()
        with tempfile.TemporaryDirectory() as temp:
            mod.DEST=Path(temp)/'assets/model.task'
            with patch.object(mod.urllib.request,'urlopen',return_value=BytesIO(b'wrong')):
                with self.assertRaises(SystemExit):mod.main()
            self.assertFalse(mod.DEST.exists())

    def test_downloader_keeps_existing_valid_asset_offline(self):
        mod=self.downloader()
        with tempfile.TemporaryDirectory() as temp:
            mod.DEST=Path(temp)/'model.task';mod.DEST.write_bytes(b'test fixture')
            mod.SHA=hashlib.sha256(b'test fixture').hexdigest()
            with patch.object(mod.urllib.request,'urlopen') as network:mod.main()
            network.assert_not_called()


if __name__=='__main__':unittest.main()
