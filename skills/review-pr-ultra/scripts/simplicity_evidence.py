#!/usr/bin/env python3
"""Print local-tool evidence for the simplicity lens, scoped to a change.

Usage: simplicity_evidence.py <base-ref>

Run from inside the repository under review, with the reviewed head checked
out. The change is the working tree against the merge base of <base-ref> and
HEAD, so committed and uncommitted edits both count (untracked files do not).

The output is a Markdown block of leads for the reviewer, not findings
(skills/review-pr/simplicity-lens.md). A missing or failing tool is named and
skipped; the script exits 0 unless the arguments or the repository are
unusable. No tool runs code from the repository: lizard and vulture parse
source, jscpd reads at most a JSON config, git reads history.

Each tool gets SIMPLICITY_TOOL_TIMEOUT seconds (default 120); raise it for a
very large repository.
"""

from __future__ import annotations

import codecs
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

try:
    TOOL_TIMEOUT = int(os.environ.get("SIMPLICITY_TOOL_TIMEOUT", "120"))
except ValueError:
    TOOL_TIMEOUT = 120

# Languages lizard parses that the user's repositories use, plus common peers.
CODE_EXT = {
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".java", ".kt",
    ".c", ".h", ".cc", ".cpp", ".hpp", ".rs", ".go", ".rb", ".php", ".cs",
    ".scala", ".swift",
}
# Thresholds for a changed function worth a look (lizard's own defaults are
# far looser: CCN 15, length 1000).
MAX_CCN, MAX_NLOC, MAX_PARAMS = 10, 60, 5
# Commits touching more files than this are renames, formatting or bumps; their
# pairs would swamp the co-change signal.
BULK_COMMIT_FILES = 25
HISTORY_COMMITS = 300
MIN_PAIR_COMMITS, MIN_PAIR_SHARE = 3, 0.5
MAX_ITEMS = 15

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
VULTURE_LINE = re.compile(r"^(?P<path>.+?):(?P<line>\d+): (?P<msg>.+)$")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True,
        encoding="utf-8", errors="surrogateescape",
    ).stdout


def diff_path(header: str) -> str | None:
    """The path in a `+++ b/<path>` header line, or None for /dev/null.

    Git appends a tab to a name with spaces, and C-quotes a name holding a
    quote, backslash or control character even with core.quotepath off.
    """
    name = header[4:].rstrip("\t")
    if name.startswith('"') and name.endswith('"'):
        raw = name[1:-1].encode("utf-8", "surrogateescape")
        name = codecs.escape_decode(raw)[0].decode("utf-8", "surrogateescape")
    return name[2:] if name.startswith("b/") else None


def changed_lines(merge_base: str) -> dict[str, set[int]]:
    """Map each changed file (as named at the head) to its added line numbers."""
    out: dict[str, set[int]] = {}
    current = None
    # Fixed prefixes and quotepath off, whatever the user's diff config says.
    diff = git("-c", "core.quotepath=off", "diff", "-U0", "--no-color",
               "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/",
               "--diff-filter=AMR", merge_base, "--")
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = diff_path(line)
            if current is not None:
                out.setdefault(current, set())
            continue
        m = HUNK.match(line)
        if m and current is not None:
            start, count = int(m.group(1)), int(m.group(2) or "1")
            out[current].update(range(start, start + count))
    return out


def run_tool(argv: list[str], cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        argv, cwd=cwd, capture_output=True, encoding="utf-8",
        errors="replace", timeout=TOOL_TIMEOUT, stdin=subprocess.DEVNULL,
    )


def lizard_section(code: dict[str, set[int]]) -> list[str]:
    files = sorted(code)
    if not files:
        return []
    proc = run_tool(["lizard", "--csv", *files])
    if proc.returncode not in (0, 1):
        raise RuntimeError(f"exit {proc.returncode}: {proc.stderr.strip()[:200]}")
    items = []
    # Rows: NLOC,CCN,tokens,params,length,location,file,function,long_name,start,end
    for parts in csv.reader(proc.stdout.splitlines()):
        if len(parts) < 11 or not parts[0].isdigit():
            continue
        nloc, ccn, params = int(parts[0]), int(parts[1]), int(parts[3])
        path, name, start, end = parts[6], parts[7], int(parts[9]), int(parts[10])
        if not code.get(path, set()) & set(range(start, end + 1)):
            continue
        if ccn > MAX_CCN or nloc > MAX_NLOC or params > MAX_PARAMS:
            items.append(f"- `{path}:{start}-{end}` `{name}`: CCN {ccn}, "
                         f"NLOC {nloc}, {params} params")
    return items


