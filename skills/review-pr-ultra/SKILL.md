---
name: review-pr-ultra
description: Deep, cross-model-verified review of a PR/branch, source file, or plan/doc. Combines review-pr's checklist (unmodified) with review-council's multi-model verification when available, degrading honestly to a solo-model review when it isn't.
---

# Review PR Ultra

## What this does

Runs two independent full review passes against the same target and merges
them into one report:

- **Pass A** — the `review-pr` skill, completely unmodified. This guarantees
  review-pr-ultra finds everything `/review-pr` finds today — a strict
  superset, never a replacement.
- **Pass B** — the `review-council:run` plugin skill, when it's installed and
  a real second model family is available. Adds independent, cross-model
  corroboration on top of Pass A.
- **Pass S** — the simplicity lens (`skills/review-pr/simplicity-lens.md`) sent
  to one non-Claude model family on its own (Step 4b). Pass A already applies
  the lens; Pass S adds an independent read for over-engineering, which a
  Claude reviewer shares blind spots with when Claude wrote the code.

If review-council isn't available, or doesn't have enough reviewer families,
this degrades to a solo Pass-A run — honestly labeled as such, never silently
presented as verified.

Always state that this skill was used, and which of `review-pr` (Pass A),
`review-council:run` (Pass B) and the simplicity pass (Pass S) ran, in the
final report.

**Delta mode.** On a first run Pass A is `review-pr` unmodified, as above. When asked to
re-run after fixes, the caller names the previous run's revision (commit SHA) and passes its
findings, and Pass A is `review-pr` in its delta mode (see that skill). That is a narrower
review than the first run, so the superset claim above applies to the first run only.
Run Pass B again when the user asks, when the diff since the previous revision exceeds about
30 changed lines (added plus deleted), or when it touches authentication, security or a
process or network boundary; otherwise label the whole result "single-pass delta" (the same
label `review-pr` uses, meaning one model, no council) in the report header, never as a
verified review. Run Pass S again only when Pass B runs again.

**Reusing a Pass A.** When the caller names a `review-pr` run of this exact revision, on the
same or a stronger model, that found nothing to fix, do not repeat it: take it as Pass A,
say so in the report, and run only Pass B.

## Step 1 — Target detection

Do not build a unified detection step. Forward the user's raw argument or
request unchanged to each pass; each skill uses its own existing detection.
review-council's auto-detect chain (open PR → staged → unstaged) doesn't
cover a fully committed local branch with no PR yet open — review-pr's own
headline case — so a shared detection step would regress exactly that case.
Pass A keeps review-pr's natural-language interpretation (including diffing
a committed branch against upstream main when there's no open PR); Pass B
keeps review-council's own auto-detect, unchanged.

**Known limitation.** For a fully committed local branch with no open PR and
a clean working tree, review-council's auto-detect cannot resolve a target
either, and has no "diff against upstream main" mode. Before invoking Pass B,
run this cheap precheck to catch that specific scenario:

```bash
gh pr view                                          # no open PR?
git diff --cached --quiet && git diff --quiet       # no staged/unstaged changes to tracked files?
```

