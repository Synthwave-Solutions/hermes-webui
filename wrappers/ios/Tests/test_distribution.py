"""Portable checks of release inputs. Never sign, upload, or invoke Xcode."""
from pathlib import Path
import shutil
import plistlib
import subprocess
import tempfile
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class DistributionTests(unittest.TestCase):
    def test_demo_packaging_rejects_missing_extra_and_linked_resources(self):
        checker = ROOT / "Tools/check_demo.py"
        with tempfile.TemporaryDirectory() as path:
            site = Path(path) / "site"
            site.mkdir()
            for filename in ("index.html", "demo.css", "demo.js", "icon.png"):
                (site / filename).write_bytes(b"fixture")

            def verify():
                return subprocess.run([sys.executable, checker, site], capture_output=True).returncode

            self.assertEqual(verify(), 0)
            unexpected = site / "other.html"
            unexpected.write_text("external")
            self.assertNotEqual(verify(), 0)
            unexpected.unlink()
            script = site / "demo.js"
            script.write_bytes(b"")
            self.assertNotEqual(verify(), 0)
            script.unlink()
            self.assertNotEqual(verify(), 0)
            script.symlink_to(site / "index.html")
            self.assertNotEqual(verify(), 0)

    def test_bad_arguments_are_rejected_before_xcode(self):
        for args in [[], ["x", "1.0.0", "1"], ["ABCDE67890", "1beta", "1"],
                     ["ABCDE67890", "1.0.0", "0"], ["ABCDE67890", "1.0.0", "../../escape"]]:
            p = subprocess.run(["bash", "export.sh", *args], cwd=ROOT, capture_output=True)
            self.assertEqual(p.returncode, 64, p.stderr)

    def test_export_is_local_and_build_number_is_preserved(self):
        with tempfile.TemporaryDirectory() as path:
            shutil.copyfile(ROOT / "export.sh", Path(path) / "export.sh")
            p = subprocess.run(["bash", "export.sh", "ABCDE67890", "1.0.0", "7", "--plan"],
                               cwd=path,
                               capture_output=True, check=True, text=True)
            self.assertIn("1.0.0 (7)", p.stdout)
            self.assertEqual(list(Path(path).iterdir()), [Path(path) / "export.sh"])
        options = plistlib.loads((ROOT / "ExportOptions.plist").read_bytes())
        self.assertEqual(options["destination"], "export")
        self.assertEqual(options["method"], "app-store-connect")
        self.assertFalse(options["manageAppVersionAndBuildNumber"])

    def test_privacy_manifest_includes_webview_content(self):
        manifest = plistlib.loads((ROOT / "App/PrivacyInfo.xcprivacy").read_bytes())
        self.assertFalse(manifest["NSPrivacyTracking"])
        entries = manifest["NSPrivacyCollectedDataTypes"]
        types = {x["NSPrivacyCollectedDataType"] for x in entries}
        self.assertEqual(len(entries), len(types))
        for kind in ("UserID", "EmailAddress", "AudioData", "PhotosorVideos", "OtherUserContent"):
            self.assertIn("NSPrivacyCollectedDataType" + kind, types)
        for record in entries:
            self.assertTrue(record["NSPrivacyCollectedDataTypeLinked"])
            self.assertFalse(record["NSPrivacyCollectedDataTypeTracking"])
            self.assertIn("NSPrivacyCollectedDataTypePurposeAppFunctionality",
                          record["NSPrivacyCollectedDataTypePurposes"])


if __name__ == "__main__":
    unittest.main()
