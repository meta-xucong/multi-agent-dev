"""V2.2 regression checks against the controller API and isolated notifier state."""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import closing, redirect_stdout, redirect_stderr
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "hooks")]

import notify_serverchan as notify
import task_terminal_notify as terminal
import test_parallel_v21 as fixtures
import test_runtime_dispatch as runtime
from audit_receipt import AuditReceipt
from evidence_index import EvidenceIndex, EvidenceRecord
from lease_store import LeaseStore
from orchestrate import handle
from parallel_manifest import ContractError
from runtime_dispatch import collect_child_provenance
from state_store import LeaseError, StateError, StateStore, StaleRevision
from task_scheduler import Scheduler


class DispatchTests(unittest.TestCase):
    def test_failed_turns_are_terminal_but_never_admissible(self):
        for reason in ("failed", "cancelled", "interrupted"):
            for method in ("turn/" + reason, "turn/completed"):
                with self.subTest(method=method, status=reason):
                    last = runtime.completed()
                    last["method"] = method
                    last["params"]["turn"] = {"status": reason}
                    result = collect_child_provenance(runtime.request(), [
                        runtime.child_started(), runtime.settings(), last])
                    self.assertTrue(result.child_completed)
                    self.assertTrue(result.parent_close_allowed)
                    self.assertFalse(result.admissible)
                    self.assertTrue(result.blockers)

    def test_settings_before_start_or_after_terminal_cannot_prove_route(self):
        for frames in ([runtime.child_started(),runtime.completed(),runtime.settings()],
                      [runtime.settings(),runtime.child_started(),runtime.completed()]):
            self.assertFalse(collect_child_provenance(runtime.request(), frames).admissible)

    def test_partial_corrections_never_erase_observed_conflicts(self):
        req = runtime.request(profile_id="madv2_think_astra_max", requested_effort="max")
        result = collect_child_provenance(req, [runtime.child_started(), runtime.settings(effort="low"),
                                              runtime.settings(model=None, effort="max"), runtime.completed()])
        self.assertFalse(result.admissible)
        self.assertIn("ROUTE_CONFLICT", result.blockers)

    def test_effort_aliases_cannot_hide_conflicting_settings(self):
        for first, second, prior in (("high", "low", []), ("low", "high", []),
                                     (None, "low", [runtime.settings()])):
            with self.subTest(effort=first, reasoning_effort=second):
                update = runtime.settings(effort=first)
                update["params"]["threadSettings"]["reasoning_effort"] = second
                result = collect_child_provenance(runtime.request(), [
                    runtime.child_started(), *prior, update, runtime.completed()])
                self.assertEqual(result.route_provenance.route_status, "ROUTE_MISMATCH")
                self.assertIn("ROUTE_CONFLICT", result.blockers)
                self.assertFalse(result.admissible)

    def test_matching_effort_aliases_and_single_alias_are_accepted(self):
        for value in ("high", None):
            with self.subTest(effort=value):
                update = runtime.settings(effort=value)
                update["params"]["threadSettings"]["reasoning_effort"] = "high"
                result = collect_child_provenance(runtime.request(), [
                    runtime.child_started(), update, runtime.completed()])
                self.assertTrue(result.admissible)

    def test_wrong_think_effort_and_unknown_profile_rejected(self):
        for profile in ("madv2_think_astra_max", "unknown"):
            with self.subTest(profile=profile), self.assertRaises(ContractError):
                runtime.request(profile_id=profile, requested_effort="low")

    def test_role_or_permission_mismatch_is_rejected(self):
        with self.assertRaises(ContractError):
            runtime.request(role="audit")
        with self.assertRaises(ContractError):
            runtime.request(sandbox_mode="read-only")

    def test_manifest_uses_role_model_effort_stage_and_sandbox(self):
        task = fixtures.manifest().task_templates[0]
        think = replace(task, role="think", stage="PRE_CONTRACT", D="D1",
                        requested_effort="max", sandbox_mode="read-only", write_set=())
        for change in (dict(requested_model="other"), dict(requested_effort="low"),
                       dict(sandbox_mode="workspace-write"), dict(stage="INTEGRATION"),
                       dict(D="D0")):
            with self.subTest(change=change), self.assertRaises(ContractError):
                replace(think, **change)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.s = StateStore(":memory:")
        self.addCleanup(self.s.close)
        self.m = fixtures.manifest()
        self.a, self.b = self.m.task_templates

    def op(self, op, *, actor="main", key=None, **payload):
        return handle(self.s, op, {"actor_id": actor, "payload": payload, "idempotency_key": key,
                                  **({"expected_revision": payload["expected_revision"]}
                                     if "expected_revision" in payload else {})})

    def dispatch(self):
        return self.op("dispatch-next", run_id="run-1")["data"]["items"]

    def init(self, *tasks):
        self.m = replace(self.m, task_templates=tasks or (self.a,))
        self.op("init", manifest=self.m.payload_without_hash())
        return self.dispatch()

    def start(self, item, attempt="attempt-1"):
        lease = item["lease"]
        self.ctx = {k: lease[k] for k in ("lease_id", "controller_epoch", "task_id", "fencing_token")}
        self.ctx["fencing_tokens"] = {x["namespace"]: x["fencing_token"] for x in item["leases"]}
        r = self.op("bind-start", **self.ctx, attempt_id=attempt)
        self.packet = replace(fixtures.ParallelV21Tests().packet("EXPLICIT_ROUTE_VERIFIED"),
                              manifest_hash=self.m.manifest_hash(), state_revision=r["entity_revision"],
                              attempt_id=attempt, lease_id=lease["lease_id"], hook_status="HOOK_ENFORCED")
        return r

    def pending(self, *, dependencies=False, revision="result", artifact="a"*64,
                route_kind="ROUTE_PROVENANCE", route_task="task-a", route_payload=None, handoff_route=None):
        self.start(self.init(self.a, self.b)[0] if dependencies else self.init()[0])
        if handoff_route:
            self.packet = replace(self.packet, route_provenance={**self.packet.route_provenance, **handoff_route})
        handed = self.op("handoff", **self.ctx, packet=self.packet.as_dict())
        self.assertTrue(handed["ok"])
        h = self.m.manifest_hash()
        index = EvidenceIndex(self.s)
        index.record(EvidenceRecord("ev-1", "run-1", "TEST_RECEIPT", "unittest", h, "base",
                                    revision, artifact, "unit", 0, "now", "local", "REDACTED", "task-a", {}))
        route = {"observed_model": "gpt-6.3-astra", "observed_effort": "high"}
        if route_payload is None:
            route_payload = fixtures.successful_route()
        index.record(EvidenceRecord("ev-route", "run-1", route_kind, "codex-runtime", h, None,
                                    "result", None, "route", 0, "now", "synthetic", "REDACTED", route_task, route_payload))
        receipt = AuditReceipt("audit-1", "audit", h, "task-a", "result", "d"*64, "PASS", "PASS",
                               "PASS", "EXPLICIT_ROUTE_VERIFIED", (), (), "PASS", dict(route,
                               hook_status="HOOK_ENFORCED", source="codex-runtime", evidence_refs=["ev-route"]),
                               "now", "main")
        self.attach = dict(self.ctx, receipt=receipt.as_dict(), expected_revision=handed["entity_revision"])

    def accept(self, **changes):
        return self.op("attach-receipt", actor="audit", **{**self.attach, **changes})

    def test_empty_or_partial_task_set_never_ready(self):
        with self.assertRaises(ContractError):
            replace(self.m, task_templates=())
        self.s.create_run(self.m)
        ok, blockers = Scheduler(self.s, LeaseStore(self.s)).can_ready_to_merge("run-1")
        self.assertFalse(ok)
        self.assertTrue(blockers)

    def test_one_writer_allows_independent_reader(self):
        other = replace(self.a, task_id="task-c", write_set=("src/c.py",), namespace=("ns-c",))
        reader = replace(self.b, dependency_ids=(), read_set=("src/b.py",))
        items = self.init(self.a, other, reader)
        self.assertEqual([item["task_id"] for item in items], ["task-a", "task-b"])
        epoch = self.s.current_controller_epoch()
        with self.assertRaises(LeaseError):
            LeaseStore(self.s).acquire("run-1", "task-c", "ns-c", "main", epoch)

    def test_conflicting_reader_and_writer_are_never_dispatched_together(self):
        reader = replace(self.b, dependency_ids=())
        self.assertEqual([x["task_id"] for x in self.init(self.a, reader)], ["task-a"])
        with self.assertRaises(LeaseError):
            LeaseStore(self.s).acquire("run-1","task-b","task:task-b","main",self.s.current_controller_epoch())

    def test_equivalent_path_spellings_cannot_race(self):
        for alias in ("src/", "src/./a.py", "src//a.py", "src/A.py"):
            with self.subTest(path=alias), closing(StateStore(":memory:")) as ledger:
                task = replace(self.b, dependency_ids=(), read_set=(alias,))
                m = replace(self.m, task_templates=(self.a, task))
                handle(ledger, "init", {"payload":{"manifest":m.payload_without_hash()}})
                items = handle(ledger, "dispatch-next", {"payload":{"run_id":"run-1"}})["data"]["items"]
                self.assertEqual([item["task_id"] for item in items], ["task-a"])
                with self.assertRaises(LeaseError):
                    LeaseStore(ledger).acquire("run-1","task-b","task:task-b","main",ledger.current_controller_epoch())
                with self.assertRaises(ContractError):
                    replace(m,task_templates=(task,),forbidden_paths=("src/a.py" if alias != "src/" else "src",))

    def test_explicit_workspace_root_accepts_relative_files_and_honors_exclusions(self):
        writer = replace(self.a, write_set=("./src/a.py",))
        reader = replace(self.b, read_set=("./src/a.py",))
        valid = replace(self.m, allowed_paths=(".",), read_paths=(".",), task_templates=(writer, reader))
        self.assertEqual(len(valid.task_templates), 2)
        for blocked in (".", "src/", "./src/a.py", "src//A.py"):
            with self.subTest(blocked=blocked), self.assertRaises(ContractError):
                replace(valid, forbidden_paths=(blocked,))
        with self.assertRaises(ContractError):
            replace(valid, task_templates=(replace(writer,write_set=("./secrets/file",)),))

    def test_reader_first_blocks_overlapping_writer(self):
        first = replace(self.b, task_id="task-0", dependency_ids=(), read_set=("src",))
        self.assertEqual([x["task_id"] for x in self.init(self.a, first)], ["task-0"])

    def test_cancel_revokes_and_stop_confirmation_frees_writer(self):
        other = replace(self.a, task_id="task-c", write_set=("src/c.py",), namespace=("ns-c",))
        item = self.init(self.a, other)[0]
        self.start(item)
        self.assertTrue(self.op("cancel", **self.ctx)["ok"])
        epoch = self.ctx["controller_epoch"]
        with self.assertRaises(LeaseError):
            self.op("heartbeat", lease_id=self.ctx["lease_id"], controller_epoch=epoch,
                    fencing_token=self.ctx["fencing_token"], expected_revision=0)
        self.assertFalse(self.dispatch())
        row = self.op("status",run_id="run-1")["data"]["leases"][0]
        self.assertEqual(row["status"],"REVOKED")
        key = row["lease_id"]
        self.op("confirm-stop",task_id="task-a",controller_epoch=epoch,
                fencing_tokens={key:row["fencing_token"]},expected_revisions={key:row["revision"]},
                stop_evidence={key:"worker stopped"})
        self.assertEqual(self.dispatch()[0]["task_id"], "task-c")

    def test_disjoint_writers_run_in_sequence(self):
        other = replace(self.a, task_id="task-c", write_set=("src/c.py",), namespace=("ns-c",))
        self.b = other
        self.pending(dependencies=True)
        self.assertTrue(self.accept()["ok"])
        self.assertEqual([item["task_id"] for item in self.dispatch()], ["task-c"])

    def test_early_integration_check_preserves_pending_dependencies(self):
        self.pending(dependencies=True)
        before = self.s.get_run("run-1")
        self.assertFalse(self.op("integrate-check", run_id="run-1")["ok"])
        self.assertEqual(before, self.s.get_run("run-1"))
        self.assertTrue(self.accept()["ok"])
        self.assertEqual(self.dispatch()[0]["task_id"], "task-b")

    def test_frozen_task_rejects_other_valid_profile_at_runtime(self):
        self.init()
        req = runtime.request(task_id="task-a", profile_id="madv2_audit_a0_astra_high")
        with self.assertRaises(ContractError):
            self.op("runtime-gate", request=req.__dict__,
                    events=[runtime.child_started(), runtime.settings(), runtime.completed()])

    def test_wrong_role_with_same_effort_is_not_evidence(self):
        req = runtime.request(task_id="task-a", profile_id="madv2_audit_a0_astra_high",
                              hook_status="HOOK_ENFORCED")
        data = collect_child_provenance(req, [runtime.child_started(), runtime.settings(), runtime.completed()])
        self.assertTrue(data.admissible)
        self.pending(route_payload=data.as_dict())
        with self.assertRaises(ContractError):
            self.accept()

    def test_conflicting_handoff_effort_prevents_acceptance(self):
        self.pending(handoff_route={"observed_effort": "low"})
        with self.assertRaises(ContractError):
            self.accept()
        self.assertFalse(self.op("integrate-check", run_id="run-1")["ok"])

    def test_conflicting_handoff_model_prevents_acceptance(self):
        self.pending(handoff_route={"observed_model": "other"})
        with self.assertRaises(ContractError):
            self.accept()

    def test_consistent_handoff_and_independent_route_can_pass(self):
        self.pending(handoff_route=fixtures.successful_route()["route_provenance"])
        self.assertEqual(self.accept()["data"]["state"], "ACCEPTED")

    def test_route_fragment_is_not_a_completed_dispatch(self):
        self.pending(route_payload=fixtures.successful_route()["route_provenance"])
        with self.assertRaises(ContractError):
            self.accept()

    def test_failed_runtime_gate_cannot_be_presented_as_successful(self):
        data = fixtures.successful_route()
        data["lifecycle"] = "CHILD_UNSUCCESSFUL"
        self.pending(route_payload=data)
        with self.assertRaises(ContractError):
            self.accept()

    def test_evidence_distinguishes_task_ids_and_secret_prefixes(self):
        row = EvidenceRecord("ev-1", "run-1", "ROUTE_PROVENANCE", "codex-runtime", self.m.manifest_hash(),
                             "base", "result", None, "read task-a", 0, "now", "synthetic", "REDACTED",
                             "task-a", fixtures.successful_route())
        with self.assertRaises(ContractError):
            replace(row, payload={"key":"sk-dummy"})

    def test_direct_run_transition_cannot_freeze_pending_work(self):
        self.init()
        run = self.s.get_run("run-1")
        with self.assertRaises(StateError):
            self.s.transition_run("run-1",run["revision"],"EVIDENCE_COLLECTION","main","check",{},
                                  self.s.current_controller_epoch(),self.m.manifest_hash())
        self.assertEqual(self.s.get_run("run-1"),run)

    def test_handoff_accepts_task_name_but_not_key_prefix(self):
        p = fixtures.ParallelV21Tests().packet()
        self.assertTrue(replace(p,assumptions=("only task-a applies",)))
        with self.assertRaises(ContractError):
            replace(p,assumptions=("sk-dummy",))

    def test_stale_test_revision(self):
        self.pending(revision="old")
        with self.assertRaises(ContractError):
            self.accept()

    def test_stale_test_artifact(self):
        self.pending(artifact="f"*64)
        with self.assertRaises(ContractError):
            self.accept()

    def test_wrong_route_evidence_kind(self):
        self.pending(route_kind="USER_DECISION")
        with self.assertRaises(ContractError):
            self.accept()

    def test_unscoped_route_evidence(self):
        self.pending(route_task=None)
        with self.assertRaises(ContractError):
            self.accept()

    def test_attempt_cannot_be_replaced_by_handoff(self):
        self.start(self.init()[0])
        packet = replace(self.packet, attempt_id="attempt-2")
        with self.assertRaises(ContractError):
            self.op("handoff", **self.ctx, attempt_id="attempt-2", packet=packet.as_dict())

    def test_guard_hold_is_not_silently_dropped(self):
        self.start(self.init()[0])
        for guard in ("BLOCK", "NEEDS_USER_DECISION"):
            response = self.op("handoff", **self.ctx, packet=replace(self.packet, guard_decision=guard).as_dict())
            self.assertFalse(response["ok"])

    def test_wrong_signer_cannot_attach(self):
        self.pending()
        with self.assertRaises(ContractError):
            self.op("attach-receipt", actor="main", **self.attach)
        self.assertEqual(self.s.list_receipts("task-a"), [])

    def test_receipt_fence_revision_and_replay(self):
        self.pending()
        for err, change in [(LeaseError, dict(fencing_token=99)), (StaleRevision, dict(expected_revision=1))]:
            with self.assertRaises(err):
                self.accept(**change)
            self.assertEqual(self.s.get_task("task-a")["state"], "AUDIT_PENDING")
            self.assertEqual(self.s.list_receipts("task-a"), [])
        first = self.accept(key="same")
        self.assertEqual(first, self.accept(key="same"))
        self.assertEqual(len(self.s.list_receipts("task-a")), 1)
        self.assertEqual(self.op("integrate-check", run_id="run-1")["data"]["state"], "READY_TO_MERGE")

    def test_receipt_needs_explicit_actor_revision_and_lease(self):
        self.pending()
        for field in ("expected_revision", "lease_id", "actor_id"):
            req = dict(self.attach)
            req.pop(field,None)
            args = {} if field == "actor_id" else {"actor_id":"audit"}
            with self.subTest(field=field), self.assertRaises((ContractError, StateError)):
                handle(self.s, "attach-receipt", dict(payload=req, **args))
        self.assertFalse(self.s.list_receipts("task-a"))

    def test_audit_reject_forces_rework_on_a_new_result(self):
        self.pending()
        rejection = dict(self.attach["receipt"], audit_id="reject", decision="REJECT",
                         behavior_result="FAIL",required_corrections=["correct result"])
        self.assertEqual(self.accept(receipt=rejection)["data"]["state"],"HELD")
        with self.assertRaises(StateError):
            self.accept()
        self.assertTrue(self.op("retry",task_id="task-a",reason="correction")["ok"])
        self.start(self.dispatch()[0], "attempt-2")
        with self.assertRaisesRegex(ContractError,"new result revision"):
            self.op("handoff",**self.ctx,packet=self.packet.as_dict())
        fixed = replace(self.packet,result_revision="fixed")
        self.assertTrue(self.op("handoff",**self.ctx,packet=fixed.as_dict())["ok"])
        with self.assertRaises(ContractError):
            self.accept()

    def test_hold_allows_resubmission_after_supplying_evidence(self):
        self.pending()
        hold = dict(self.attach["receipt"], audit_id="hold", decision="HOLD")
        result = self.accept(receipt=hold)["data"]
        self.assertEqual(result["state"],"AUDIT_PENDING")
        with self.assertRaises(StaleRevision):
            self.accept()
        self.assertTrue(self.accept(expected_revision=result["revision"])["ok"])

    def test_receipt_rollback_after_insert(self):
        self.pending()
        with patch.object(self.s, "_event", side_effect=RuntimeError("write failure")):
            with self.assertRaises(RuntimeError):
                self.accept()
        self.assertEqual(self.s.list_receipts("task-a"), [])
        self.assertEqual(self.s.get_task("task-a")["state"], "AUDIT_PENDING")
        self.assertTrue(self.accept()["ok"])

    def test_no_direct_acceptance_without_receipt(self):
        self.pending()
        task = self.s.get_task("task-a")
        with self.assertRaises((ContractError, StateError)):
            self.s.transition_task("task-a", task["revision"], "ACCEPTED", "main", "skip",
                                   lease_id=task["lease_id"], controller_epoch=self.ctx["controller_epoch"],
                                   fencing_token=self.ctx["fencing_token"], manifest_hash=self.m.manifest_hash())

    def test_expire_confirm_redispatch_and_accept_new_bundle(self):
        item = self.init(replace(self.a, namespace=("ns-a", "ns-extra")))[0]
        self.start(item)
        with patch("time.time", return_value=item["lease"]["expires_at"] + 1):
            self.assertEqual(self.op("recover")["data"]["expired"], 2)
            self.assertFalse(self.dispatch())
            leases = self.op("status", run_id="run-1")["data"]["leases"]
            ids = {row["lease_id"]: row["revision"] for row in leases}
            tokens = {row["lease_id"]: row["fencing_token"] for row in leases}
            stop = dict(task_id="task-a", controller_epoch=self.ctx["controller_epoch"],
                        fencing_tokens=tokens, expected_revisions=ids)
            with self.assertRaises(LeaseError):
                self.op("confirm-stop", **stop, stop_evidence={})
            self.op("confirm-stop", **stop, stop_evidence={k:"worker stopped" for k in ids})
            fresh = self.dispatch()[0]
            self.assertNotIn(fresh["lease"]["lease_id"], ids)
            self.assertTrue(self.start(fresh, "attempt-2")["ok"])
            self.assertTrue(self.op("handoff", **self.ctx, packet=self.packet.as_dict())["ok"])

    def test_heartbeat_renews_only_current_leases(self):
        item = self.init()[0]
        self.start(item)
        args = {k: self.ctx[k] for k in ("lease_id", "fencing_token", "controller_epoch")}
        with patch("time.time", return_value=item["lease"]["expires_at"] - 20):
            updated = self.op("heartbeat", **args, expected_revision=0)
            self.assertGreater(updated["data"]["expires_at"], item["lease"]["expires_at"])
            with self.assertRaises(LeaseError):
                self.op("heartbeat", **args, expected_revision=0)


