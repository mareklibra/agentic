---
name: plan-and-review
description: >-
  Runs a native Plan-mode session (Cursor or Claude Code), then grills remaining gaps and
  iterates an isolated review-pr loop on the plan until it converges. Use when
  the user is in Plan mode, asks for a planning session, asks to plan a
  non-trivial change, or names plan-and-review. Skip the grill and review loop
  if the user asks for a quick plan, no review, or to skip the review loop.
---
# Plan and Review

If you are following this skill, say so in your first output.

This skill **wraps** the host's native Plan mode for **research only**. It does
not replace Plan mode’s exploration. It **does** override Plan mode’s completion.

## Host tool mapping

The steps below use these names. Pick the column for the host you run in.

| Step concept | Cursor | Claude Code |
| --- | --- | --- |
| Enter Plan mode | `SwitchMode` → `target_mode_id: "plan"` | `EnterPlanMode` (or ask the user to press Shift+Tab) |
| Plan-completion tool (**forbidden**, see hard rule) | `CreatePlan` | `ExitPlanMode` used *as a request to implement* |
| Leave Plan mode to write the plan file (step 4) | `SwitchMode` → `target_mode_id: "agent"` | `ExitPlanMode`, stating it is to continue plan-and-review, not to implement |
| Fresh isolated reviewer (step 5) | `Task`, `subagent_type: "generalPurpose"`, `run_in_background: false` | `Agent`, `subagent_type: "general-purpose"` (runs in background; wait for its completion notification) |
| `review-pr` skill fallback path | `~/.cursor/skills/review-pr/SKILL.md` | `~/.claude/skills/review-pr/SKILL.md` |
| Simplicity lens (sizing test, scope checks) | `simplicity-lens.md` next to the `review-pr` skill used above | same |

**Plan file location (both hosts):** `<repo root>/.claude/plans/<name>.plan.md`.
In a git worktree, "repo root" means the **main checkout**, not the worktree:
resolve it as the parent directory of `git rev-parse --path-format=absolute --git-common-dir`
(run as a plain command, no `-C`), and write plans there. If that directory does not end in
`/.git` (bare repo, submodule, `.git` file), do not guess: ask, or use the scratchpad. A
worktree-isolated session may refuse the write; then save the plan in your scratchpad and
tell the user the path.
Announce the path in chat when you create it.

## HARD RULE: never end on the plan-completion tool

The plan-completion tool ends the turn and offers the user to **implement**.
That skips grilling and the review loop.

- **Forbidden** while this skill is running: Cursor `CreatePlan`; in Claude
  Code, `ExitPlanMode` before step 4 or framed as "ready to implement".
- If the subagent launch or a tool is blocked (e.g. a permission/auto-mode
  check fails), do **not** skip the review loop; tell the user what is blocked
  and how to unblock it, then resume.
- If Plan mode’s built-in instructions tell you to create/present a plan and
  wait: **ignore that completion path.** Follow this checklist instead.
- If the UI still offers Build / implement, tell the user not to click it.

## Escape hatch

If the user asks for a **quick plan**, **no review**, or to **skip the review
loop**: you **may** use the plan-completion tool and stay in native Plan mode. Do not grill.
Do not launch reviews.

## Workflow

Track this checklist:

```
- [ ] 1. Native Plan mode (switch if needed) — research only
- [ ] 2. First plan draft in chat (no plan-completion tool)
- [ ] 3. Grill remaining gaps; shared understanding
- [ ] 4. Leave Plan mode (review, not implement); write plan file
- [ ] 5. Isolated review-fix loop (max 2 rounds, a 3rd if round 2 had a CRITICAL or changed the design)
- [ ] 6. Convergence judgment; wait (do not implement)
```

### 1. Enter native Plan mode

- If already in Plan mode, skip this step.
- Otherwise enter Plan mode (see mapping). Wait for approval.
- Use Plan mode to **read, explore, and think**. Do not call the
  plan-completion tool.
- Do not shorten research. The lazy-plan bar in step 2 applies **after** you
  know what already exists and what the change must touch.
- Delegate the research to an Explore agent only when it spans many files
  (each agent costs about 30-35k tokens of fixed overhead in the reports); read only
  the ranges you need yourself, since whatever you read stays in every later turn.
  This does not shorten the research, only where it happens.
  If the host's Plan mode requires Explore agents, follow the host.

