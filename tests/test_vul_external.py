import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "tools" / "dev" / "vul_external.py"
spec = importlib.util.spec_from_file_location("vul_external", SCRIPT)
vul_external = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vul_external)


class TestVulExternal(unittest.TestCase):
    def test_plugin_packages_come_from_manifest(self):
        names = vul_external.plugin_package_names()
        self.assertEqual(names, {"sqlalchemy", "geoalchemy2", "typing-extensions", "pyqtgraph"})

    def test_requirements_use_locked_versions(self):
        listing = [
            {"name": "SQLAlchemy", "version": "2.0.59", "kind": "pypi"},
            {"name": "typing_extensions", "version": "4.15.0", "kind": "conda"},
            {"name": "numpy", "version": "2.3.0", "kind": "conda"},
        ]
        requirements = vul_external.requirements_from_listing(listing, {"sqlalchemy", "typing-extensions"})
        self.assertEqual(requirements, ["sqlalchemy==2.0.59", "typing-extensions==4.15.0"])

    def test_missing_package_raises(self):
        with self.assertRaises(ValueError):
            vul_external.requirements_from_listing([], {"sqlalchemy"})
