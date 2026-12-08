---
name: ast-guard
description: >-
  Generic AST structural guard and deterministic codemod skill using ast-grep (or language AST tools).
  Use to lock architectural boundaries, detect bypasses of shared helpers/guards/middleware, eliminate
  anti-patterns with deterministic exit-code gates, or execute repo-wide structural refactors via
  AST codemods instead of fragile find-and-replace.
---

# AST Guard — Structural Locking & Deterministic Codemods

Turn recurring architectural rules, boundary constraints, and repo-wide migrations into deterministic
AST rules so neither humans nor agents rely on memory or manual multi-file edits.

## Mode Selection

Pick one mode (or run Mode A first to discover targets, then Mode B to migrate):

- **Mode A — Structural Guard (Audit & Lock)**: Discover structural invariants in the repo, encode them
  as runnable `ast-grep` rules (`sgconfig.yml` + `rules/*.yml`), run them against the codebase, and
  report real findings (not style nitpicks).
- **Mode B — Deterministic Codemod (Repo-Wide Refactor)**: Whenever a structural change touches more
  than ~3 files, write a tested AST rewrite rule (`ast-grep`, `ts-morph`, `LibCST`, etc.) instead of
  hand-editing files one by one.

## Step 1: Discover High-Leverage Structural Invariants (Read-Only)

Survey the repo's architecture before writing any rule. Look for **load-bearing conventions** that
silently break when bypassed:

1. **Security / Auth / Permission Gates**: Route handlers or RPC endpoints that must call an auth,
   permission, or tenant-scoping guard.
2. **Audit / Logging / Masking**: Sensitive mutations that must record an audit entry or sanitize
   secrets/PII through a shared helper.
3. **Time / Randomness / External I/O Boundaries**: Codebases with a shared clock/time helper where
   scattered `new Date()` / `Date.now()` / `Math.random()` breaks determinism or schedule logic.
4. **Data Visibility / Scoping**: Public queries that must pass through a visibility, soft-delete, or
   schedule filter rather than raw DB queries.
5. **Module & Layer Boundaries**: Forbidden cross-layer imports (e.g. UI importing server internals,
   domain importing HTTP transport, bypassing a module's public entry point).
6. **Legacy API / Dual-Track Patterns**: Deprecated helpers or old patterns still present that agents
   could accidentally copy.

## Step 2: Check Tooling

Prefer **`ast-grep`** (`sg` or `npx -y -p @ast-grep/cli ast-grep` — note that plain
`npx -y @ast-grep/cli` fails because the binary name is `ast-grep`) because it is fast,
cross-language (TS/JS, Python, Go, Rust, Java, etc.), and rules look like real code.
- Remember that **TypeScript (`ts`) and TSX (`tsx`) are separate languages** in `ast-grep`; rules
  covering both need a rule file for each language.
- Keep audit-only rule configs outside the product repo (e.g. under a review folder) until promoted
  into a CI gate.
- If `ast-grep` is unavailable, fall back to a language-native AST script (`typescript` Compiler API,
  Python `ast`, etc.) — **never** fall back to fragile regex for nested syntax.

## Step 3: Write Rules That Prove Themselves (5 Quality Bars)

Every guard rule MUST satisfy five quality bars:

1. **High signal, strict separation of Gate vs. Hint**:
   - **Gate (`error`)**: 0 false positives on real code; suitable for CI exit-code blocking.
   - **Audit Hint (`warning` / `hint`)**: Useful for human review, or patterns where missing dataflow
     causes false positives (e.g. checking whether a URL was sanitized in another hook). **Never**
     hack around dataflow blind spots with fragile function-name allowlists — downgrade to `hint`
     and recommend a Layer-1 Branded Type (e.g. `SafeUrl`) instead.
2. **Scoped cleanly + Closed-Shape & Two-Way Delegation**:
   - Restrict `files` / `ignores` cleanly (exclude tests, fixtures, generated code, helper defs).
   - **Closed-Shape Guard**: If your rules match handlers by export/declaration shape, add a companion
     rule forbidding alternate export shapes so new code cannot silently bypass the whole rule set.
   - **Top-Level + Return Check**: Require guards to sit at the top level of the handler body (not
     nested inside a conditional) AND verify their error result is actually returned.
   - **Two-Way Delegation**: Whenever a rule exempts a handler because it delegates to a service helper
     (e.g. `writeAudit` inside a service), add a second rule verifying that helper actually performs
     the invariant.
3. **Negative test (Able to fail)**: `ast-grep test` catches known-bad snippets.
4. **Positive test (No false alarm)**: `ast-grep test` stays silent on sanctioned patterns.
5. **Real-Code Copy Mutation Check & 3 Red-Team Bypass Probes**: Because `ast-grep test` does NOT
   evaluate `files` / `ignores`, copy target real files to a scratch directory, deliberately break
   the invariant in real code, and confirm `ast-grep scan` catches it (leaving the real repo
   untouched). Remember that `has` only proves **presence**, NOT order, scope, or atomicity —
   always red-team your gate against three standard bypasses:
   - **Order bypass**: move the auth/CSRF guard *after* the first DB mutation.
   - **Inner-handler / atomicity bypass**: rewrite an inner helper as an arrow function (evading
     `function_declaration` rules) or move `writeAudit` *outside* the DB transaction.
   - **Glob coverage gap**: place a new sensitive route in a sibling directory outside `files`
     globs (prefer a central wrapper + deny-by-default glob over an endpoint allowlist).

## Step 4: Run & Report Findings Honestly

When auditing an existing repo:
- **Do NOT weaken a rule just to make the repo pass.** Existing violations are real findings.
- **Trace both writer and reader** before assigning severity (e.g., a timezone bug that is persisted
  and used for schedule/ranking comparison is P1, whereas display-only formatting is P2).
- Group findings by **severity**:
  - **P0 — Security / Data-Integrity Bypass** (missing auth/perm/scoping/audit on a real path)
  - **P1 — Boundary / Determinism Leak** (bypassing shared clock, visibility, cache, or layer boundary)
  - **P2 — Dual-Track / Dead Pattern** (legacy APIs or inconsistent patterns that mislead agents)
- For each finding, report exact `file:line`, the matched snippet, why it matters, and the exact
  remediation (or codemod rule).

## Step 5 (Mode B Only): Codemod Execution Discipline

1. Write the AST rewrite rule + at least 3 input→output test cases (normal, edge case, should-not-match).
2. Run dry-run / diff preview and inspect the diff summary.
3. Apply across the repo in one deterministic pass.
4. Run the repo's typecheck, lint, and tests; delete the legacy API once all callers are migrated.

## Step 6: ID Echo & Invariant Ratchet (When `specframe` / `invariants.md` Exists)

- **ID Echo**: Whenever a rule guards a registered invariant (e.g. `INV-TIME-01`), include that exact
  invariant ID in the rule's `message` or `note` (underscore form `INV_TIME_01` is also accepted)
  so `specframe check --code` can verify two-way linkage automatically.
- **Invariant Ratchet**: If an audit discovers a cross-cutting red line (not a one-off typo), register
  it as a **candidate** invariant (e.g. via `add_invariant` — **never** self-approve; human approval
  is required) and run a same-class scan (`specframe inv`) to catch sibling leaks before closing.

## Output Format (Audit Report)

Deliver a concise report containing:
1. **Rules created / run** (rule ID, target invariant, scope).
2. **Findings table** (Severity, Rule ID, `file:line`, concrete risk).
3. **Noise / Blind-spot notes** (what AST caught well vs. what requires type-level, formal, or runtime
   verification instead — so the skill itself can be improved).
