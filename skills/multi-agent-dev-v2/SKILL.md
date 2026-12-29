---
name: multi-agent-dev-v2
description: "V2.2 按 D/I/A 风险轴组织主控、按需思考、最小执行和分级审计，强调文档边界、持续纠偏与证据放行；适用于用户要求按多 Agent 开发流程实施或审查任务。普通编码、解释或概念讨论不触发。"
---

# Multi-agent development V2.2

Use this workflow for multi-agent implementation or audit requests. Follow the user's latest instructions and the target project's `AGENTS.md`, contracts, and development documents first. This skill never expands scope or authorizes commits, pushes, deployment, paid calls, or external changes.

## Scope discipline — highest-priority operating rule

Implement only the user's explicit request. Inspect the actual project and call path, follow its conventions, reuse existing mechanisms, and make the smallest sufficient change. Do not prepare for hypothetical future requirements or add speculative abstractions, defensive layers, duplicate safeguards, or unrelated cleanup.

- **Hash checks follow the task and project contract:** Do not add hash, checksum, fingerprint, or integrity-digest work unrelated to the requested outcome or existing project requirements. When a requested workflow or project contract requires these checks, run them without separate authorization.
- **Fallbacks need a proven consumer:** Add a fallback only when project evidence identifies the existing downstream consumer, its call path, and why it depends on that exact behavior. If any part is unverified, omit the fallback.
- **Handle verified failures within scope.** A reachable case qualifies when evidence shows that it breaks the requested behavior, violates an existing applicable project contract, or meets an established P0 criterion. Fix only the demonstrated failure in the affected path. The first two grounds do not require a severity label. Omit hypothetical cases and unrelated cleanup.
- **Validation stays proportional:** Run required project checks and the minimum additional validation that verifies the requested behavior. Do not add or run redundant checks without a concrete task-related reason.
- **No self-authorized expansion:** “Best practice,” extra safety, or assumed future risk is not authorization. Leave optional work out and continue the requested task.

These rules take precedence over optional mechanisms, generic checklists, and conflicting conventions elsewhere in this skill or project. Follow project instructions for the requested behavior within these constraints. Do not turn these rules into extra forms, gates, or user interruptions.

### Periodic scope review

While this skill is active, after every three user turns (counting the initiating request), briefly compare the work so far with the rules above and the user's latest scope. Repeat immediately after a user correction or scope change. This is an internal review only: no report, checklist artifact, extra audit, or pause is needed unless the review finds actual drift. If drift exists, stop only that out-of-scope work, undo it when safe, and continue the requested task.

### Scope monitor

For active implementation or audit work under this skill, use one read-only scope-monitor subagent when subagents are available and delegation is permitted. Start the interval at task start; at a natural coordination point, launch the first review after about five minutes, then launch or reuse it about five minutes after the previous review started. Review before delivery even if the task finishes sooner. On a user correction or scope change, notify it and review the updated scope at the next available point. Do not run overlapping monitor reviews. Pass the original request, subsequent scope changes, relevant project instructions, and the actual changed files or proposed action; read [scope-monitor.md](references/scope-monitor.md) for the handoff and correction procedure.

The monitor immediately sends concrete scope violations to Main. Before writing, adopting an audit fix, running tests, or delivering, Main must collect and handle received findings: pause the affected path at the next opportunity, stop its writer, check the evidence, make the smallest correction, and request a focused monitor recheck. Resume automatically once the finding is resolved. Do not claim audit PASS or task completion while a confirmed violation remains unresolved. Continue independent work where possible. This is a scope check, not a general audit. If a monitor cannot be started, report that limitation honestly; do not claim independent monitoring.

The five-minute interval is best effort during active work: check elapsed time at coordination points, not through a polling loop. A subagent message cannot guarantee interruption of an in-flight tool call or work while the session is idle. The optional synchronous scope Hook described in [scope-enforcement-design.md](references/scope-enforcement-design.md) and [scope-monitor.md](references/scope-monitor.md) can block supported later calls when explicitly installed, trusted, and verified in the actual runtime. Codex's documented non-managed Hook trust uses a definition hash; when Hook setup is requested, follow the platform's normal trust flow without a separate authorization request for that hash operation. Hook selection alone does not install or activate it. Synthetic tests do not establish live coverage. Do not claim system-wide enforcement or install it globally by default.

### Delegated agent lifecycle

Main owns delegation, monitoring, final integration and external notifications. Child roles report to Main and never start another monitor or send task notices. Reuse the same monitor for this task's rechecks when supported. After collecting final results, close idle agents only if `close_agent` is available and no follow-up remains. Never close running agents or agents awaiting user input. At capacity, inspect the actual agent list and reuse an eligible idle agent for the same work or wait for a running role. If cleanup is unavailable, report that limitation when it affects progress. Never assume a slot was released.

