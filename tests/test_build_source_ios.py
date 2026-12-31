import hashlib
import subprocess
import json
from pathlib import Path
import plistlib
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_source_ios import compile_release, inspect_native_app, ios_device_build_version, verify_generated
from test_ios_build import executable, name


class NativeSourceBuildTests(unittest.TestCase):
    def test_single_mac_runs_launcher_before_private_build(self):
        workflow = (ROOT / ".github/workflows/build-source-ios.yml").read_text()
        self.assertEqual(workflow.count("runs-on: macos-"), 1)
        job = workflow.split("  source-ios:", 1)[1]
        self.assertIn("needs: test", job)
        self.assertIn("runs-on: macos-26-intel", job)
        launcher, private = job.split("      - name: Verify preinstalled", 1)
        self.assertIn("resource_import_smoke.py", launcher)
        self.assertIn("test_import_translations.py", launcher)
        self.assertIn("test_config_defaults.py", launcher)
        self.assertNotIn("if: env.BUILD_IPA", launcher)
        self.assertIn("github.event_name == 'workflow_dispatch'", launcher)
        self.assertIn("contains(github.event.head_commit.message, '[build-ios]')", launcher)
        for step in private.split("      - name: "):
            self.assertIn("env.BUILD_IPA == 'true'", step.splitlines()[1])
        self.assertLess(private.index("Seal IPA"), private.index("Upload encrypted IPA"))

    def test_build_tool_setup_uses_prebuilt_dependencies(self):
        workflow = (ROOT / ".github/workflows/build-source-ios.yml").read_text()
        job = workflow.split("  source-ios:", 1)[1]
        self.assertNotIn("brew install", job)
        self.assertNotIn("ccache --show-stats", job)
        self.assertIn("--only-binary=:all:", job)
        self.assertIn("cmake --version", job)
        self.assertIn("ninja --version", job)

    @patch("build_source_ios.subprocess.Popen")
    def test_compile_progress_and_failure(self, popen):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / ".ninja_log").write_text("# ninja log v5\nprivate.cpp\n")
            proc = popen.return_value.__enter__.return_value
            proc.wait.side_effect = [subprocess.TimeoutExpired("cmake", 60), 0, 1]
            with patch("builtins.print") as show:
                compile_release(path, path, {})
                show.assert_any_call("Ninja output records: 1", flush=True)
                self.assertNotIn("private.cpp", str(show.call_args_list))
                with self.assertRaisesRegex(ValueError, "exited with 1"):
                    compile_release(path, path, {})
            self.assertTrue(popen.call_args.kwargs["stdout"].closed)

    def app(self, root):
        app = root / "Prototype.app"
        app.mkdir()
        (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": "Prototype",
            "CFBundleIdentifier": "io.github.mftfm.prototypex", "MinimumOSVersion": "26.0"}))
        data = executable()
        data[104:120] = name("__text")
        commands_size = struct.unpack_from("<I", data, 20)[0]
        struct.pack_into("<I", data, 16, 3)
        struct.pack_into("<I", data, 20, commands_size + 24)
        struct.pack_into("<6I", data, 32 + commands_size, 0x32, 24, 2, 26 << 16, (26 << 16) | (5 << 8), 0)
        (app / "Prototype").write_bytes(data)
        (app / "dm").mkdir()
        for path in (ROOT / "ios/resources/PrototypeData.manifest.json", ROOT / "ios/config/prototype.toml"):
            (app / "dm" / path.name).write_bytes(path.read_bytes())
        return app

    def test_packaged_artifact_matches_reviewed_inputs(self):
        from build_source_ios import verify_package, package
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = self.app(root)
            ipa = root / "candidate.ipa"
            template = plistlib.loads((ROOT / "ios/source-port/Info.plist.in").read_bytes())
            info = app / "Info.plist"
            info.write_bytes(plistlib.dumps(template))
            hud = app / "dm/art/hud"
            hud.mkdir(parents=True)
            fonts = (b"latin", b"exports")
            for name, data in zip(("fonts_latin.gfx", "gfxfontlib.gfx"), fonts):
                (hud / name).write_bytes(data)
            digest = hashlib.sha256((app / "Prototype").read_bytes()).hexdigest()
            package(app, ipa)
            result = verify_package(ipa, digest, *fonts)
            self.assertEqual(result["build_number"], template["CFBundleVersion"])
            for wrong in (("stale", *fonts), (digest, b"bad", fonts[1]), (digest, fonts[0], b"bad")):
                with self.assertRaises(ValueError):
                    verify_package(ipa, *wrong)
            template["CFBundleVersion"] = "0"
            info.write_bytes(plistlib.dumps(template))
            package(app, ipa)
            with self.assertRaisesRegex(ValueError, "version"):
                verify_package(ipa, digest, *fonts)

    def test_english_build_rejects_bundled_translation(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self.app(Path(directory))
            (app / "dm/chinese").mkdir()
            with self.assertRaisesRegex(ValueError, "Chinese overlay"):
                inspect_native_app(app, {"sub_82230000"}, "_sub_82230000", "Prototype:")

    def test_compiled_app_requires_every_translated_guest_function_and_static_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self.app(Path(directory))
            dependencies = "Prototype:\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0)\n"
            names = {"sub_82230000", "sub_822300A0"}
            result = inspect_native_app(app, names, "__imp__sub_82230000\n_sub_822300A0\n", dependencies)
            self.assertEqual(result["translated_functions_verified"], 2)
            self.assertEqual(result["macho_platform"], "iOS")
            with self.assertRaisesRegex(ValueError, "missing 1 translated"):
                inspect_native_app(app, names, "_sub_82230000\n", dependencies)
            with self.assertRaisesRegex(ValueError, "unbundled"):
                inspect_native_app(app, names, "_sub_82230000\n_sub_822300A0", dependencies + "\t@rpath/librexruntime.dylib (compatibility version 1.0.0)\n")
            data = bytearray((app / "Prototype").read_bytes())
            struct.pack_into("<I", data, 12, 6)
            (app / "Prototype").write_bytes(data)
            with self.assertRaises(ValueError):
                inspect_native_app(app, names, "", dependencies)

    def test_device_platform_and_deployment_are_verified_from_macho(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self.app(Path(directory))
            original = (app / "Prototype").read_bytes()
            self.assertEqual(ios_device_build_version(original)["sdk_version"], "26.5.0")
            command = 32 + 384
            for platform in (1, 6, 7):
                data = bytearray(original)
                struct.pack_into("<I", data, command + 8, platform)
                with self.subTest(platform=platform), self.assertRaisesRegex(ValueError, "iOS devices"):
                    ios_device_build_version(data)
            for minimum in (25 << 16, (26 << 16) | (5 << 8)):
                data = bytearray(original)
                struct.pack_into("<I", data, command + 12, minimum)
                with self.subTest(minimum=minimum), self.assertRaisesRegex(ValueError, "deployment target"):
                    ios_device_build_version(data)
            with self.assertRaisesRegex(ValueError, "iOS devices"):
                ios_device_build_version(executable())

    def test_authenticated_extraction_is_rechecked_before_preparation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "generated"
            generated.mkdir()
            data = b"int translated_guest() { return 7; }\n"
            (generated / "guest.cpp").write_bytes(data)
            receipt = {"schema": 1, "project": "prototype", "original_xex_sha256": "0" * 64,
                "official_tool": {}, "source_count": 1, "uncompressed_bytes": len(data),
                "files": [{"path": "guest.cpp", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}]}
            (generated / "codegen-manifest.json").write_text(json.dumps(receipt))
            (root / "ci-inputs").mkdir()
            (root / "ci-inputs/codegen.json").write_text(json.dumps(receipt))
            with patch("build_source_ios.ROOT", root):
                self.assertEqual(verify_generated(generated), receipt)
                (generated / "guest.cpp").write_bytes(data.replace(b"7", b"8"))
                with self.assertRaisesRegex(ValueError, "file changed"):
                    verify_generated(generated)
                (generated / "guest.cpp").write_bytes(data)
                (generated / "unreviewed.cpp").write_bytes(data)
                with self.assertRaisesRegex(ValueError, "unreviewed files"):
                    verify_generated(generated)


if __name__ == "__main__":
    unittest.main()