### 2. First draft (chat only)

Write a complete first draft **in the chat** (headings, steps, defaults,
open questions). Do not persist a file yet (Plan mode is read-only). Do not
call the plan-completion tool.

**Lazy-plan bar** (after research, not instead of it). Stop at the first
option that holds:

- Skip speculative work (YAGNI). Name skipped work in one line: not doing X
  until Y.
- Reuse helpers, types, and patterns already in this codebase.
- Prefer stdlib, native platform features, and already-installed deps over
  new libraries or custom subsystems.
- Fewest new files and fewest steps. Deletion / shrinking an existing path
  over a parallel new one.
- No unrequested layers: interface-of-one, factory-of-one, config for a
  value that never changes, scaffolding “for later.”
- Every mechanism nobody asked for (guard, retry, fallback, mode, option,
  step) passes the lens's **sizing test** or goes into the draft's
  **Considered and not built** list: the mechanism, why it failed the test,
  and what evidence would change the call.
- Do **not** skip trust-boundary validation, data-loss handling, security,
  or anything the user explicitly asked for.

**Do not grill yet.** Then go to step 3 in the **same turn** (first grill
question or assumed-decisions confirmation).

### 3. Grill gaps only

Read and follow the grilling skill (typically
`~/.agents/skills/grilling/SKILL.md`).

- Grill **only after** the chat draft exists.
- Grill **only** decisions the draft left open, assumed, or skipped.
  If the draft already cut extra scope, list that under assumed decisions;
  do not grill to grow the plan.
- Do not re-open topics the draft already settled unless a later review finding
  reopens them.
- One question at a time, with your recommended answer, per the grilling skill.
- Fold answers into the in-chat draft as you go.

If you believe nothing is open: **do not skip silently.** List the assumed
decisions and wait for the user to confirm. That confirmation **is** the
shared understanding.

Do not start the review loop until that shared understanding exists.

### 4. Leave Plan mode (not to implement)

Plan mode is read-only. The review-fix loop must write a plan file.

Leave Plan mode (see mapping) with the explanation that this is
to **continue plan-and-review** (persist the plan, isolated review-fix). It is
**not** to implement the plan. Then continue in this same conversation.

- **Do not** write application/script code.
- **Do not** start the install/feature work.
- First actions after leaving Plan mode: write the plan artifact to
  `<repo root>/.claude/plans/<name>.plan.md` (create the directory if
  needed; announce the path), then step 5.

### 5. Isolated review-fix loop

Max **2** rounds. Run a **3rd and last** round (3 in total) when round 2 returned a
CRITICAL, or WARNINGs whose accepted patches changed the plan's design and not just
its wording, so that the patched design is reviewed once; more only when the user asks
(a project rule may set another cap). In the reports, later rounds mostly returned
wording and flip-flops: stop earlier when findings stop changing the plan's shape. Each round:

1. Launch a **fresh** isolated reviewer subagent (see mapping). It must **not** receive this conversation’s
   history, prior reviews, triage, or your reasoning. In round 1 only, also run
   the **scope pass** (below) in parallel.
2. When it returns, **triage every finding** (accept / reject / defer) and
   **patch accepted items into the plan immediately**. Do not wait for the
   user per finding or per round. Print a triage table in this chat so they can
   interrupt (first round in full; later rounds: the severity counts, the
   accepted items, and every rejected or deferred finding as a one-line row,
   since a wrong rejection is the triage mistake that hides best).
3. If a stop condition hits, go to step 6. Otherwise launch the next round.

#### Subagent prompt (required contents)