(Use the tracked-file diff check, not a generic "clean `git status`" —
untracked files are irrelevant to review-council's own detection and a
`git status`-based check would miss cases it shouldn't.)

If both are true: skip Pass B for this run — don't let review-council prompt
the user mid-run — and go straight to Step 7 (degraded-mode report). Pass A's
coverage is unaffected; only cross-model verification is skipped for this run.

## Step 2 — Availability check (gate for Pass B)

Check whether `review-council:run` appears in the current skill listing. If
it does, invoke `review-council:setup` and read **only its per-provider
detection lines** (Codex / Google / Perplexity availability) — not its own
headline "council mode ready" verdict, which is satisfiable by Perplexity
alone and would disagree with the gate below. Decline or skip any unrelated
interactive prompts `review-council:setup` raises (yq install consent,
config-file scaffold offer) — those belong to a one-time setup flow, not
something to surface on every `/review-pr-ultra` run.

**Gate for running Pass B:** Claude plus at least one **repo-capable** second
family — Codex or Google (agy/gemini). Perplexity alone does not satisfy the
gate: it's diff-only/tool-less, and can't serve as a Step 6 double-check
verifier either (same rule review-council itself applies — never route
code-tracing findings to Perplexity).

If the plugin isn't installed, or the gate isn't met: skip Pass B entirely
and go to Step 7 (degraded-mode report) once Pass A completes. Every route
to Step 7 runs Step 4b (Pass S) and then Step 5's Pass S rules first.

**Choosing a non-Claude family** (used by Step 4b and Step 6). Codex first,
then Google (`agy`, with `gemini` as its fallback binary), then DeepSeek
(last bullet).
- When Pass B ran, use the repo-capable families in the roster the council
  announced (not merely the installed ones); it already reflects the repo's
  `.review-council/config*.yml` and its health probe.
- When Pass B did not run, but the plugin is installed: drop a family that
  the plugin's `scripts/rc-config.sh` (run in the repo root) prints as
  `reviewer.codex.enabled=false` or `reviewer.google.enabled=false`, then
  probe the rest in order with `rc-invoke-provider.sh --probe <codex-path> ""`
  and `rc-invoke-provider.sh --probe <agy-path> <gemini-path-or-"">`.
  `HEALTHY` and `INCONCLUSIVE` are usable (a cold `agy` is usually
  INCONCLUSIVE); `UNHEALTHY` drops the family.
- Without the plugin on this host (for example in Cursor without Claude
  Code installed) there is no dispatch script for Codex or Google.
- **DeepSeek, last**, for Step 4b and the plan scope pass only (never Step 6
  or Pass B: it is tool-less and cannot trace code). Reached when Pass B did
  not run and neither Codex nor Google is usable, including the two cases
  above where the plugin is missing or every family was dropped. It needs no
  plugin. Use it only when `AGENTIC_DEEPSEEK_MODEL` is set and
  `python3 <review-pr-ultra dir>/scripts/deepseek_review.py --probe` prints
  `HEALTHY`; `UNHEALTHY` or `SKIPPED` drops it. If nothing is left, there is
  no family.

Name the chosen family before any content is sent to it, and leave secrets
out of what is sent: no `.env`, key or credential files, even when they are
in the diff. A failed call is reported as failed; never move the same
content to another family on your own.

## Step 3 — Pass A: `review-pr`, unmodified

Invoke the `review-pr` skill against the target exactly as it runs
standalone. It produces its full finding set (every existing focus area),
each with file, line, severity, title, and paste-ready comment.

**Simplicity evidence.** For a branch or PR target whose head is checked out
in the working tree (not a PR reviewed by number without checkout), run once,
from the repo root, `python3 <this skill's dir>/scripts/simplicity_evidence.py
<base>`, where `<base>` is the upstream main branch Pass A diffs against. It
prints a Markdown block of leads from `lizard`, `jscpd`, `vulture` and git
co-change history, naming tools that are missing. Hand the block to Pass A as
context and keep it for Pass S. Skip it for file and plan targets.

For file/plan targets (not PR/branch), apply review-pr's checklist directly
to the file/plan content — skip the diff-against-upstream-main and
approval-recommendation parts of its instructions, since those only make
sense for a PR/branch target.

## Step 4 — Pass B: `review-council:run` (conditional)

Only if Step 2's gate passed. Invoke it against the same target,
**sequentially after Pass A, in the main conversation** — not backgrounded —
because review-council has its own interactive gates (e.g. a missing
configured static-analysis tool) that need a live user to answer.

review-council's own instructions are written to resist early termination
(reaching its Step 6.6 is framed as a stage that must always be offered, not
one that may be silently dropped). Override that explicitly: as part of
invoking `review-council:run`, tell it outright that this run ends at
*review-council's own* Step 6 (Report), and *review-council's own* Step
6.6 (digest posting) and Step 7 (learnings capture) must not be reached —
regardless of that plugin's own config. (Those step numbers belong to
review-council's internal numbering, distinct from this skill's own steps.)

