# Guard and audit boundaries

This reference applies only to the optional controller workflow when the user requests it. Its hash operations are part of that workflow and do not require separate authorization. It does not add gates to ordinary tasks; the parent `SKILL.md` scope discipline controls.

Deterministic Guard checks schema, paths, manifest binding, lease and fencing tokens, revision, required evidence and side-effect policy. Semantic Guard is read-only and emits ALLOW, WARN, BLOCK or NEEDS_USER_DECISION with reason codes.

A worker HandoffPacket must have audit_receipt=null. It must include a result revision, diff or artifact hash, test receipts, next allowed actions and no unresolved open questions for SUCCEEDED status.

Independent Audit reads a frozen target and writes an AuditReceipt bound to:

- target manifest hash;
- target task result revision;
- target diff hash;
- auditor identity distinct from writer and task owner.

PASS permits the controller to move AUDIT_PENDING to ACCEPTED, subject to target binding. HOLD, REJECT, or DEGRADED remain visible and do not silently advance acceptance. Missing runtime route evidence stays ROUTE_UNVERIFIED; a route mismatch is a blocking finding.

## V2.2 evidence and acceptance

A worker reporting BLOCK or NEEDS_USER_DECISION cannot advance. Bind the handoff to its actual attempt, base, lease and revision. An independent submitter must match `auditor_actor` and any manifest-designated auditor, and differ from the task owner. The controller trusts its local caller to identify the real actor.

Bind each passing TEST_RECEIPT to the exact task, result revision, successful command and a submitted artifact or diff hash. Include the matching base revision if supplied. For ROUTE_PROVENANCE use the complete successful `data` object from `runtime-gate` as the evidence payload. The controller matches task, profile, access mode, completion, observed model and effort, Hook status, source and revision. A bare model/effort pair or a route fragment cannot establish successful completion. Keep runtime and Hook proof separate. The controller records supplied facts and cannot infer live observations from a template.

The PASS receipt, accepted task, event, lease release and idempotency record commit together. A stale lease, stale task revision or failed write rolls back that acceptance. The audit must bind the latest frozen result after corrections.

For `attach-receipt` provide an explicit `actor_id` and `expected_revision` plus a payload containing `task_id`, `lease_id`, `controller_epoch`, `fencing_token`, `receipt` and, when needed, `fencing_tokens`. Every decision advances the task revision. A HOLD or DEGRADED verdict without corrections permits a new receipt on the updated AUDIT_PENDING revision. A REJECT or required correction places the task in HELD, releases the finished worker's leases and requires `retry` within budget, a fresh dispatch and a new result revision. Old approval requests cannot accept a rejected result.
