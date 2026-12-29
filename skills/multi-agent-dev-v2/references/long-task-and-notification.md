# Long-task recovery and optional notifications

Follow the parent `SKILL.md` scope discipline. These mechanisms are conditional; do not add lifecycle setup, notification, or recovery work to a task that does not need or request it.

## Context recovery

Use `context-lean` for genuinely long, multi-phase, high-volume, handoff-heavy, or context-degraded work. Keep checkpoints short and limited to facts needed to resume the requested task: current scope, baseline or existing changes that must be preserved, active writer, work completed, unresolved blocker, and next action. Do not create checkpoints for short tasks or expand scope during recovery.

## Notifications

Send a ServerChan notification only when the user explicitly requests it or an existing project instruction requires it. Do not register lifecycle Hooks or emit a terminal notification by default. If a notification is requested, use the bundled notifier's documented secret handling and report delivery accurately; do not expose credentials. Never claim that a notification or Hook ran without direct evidence.

When notifications are enabled, Main owns delivery. Use one local `--task-id` for a task. Never put the task ID, question, private context, credentials or the SendKey in any notification. Use a neutral project label. Report failures accurately. Do not append a machine-readable terminal marker to the visible reply.

- Before waiting for a reply, send `--status waiting --wait-id ask-1`. Assign a new local event ID for each new question. Reuse the ID only for a retry of that same question. Both local IDs are required for this status. The notifier replaces all free text with a fixed waiting notice and stores successful wait receipts separately. A failed wait notice cannot replace or suppress a terminal notice.
- Send one final outcome per task. Use `--status done --verification "<brief check result>"` on verified completion, `--status blocked` only for a final blocker, or `--status stopped` for an interruption. Keep the title, short text, message and verification free of sensitive details. Use the same task ID when retrying. The local receipt suppresses subsequent sends after a confirmed outcome. Calls without an ID lack deduplication. A lost network acknowledgment can still cause a duplicate.
- Let the notifier read `SCT_SENDKEY` or the user's `.codex/secrets/serverchan_sendkey.txt`. Never pass the key on the command line or read it into an agent message. Dry runs and unit tests use isolated or mocked delivery.

V2 includes an optional lifecycle handler at `../hooks/task_terminal_notify.py`. It is not automatically installed or trusted. Only configure and rely on it after probing its event paths on the target Codex version. Without that Hook, interruption compensation is unavailable; explicit terminal and user-question notifications still use the bundled notifier directly. A notification failure is a delivery risk and must be surfaced; do not claim it was sent.
