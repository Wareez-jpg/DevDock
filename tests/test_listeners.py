import unittest

from devdock.network.listeners import is_likely_development_process


class ListenerDetectionTests(unittest.TestCase):
    def test_common_dev_runtimes_are_identified(self):
        self.assertTrue(is_likely_development_process("node.exe"))
        self.assertTrue(is_likely_development_process("python.exe"))
        self.assertTrue(is_likely_development_process("dotnet"))

    def test_unrelated_process_is_not_identified(self):
        self.assertFalse(is_likely_development_process("explorer.exe"))


if __name__ == "__main__":
    unittest.main()
