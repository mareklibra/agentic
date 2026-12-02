# Simplicity lens

The rubric `review-pr` applies for minimal change and reuse. `review-pr-ultra` (Pass S) and
`plan-and-review` (scope pass) send it to a second model on its own. Ideas adapted from
[EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin)
(MIT): its maintainability, structure, reuse, test-value and scope-guardian reviewers and its
sizing test.

Report only; never edit. Push for changes that **delete** complexity, not move it: fewer
concepts, branches and layers. A finding that removes work meets the same bar as one that
adds work, and "more thorough" or "more robust" is not by itself a reason to keep or add
anything.

## Sizing test

A mechanism nobody asked for (a guard, retry, fallback, mode, option, flag, abstraction,
step) stays only when one of these holds:

1. An existing contract requires it.
2. Leaving it out lets harm land before anyone notices. Trace the failure; do not assume it.
   An instruction asking a person to avoid the failure does not count as noticing it.
3. Adding it later is expensive: stored data or its format, a shared interface, money,
   security.

A mechanism that passes gets the smallest form that closes its gap; anything built around it
faces the test again. Apply the test both ways: also report a missing mechanism that passes
it. It never trims what the request asked for. When unsure, keep the mechanism.

## Code

Each finding needs evidence from both sides of the claim: quote the code and name the callers,
consumers or the existing symbol.

- **Complexity moved, not removed**: the same logic spread over more files, helpers or modes
  without fewer concepts. Name the reframe that deletes branches, flags or layers.
- **Speculative generality**: an interface with one implementation, a factory for one type,
  a config value or extension point that nothing varies.
- **Pass-through layer**: a wrapper or helper that only forwards, or changes only when the
  thing it wraps does.
- **Unrequested surface**: a new flag, parameter, export or config key the request did not
  ask for.
- **Dependency for a few lines**: name the stdlib function, platform feature or repo helper
  that already does it.
- **Missed reuse**, within the change or with existing code: name the symbol to use.
- **Special case**: an `if` for one value, a parameter for one caller, a swallowed error, a
  retry or sleep, a disabled test. Report the requirement it hints at, not a local patch.
- **Hidden or needless link**: pieces that must change together with nothing in the code
  saying so (copied values or logic, a required call order), or pieces tied together that
  change for different reasons. Co-change evidence is a lead; confirm by reading both sides.
- **Dead code**: unused code, commented-out code, compatibility paths for something that
  never shipped (check there is no persisted, public or external caller).
- **Comment that restates the code or narrates the change.** Comments that explain *why*
  stay.

## Tests (SUGGESTION only)

- **False confidence**: the expected value comes from the code or mock under test, or nothing
  asserted could fail.
- **Duplicate coverage**: the same behavior asserted at several layers or in near-identical
  tests.
- **Test-only seam**: production code that only tests use.

A deletion names the remaining test that covers the behavior, or shows the test asserts
nothing that could fail. Never propose deleting a test that fails now (report it as a
possible defect), or the only test guarding an API, schema, migration, storage format or
security behavior.

## Markdown (skills, plans, docs)

- Each rule has one owning statement; other places point to it.
- No restated counts ("the four outcomes") that drift from their source.
- A sentence that could move to any project unchanged carries nothing here.
- A step, section or layer the reader does not need to act.
- An adjective where the mechanism belongs: say what happens.
- On a second finding against the same block, fix the block's form (restate the condition,
  move the boundary), not one more case.

## Plans

- **What already exists**: code, a library or a tool that solves part of it.
- **Minimum change set**: the smallest change to the current system that delivers the goal.
- More than 8 files or more than 2 new abstractions needs a goal of matching size.
- A scope item that serves no stated goal; a framework built ahead of need.
- The sizing test on every unrequested mechanism. One that fails belongs in the plan's
  "Considered and not built" list with why and what evidence would change the call.

## Not findings

- A safety check at a trust boundary, a data-loss guard, accessibility.
- Complexity that mirrors the domain's rules.
- An abstraction with two or more real consumers.
- Structure a framework requires.
- Style taste, and future-proofing with no current signal.

## Output

When one change removes several findings, report that change once and list the findings it
removes under it.

Per finding: severity (**WARNING** for a clear structural regression, otherwise
**SUGGESTION**; never CRITICAL), one tag (`delete`, `reuse`, `stdlib`, `inline`, `shrink`,
`yagni`), location (`file:line` or plan section), the problem, the concrete change (what to
delete, move or reuse), and the evidence. Add `Checkable: <fact>` when the finding rests on a
fact a grep or a file read can confirm, for example `` Checkable: `parseOpts` has 1 caller ``.

When run as its own pass, answer under exactly these two headings:

```
## Findings
## Overall Assessment
```

Under Findings write `None.` when nothing qualifies.
