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

    @patch("migrate.connect_phone")
    @patch("migrate.fetch", side_effect=AssertionError("network or file access"))
    def test_read_only(self, fetch, connect):
        def read(*args, **kwargs):
            if args[0] == "get-state":
                return "device"
            cmd = args[2]
            if cmd == "am get-current-user":
                return "0"
            if cmd.startswith("pm path "):
                return "package:/" + cmd.split()[-1] + "/base.apk"
            if cmd.startswith("sha256sum "):
                return migrate.SRC if migrate.OLD in cmd else migrate.LATEST
            if cmd.startswith("pm list "):
                return "package:" + migrate.NEW
            if cmd.startswith("run-as "):
                if cmd.endswith(" id"):
                    return "uid"
                self.assertIn("echo checked", cmd)
                return ("launchd\ndisk0s1\n" if migrate.OLD in cmd else "") + "checked"
            self.fail(cmd)
        with patch("migrate.adb", side_effect=read):
            migrate.main(["--phone", "--check"])

    def test_destination(self):
        complete = {"launchd", "disk0s1", "setup-by-script"}
        with patch("migrate.inspect", side_effect=[complete, complete]):
            self.assertFalse(migrate.check_data())
        with patch("migrate.inspect", side_effect=[complete, {"root"}]):
            with self.assertRaises(RuntimeError):
                migrate.check_data()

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
            call(["adb", "-s", "127.0.0.1:42000", "get-state"], input=b"", stdout=subprocess.PIPE, stderr=subprocess.PIPE),
        ])

    @patch("builtins.input", side_effect=["", "43567"])
    @patch("subprocess.run")
    def test_already_paired(self, run, _):
        migrate.connect_phone()
        run.assert_called_once_with(["adb", "connect", "127.0.0.1:43567"], check=True)


if __name__ == "__main__":
    unittest.main()
