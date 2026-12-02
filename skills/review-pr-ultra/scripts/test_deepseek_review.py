"""Tests for deepseek_review.py: a fake `claude` binary on PATH.

Run: python3 -m unittest skills/review-pr-ultra/scripts/test_deepseek_review.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("deepseek_review.py")

# Records argv and stdin, then behaves as FAKE_MODE says.
FAKE_CLAUDE = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import json, os, sys, time
    stdin = sys.stdin.read()
    with open(os.environ["FAKE_LOG"], "w") as f:
        json.dump({"argv": sys.argv[1:], "stdin": stdin}, f)
    mode = os.environ.get("FAKE_MODE", "ok")
    sys.stderr.write("[claude-code:unrecognized_model] noise\\n")
    if mode == "fail":
        sys.exit(3)
    if mode == "hang":
        time.sleep(30)
    if mode == "empty":
        sys.exit(0)
    print("reply to: " + stdin.strip())
    """
)


class DeepSeekTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="deepseek-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "log.json"
        self.prompt = self.tmp / "prompt.md"
        self.prompt.write_text("review this plan\n")

    def install_fake(self):
        fake = self.bin / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)

    def run_script(self, *args, model="m1", mode="ok", timeout="30"):
        env = {
            "PATH": f"{self.bin}{os.pathsep}/usr/bin{os.pathsep}/bin",
            "FAKE_LOG": str(self.log),
            "FAKE_MODE": mode,
            "DEEPSEEK_TIMEOUT": timeout,
        }
        if model is not None:
            env["AGENTIC_DEEPSEEK_MODEL"] = model
        done = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *args],
            env=env,
            capture_output=True,
            text=True,
        )
        return done

    def test_not_configured_is_silent_skip(self):
        for model, installed in ((None, True), ("", True), ("m1", False)):
            with self.subTest(model=model, installed=installed):
                (self.bin / "claude").unlink(missing_ok=True)
                if installed:
                    self.install_fake()
                done = self.run_script(str(self.prompt), model=model)
                self.assertEqual(done.returncode, 0)
                self.assertEqual(done.stdout.strip(), "SKIPPED: not configured")
                self.assertFalse(self.log.exists())

    def test_probe_healthy(self):
        self.install_fake()
        done = self.run_script("--probe")
        self.assertEqual(done.stdout.strip(), "HEALTHY")

    def test_probe_unhealthy_cases(self):
        self.install_fake()
        for mode in ("empty", "fail", "hang"):
            with self.subTest(mode=mode):
                done = self.run_script("--probe", mode=mode, timeout="1")
                self.assertTrue(done.stdout.startswith("UNHEALTHY: "), done.stdout)
                self.assertEqual(done.returncode, 0)

    def test_review_success_prints_tool_line_and_reply_only(self):
        self.install_fake()
        done = self.run_script(str(self.prompt))
        self.assertEqual(done.stdout, "TOOL: DeepSeek\nreply to: review this plan\n")
        self.assertNotIn("unrecognized_model", done.stdout)

    def test_review_failures_are_skipped(self):
        self.install_fake()
        for mode in ("fail", "hang", "empty"):
            with self.subTest(mode=mode):
                done = self.run_script(str(self.prompt), mode=mode, timeout="1")
                self.assertTrue(done.stdout.startswith("SKIPPED: "), done.stdout)
                self.assertEqual(done.returncode, 0)

    def test_call_is_bare_and_tool_less(self):
        self.install_fake()
        self.run_script(str(self.prompt), model="some/model")
        seen = json.loads(self.log.read_text())
        argv = seen["argv"]
        self.assertIn("--bare", argv)
        self.assertIn("--no-session-persistence", argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertEqual(argv[argv.index("--model") + 1], "some/model")
        self.assertEqual(seen["stdin"], "review this plan\n")

    def test_bad_timeout_falls_back_to_default(self):
        self.install_fake()
        for value in ("abc", "0", "-5"):
            with self.subTest(value=value):
                done = self.run_script(str(self.prompt), timeout=value)
                self.assertTrue(done.stdout.startswith("TOOL: DeepSeek"), done.stdout)

    def test_failure_reason_carries_last_stderr_line(self):
        self.install_fake()
        done = self.run_script("--probe", mode="fail")
        self.assertIn("claude exited 3: [claude-code:unrecognized_model]", done.stdout)

    def test_usage_errors(self):
        self.install_fake()
        self.assertEqual(self.run_script().returncode, 2)
        self.assertEqual(self.run_script(str(self.tmp / "missing.md")).returncode, 2)


if __name__ == "__main__":
    unittest.main()
