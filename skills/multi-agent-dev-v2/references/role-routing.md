# Optional role and route guidance

Use this reference only for requested multi-agent delegation. The parent `SKILL.md` Scope discipline controls. Do not perform D/I/A classification, profile selection, or provenance collection as ceremony; use only the parts needed to route the requested work. Independent audit is conditional as described in `execution-audit.md`, not an automatic A0 step.

Give every dispatched role the full Scope discipline and current request. Require evidence of a failure affecting the requested behavior, an applicable contract or an established P0 before adding special handling. A fallback also needs a proven consumer and call path.

## Logical roles

| Role | Responsibility | Write access |
| --- | --- | --- |
| Main | Read project rules, freeze contract, classify D/I/A, coordinate one writer, correct drift, integrate and report | Owns orchestration; implementation only when explicitly acting as the sole writer |
| Think | Resolve a material design/source/contract/acceptance ambiguity; return the minimum decision and risks | Read-only; no code, tests, or scope expansion |
| Execute | Implement the frozen contract and targeted tests in its owned boundary | One writer at a time; no public semantic or acceptance changes |
| Scope monitor | Independently inspect actual task changes for concrete violations of the requested scope and Scope discipline | Read-only; report to Main; recheck corrections |
| Audit | Independently compare a fixed version with requirements, diff, tests, and evidence | Read-only; cannot repair or approve its own changes |

Skip Think for a settled D0 decision. Reopen only the affected decision as D1 if evidence contradicts the design, repeated attempts leave the cause unresolved, or Main and Audit disagree materially on root cause. Use PRE_CONTRACT for this reassessment. Pause that writer, have Think analyze the evidence and let Main decide before refreezing the contract as D0. In controller mode use a new manifest for a changed contract. Preserve prior evidence.

## D/I/A classification

- **D0 / D1 — design ambiguity.** D0 means goal, source semantics, implementation method, contract, and acceptance are clear. D1 means a real unresolved choice could change one of those. Task size alone is not D1. D1 invokes Think before the contract is frozen.
- **I0 / I1 / I2 / I3 — implementation difficulty.** I0 requires an exact bounded change, known files/symbols, no public/high-consequence semantic changes, located source when required, and a test that requires no invented behavior. I1 is normal implementation under a frozen contract. I2 requires a concrete cross-module invariant, interacting failure/recovery branches, competing causal paths, or steps not directly derivable from existing implementation. I3 is exceptional: an I2 issue has resisted evidence-producing attempts without changing scope, and a human rechecks before the highest tier.
- **A0 / A1 / A2 — audit risk.** A0 is localized behavior; A1 covers cross-module invariants, recovery paths, source equivalence, or strict negative constraints; A2 covers security, permissions, billing, persistence, public contracts, secrets/privacy, or another project-declared critical gate.

File count, task size, a routine failure, or an agent asking for more effort is not an upgrade reason. Record one concise factual trigger. Reclassify downward when the difficult issue is resolved.

## Fixed route matrix

| Role/profile | Requested model | Requested effort | Use |
| --- | --- | --- | --- |
| Main / integration | `gpt-6.3-astra` | `max` | Host session |
| Scope monitor | `gpt-6.3-astra` | `high` | Read-only scope review |
| Think `madv2_think_astra_max` | `gpt-6.3-astra` | `max` | Initial or reopened D1 decision |
| Execute I0 `madv2_execute_i0_astra_low` | `gpt-6.3-astra` | `low` | Every I0 admission condition is evidenced |
| Execute I1 `madv2_execute_i1_astra_high` | `gpt-6.3-astra` | `high` | Normal frozen-contract work |
| Execute I2 `madv2_execute_i2_astra_xhigh` | `gpt-6.3-astra` | `xhigh` | A specific I2 trigger is recorded |
| Execute I3 `madv2_execute_i3_astra_max` | `gpt-6.3-astra` | `max` | Exceptional, human-reviewed I3 only |
| Audit A0 `madv2_audit_a0_astra_high` | `gpt-6.3-astra` | `high` | Requested or project-required routine audit |
| Audit A1 `madv2_audit_a1_astra_xhigh` | `gpt-6.3-astra` | `xhigh` | Independent review for unresolved cross-boundary risks |
| Audit A2 `madv2_audit_a2_astra_max` | `gpt-6.3-astra` | `max` | Independent by default for A2 |

Resolve each request through `python -B scripts/role_policy.py <role> [tier]` from the skill directory. Examples include `think`, `scope_monitor`, `execute I1` and `audit A2`. The policy checks the eight bundled Think, Execute and Audit templates against the corresponding routes. Use the requested access mode as well as model and effort. Direct dispatch of a policy-only role requires explicit settings. Never silently substitute a route.

## Dispatch contract

The optional pure helper `../scripts/route_contract.py` builds/parses the first non-empty marker line:

```text
MAD_ROUTE_V2 {"role":"execute","design_ambiguity":"D0","implementation":"I1","audit_risk":"A0","stage":"CONTRACT_FROZEN","profile_id":"madv2_execute_i1_astra_high","task_id":"task-001","contract_rev":"v2.0.0-route-contract"}
```

The marker is routing intent only. It is not a Hook receipt, proof of profile discovery, or runtime model provenance. Role-stage bindings are fixed: Think → `PRE_CONTRACT` and D1; Execute → `CONTRACT_FROZEN` and D0; Audit → `VERSION_FROZEN` and D0. Profile ID must agree with the corresponding I or A tier. Reject malformed, duplicate-key, unknown-field, unsafe task-id, wrong-stage, wrong-profile, and wrong-contract inputs. Unmarked unrelated messages are not errors for the helper.

When route evidence is required, record the request separately from observed runtime provenance using `PROFILE_VERIFIED`, `EXPLICIT_ROUTE_VERIFIED`, `ROUTE_UNVERIFIED`, or `ROUTE_MISMATCH`. A profile file or returned receipt is not provenance.