Load reference files only when their mechanism is relevant: [role-routing.md](references/role-routing.md) for requested delegation, [execution-audit.md](references/execution-audit.md) for risk-based or requested audit, [hook-routing-fallback.md](references/hook-routing-fallback.md) for an explicitly required route, and [long-task-and-notification.md](references/long-task-and-notification.md) for recovery and notification delivery. For installation, see [README.md](README.md).

### Main, Think and Audit

Use the lightest workflow that meets the task. Main owns integration. Keep one writer at a time across Main and delegated agents. Read-only work may proceed independently. Use a delegated writer only when requested or required by the project.

- Invoke Think at `max` on material ambiguity. Also reopen the affected decision when execution disproves the design, evidence-producing attempts leave the same root cause unresolved, or Main and Audit materially disagree on that cause. Pause only the affected writer. Give Think the evidence and competing explanations. Main decides, updates the affected contract if needed and returns it to one writer. Think cannot approve its own proposal.
- Assess the risk of the actual change. A0 localized changes get self-review. A1 requires an independent auditor when correctness depends on a cross-module invariant, recovery behavior or a strict constraint that local checks cannot establish. A2 covers security, permissions, money, persistent data, migrations, secrets, privacy, public contracts or project-critical gates. For A2, dispatch a separate read-only auditor by default before acceptance. Honor explicit user directions and project-required reviews. A user-requested independent audit applies at any tier.
- Audit the frozen result and recheck corrections against the new version. If a required auditor cannot run, report that independent verification is missing. Never substitute the scope monitor or claim a pass. See [execution-audit.md](references/execution-audit.md).

For every delegated role, including Think, Execute, Audit, and Scope monitor, include the full Scope discipline above, the original request and subsequent scope changes, relevant files or call paths, and the evidence needed to verify the outcome. Every auditor checks those rules against actual additions and their call paths; changed-file location alone is not a scope audit. Do not require exhaustive manifests, invented non-goals, risk tiers, or route records for a simple task. Compare changes to the actual request as you work. Stop only the affected path when it relies on an unsupported assumption; continue independent requested work.

### Model and reasoning effort

Use `gpt-6.3-astra` for Main and every subagent. Main and Think use `max`. Scope monitor uses `high` explicitly. The authoritative routes are in [role_policy.py](scripts/role_policy.py). See [role-routing.md](references/role-routing.md) for tiers. Match role, model, effort and access mode before dispatch. Use `fork_turns="none"` when the host requires it for overrides. Include the full handoff above. Restrict read-only roles to inspection and reporting. State any relevant limitation if the host cannot enforce the requested settings.

At startup compare any observed session model and effort with the Main route. Disclose a known mismatch. Treat missing runtime evidence as unverified. A loaded skill cannot change the live host model or effort. For a fresh session use [start-main.ps1](scripts/start-main.ps1) as described in [README.md](README.md). Do not silently change global defaults or start a second Main.

Model/profile files express requested configuration, not proof of runtime use. Never claim a model or effort was used without evidence. Route provenance is relevant only when the user or project explicitly requires a particular route; missing route evidence must not block unrelated requested implementation.

### Notifications and optional controller

Load context-lean only for long, multi-phase, high-volume, handoff-heavy, or context-degraded work. Lifecycle registration, Hooks, and ServerChan notifications are optional external mechanisms: use them only when the user explicitly requests them or the project explicitly requires them. Do not add an external notification or registration as a default terminal step.

When notifications are enabled, Main sends them via [the notifier](scripts/notify_serverchan.py). Use one stable task ID, a distinct `--status waiting --wait-id <event-id>` for each question and one terminal outcome. Follow [the delivery guide](references/long-task-and-notification.md) to keep private details out of notices.


The V2.2 controller and its hash-bound manifests, receipts, and evidence index are an optional advanced implementation path, not the default workflow. Invoke them only when the user explicitly asks for that controller workflow; its required hash operations are part of the controller and need no separate authorization. For ordinary tasks, work directly in the project using its existing process.

For the optional controller workflow, read [parallel-orchestration.md](references/parallel-orchestration.md), [guard-and-audit.md](references/guard-and-audit.md), and [model-effort-routing.md](references/model-effort-routing.md).

For live child-thread dispatch, read [runtime-dispatch.md](references/runtime-dispatch.md) only when that dispatch mechanism is requested. Do not use it as a default gate for routine work. The helper `scripts/runtime_dispatch.py` is an optional transport-specific mechanism and may perform hash-bound checks; when the user requests this mechanism, those checks need no separate authorization.
