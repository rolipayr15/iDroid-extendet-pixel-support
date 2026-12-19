# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the phone-only control flow without a connected device."""
import subprocess
import unittest
from unittest.mock import patch, call
import migrate


class LocalAdb(unittest.TestCase):
    def setUp(self):
        migrate.ADB = "adb"
        migrate.serial = None

    def test_bad_ports(self):
        for port in ["0", "65536", "127.0.0.1:1234", "-s", "1;id", ""]:
            with self.assertRaises(ValueError):
                migrate.loopback(port)

    @patch("builtins.input", side_effect=["33001", "42000"])
    @patch("subprocess.run")
    def test_ports(self, run, _):
        run.return_value = subprocess.CompletedProcess([], 0, stdout=b"device\n")
        migrate.connect_phone()
        self.assertEqual(migrate.adb("get-state"), "device")
        self.assertEqual(run.call_args_list, [
            call(["adb", "pair", "127.0.0.1:33001"], check=True),
            call(["adb", "connect", "127.0.0.1:42000"], check=True),
            call(["adb", "-s", "127.0.0.1:42000", "get-state"], input=b"", stdout=subprocess.PIPE),
        ])

    @patch("builtins.input", side_effect=["", "43567"])
    @patch("subprocess.run")
    def test_already_paired(self, run, _):
        migrate.connect_phone()
        run.assert_called_once_with(["adb", "connect", "127.0.0.1:43567"], check=True)


if __name__ == "__main__":
    unittest.main()
