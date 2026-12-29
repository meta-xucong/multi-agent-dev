# Scope, execution, and optional audit

The `Scope discipline` section in the parent `SKILL.md` controls this workflow. This reference must not be used to add gates or checks that the request and project do not require.

## Before writing

Understand the requested outcome, relevant project instructions, actual call path, and existing implementation. Inspect the working tree when needed to avoid overwriting existing user work. Keep a concise scope note only when delegation or a multi-step task makes one useful; do not create a task record, enumerate artificial non-goals, or freeze allowed files for a simple change.

## Implement and validate

- Make the smallest sufficient change using project conventions and existing mechanisms.
- Add a fallback only with verified evidence for its existing consumer, call path, and dependency on that exact behavior.
- Handle reachable failures proven to break requested behavior, an applicable contract or an established P0 criterion. Document the actual reproduction or call path.
- Run project-required checks and the minimum additional validation tied to the requested behavior. Hash/checksum work should be limited to the requested outcome or existing project requirements; required checks do not need separate authorization.
- If an assumption proves unsupported, omit the dependent behavior and continue the rest of the requested work where possible. Ask only when the unresolved point materially prevents the requested outcome.

## Independent audit (conditional)

Honor the user's explicit direction and project-required audits at every tier. A0 uses self-review by default. A1 calls for a separate auditor if a cross-module invariant, recovery case or strict constraint remains unproven by local checks. A2 defaults to an independent read-only audit of the frozen version. See [role-routing.md](role-routing.md) for classification. Scope monitoring cannot replace the audit. If a mandatory check is unavailable, state the limitation and withhold the independent pass.

When an audit is required, give the auditor the full Scope discipline, original request, latest scope, and actual changes. Check each rule against the diff and relevant call paths. A changed file being in the right module does not establish compliance. Reject unrequested fallback behavior without a verified consumer and call path. Verify that each special case satisfies one of the grounds above. When Main and Audit disagree on the root cause, pause the affected change, ask Think to evaluate both explanations and return the decision to Main. Audit the corrected version before acceptance. The auditor may return `PASS`, `FAIL`, or `INSUFFICIENT_EVIDENCE` with concrete evidence; do not demand evidence unrelated to the acceptance criteria. A failed finding should lead to the smallest correction supported by the request. Missing optional evidence is not a blocker.
