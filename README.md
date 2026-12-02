# Agentic

My personal set of skills.

## Install

```bash
./scripts/install-skills.sh                  # skills and global rules only
./scripts/install-skills.sh --with-plugins   # also the Review Council plugin (needs `claude`)
```

Symlinks each skill into `~/.cursor/skills` and `~/.claude/skills`, and the global agent rules [`rules/AGENTS.md`](rules/AGENTS.md) to `~/.config/agents/AGENTS.md`. Idempotent; reports skill name collisions without overwriting, and moves an existing `~/.config/agents/AGENTS.md` to `AGENTS.md.bak.<timestamp>` before linking.

## Global agent rules

[`rules/AGENTS.md`](rules/AGENTS.md) holds the project-independent rules: working style, git and worktrees, commit messages, plan files, review tiers, testing, data safety. A project's own `AGENTS.md` adds its gate command, Tier 2 areas and data hazards.

Wire it into each tool once:

- Claude Code: add `@~/.config/agents/AGENTS.md` to `~/.claude/CLAUDE.md`.
- Cursor: an `alwaysApply: true` rule in `~/.cursor/rules/` that says to read `~/.config/agents/AGENTS.md` (Cursor rules cannot import files).

## External
- Grilling: https://github.com/mattpocock/skills
- local review: https://github.com/deployhq/review-council — see [Review Council setup](#review-council-setup) below
- simplicity lens ideas: https://github.com/EveryInc/compound-engineering-plugin (MIT; not installed, see [Simplicity lens](#simplicity-lens))

## Review Council setup

