# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import migrate


class Offline(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        for setting, value in [('HERE', self.root), ('ADB', None),
                               ('APK', hashlib.sha256(b'apk').hexdigest()),
                               ('WORKER', hashlib.sha256(b'worker').hexdigest())]:
            change = patch.object(migrate, setting, value)
            change.start()
            self.addCleanup(change.stop)

    @patch('urllib.request.urlopen')
    def test_prepare_and_reuse(self, download):
        download.side_effect = [io.BytesIO(b'apk'), io.BytesIO(b'worker')]
        migrate.main(['--download'])
        migrate.main(['--download'])
        migrate.prepare(True)
        self.assertEqual(download.call_count, 2)

    @patch('migrate.connect_phone')
    @patch('urllib.request.urlopen')
    def test_offline_fails_before_pairing(self, download, connect):
        for data in [None, b'bad']:
            if data:
                (self.root / migrate.assets()[0][0]).write_bytes(data)
            with self.assertRaisesRegex(RuntimeError, '--download'):
                migrate.main(['--phone', '--offline'])
        download.assert_not_called()
        connect.assert_not_called()

    @patch('urllib.request.urlopen')
    def test_retry_after_bad_download(self, download):
        download.side_effect = [io.BytesIO(b'apk'), io.BytesIO(b'bad'), io.BytesIO(b'worker')]
        with self.assertRaisesRegex(RuntimeError, 'SHA-256'):
            migrate.main(['--download'])
        self.assertFalse((self.root / 'pixel-copy-arm64-v2').exists())
        migrate.main(['--download'])
        self.assertEqual(download.call_count, 3)


if __name__ == '__main__':
    unittest.main()