Also ask it, in the same invocation text, to run its Step 0.2.1 health probe for this
run (`settings.health_probe=true`, i.e. `RC_HEALTH_PROBE=true`). Step 2 only proves a
family is installed; the probe drops a Codex or Google slot whose auth or quota is dead
before Round 1 wastes a reviewer on it. It is fail-open, so a slow or throttled provider
stays in. The Skill tool cannot set env vars, so this travels as text; if the council
announces its roster without having probed, the per-machine fallback is
`settings: { health_probe: true }` in `.review-council/config.local.yml`.

Capture its judge ledger and report (findings, severity, badges).

**Skip Pass B** (go to Step 4b, then Step 7) on any of three conditions:
1. Step 2's gate wasn't met, or the plugin isn't installed.
2. Step 1's precheck found no open PR and a clean tracked-file diff (the
   committed-branch known-limitation case).
3. Pass B was invoked but review-council's own run aborted mid-execution
   (e.g. every available provider failed at runtime). In this case, Pass A's
   already-complete results are still reported via Step 7 — never discarded.

## Step 4b — Pass S: simplicity lens on a non-Claude family

Runs whether or not Pass B ran. **Skip** it, and say why in the report header,
when:
- no family is available (Step 2, "Choosing a non-Claude family"), or
- the target is a code diff under about 30 changed lines (added plus deleted,
  Markdown excluded). Pass A already applied the lens to it.

Plan, doc and Markdown-only targets always run.

Write one prompt file: the full text of `skills/review-pr/simplicity-lens.md`;
the change's stated intent, since the sizing test never trims what was asked
for (the PR title and body, or `git log --format='%s%n%n%b' <base>..HEAD` for
a branch, or the plan's goal section); the target exactly as Pass A resolved
it (`git diff <base>...HEAD` plus any uncommitted diff for a branch,
`gh pr diff <n>` for a PR, the path for a file or plan, which the model reads
itself, except for DeepSeek, which cannot open a path: paste the file or plan
text into the prompt file); the simplicity-evidence block when
Step 3 produced one; and the instruction to answer under the lens's
`## Findings` / `## Overall Assessment` headings.

**If DeepSeek is the chosen family**, dispatch with
`python3 <this skill's dir>/scripts/deepseek_review.py <prompt-file>` and skip
the script below. Its output (`TOOL: DeepSeek` and the reply, or `SKIPPED:
<reason>`) is what this step consumes. Its cap is `DEEPSEEK_TIMEOUT` seconds
(default 300), so set the Bash tool timeout to that plus 30 s (330000 ms by
default); the Step 6 escalation rule does not apply.

**Otherwise**, dispatch it as one call:

```
rc-invoke-provider.sh <primary-bin> <fallback-bin> <prompt-file>
```

with the same script location, timeout sizing and escalation rule as Step 6
("Dispatch mechanism", "Harness timeout sizing"). A `SKIPPED` result means
Pass S did not run; name its reason in the header.

For each Pass S finding with a `Checkable:` line, check that fact yourself
with grep or a file read (no model call) before Step 5: true marks the finding
for `[checked]`, false moves it to "Refuted During Cross-Check" with the
contrary evidence.

## Step 5 — Merge

Union Pass A's and Pass B's findings by semantic fingerprint (file +
symbol/area + concern) — this is your own judgment call, the same kind of
semantic matching review-council's judge already does, not a script.

Severity scale mapping: review-pr CRITICAL = review-council critical;
review-pr WARNING = review-council important; review-pr SUGGESTION =
review-council suggestion.

Pass A's findings have no structured `symbol`/`concern` fields (review-pr
only emits a title + paste-ready comment) — infer them from that text. This
is a looser match than review-council's own same-schema dedup: when a match
is ambiguous, treat the two findings as separate rather than silently
merging unrelated ones.

- **Same finding in both** → keep once, severity = the more severe of the
  two ratings. Badge: keep review-council's native badge if it's already
  `[verified]` or `[cross-reviewed]` (already the strongest signal);
  otherwise (native badge was `[1 reviewer · unverified]`, `[unverified]`,
  or `[tool-only:<rule>]`) upgrade to `[cross-checked]` — two independent
  pipelines reaching the same finding is itself cross-pipeline
  corroboration, even if council's own internal reviewers didn't agree among
  themselves. (Edge case, not worth engineering around unless observed in
  practice: if Pass B silently degrades to a single reviewer mid-run — not a
  full abort — this upgrade slightly overstates independence.)