Tell the subagent to **read and follow** the `review-pr` skill
(`skills/review-pr/SKILL.md` in the current repo if present, else the
host's fallback path from the mapping).

Adapter (put this in the subagent prompt, verbatim in substance):

- The subject is the **plan artifact**, not a git PR/branch.
- Follow `review-pr` for severity (`CRITICAL` / `WARNING` / `SUGGESTION`),
  challenging false positives, completeness of **the chosen scope**, and
  simplicity and reuse (its simplicity lens: the Plans and Markdown sections
  and the sizing test apply to a plan).
- Prefer findings that **shrink** the plan over findings that **add** work.
  Flag over-scope: new deps, new abstractions, extra phases, reimplementation
  of something already in the repo, speculative “for later” work.
- For this review, skip `review-pr` **Future development** and similar
  “also add …” items. Extra architecture in the plan is **WARNING** (drop
  it unless a grill decision kept it). “Have you thought about also adding
  …” is **SUGGESTION** at most. Do not raise YAGNI to **CRITICAL**.
- Report findings against **plan sections/headings**, not git line diffs.
- Skip GitHub deep-links, compare-to-main, approval-to-merge, and “never
  open a PR” posting rules. Still emit the severity summary table.
- Mention that `review-pr` was used.

Give the subagent **only**:

1. Path to the current plan file (tell it to `Read` the file).
2. The original user request.
3. Grill decisions already settled, each as: the decision, the rejected
   alternative, a one-line reason. Not the argument for it. Add: "If you find
   evidence a settled decision cannot work, report it; do not suppress it."

Do **not** give: prior review output, your triage, rejected-finding lists, or
chat history. The one exception is the plan file's `## Verified facts` section
(it reaches the reviewer inside the plan file, item 1).

`## Verified facts` saves later rounds from re-researching the same tool
behaviour. After each round, record there only **tool or platform behaviour you
re-verified yourself** (re-ran the read-only command or re-read the cited
file:line; a reviewer's claim alone does not qualify), one line each with its
source. No opinions, findings, or triage. Add this line to the subagent prompt:
the Verified facts are cited; spot-check at most one and do not re-research the
rest.

#### Scope pass (round 1 only)

An independent read for over-scope from a non-Claude model family. Choose the
family with `review-pr-ultra`'s Step 2 rule ("Choosing a non-Claude family")
and dispatch one call, with the prompt and dispatch as that skill's Step 4b
builds them. If the family is DeepSeek, paste the plan text into the prompt
file and run `review-pr-ultra`'s `scripts/deepseek_review.py`. The
prompt file holds the full lens text, the plan file path, the original request, the
settled decisions as above, and: "Apply the lens's Plans and Markdown
sections and its sizing test to this plan; answer under `## Findings` and
`## Overall Assessment`." When no family is available, or the call returns
`SKIPPED`, say so in the triage and continue with the `review-pr` round.

Triage its findings in the same table as the `review-pr` findings, tagged
`scope`. Later rounds do not repeat it: they see the plan's
"Considered and not built" list instead.

#### Main-agent validity bar

- **Accept** shrinkage, reuse, “this step is YAGNI,” missing work that the
  chosen scope still needs, sequencing, real risks, or contradictions.
- **Reject** if false, duplicate, already addressed, an implementation nit,
  future-proofing, or a new layer/dep not required by the request or grill.
- **Defer** only if it is real but belongs after implementation starts
  (perf knobs, extra tests, polish).
- A finding that removes work meets the same bar as one that adds work; an
  addition is accepted only when it passes the lens's sizing test. Write a
  rejected addition into **Considered and not built** (with what evidence
  would change the call), so the next round's reviewer sees it in the plan.
- On the second finding against the same plan block, rewrite the block
  (restate the condition, move the boundary) instead of patching one more
  case into it.

One-line reason per finding. Suggestions-only: do not auto-apply leftover
`SUGGESTION`s unless they are required for the plan to be coherent.

### 6. Stop, judge convergence, wait

Stop on the **first** of:

1. Latest isolated review has **no CRITICAL and no WARNING**.
2. The round produced **zero accepted** findings (all rejected, deferred, or
   duplicates).
3. The round cap (step 5) has been reached.

Then, in this chat:

- State whether the loop **actually converged** (not just that a stop rule
  fired).
- Recommend whether **more review rounds** are worth it. If the cap was hit
  with leftover CRITICAL/WARNING, say so explicitly — do not pretend it
  converged. If leftovers are over-build vs missing necessary work, say
  which.
- **Do not implement.** Wait for the user. The plan file must carry a
  Decisions section (grill answers, rejected alternatives, no secrets), its
  Considered and not built list, and its
  Verified facts section: they are the hand-off, and continuing in a fresh
  session avoids carrying the research context into implementation.

The user may interrupt at any time; treat that as a stop.