def jscpd_section(merge_base: str, changed: dict[str, set[int]]) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="simplicity-jscpd-") as out_dir:
        proc = run_tool(["jscpd", "--baseline-from-ref", merge_base,
                         "--reporters", "json", "--output", out_dir, "."])
        report = Path(out_dir, "jscpd-report.json")
        if not report.exists():
            raise RuntimeError(f"exit {proc.returncode}: {proc.stderr.strip()[:200]}")
        data = json.loads(report.read_text(encoding="utf-8"))
    items = []
    for dup in data.get("duplicates", []):
        a, b = dup["firstFile"], dup["secondFile"]
        if not dup.get("isNew") or not (a["name"] in changed or b["name"] in changed):
            continue
        items.append(f"- `{a['name']}:{a['start']}-{a['end']}` ~ "
                     f"`{b['name']}:{b['start']}-{b['end']}` ({dup['lines']} lines)")
    return items


def vulture_section(code: dict[str, set[int]]) -> list[str]:
    # Tracked files only; one deleted in the working tree would fail the run.
    py = [f for f in git("ls-files", "-z", "--", "*.py").split("\0")
          if f and os.path.exists(f)]
    if not any(f.endswith(".py") for f in code) or not py:
        return []
    # Scan every tracked Python file so a name used elsewhere is not "unused",
    # then keep only hits on changed lines. Confidence 60 includes unused
    # functions and classes; 80 would keep little beyond imports.
    proc = run_tool(["vulture", "--min-confidence", "60", *py])
    if proc.returncode not in (0, 3):
        raise RuntimeError(f"exit {proc.returncode}: {proc.stderr.strip()[:200]}")
    items = []
    for line in proc.stdout.splitlines():
        m = VULTURE_LINE.match(line)
        if m and int(m["line"]) in code.get(m["path"], set()):
            items.append(f"- `{m['path']}:{m['line']}`: {m['msg']}")
    return items


def cochange_section(merge_base: str, changed: dict[str, set[int]]) -> list[str]:
    log = git("-c", "core.quotepath=off", "log", f"-{HISTORY_COMMITS}", "--no-merges", "--name-only",
              "--format=%x00", merge_base)
    commits = [set(filter(None, c.splitlines())) for c in log.split("\0")]
    commits = [c for c in commits if 0 < len(c) <= BULK_COMMIT_FILES]
    alive = set(filter(None, git("ls-files", "-z").split("\0")))
    items = []
    for path in sorted(changed):
        mine = [c for c in commits if path in c]
        pairs = Counter(other for c in mine for other in c if other != path)
        for other, n in pairs.most_common():
            if n < MIN_PAIR_COMMITS or n / len(mine) < MIN_PAIR_SHARE:
                break
            if other in changed or other not in alive:
                continue
            items.append(f"- `{path}` changed with `{other}` in {n} of its "
                         f"{len(mine)} recent commits; `{other}` is not in this change")
    return items


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(errors="replace")
    if len(argv) != 2 or argv[1].startswith("-"):
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    try:
        merge_base = git("merge-base", argv[1], "HEAD").strip()
        changed = changed_lines(merge_base)
    except subprocess.CalledProcessError as exc:
        print(f"error: git failed: {exc.stderr.strip()}", file=sys.stderr)
        return 2
    except FileNotFoundError:
        print("error: git is not on PATH", file=sys.stderr)
        return 2
    code = {p: ln for p, ln in changed.items() if Path(p).suffix in CODE_EXT}

    sections = [
        ("lizard", "Complex changed functions "
         f"(lizard: CCN > {MAX_CCN}, NLOC > {MAX_NLOC} or > {MAX_PARAMS} params)",
         lambda: lizard_section(code)),
        ("jscpd", "New duplication (jscpd: clones absent at the base that touch a changed file)",
         lambda: jscpd_section(merge_base, changed)),
        ("vulture", "Unused Python on changed lines (vulture)",
         lambda: vulture_section(code)),
        ("git", "Co-change: files that usually change with a changed file but are not "
         "in this change", lambda: cochange_section(merge_base, changed)),
    ]

    print("## Simplicity evidence (leads, not findings)\n")
    print(f"Base: `{argv[1]}` (merge base `{merge_base[:12]}`), "
          f"{len(changed)} changed files, {len(code)} of them code.\n")
    notes = []
    for tool, title, collect in sections:
        if shutil.which(tool) is None:
            notes.append(f"{tool}: not installed")
            continue
        try:
            items = collect()
        except subprocess.TimeoutExpired:
            notes.append(f"{tool}: timed out after {TOOL_TIMEOUT}s")
            continue
        except (RuntimeError, OSError, ValueError, KeyError,
                subprocess.CalledProcessError) as exc:
            notes.append(f"{tool}: failed ({exc})")
            continue
        print(f"### {title}\n")
        if not items:
            print("None.\n")
            continue
        print("\n".join(items[:MAX_ITEMS]))
        if len(items) > MAX_ITEMS:
            print(f"- … {len(items) - MAX_ITEMS} more")
        print()
    if notes:
        print("Skipped: " + "; ".join(notes) + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
