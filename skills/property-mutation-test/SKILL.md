---
name: property-mutation-test
description: >-
  Generic behavior-test hardening skill combining Property-Based Testing (PBT) and targeted Mutation
  Checking. Use to turn domain invariants into randomized edge-case tests and verify that existing
  or new tests actually fail when production logic is subtly broken (catching hollow or mock-heavy tests).
---

# Property & Mutation Test — Behavior Verification Hardening

Unit tests check the handful of examples a developer thought of. This skill hardens a repo's test
layer in two concrete ways:
1. **Property-Based Testing (PBT)**: Turn domain invariants into executable properties hammered with
   hundreds of generated edge cases.
2. **Targeted Mutation Checking**: Deliberately inject subtle bugs (mutants) into high-risk logic and
   verify that the test suite actually turns red.

## Step 1: Select High-Value Targets

Do NOT spray PBT or mutations across UI glue or trivial CRUD. Pick 2–5 load-bearing pure/core modules
where edge cases hurt most:
- Permission / access-control evaluators
- Scheduling, time-window, pagination, or visibility filters
- Financial / ledger / quota / pricing / reconciliation calculations
- Sanitizers, parsers, serializers, maskers, or state-machine reducers

## Step 2: Audit Existing Tests & CI Wiring for Hollow Coverage

Before adding new tests:
1. **Check CI config first** (`.gitlab-ci.yml`, `.github/workflows/`, etc.): list which test files are
   actually executed in CI vs. orphaned/manual-only. Always report **"Caught by local tests"** and
   **"Caught by CI"** in separate columns.
2. **Check pinned environment variables** (e.g. a non-UTC `TZ` or fixed locale) that can silently
   mask timezone or environment-dependent bugs.
3. Inspect existing tests covering the selected targets:
   - Flag **mock-heavy tests** that only assert mock call counts instead of observable behavior.
   - Flag **happy-path-only tests** missing malformed inputs, boundary values, or concurrency.
   - Flag **weak assertions** (e.g. only checking HTTP 200 without verifying persisted state).

## Step 3: Targeted Mutation Check (Prove Tests Can Catch Bugs)

For each selected core module, run a **targeted mutation check** inside a **disposable git worktree
or scratch copy** (never mutate the user's main working tree in place, so an interrupted run can
never leave stray mutations behind):

1. **Always run the baseline first** and confirm it passes.
2. Pick 3–5 realistic mutations per module:
   - **Boundary flip**: `<` ↔ `<=`, `>` ↔ `>=`
   - **Guard removal**: delete or negate a permission, visibility, or validation check
   - **Boolean/Logic flip**: `&&` ↔ `||`, invert a condition
   - **Cleanup / Reset becomes no-op**: disable failure-counter reset or time-window rollover
   - **Environment / Timezone drop**: remove explicit timezone offset or normalization
3. For each mutant, run both the targeted test suite and (where feasible) the CI suite:
   - **Pick mutations past input validation**: avoid mutants that are immediately rejected by outer
     input validation before reaching behavior logic — mutate the *output/recompute* path so the
     behavioral oracle actually gets tested.
   - Record **KILLED** ONLY when a failing assertion has a **verified causal link** to the mutant
     (ignore unrelated flaky failures; always cite the failing assertion).
   - Record **SURVIVED** when tests stay green (real test or CI-wiring gap!).

## Step 4: Turn Invariants into Property-Based Tests & Concurrency Probes

For each survived mutant or critical domain invariant, run a fast seeded PBT script (`fast-check`,
`Hypothesis`, `proptest`, or a zero-dependency seeded PRNG like `mulberry32`). For standalone pure
TypeScript modules without DB dependencies, you can load them directly via `typescript.transpileModule`
in Node to run thousands of cases in <1s.

Classic high-leverage properties:
- **Fail-closed on malformed input**: garbage strings (`"abc"`), invalid dates (`"2026-04-31"`),
  control chars, `NaN` must be rejected — never silently treated as "unrestricted" or "valid".
- **Environment independence**: result under `TZ=UTC` equals result under local timezone.
- **Conservation / Balance**: sum before == sum after; balance never drops below 0.
- **Idempotency & Round-trip**: `f(f(x)) == f(x)` or `decode(encode(x)) == x`.
- **Differential / Oracle**: implementation matches a simple reference model across 500+ inputs.
- **Check-then-act concurrency probe**: whenever code has an `await` between a check (e.g. rate
  limit, quota, lock) and state update, fire parallel requests to verify race resistance.

Always log the **seed + shortest failing counterexample**, and classify every finding into:
1. **Active Bug** (reproducible from an external entry point)
2. **Defense-in-Depth Gap** (currently blocked by caller, but inner guard is porous)
3. **Product Decision** (ambiguous spec — needs human call)

## Step 5: Stateless Interleaving Check (For Cache / State-Machine / Concurrency Code)

In languages without a native code-level SMT verifier (such as TypeScript/JavaScript), hand-translating
complex cache or state-machine code into an external solver (e.g. Z3) often drifts from the real code.
Instead, when auditing pure/isolated cache, scheduler, or state-machine modules:
- Load the **real production module directly** in a lightweight stateless model checker that explores
  bounded action interleavings (e.g. concurrent requests × writes × schedule boundaries up to depth
  9–11, typically hundreds of thousands of paths in <15s with zero translation drift).
- Prove the checker is **able to fail** first by mutating a copy of the module (e.g. dropping purge,
  removing generation check) and verifying the checker catches it.

## Step 6: ID Echo & Invariant Ratchet (When `specframe` / `invariants.md` Exists)

- **ID Echo**: Tag every test that enforces a registered invariant with `[INV-…]` in its test name
  (and top comment for standalone checker scripts) so `specframe check --code` verifies linkage.
- **Invariant Ratchet**: Whenever PBT, mutation checks, or concurrency probes expose a cross-cutting
  system rule, register it as a **candidate** invariant (never self-approve; let the human decide)
  and check sibling modules for the same class of leak.

## Output Format (Audit / Hardening Report)

1. **Targets audited** (`file`, core responsibility, existing test files).
2. **Mutation Matrix** (Module, Mutant description, Expected vs. Actual: KILLED / SURVIVED).
3. **PBT Findings** (Invariant tested, generator bounds, any real bug or edge-case counterexample found
   with exact seed).
4. **Recommended / Added Tests** (ranked by risk eliminated).