[Review Council](https://github.com/deployhq/review-council) is a Claude Code plugin (not vendored in this repo) that runs multi-agent code review via `/review-council:run`.

### 1. Install the plugin

`./scripts/install-skills.sh --with-plugins` does this and skips it when `claude plugin list` already shows the plugin. By hand, in Claude Code:

```bash
/plugin marketplace add deployhq/review-council
/plugin install review-council
```

### 2. Install extra reviewer CLIs (optional but recommended)

Claude + a dedicated Security reviewer always run natively. For council mode (cross-model verification) at least one more reviewer family is needed:

```bash
# Codex (OpenAI) reviewer
npm install -g @openai/codex && codex login

# Google reviewer (Antigravity CLI, preferred over gemini)
curl -fsSL https://antigravity.google/cli/install.sh | bash
```

Optional: a `PERPLEXITY_API_KEY` env var enables the Perplexity (dependency/CVE) reviewer.

### 3. Install supporting tools

```bash
# yq (mikefarah v4) — enables .review-council/config.yml; without it, defaults + RC_* env vars still work
brew install yq   # or see https://github.com/mikefarah/yq#install

# gh CLI — needed for reviewing PRs by number
# https://cli.github.com/
```

### 3b. Install static-analysis tools (optional)

Review Council's static scan (Step 2.5) uses up to 8 scanners and asks on every run if any are missing. All are optional, and a missing one is just skipped. `setup` only detects them and never installs them. Needs `gh` (authenticated) for the release downloads.

**Fedora** (verified on Fedora 44; `sudo` is needed only for `dnf`):

```bash
mkdir -p ~/.local/bin   # make sure ~/.local/bin is on PATH

# packaged in Fedora: shellcheck, gitleaks, ruff (+ pipx for semgrep)
sudo dnf install -y ShellCheck gitleaks ruff pipx
pipx install semgrep

# trufflehog (official installer)
curl -sSfL https://raw.githubusercontent.com/trufflesecurity/trufflehog/main/scripts/install.sh | sh -s -- -b ~/.local/bin

# single-binary releases via gh: osv-scanner, hadolint, actionlint
gh release download -R google/osv-scanner -p 'osv-scanner_linux_amd64' -O ~/.local/bin/osv-scanner --clobber
gh release download -R hadolint/hadolint  -p 'hadolint-linux-x86_64'   -O ~/.local/bin/hadolint   --clobber
gh release download -R rhysd/actionlint   -p '*_linux_amd64.tar.gz'    -O - | tar -xz -C ~/.local/bin actionlint
chmod +x ~/.local/bin/{osv-scanner,hadolint,actionlint}
```

**macOS:**

```bash
brew install gitleaks trufflehog osv-scanner semgrep ruff shellcheck actionlint hadolint
```

**Verify** (every tool should print a version):

```bash
for t in gitleaks trufflehog osv-scanner semgrep ruff shellcheck actionlint hadolint; do
  printf '%-12s' "$t"; command -v "$t" >/dev/null && "$t" --version 2>&1 | head -1 || echo MISSING
done
```

Notes:
- No restart is needed; Review Council re-probes with `command -v` on each run.
- `trufflehog` verifies found credentials with live outbound network calls. To opt out, drop it from `static_analysis.tools` in `.review-council/config.yml` (or set `RC_STATIC_TOOLS`).
- `semgrep` fetches the `p/default` ruleset from the network on first use.
- Alternative with no local install: Docker can run gitleaks, trufflehog, semgrep and osv-scanner from their images (Review Council offers this when the daemon is up). The lint tools have no Docker path.

### 4. Configure

No custom config is in use — Review Council runs entirely on its built-in defaults (all reviewers enabled, auto-detected by what's installed). Run `/review-council:setup` to verify which providers are detected. If you want to pin reviewers/lenses later, add a `.review-council/config.yml` to the target repo (team-shared) and/or a gitignored `.review-council/config.local.yml` (per-machine overrides) — full schema in the plugin's `rules/config.md`.

### Used by `/review-pr-ultra` and `/plan-and-review`

`review-pr-ultra` uses Review Council for cross-model verification (Pass B) when it's installed and a second reviewer family is available, and degrades to a solo `review-pr` pass (clearly labeled as such) when it isn't. Its simplicity pass (Pass S) and `plan-and-review`'s scope pass send the [simplicity lens](#simplicity-lens) to one non-Claude family through Review Council's `rc-invoke-provider.sh`, so they need the plugin and Codex or `agy`, or [DeepSeek](#deepseek-optional), which needs no plugin. See [Non-Claude reviewers per machine](#non-claude-reviewers-per-machine).

## Simplicity lens

[`skills/review-pr/simplicity-lens.md`](skills/review-pr/simplicity-lens.md) is one rubric against over-engineering: a sizing test for mechanisms nobody asked for, code, test, Markdown and plan checks, and what is not a finding. Its ideas come from the compound-engineering plugin's reviewers (credited in the file); the plugin itself is not installed, because it would add about 38 overlapping skills.

Where it runs:

- `review-pr` applies it in every review.
- `review-pr-ultra` also sends it, with local-tool evidence, to a non-Claude family as Pass S (skipped for code diffs under about 30 changed lines, Markdown not counted, and when no such family is available).
- `plan-and-review` uses its sizing test for the plan draft and triage, keeps a "Considered and not built" list in the plan file, and in round 1 sends its plan checks to a non-Claude family.

### Local evidence tools (optional)

[`skills/review-pr-ultra/scripts/simplicity_evidence.py`](skills/review-pr-ultra/scripts/simplicity_evidence.py) runs these on the changed lines and prints leads for both passes; a missing tool is named and skipped. None of them runs code from the reviewed repository.

| Tool | Reports |
| --- | --- |
| `lizard` | changed functions over CCN 10, 60 lines or 5 parameters (TS/JS, Python, Java, C/C++, Rust, Go, …) |
| `jscpd` (v5) | duplication the change introduced, compared with the base branch |
| `vulture` | unused Python on changed lines |
| `git` | files that usually change with a changed file but are missing from the change |

**Fedora and macOS** (needs `pipx` and Node.js; `npm` installs into the active Node version):

```bash
pipx install lizard
pipx install vulture
npm install -g jscpd
```

**Verify:**

```bash
for t in lizard vulture jscpd; do
  printf '%-8s' "$t"; command -v "$t" >/dev/null && "$t" --version 2>&1 | head -1 || echo MISSING
done
```

## Non-Claude reviewers per machine

Pass S, Step 6 and the plan scope pass use one family, Codex first, then Google (`agy`), then [DeepSeek](#deepseek-optional) if you set it up (Pass S and the scope pass only); Pass B uses every family it finds. Codex and Google are native Review Council families, so there is nothing to configure beyond signing in. A repo can turn a family off in `.review-council/config.yml` (`reviewers.codex.enabled: false`).

**A machine with no extra payments:**

- Codex on the ChatGPT Free plan, which includes limited local Codex use (`/status` in `codex` shows what is left):
  ```bash
  npm install -g @openai/codex && codex login
  ```
- Antigravity's free Individual tier with a personal Google account (weekly agent quota; Workspace accounts do not get it):
  ```bash
  curl -fsSL https://antigravity.google/cli/install.sh | bash   # then run agy once and sign in
  ```
- Free quotas run out. Review Council's health probe then drops that family, and Pass S says it was skipped.

**A machine with a paid Codex plan:** the same `codex login`; Codex is the first choice.

### DeepSeek (optional)

A last-resort family for Pass S and the plan scope pass, used only when Codex and Google are not usable. It is not a Review Council provider: `skills/review-pr-ultra/scripts/deepseek_review.py` calls it through the `claude` CLI, so the plugin is not needed. It is never used for Step 6 or Pass B, because the call is tool-less: the model sees only the prompt (a plan or file is pasted into it).

Set it up where `claude` already reaches a DeepSeek model, for example through a gateway:

```bash
# model id exactly as your gateway serves it; the env block of ~/.claude/settings.json works in every Claude Code session
export AGENTIC_DEEPSEEK_MODEL=<model-id>
python3 skills/review-pr-ultra/scripts/deepseek_review.py --probe   # HEALTHY
```

- Unset (or empty) means no DeepSeek, silently: the report header says no family was available.
- It needs the `claude` CLI and `ANTHROPIC_API_KEY` authentication (`--bare` ignores a browser login). Without the key the probe says `UNHEALTHY` and DeepSeek is skipped. Cursor-only installs have no `claude`, so nothing happens there.
- Privacy: the prompt, which holds the diff or plan, goes to whatever host `claude` is configured for, which may be a third-party model provider behind a gateway and not Anthropic. Check that provider's data terms first, and do not use DeepSeek on confidential repositories unless they allow it. `--bare` keeps your `CLAUDE.md`, hooks and plugins out of the call. Keep secrets out of what you review.
- `DEEPSEEK_TIMEOUT` (seconds, default 300) caps one call; a failed probe prints the last line `claude` wrote to stderr as the reason.
- Tests: `python3 -m unittest skills/review-pr-ultra/scripts/test_deepseek_review.py`.

