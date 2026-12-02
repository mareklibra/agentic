#!/usr/bin/env python3
"""Send one prompt file to a DeepSeek model through the `claude` CLI.

Usage:
  deepseek_review.py --probe          print HEALTHY, UNHEALTHY: <reason> or SKIPPED: <reason>
  deepseek_review.py <prompt-file>    print "TOOL: DeepSeek" and the reply, or SKIPPED: <reason>

The model is named by AGENTIC_DEEPSEEK_MODEL. When it is unset or empty, or
no `claude` binary is on PATH, the output is "SKIPPED: not configured" and the
exit code is 0, so a machine without DeepSeek skips it silently.

The call is tool-less (`--tools ""`) and `--bare`, so the model sees only the
prompt file: no repository access, no CLAUDE.md, hooks or plugins from this
host. `--bare` authenticates with ANTHROPIC_API_KEY only; without that key the
probe says UNHEALTHY. Stdin comes from the prompt file and the call has a hard
timeout (DEEPSEEK_TIMEOUT seconds, default 300; the probe uses at most 30).
The gateway's model-id warning is on stderr and is not printed.

Exit code: 0 for every verdict, 2 for a usage error.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    TIMEOUT = int(os.environ.get("DEEPSEEK_TIMEOUT", "300"))
except ValueError:
    TIMEOUT = 0
if TIMEOUT <= 0:
    TIMEOUT = 300
PROBE_TIMEOUT = min(30, TIMEOUT)
PROBE_PROMPT = "Reply with the single word: ok"


def ask(claude: str, model: str, prompt: str, timeout: int) -> tuple[str | None, str]:
    """Return (reply, "") on success, or (None, reason) on any failure."""
    argv = [claude, "-p", "--bare", "--model", model, "--tools", "", "--no-session-persistence"]
    try:
        done = subprocess.run(
            argv,
            input=prompt,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return None, f"timed out after {timeout}s"
    except OSError as exc:
        return None, f"cannot run claude: {exc.strerror or exc}"
    if done.returncode != 0:
        lines = [ln.strip() for ln in done.stderr.splitlines() if ln.strip()]
        detail = f": {lines[-1][:120]}" if lines else ""
        return None, f"claude exited {done.returncode}{detail}"
    reply = done.stdout.strip()
    if not reply:
        return None, "empty reply"
    return reply, ""


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] in ("-h", "--help"):
        print(__doc__, file=sys.stderr)
        return 2
    probe = argv[1] == "--probe"
    prompt = PROBE_PROMPT
    if not probe:
        try:
            prompt = Path(argv[1]).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"usage: cannot read prompt file: {exc.strerror or exc}", file=sys.stderr)
            return 2

    model = os.environ.get("AGENTIC_DEEPSEEK_MODEL", "").strip()
    claude = shutil.which("claude")
    if not model or not claude:
        print("SKIPPED: not configured")
        return 0

    reply, reason = ask(claude, model, prompt, PROBE_TIMEOUT if probe else TIMEOUT)
    if probe:
        print("HEALTHY" if reply else f"UNHEALTHY: {reason}")
    elif reply:
        print("TOOL: DeepSeek")
        print(reply)
    else:
        print(f"SKIPPED: {reason}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
