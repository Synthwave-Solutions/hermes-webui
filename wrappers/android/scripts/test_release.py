import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from release import check_manifest, sign, validate


MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="solutions.synthwave.synthpulse" android:versionCode="1">
    <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="36"/>
    <application android:allowBackup="false" android:usesCleartextTraffic="false"/>
</manifest>"""


class ReleaseTest(unittest.TestCase):
    def test_api_36_and_release_settings(self):
        check_manifest(MANIFEST)
        for before, after in (
            ('"36"', '"35"'),
            ('versionCode="1"', 'versionCode="0"'),
            ('allowBackup="false"', 'allowBackup="true"'),
            ('usesCleartextTraffic="false"', 'usesCleartextTraffic="true"'),
            ('synthwave.synthpulse', 'other.app'),
            ('<application ', '<application android:debuggable="true" '),
            ('<application ', '<application android:testOnly="true" '),
        ):
            with self.subTest(field=before), self.assertRaises(ValueError):
                check_manifest(MANIFEST.replace(before, after))

    def test_missing_code_or_already_signed_rejected_before_launching_tools(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / 'candidate.aab'
            for files, reason in [((), 'Missing base module'),
                                  (('base/dex/classes.dex', 'META-INF/KEY.SF'), 'unsigned')]:
                with zipfile.ZipFile(source, 'w') as archive:
                    for member in files:
                        archive.writestr(member, b'')
                with self.assertRaisesRegex(ValueError, reason):
                    validate(source, 'unused.jar')

    def test_incomplete_or_modified_demo_rejected_before_launching_tools(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / 'candidate.aab'
            for names in [[], ["demo.js", "index.html", "demo.css", "icon.png"]]:
                with zipfile.ZipFile(source, 'w') as archive:
                    archive.writestr('base/dex/classes.dex', b'')
                    for name in names:
                        archive.writestr('base/assets/' + name, b'wrong contents')
                with self.assertRaisesRegex(ValueError, 'demo'):
                    validate(source, 'unused.jar')

    def test_missing_signing_opt_in_or_credentials_fails(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / 'candidate.aab'
            source.write_bytes(b'unsigned')
            for env in ({}, {'SP_ANDROID_SIGN_RELEASE': '1'}, {'SP_ANDROID_SIGN_RELEASE': 'yes'}):
                with patch.dict(os.environ, env, clear=True), self.assertRaises(ValueError):
                    sign(source)
            self.assertEqual(list(source.parent.iterdir()), [source])
            self.assertEqual(source.read_bytes(), b'unsigned')
