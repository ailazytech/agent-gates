---
name: gate-audit
description: >-
  Top-down deterministic engineering gate audit across any codebase (Layers 1 to 6: Structure/Types,
  Static/AST, Behavior/Property/Mutation Tests, Formal Verification, Runtime Safety, and Fast Feedback
  Loops). Produces a prioritized gap report and routes concrete work to specialized skills so human
  judgment cost stays minimal.
---

# Gate Audit — Top-Down Deterministic Engineering Checkup

Inspect a repository **top-down** along the deterministic layers (L0 to L6) that shift judgment cost
away from humans and prompts into executable code:

```text
0. Spec-to-Arch Logic Gate     (specframe invariants, state reachability, contract drift — if present)
1. Codebase Structure & Types  (make the right thing easy; illegal states unrepresentable)
2. Static Analysis & AST       (catch violations before code runs)
3. Behavior / PBT / Mutation   (lock observable behavior, interleavings & prove tests catch bugs)
4. Formal Methods              (prove invariants across all states/interleavings)
5. Runtime Safety              (fail-fast assertions, deterministic injection, observability)
6. Fast Feedback Loops         (reproducible, <15s fast gate + CI parity + rule evals)
```

## Audit Procedure (Read-Only)

Evaluate each layer directly from the repository files (do NOT guess or assume):

### Layer 0 — Spec-to-Arch Logic Gate (When `specframe/` or `invariants.md` Exists)
- Run `specframe check --code` and `specframe contract --check` (skip cleanly if the repo does not
  use `specframe`).
- Surface spec-layer logic gaps before touching code: `via-blocked`, `outcome-ambiguous`,
  `flow-exception-unmodeled`, `inv-no-gate` (approved invariant lacking a deterministic gate),
  `inv-gate-missing` / `inv-gate-unlinked`, and `inv-orphan`.
- **Anti-False-Green Coverage Meter**: Never treat `exit 0` as proof of coverage. At every layer
  verify *what was actually measured* — flag `specframe` whole-category `unverifiable` routes,
  AST rules using allowlist globs or presence-only checks, and CI pipelines using hardcoded test
  whitelists without a machine-readable exclusion list.
- **Invariant Ratchet**: Whenever Layers 1–6 uncover a new cross-cutting red line, route it back up
  as a candidate `INV-` in `specframe` (human approves; agent never self-approves) and check sibling
  targets via `specframe inv`.

### Layer 1 — Structure & Types
- Check compiler strictness (`tsconfig.json`, `mypy`/`pyright`, `clippy`, etc.) — for every relaxed
  flag (e.g. `noImplicitAny: false`, `noUncheckedIndexedAccess`), **actually run the compiler with
  that flag enabled once** to count the exact error delta (0 errors = immediate free win!).
- Identify **illegal-state risks** (multiple boolean flags instead of discriminated unions, raw
  strings for dates/IDs, `Record<string, unknown>` flowing across boundaries).
- Identify **shallow-module sprawl** vs. deep modules, unclear public entrypoints, and obvious dead
  code / dual-track legacy APIs that agents might copy.

### Layer 2 — Static Analysis & AST
- Check existing linters, formatters, import-boundary rules, and dead-code detectors.
- Identify **project-specific invariants currently enforced only by human memory or prose rules** that
  should be promoted into `ast-grep` / custom lint rules (route to `ast-guard`).

### Layer 3 — Behavior, Property & Mutation Testing
- Check what test layers exist (E2E/integration vs. brittle mock-heavy unit tests).
- Identify core logic modules with weak edge-case coverage or untested invariants (route to
  `property-mutation-test` and, for full app driving, `create-verification-skill`).

### Layer 4 — Formal Verification Candidates
- Identify the top 1–3 highest-cost logic targets where tests rarely reach the breaking interleaving or
  input combination: concurrency/retries, state machines, cache invalidation, permission matrices,
  ledgers/reconciliation (route to `create-formal-verification-skill` + `statechart`).

### Layer 5 — Runtime Safety & Reproducibility
- Check boundary schema validation, runtime invariant assertions, and whether time/randomness/I/O are
  abstracted behind injectable seams (enabling record/replay or deterministic simulation).
- Check structured logging/tracing and safe rollout mechanisms where applicable.

### Layer 6 — Feedback Loops & Rule Hygiene
- **Actually run** the fastest local verification commands (typecheck, lint, unit tests) and time
  them — a broken local environment (missing deps, unrunnable DB tests) is itself a high-priority
  finding. Check if a single <15s `verify:fast` command exists covering core pure logic.
- **Audit CI test selection**: check whether CI uses a hardcoded whitelist (so new/critical test
  suites silently never run in CI) vs. an exclusion list, and list every test file omitted from CI.
- Inspect `AGENTS.md` / `CLAUDE.md` / `.agents/rules/` for prose rules that should be promoted down
  into Layers 1–3 instead of consuming prompt tokens.

## Output Format

Produce a crisp, evidence-backed report (every claim cites real `file:line` paths; if auditing only
selected layers, mark unexamined layers as `未查` rather than guessing):

1. **Layer Scorecard (L1–L6)**: Current state, biggest risk, and what is already strong.
2. **Top Findings Ranked by Leverage**: Highest reduction in human review/judgment cost first.
3. **Concrete Routing Plan**: Short, independent task briefs ready to dispatch to execution agents:
   - `ast-guard` brief (exact invariants to lock/scan)
   - `create-formal-verification-skill` brief (exact top target + invariant)
   - `property-mutation-test` brief (exact 2–3 core modules to mutate & property-test)
   - Fast-loop / Type-strictness quick wins
