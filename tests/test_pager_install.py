"""Installer integration checks against the real pinned llama.cpp sources.

PAGER_TEST_LLAMA_DIR=/path/to/llama.cpp python3 -m unittest discover \
    -s tests -p 'test_pager_install.py' -v

Only temporary copies are modified; the supplied checkout is read with git show.
"""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO = Path(__file__).resolve().parents[1]
INSTALLER = REPO / "pager" / "apply_pager_patch.py"
PATCHED = ("llama-mmap.cpp", "llama-context.cpp", "CMakeLists.txt")


def load_installer():
    spec = importlib.util.spec_from_file_location("apply_pager_patch", INSTALLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PagerInstallTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        checkout = os.environ.get("PAGER_TEST_LLAMA_DIR")
        if not checkout:
            raise unittest.SkipTest("set PAGER_TEST_LLAMA_DIR to a checkout containing b11744")
        cls.upstream = {
            name: subprocess.check_output(
                ["git", "-C", checkout, "show", f"b11744:src/{name}"]
            )
            for name in PATCHED
        }

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.checkout = Path(self.temp.name)
        self.src = self.checkout / "src"
        self.src.mkdir()
        for name, data in self.upstream.items():
            (self.src / name).write_bytes(data)

    def install(self, success=True):
        result = subprocess.run(
            [sys.executable, str(INSTALLER), "--llama-dir", str(self.checkout)],
            capture_output=True, text=True,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.src.iterdir()}

    def assert_installed(self):
        for name in ("llama-pager.h", "llama-pager.cpp"):
            self.assertEqual((self.src / name).read_bytes(), (REPO / "pager" / name).read_bytes())
        mmap = (self.src / "llama-mmap.cpp").read_text()
        self.assertEqual(mmap.count('#include "llama-pager.h"'), 1)
        self.assertEqual(mmap.count("llama_pager_create(fd, file->size())"), 1)
        self.assertEqual(mmap.count("llama_hints_attach(addr, fd, file->size())"), 1)
        context = (self.src / "llama-context.cpp").read_text()
        self.assertEqual(context.count('#include "llama-pager.h"'), 1)
        self.assertEqual(context.count("cparams.cb_eval           = llama_hints_eval_cb;"), 1)
        cmake = (self.src / "CMakeLists.txt").read_text()
        self.assertEqual(cmake.count("    llama-pager.cpp\n"), 1)

    def test_fresh_install_and_repeat_preserve_files_and_timestamps(self):
        self.install()
        self.assert_installed()
        before = self.snapshot()
        mtimes = {p.name: p.stat().st_mtime_ns for p in self.src.iterdir()}
        self.install()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({p.name: p.stat().st_mtime_ns for p in self.src.iterdir()}, mtimes)

    def test_upgrade_header_only_install(self):
        self.install()
        mmap = (self.src / "llama-mmap.cpp").read_bytes()
        # Old installs have the pager's mmap hooks only: no hints hook, no
        # llama-context.cpp edits, no CMake entry and no .cpp file.
        installer = load_installer()
        old_mmap = installer.patched_text(self.upstream["llama-mmap.cpp"].decode(),
                                          installer.MMAP_EDITS[:5], "llama-mmap.cpp")
        (self.src / "llama-mmap.cpp").write_text(old_mmap)
        (self.src / "llama-context.cpp").write_bytes(self.upstream["llama-context.cpp"])
        (self.src / "CMakeLists.txt").write_bytes(self.upstream["CMakeLists.txt"])
        (self.src / "llama-pager.cpp").unlink()
        old_header = REPO / "results" / "thread_counts" / "llama-pager.h"   # the header of an old install
        (self.src / "llama-pager.h").write_bytes(old_header.read_bytes())
        self.install()
        self.assert_installed()
        self.assertEqual((self.src / "llama-mmap.cpp").read_bytes(), mmap)

    def test_reinstall_updates_implementation(self):
        self.install()
        (self.src / "llama-pager.cpp").write_text("// stale installed implementation\n")
        self.install()
        self.assert_installed()

    def test_incompatible_sources_fail_before_any_file_is_changed(self):
        for name in PATCHED:
            with self.subTest(file=name):
                path = self.src / name
                path.write_text("// incompatible upstream source\n")
                before = self.snapshot()
                self.install(success=False)
                self.assertEqual(self.snapshot(), before)
                path.write_bytes(self.upstream[name])


if __name__ == "__main__":
    unittest.main()
