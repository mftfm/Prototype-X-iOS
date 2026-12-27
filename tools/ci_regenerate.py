"""Run a private build from the existing pinned resource release on macOS."""
import argparse
import hashlib
import platform
from pathlib import Path
import subprocess
import sys
import tempfile

from ci_codegen import XEX_SHA256
from mac_source_probe import download_parts
from pack_resources import read_manifest

ROOT = Path(__file__).resolve().parents[1]
SDK_HOSTS = {
    "arm64": ("arm64", "1192638b51a6963aa6a4f24b77ebcb90c16f7fd0b91b311e11a90100f5274326"),
    "x86_64": ("amd64", "a71b12e8c91d7f9084683166c59a176634e6adc711f2c60f80cc4a286aa13642"),
}


def game_input(folder, manifest):
    record, = (item for item in manifest["files"] if item["path"] == "game/default.xex")
    if record["sha256"] != XEX_SHA256 or record["size"] != 14397440:
        raise ValueError("Unexpected game revision")
    parts = manifest["parts"]
    selected = [parts[i] for i in sorted({s["part"] for s in record["segments"]})]
    download_parts(folder, {"parts": selected})
    game = folder / "game"
    game.mkdir()
    target = game / "default.xex"
    with target.open("xb") as dest:
        for seg in record["segments"]:
            with (folder / parts[seg["part"]]["name"]).open("rb") as source:
                source.seek(seg["offset"])
                dest.write(source.read(seg["length"]))
    if hashlib.sha256(target.read_bytes()).hexdigest() != XEX_SHA256:
        raise ValueError("Resource executable checksum mismatch")
    return game


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        arch, expected = SDK_HOSTS[platform.machine()]
        url = ("https://github.com/rexglue/rexglue-sdk/releases/download/v0.10.0/"
               f"rexglue-sdk-0.10.0-mac-{arch}.zip")
        sdk = folder / "sdk.zip"
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
                        "--proto", "=https", "-o", str(sdk), url], check=True)
        if hashlib.sha256(sdk.read_bytes()).hexdigest() != expected:
            raise ValueError("ReXGlue SDK checksum mismatch")
        subprocess.run(["ditto", "-x", "-k", str(sdk), str(folder / "sdk")], check=True)
        tool, = (folder / "sdk").rglob("bin/rexglue")
        tool.chmod(0o755)
        game = game_input(folder, read_manifest(ROOT / "ios/resources/PrototypeData.manifest.json"))
        subprocess.run([sys.executable, ROOT / "tools/regenerate.py", "--game", game,
                        "--rexglue", tool, "--output", args.output], check=True)


if __name__ == "__main__":
    main()