- **Council-only** → include, rendered in review-pr's output format (Step 8).
- **Review-pr-only** → pass to Step 6.

Pass S findings join the same union, as source `simplicity`, whether or not
Pass B ran (without Pass B, this is the only part of this step that runs):
- **Also found by Pass A or Pass B** → keep once (more severe rating). Keep
  an existing `[verified]` or `[cross-reviewed]` badge; otherwise
  `[cross-checked]`. Such a review-pr finding no longer goes to Step 6.
- **Pass S only** → `[checked]` when its `Checkable:` fact held in Step 4b,
  otherwise `[unverified]`. They do not go to Step 6.

## Step 6 — Independent double-check (CRITICAL/WARNING review-pr-only findings only)

SUGGESTION-tier review-pr-only findings skip this step entirely — tag them
`[unverified]` directly in the final report.

**Choosing the verifier.** Step 2, "Choosing a non-Claude family" (Step 6
only runs after Pass B, so this is always its announced roster).

**Batch, don't call once per finding.** Batch every review-pr-only
CRITICAL/WARNING finding routed to that family into a **single** dispatch —
this avoids paying a slow cold start (e.g. `agy`'s multi-minute first call)
per finding, matching review-council's own batching pattern. Give each
finding a short `<finding-id>` in the dispatch and ask the verifier to echo
it back on each verdict line, in the exact shape:

```
<finding-id> | VERDICT — evidence
```

Because this is parsed by `rc-invoke-provider.sh`'s own output classifier
(below), `<finding-id>` must use only its required charset — alphanumerics
plus `._:-`, no spaces — and the verdict word must be exactly one of
`upheld` / `refuted` / `inconclusive`. A differently-shaped id or line risks
the script misclassifying a valid batch response as empty/failed output.

**Dispatch mechanism.** Reuse review-council's own `rc-invoke-provider.sh`
rather than re-deriving its safety behavior by hand — it already closes the
child's stdin and applies a hard TERM-then-KILL timeout, which a bare CLI
call does not (review-council's own history records a production bug where a
healthy Codex reviewer hung for the full timeout from exactly this gap):

```
rc-invoke-provider.sh <primary-bin> <fallback-bin> <prompt-file>
```

Locate the script under the installed review-council plugin's own directory
(resolve its install path the same way `review-council:setup`/`:run` would,
then join `scripts/rc-invoke-provider.sh`) — don't assume `CLAUDE_PLUGIN_ROOT`
is set outside review-council's own orchestration context. This is a soft
dependency on an unversioned internal file of a third-party plugin that
could change between review-council releases — accepted as a tradeoff since
it's strictly safer and less code than reimplementing stdin-closing +
hard-timeout behavior from scratch.

If the second family is Codex and it's MCP-only (no CLI binary present),
call `mcp__codex__codex` directly instead — this path has no script to
reuse, so it keeps its own stdin/timeout handling as a Task-tool dispatch.

**Harness timeout sizing.** Invoking the script is still a Bash-tool call,
and the harness's own Bash tool has a default 120000 ms timeout and a
600000 ms ceiling — shorter than the script's own default 600s internal cap,
let alone `agy`'s documented multi-minute cold start. Use the identical
sizing/escalation rule review-council's own "Reviewer: Codex"/"Reviewer:
Google" sections use for this same script call:

- Cap the foreground attempt at `FG_CAP = min(<reviewer_timeout_seconds>, 570)`
  seconds (default `reviewer_timeout_seconds` is 600, so `FG_CAP` defaults to
  570).
- Set `RC_REVIEWER_TIMEOUT=<FG_CAP>` as the env var for the script
  invocation.
- Set the Bash **tool's own** `timeout` parameter to `(FG_CAP × 1000) + 30000`
  ms.
- Run it in the foreground — don't proactively background it.
- Escalate only if the Bash tool's timeout actually kills the call: re-run
  the exact same command once with `run_in_background: true` and the full
  `RC_REVIEWER_TIMEOUT=<reviewer_timeout_seconds>` (uncapped).
- A result returned by the foreground attempt (including a `SKIPPED`) is
  final — don't re-run just because the configured cap exceeds 570s.

**Verdict handling.** Give the verifier only each finding's claim and the
relevant file/lines — never review-pr's reasoning. Ask for UPHELD / REFUTED
(must cite counter-evidence) / INCONCLUSIVE.

- A `SKIPPED` result (soft or hard) is treated the same as INCONCLUSIVE —
  tag `[unverified]`, never REFUTED — absence of a verdict is never positive
  counter-evidence.
- **Drop only on REFUTED.** A REFUTED finding is removed from the main
  severity sections but never vanishes silently: record it in a
  "Refuted During Cross-Check" subsection in the final report (Step 8),
  naming the finding and the verifier's cited counter-evidence. "Drop"
  always means "moved and explained," never "disappeared."
- **UPHELD** tags the finding `[cross-checked]` — deliberately distinct from
  review-council's own `[cross-reviewed]` badge, since this is one ad hoc
  verifier call, not review-council's full lens/refutation/judge pipeline.
- **INCONCLUSIVE**, and every skipped SUGGESTION-tier finding, is tagged
  `[unverified]` — not `[1 reviewer · unverified]`. Per review-council's own
  Step 5.3 semantics, `[1 reviewer · unverified]` means "no other family
  exists to check against"; Step 6 is only ever reached after the
  ≥2-repo-capable-family gate has already passed, so that badge would
  overstate the limitation here.

## Step 7 — Degraded-mode report

If Pass B never ran, or started but didn't finish, tag every finding that has
no badge from Step 5's Pass S rule `[1 reviewer · unverified — <reason>]`,
where `<reason>` reflects the actual cause:

- `no independent model available` — plugin absent or gate not satisfied.
- `Pass B skipped: no resolvable target for committed-branch review` — the
  Step 1 known-limitation scenario (a model was available, but
  review-council couldn't resolve a target).
- `Pass B invocation failed: <review-council's own abort reason>` — the gate
  passed and a target resolved, but review-council's own run aborted
  mid-execution, including the case where its health probe dropped every
  repo-capable family.

In all three cases, report Pass A's already-complete results via this path —
never discard them because Pass B didn't finish. State the specific
limitation in the report header up front — never a generic reason that
doesn't match what actually happened.

## Step 8 — Final report

Reuse review-pr's existing Output Style near-verbatim:

- Severity summary table (CRITICAL / WARNING / SUGGESTION counts).
- Per finding: exact file + line, a short paste-ready review comment, and a
  GitHub `/pull/<n>/changes#diff-<sha256>R<line>` deep-link for PR targets
  (file:line reference for file/plan targets).
- "What's done well" (brief).
- Approval recommendation (Request Changes / Approve with comments /
  Approve) — only for PR/branch targets, matching review-pr's own scope for
  this section.
- Each finding shows its corroboration badge where one applies.

**Council-only findings don't arrive in this shape natively** —
review-council emits `location`/`issue`/`recommendation`, not a paste-ready
comment or deep-link. Synthesize both for every council-only finding using
review-pr's own conventions, so the merged report is uniformly formatted,
never two-tier.

**Badge legend** — print one, covering every badge that actually appears in
this report: `[verified]`, `[cross-reviewed]`, `[cross-checked]`,
`[checked]`, `[1 reviewer · unverified]`, `[unverified]`,
`[tool-only:<rule>]`. No badge may appear unexplained. Two are new, not
review-council's native badges: `[cross-checked]` (one ad hoc cross-model
verifier call via Step 6, or Pass S agreeing with Pass A or B) and
`[checked]` (a Pass S finding whose stated fact was confirmed by grep or a
file read).

**Refuted During Cross-Check** — if Step 6 refuted any review-pr-only
finding, or Step 4b found a Pass S `Checkable:` fact false, include this
subsection listing the finding and the counter-evidence, rather than omitting
refuted findings without a trace.

## Step 9 — Hard rules (carried over verbatim from review-pr)

- Never auto-open a PR or post comments — the user does that manually.
- Jira access is read-only via `acli`. If a write would be needed, say so
  and let the user do it manually.
- Always state that this skill was used, and which passes actually ran.
