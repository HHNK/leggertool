import os
import tempfile
import unittest

from legger.utils.version import UNKNOWN_VERSION, get_version, with_version


class TestVersion(unittest.TestCase):
    def write_metadata(self, content):
        handle, path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(handle, "w", encoding="utf-8") as f:
            f.write(content)
        self.addCleanup(os.remove, path)
        return path

    def test_reads_version_from_metadata(self):
        path = self.write_metadata("[general]\nname=legger\nversion=9.8.7\n")
        self.assertEqual(get_version(path), "9.8.7")

    def test_multiline_values_and_percent_sign(self):
        path = self.write_metadata(
            "[general]\ndescription=eerste regel\n    tweede regel met 100%\nversion=1.2.3\n"
        )
        self.assertEqual(get_version(path), "1.2.3")

    def test_missing_file(self):
        self.assertEqual(get_version("/bestaat/niet/metadata.txt"), UNKNOWN_VERSION)

    def test_missing_version(self):
        path = self.write_metadata("[general]\nname=legger\n")
        self.assertEqual(get_version(path), UNKNOWN_VERSION)

    def test_plugin_metadata_has_semantic_version(self):
        self.assertRegex(get_version(), r"^\d+\.\d+\.\d+$")

    def test_with_version(self):
        self.assertEqual(
            with_version("Legger"), "Legger (versie {0})".format(get_version())
        )
