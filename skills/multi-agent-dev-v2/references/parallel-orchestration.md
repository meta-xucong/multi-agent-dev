# Optional controller-based parallel orchestration

Use this document only when the user explicitly requests the V2.2 controller workflow. It is not the default for ordinary implementation or review. The parent `SKILL.md` scope discipline remains controlling.

The controller uses SHA-256 hashes for manifests, task bindings, diffs, and audit receipts. Use it only when the user explicitly requests the controller workflow; its hash operations are part of that workflow and need no separate authorization. A request to use multi-agent work alone does not select this optional controller.

When requested, follow the controller's existing CLI and project documentation. Keep write ownership and task boundaries clear, but define only the task structure needed for the requested work. Do not introduce additional guards, retries, recovery cases, evidence records, or audit steps unless the user or existing project requirements call for them.

Controller records and local probes establish only what they directly observe. Do not infer live Hook, profile, model, effort, or external-service behavior without evidence when the requested workflow depends on it. If it does not depend on those facts, proceed without collecting them.

## V2.2 controller sequence

Run `python -B scripts/orchestrate.py <operation> --state-dir <private-sqlite-file>` from the package directory. Use one private database per workspace. Send one JSON object with `actor_id` and `payload` on stdin. Use unique task IDs within a ledger. The CLI coordinates trusted local callers and does not launch, authenticate or terminate worker processes.

1. Use `init` with a non-empty `manifest` under `v2.2.0-controlled-parallel`. The policy validates stage, D/I/A, access, model and effort. Complete older runs with their matching controller and start new runs with a fresh V2.2 manifest. Never edit a frozen manifest in place.
2. Use `dispatch-next` with `run_id`. A single writer may hold leases in the ledger. Independent readers may run alongside it when their declared paths do not overlap the writer’s changes. Use `bind-start` with the task, primary lease ID, epoch, fencing token, attempt ID and expected task revision. For multiple namespaces supply `fencing_tokens` keyed by namespace. Keep the same attempt through checkpoints and handoff.
3. Leases default to 90 seconds. The caller must invoke `heartbeat` for each lease every 20 seconds while active, including during audit. Send `lease_id`, `controller_epoch`, `fencing_token` and `expected_revision` for that lease. Retain the returned lease revision. Task and lease revisions are distinct.
4. On expiry call `recover`, then `status` with `run_id` to see outstanding leases. Confirm the old worker has stopped. Use `confirm-stop` with `task_id`, current `controller_epoch` and the full `stop_evidence`, `fencing_tokens` and `expected_revisions` maps, all keyed by lease ID. A confirmed UNKNOWN task becomes PLANNED. Redispatch it with fresh leases. Never use retry to clear an unconfirmed lease. A cancellation revokes outstanding leases. Confirm the cancelled worker stopped before assigning conflicting work.
5. Check successful child completion with `runtime-gate` using the requested profile and real observations. Use `handoff` with the current task revision and lease bundle. Persist verified evidence with `record-evidence` and an `evidence` object matching `EvidenceRecord`. See [guard-and-audit.md](guard-and-audit.md). For `attach-receipt` include the explicit independent auditor ID, current task revision, primary lease ID, lease fences and receipt. Use a stable `idempotency_key` for exact request replay. Only acknowledge a finished worker as handed off. An accepted handoff releases the writer slot.
6. Use `integrate-check` with `run_id`. A hold preserves the dispatchable run. Only the complete, nonempty set of accepted tasks with valid evidence can advance.
