"""Tests for simplicity_evidence.py: temp git repos and fake tool binaries.

Run: python3 -m unittest skills/review-pr-ultra/scripts/test_simplicity_evidence.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("simplicity_evidence.py")
GIT = shutil.which("git")


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="simplicity-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = self.tmp / "repo"
        self.bin = self.tmp / "bin"
        self.repo.mkdir()
        self.bin.mkdir()
        # Only the fakes, git and what the fakes call: the real lizard, jscpd
        # and vulture stay invisible.
        for tool in ("git", "sleep", "mkdir", "cat"):
            os.symlink(shutil.which(tool), self.bin / tool)
        self.git("init", "-q", "-b", "main")

    def git(self, *args):
        return subprocess.run(
            [GIT, "-c", "user.email=t@example.com", "-c", "user.name=t",
             "-c", "commit.gpgsign=false", *args],
            cwd=self.repo, check=True, capture_output=True, text=True,
        ).stdout

    def commit(self, files: dict[str, str], msg="c"):
        for name, body in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
        self.git("add", "-A")
        self.git("commit", "-qm", msg)

    def fake(self, name, script):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + textwrap.dedent(script))
        path.chmod(0o755)

    def run_script(self, *args, timeout="5"):
        env = {"PATH": str(self.bin), "HOME": str(self.tmp),
               "SIMPLICITY_TOOL_TIMEOUT": timeout}
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.repo,
                              env=env, capture_output=True, text=True, timeout=60)

    def base_and_branch(self):
        """main has a.py (3 lines); the branch adds lines 4-5 and b.py."""
        self.commit({"a.py": "x = 1\ny = 2\nz = 3\n"}, "base")
        self.git("checkout", "-qb", "topic")
        self.commit({"a.py": "x = 1\ny = 2\nz = 3\nw = 4\nv = 5\n",
                     "b.py": "q = 1\n"}, "change")

    def test_missing_tools_are_named_and_run_continues(self):
        self.base_and_branch()
        res = self.run_script("main")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("2 changed files, 2 of them code", res.stdout)
        self.assertIn("lizard: not installed; jscpd: not installed; "
                      "vulture: not installed", res.stdout)
        self.assertIn("### Co-change", res.stdout)

    def test_lizard_keeps_only_complex_functions_touching_the_change(self):
        self.base_and_branch()
        self.fake("lizard", """\
            echo '70,12,300,2,70,"hot@1-5@a.py","a.py","hot","hot()",1,5'
            echo '70,12,300,2,70,"old@1-3@a.py","a.py","old","old()",1,3'
            echo '5,2,30,1,5,"easy@1-5@a.py","a.py","easy","easy()",1,5'
            echo '5,2,30,7,5,"wide@1-1@b.py","b.py","wide","wide()",1,1'
            """)
        out = self.run_script("main").stdout
        self.assertIn("`a.py:1-5` `hot`: CCN 12, NLOC 70, 2 params", out)
        self.assertIn("`b.py:1-1` `wide`: CCN 2, NLOC 5, 7 params", out)
        self.assertNotIn("`old`", out)   # lines 1-3 did not change
        self.assertNotIn("`easy`", out)  # under every threshold

    def test_jscpd_keeps_only_new_clones_touching_the_change(self):
        self.base_and_branch()
        self.fake("jscpd", """\
            while [ $# -gt 0 ]; do [ "$1" = --output ] && out=$2; shift; done
            mkdir -p "$out"
            cat > "$out/jscpd-report.json" <<'EOF'
            {"duplicates": [
             {"isNew": true, "lines": 9, "firstFile": {"name": "a.py", "start": 1, "end": 9},
              "secondFile": {"name": "c.py", "start": 2, "end": 10}},
             {"isNew": false, "lines": 8, "firstFile": {"name": "a.py", "start": 1, "end": 8},
              "secondFile": {"name": "d.py", "start": 1, "end": 8}},
             {"isNew": true, "lines": 7, "firstFile": {"name": "e.py", "start": 1, "end": 7},
              "secondFile": {"name": "f.py", "start": 1, "end": 7}}]}
            EOF
            """)
        out = self.run_script("main").stdout
        self.assertIn("`a.py:1-9` ~ `c.py:2-10` (9 lines)", out)
        self.assertNotIn("d.py", out)  # existed at the base
        self.assertNotIn("e.py", out)  # new, but outside the change

    def test_vulture_keeps_only_hits_on_changed_lines(self):
        self.base_and_branch()
        self.fake("vulture", """\
            echo "a.py:4: unused variable 'w' (60% confidence)"
            echo "a.py:2: unused variable 'y' (60% confidence)"
            exit 3
            """)
        out = self.run_script("main").stdout
        self.assertIn("`a.py:4`: unused variable 'w'", out)
        self.assertNotIn("'y'", out)

    def test_uncommitted_edits_count_as_changed(self):
        self.base_and_branch()
        (self.repo / "a.py").write_text("x = 1\ny = 2\nz = 3\nw = 4\nv = 5\nu = 6\n")
        self.fake("vulture", """\
            echo "a.py:6: unused variable 'u' (60% confidence)"
            exit 3
            """)
        self.assertIn("`a.py:6`", self.run_script("main").stdout)

    def test_timeout_and_failure_are_reported_not_fatal(self):
        self.base_and_branch()
        self.fake("lizard", "sleep 5\n")
        self.fake("jscpd", "echo boom >&2; exit 2\n")
        res = self.run_script("main", timeout="1")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("lizard: timed out after 1s", res.stdout)
        self.assertIn("jscpd: failed (exit 2: boom)", res.stdout)

    def test_cochange_reports_partner_missing_from_change_and_skips_bulk(self):
        for i in range(3):
            self.commit({"x.ts": f"// {i}\n", "y.ts": f"// {i}\n"}, f"pair {i}")
        # One bulk commit (more than 25 files) must not create pairs.
        self.commit({f"bulk/{i}.ts": "//\n" for i in range(30)} | {"x.ts": "// b\n"},
                    "bulk")
        self.git("checkout", "-qb", "topic")
        self.commit({"x.ts": "// new\n"}, "change")
        out = self.run_script("main").stdout
        self.assertIn("`x.ts` changed with `y.ts` in 3 of its 3 recent commits", out)
        self.assertNotIn("bulk/", out)

    def test_bad_arguments_and_unknown_ref_exit_2(self):
        self.base_and_branch()
        self.assertEqual(self.run_script().returncode, 2)
        self.assertEqual(self.run_script("--help").returncode, 2)
        res = self.run_script("no-such-ref")
        self.assertEqual(res.returncode, 2)
        self.assertIn("git failed", res.stderr)


if __name__ == "__main__":
    unittest.main()
