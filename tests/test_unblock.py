import os
import tempfile
import unittest
from pathlib import Path

import desktop

ZONE = '[ZoneTransfer]\r\nZoneId=3\r\n'


@unittest.skipUnless(os.name == 'nt', 'NTFS alternate data streams')
class UnblockBundleTests(unittest.TestCase):
    def test_downloaded_mark_is_removed_from_libraries_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root / '_internal' / 'pythonnet' / 'runtime'; nested.mkdir(parents=True)
            files = [nested / 'Python.Runtime.dll', root / 'Local Clipping Studio.exe', root / 'README.md']
            for file in files:
                file.write_bytes(b'x')
                try:
                    with open(str(file) + ':Zone.Identifier', 'w') as stream:
                        stream.write(ZONE)
                except OSError:
                    self.skipTest('Temp volume does not support alternate data streams')
            self.assertEqual(desktop.unblock_bundle(root), 2)
            for file in files[:2]:
                self.assertFalse(os.path.exists(str(file) + ':Zone.Identifier'))
                self.assertEqual(file.read_bytes(), b'x')
            self.assertTrue(os.path.exists(str(files[2]) + ':Zone.Identifier'))
            self.assertEqual(desktop.unblock_bundle(root), 0)


if __name__ == '__main__':
    unittest.main()
