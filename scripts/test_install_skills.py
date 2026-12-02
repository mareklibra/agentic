"""Tests for install-skills.sh: a temp HOME and a fake `claude` on PATH.

Run: python3 -m unittest scripts/test_install_skills.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("install-skills.sh")
REPO = SCRIPT.parent.parent
PLUGIN = "review-council@review-council-marketplace"


class InstallSkillsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="install-skills-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.home = self.tmp / "home"
        self.bin = self.tmp / "bin"
        self.home.mkdir()
        self.bin.mkdir()
        self.log = self.tmp / "claude.log"

    def fake_claude(self, listed="", marketplaces="", fail=""):
        """`claude` that logs its argv; list output and failures are set here."""
        (self.bin / "claude").write_text("#!/bin/sh\n" + textwrap.dedent(f"""\
            echo "$*" >> {self.log}
            case "$*" in
              "plugin list") printf '%s\\n' '{listed}' ;;
              "plugin marketplace list") printf '%s\\n' '{marketplaces}' ;;
              "{fail}") exit 1 ;;
            esac
            """))
        (self.bin / "claude").chmod(0o755)

    def run_script(self, *args, with_fake=True):
        path = f"{self.bin}:/usr/bin:/bin" if with_fake else "/usr/bin:/bin"
        return subprocess.run(["bash", str(SCRIPT), *args],
                              env={"HOME": str(self.home), "PATH": path},
                              capture_output=True, text=True, timeout=60)

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_without_flag_links_skills_and_never_calls_claude(self):
        self.fake_claude()
        res = self.run_script()
        self.assertEqual(res.returncode, 0, res.stderr)
        link = self.home / ".claude/skills/review-pr"
        self.assertEqual(link.resolve(), (REPO / "skills/review-pr").resolve())
        self.assertTrue((self.home / ".cursor/skills/review-pr").is_symlink())
        self.assertEqual(self.calls(), [])

    def test_flag_adds_marketplace_and_installs_plugin(self):
        self.fake_claude()
        res = self.run_script("--with-plugins")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.calls(), [
            "plugin list", "plugin marketplace list",
            "plugin marketplace add deployhq/review-council",
            f"plugin install {PLUGIN}"])
        self.assertIn(f"plugin installed: {PLUGIN}", res.stdout)

    def test_flag_skips_marketplace_add_when_already_configured(self):
        self.fake_claude(marketplaces="  ❯ review-council-marketplace")
        self.run_script("--with-plugins")
        self.assertNotIn("plugin marketplace add deployhq/review-council", self.calls())
        self.assertIn(f"plugin install {PLUGIN}", self.calls())

    def test_flag_changes_nothing_when_plugin_is_listed(self):
        self.fake_claude(listed=f"  ❯ {PLUGIN}")
        res = self.run_script("--with-plugins")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self.calls(), ["plugin list"])
        self.assertIn("plugin already installed", res.stdout)

    def test_failed_install_exits_nonzero_after_the_summary(self):
        self.fake_claude(fail=f"plugin install {PLUGIN}")
        res = self.run_script("--with-plugins")
        self.assertEqual(res.returncode, 1)
        self.assertIn(f"plugin install failed: {PLUGIN}", res.stderr)
        self.assertIn("added=", res.stdout)

    def test_flag_without_claude_on_path_fails_after_linking(self):
        res = self.run_script("--with-plugins", with_fake=False)
        self.assertEqual(res.returncode, 1)
        self.assertIn("plugin install failed: claude is not on PATH", res.stderr)
        self.assertTrue((self.home / ".claude/skills/review-pr").is_symlink())

    def test_unknown_or_extra_arguments_are_a_usage_error(self):
        self.fake_claude()
        for args in (["--with-plugin"], ["--with-plugins", "x"], ["x"]):
            res = self.run_script(*args)
            self.assertEqual(res.returncode, 2, args)
            self.assertIn("usage:", res.stderr)
        self.assertFalse((self.home / ".claude").exists())
        self.assertEqual(self.calls(), [])


if __name__ == "__main__":
    unittest.main()