class NotificationTests(unittest.TestCase):
    def test_waits_are_separate_minimal_and_do_not_suppress_terminal_retry(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(notify,"load_sendkey",return_value="stub"), \
                patch.object(notify,"send_notification",side_effect=[True, True, False]) as send, \
                patch.object(terminal,"_run_notifier",return_value=(True, "ok")) as retry, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            root = Path(folder)
            terminal.register_active_session("test", "local-id", root)
            args = ["--task-id","local-id","--state-dir",folder,"--retries","1"]
            for event in ("ask-1", "ask-1", "ask-2"):
                self.assertEqual(notify.main(args + ["--status","waiting","--wait-id",event,
                    "--message","private question","--project","private project","--title","private",
                    "--short","private","--verification","private"]), 0)
            self.assertEqual(send.call_count, 2)
            self.assertNotIn("private", repr(send.call_args_list))
            self.assertNotIn("ask-", repr(send.call_args_list))
            self.assertEqual(notify.main(args+["--status","done","--verification","ok"]), 1)
            terminal.handle({"hook_event_name":"Stop","session_id":"test"},root)
            self.assertEqual(retry.call_count,1)
            self.assertEqual(retry.call_args.args[0]["status"],"done")
            self.assertEqual(notify.main(args+["--status","done","--verification","ok"]), 0)
            self.assertEqual(send.call_count,3)

    def test_interruption_does_not_copy_working_directory(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(terminal,"_run_notifier",return_value=(True,"ok")) as send:
            terminal.register_active_session("session","local-id",Path(folder))
            terminal.handle({"hook_event_name":"Interrupt","session_id":"session",
                             "cwd":"C:/project/PRIVATE_QUESTION"},Path(folder))
            self.assertEqual(send.call_args.args[0]["project"],"Codex")

    def test_status_specific_default_message(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(notify.main(["--status","done","--verification","ok","--dry-run"]),0)
        self.assertNotIn("stopped", output.getvalue())

    def test_wait_requires_distinct_event_key(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(notify.main(["--status","waiting","--task-id","a","--dry-run"]),2)
            self.assertEqual(notify.main(["--status","waiting","--wait-id","w","--dry-run"]),2)


if __name__ == "__main__":
    unittest.main()
