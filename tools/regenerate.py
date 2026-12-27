#!/usr/bin/env python3
"""Regenerate Prototype privately from a matching game executable, with no CI key."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from ci_codegen import XEX_SHA256, safe_path
from prepare_source_port import generated_sources
from build_source_ios import expected_functions, verify_generated

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {
    "prototype_manifest.toml": "424420f73aaa00cf0f526d75fc25291384c004f263c4a794c99db5f7499b19dd",
    "overrides.toml": "fe7b787082a9e380568839b721d05e5852829848571cc4854946c26e5b2afdf7",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def stage_inputs(game, reference, scratch):
    source = game / "default.xex"
    if source.is_symlink() or not source.is_file() or source.stat().st_size != 14397440:
        raise ValueError("Expected the original game/default.xex from the matching resource set")
    data = source.read_bytes()
    if digest(data) != XEX_SHA256:
        raise ValueError("Game executable differs from the supported revision")
    (scratch / "game").mkdir()
    (scratch / "game/default.xex").write_bytes(data)
    for name, checksum in CONFIG.items():
        data = (reference / "prototype" / name).read_bytes().replace(b"\r\n", b"\n")
        if digest(data) != checksum:
            raise ValueError("Reference configuration changed: " + name)
        (scratch / name).write_bytes(data)


def matching_bytes(data, expected):
    # ReXGlue text streams may use platform-specific newlines. Accept a
    # conversion only if the resulting file exactly matches its reviewed hash.
    lf = data.replace(b"\r\n", b"\n")
    for candidate in (data, lf, lf.replace(b"\n", b"\r\n")):
        if len(candidate) == expected["bytes"] and digest(candidate) == expected["sha256"]:
            return candidate
    return None


def collect(source, target, records):
    expected = {item["path"]: item for item in records}
    files = {path.relative_to(source).as_posix() for path in source.rglob("*")
             if path.is_file() and path.name not in
             {"codegen.build.stamp", "codegen.d", "codegen.partition.json", "codegen.stamp"}}
    mismatch = []
    for name in sorted(files & expected.keys()):
        relative = safe_path(name)
        path = source / relative
        if path.is_symlink() or not path.resolve().is_relative_to(source.resolve()):
            raise ValueError("Unexpected generated link")
        data = matching_bytes(path.read_bytes(), expected[name])
        if data is None:
            mismatch.append(name)
        else:
            (target / relative).parent.mkdir(parents=True, exist_ok=True)
            (target / relative).write_bytes(data)
    return {"missing": sorted(expected.keys() - files), "unexpected": sorted(files - expected.keys()),
            "changed": mismatch}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Directory holding default.xex")
    parser.add_argument("--rexglue", type=Path, required=True, help="Trusted local ReXGlue executable")
    parser.add_argument("--reference", type=Path, default=ROOT / "references/prototype-switch")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--compare-latest", action="store_true",
                        help="Generate 0.16.1 migration output separately. Never used as the approved iOS input.")
    args = parser.parse_args()
    tool = args.rexglue.resolve(strict=True)
    mode = "work/rex-0.16.1" if args.compare_latest else "work/generated"
    output = (args.output or ROOT / mode).resolve()
    version = "0.16.1" if args.compare_latest else "0.10.0"
    identity = subprocess.check_output([str(tool), "--version"], text=True).splitlines()
    if not identity or identity[0].strip() != version:
        raise ValueError(f"Expected ReXGlue {version} for this mode")
    if output.exists() or output.is_relative_to(args.game.resolve()):
        raise ValueError("Choose a fresh output outside the original game directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    reviewed = json.loads((ROOT / "ci-inputs/codegen.json").read_text(encoding="utf8"))
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".codegen-") as work:
        scratch = Path(work)
        stage_inputs(args.game, args.reference, scratch)
        env = {k: v for k, v in os.environ.items() if k not in {"PROTOTYPE_CODEGEN_KEY", "PROTOTYPE_GUEST_KEY"}}
        command = [str(tool), "-f", "codegen", "prototype_manifest.toml"]
        if args.compare_latest:
            config = scratch / "overrides.toml"
            text = config.read_text(encoding="utf8")
            if text.count("[rexcrt]") != 1:
                raise ValueError("Missing original shim table")
            config.write_text(text.replace("[rexcrt]", "[shim]"), encoding="utf8", newline="\n")
            command = [str(tool), "codegen", "prototype_manifest.toml", "--threads", "4"]
        subprocess.run(command, cwd=scratch,
                       env=env, check=True, timeout=1800)
        source = scratch / "generated/default"
        if args.compare_latest:
            names = set(re.findall(r"sub_[0-9a-fA-F]{8}", (source / "prototype_init.cpp").read_text(encoding="utf8")))
            count = len(list(source.glob("*.cpp")))
            if not names or not count or output.exists():
                raise ValueError("Missing codegen output or destination conflict")
            source.rename(output)
            print(f"Migration only: {count} C++ sources, {len(names)} function names. Not approved for iOS.")
            return
        target = scratch / "verified"
        target.mkdir()
        differences = collect(source, target, reviewed["files"])
        if any(differences.values()):
            print(json.dumps({key: len(items) for key, items in differences.items()}))
            raise ValueError("Generated files differ from the reviewed iOS translation. No output installed.")
        receipt = {key: reviewed[key] for key in ("schema", "project", "original_xex_sha256", "official_tool",
                                                  "source_count", "uncompressed_bytes", "files")}
        (target / "codegen-manifest.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n",
                                                      encoding="utf8", newline="\n")
        verify_generated(target)
        print(f"Verified {len(generated_sources(target))} C++ sources and {len(expected_functions(target))} functions")
        if output.exists():
            raise ValueError("Output appeared while generating")
        target.rename(output)


if __name__ == "__main__":
    main()
