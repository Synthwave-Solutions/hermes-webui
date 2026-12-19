"""Check an unsigned Play bundle and optionally sign a separate upload copy."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ANDROID = "{http://schemas.android.com/apk/res/android}"
DEMO = Path(__file__).resolve().parents[2] / "demo" / "site"
ASSETS = ("index.html", "demo.css", "demo.js", "icon.png")


def check_manifest(xml):
    root = ET.fromstring(xml)
    sdk = root.find("uses-sdk")
    app = root.find("application")
    if (root.get("package") != "solutions.synthwave.synthpulse"
            or int(root.get(ANDROID + "versionCode", "0")) < 1):
        raise ValueError("Unexpected application ID or version code")
    if (sdk is None or int(sdk.get(ANDROID + "targetSdkVersion", "0")) < 36
            or sdk.get(ANDROID + "minSdkVersion") != "29"):
        raise ValueError("Expected minSdk 29 and targetSdk 36 or newer")
    if (app is None or app.get(ANDROID + "debuggable", "false") != "false"
            or app.get(ANDROID + "testOnly", "false") != "false"
            or app.get(ANDROID + "usesCleartextTraffic") != "false"
            or app.get(ANDROID + "allowBackup") != "false"):
        raise ValueError("Unsafe application settings in release bundle")


def validate(bundle, tool):
    with zipfile.ZipFile(bundle) as archive:
        files = archive.namelist()
        if "base/dex/classes.dex" not in files:
            raise ValueError("Missing base module code")
        if any(f.startswith("META-INF/") and f.upper().endswith(".SF") for f in files):
            raise ValueError("Expected an unsigned bundle")
        for name in ASSETS:
            path = "base/assets/" + name
            if (files.count(path) != 1 or not (DEMO / name).is_file()
                    or archive.read(path) != (DEMO / name).read_bytes()):
                raise ValueError("Missing or modified local demo asset: " + name)
    command = ["java", "-jar", str(tool)]
    path = "--bundle=" + str(bundle)
    env = {key: value for key, value in os.environ.items() if not key.startswith("SP_ANDROID_")}
    subprocess.run([*command, "validate", path], check=True, env=env)
    check_manifest(subprocess.check_output([*command, "dump", "manifest", path], env=env))
    print("Release bundle validated.")


def sign(bundle):
    if os.environ.get("SP_ANDROID_SIGN_RELEASE") != "1":
        raise ValueError("Set SP_ANDROID_SIGN_RELEASE=1 to opt in to signing")
    for name in ("SP_ANDROID_STORE", "SP_ANDROID_ALIAS", "SP_ANDROID_STORE_PASSWORD",
                 "SP_ANDROID_KEY_PASSWORD"):
        if not os.environ.get(name):
            raise ValueError("Missing " + name)
    store = Path(os.environ["SP_ANDROID_STORE"])
    if not store.is_absolute() or not store.is_file():
        raise ValueError("SP_ANDROID_STORE must be an absolute path to the upload keystore")
    output = bundle.with_name("SynthPulse-Android-upload.aab")
    if output.exists():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=bundle.parent) as temp:
        signed = Path(temp) / "upload.aab"
        subprocess.run([
            "jarsigner", "-keystore", str(store), "-storepass:env", "SP_ANDROID_STORE_PASSWORD",
            "-keypass:env", "SP_ANDROID_KEY_PASSWORD", "-signedjar", str(signed),
            str(bundle), os.environ["SP_ANDROID_ALIAS"],
        ], stdin=subprocess.DEVNULL, check=True)
        result = subprocess.check_output([
            "jarsigner", "-J-Duser.language=en", "-verify", str(signed),
        ], text=True)
        if "jar verified." not in result or "unsigned entries" in result:
            raise ValueError("Upload signature verification failed")
        signed.rename(output)
    print("Signed locally:", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--bundletool", type=Path, required=True)
    parser.add_argument("--sign", action="store_true")
    args = parser.parse_args()
    validate(args.bundle.resolve(), args.bundletool)
    if args.sign:
        sign(args.bundle.resolve())
