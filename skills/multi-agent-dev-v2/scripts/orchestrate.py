#!/usr/bin/env python3
"""Controller-only V2.2 orchestration CLI; stdin/stdout are one-line JSON."""
from __future__ import annotations
import argparse, json, sys, tempfile, uuid
from pathlib import Path
from parallel_manifest import ContractError, parse_manifest, validate_fs_paths, strict_loads
from state_store import StateStore, StateError, StaleRevision, IdempotencyConflict, LeaseError
from lease_store import LeaseStore
from role_policy import task_route
from task_scheduler import Scheduler
from semantic_guard import packet_from_dict, inspect_handoff
from handoff_contract import HandoffPacket
from evidence_index import EvidenceIndex, EvidenceRecord
from runtime_dispatch import RuntimeDispatchRequest, collect_child_provenance

EXIT={"ok":0,"schema":2,"conflict":3,"gate":4,"internal":5}
def reply(ok: bool, code: str, data=None, entity_revision=None, evidence_refs=None):
    return {"ok":ok,"code":code,"entity_revision":entity_revision,"data":data,"evidence_refs":evidence_refs or []}

def handle(state: StateStore, op: str, request: dict):
    payload=request.get("payload") or {}; actor=request.get("actor_id","main"); idem=request.get("idempotency_key")
    if op=="runtime-gate":
        runtime_request=RuntimeDispatchRequest(**(payload.get("request") or {}))
        task = state.get_task(runtime_request.task_id)
        if task:
            spec = task["spec"]
            expected = task_route(spec["role"], spec["I"], spec["A"])
            if runtime_request.profile_id != expected.profile_id:
                raise ContractError("dispatch profile conflicts with the frozen task")
        result=collect_child_provenance(runtime_request,payload.get("events") or [])
        return reply(result.admissible,"OK" if result.admissible else "GATE_HOLD",result.as_dict(),evidence_refs=list(result.evidence_refs))
    if op=="init":
        raw_manifest=payload.get("manifest",payload); manifest=parse_manifest(raw_manifest)
        if payload.get("workspace_root"): validate_fs_paths(payload["workspace_root"],list(manifest.allowed_paths)+list(manifest.read_paths))
        state.create_run(manifest,idem)
        if not state.list_tasks(manifest.run_id): state.add_tasks(manifest.run_id,[manifest.runtime_task(t.task_id) for t in manifest.task_templates])
        run=state.get_run(manifest.run_id)
        init_epoch=state.acquire_controller(actor)
        if run["state"]=="INTAKE":
            for next_state in ("DESIGN_PENDING","SCOPE_FROZEN","DISPATCHABLE"):
                run=state.transition_run(manifest.run_id,run["revision"],next_state,actor,"manifest_frozen",{},init_epoch,manifest.manifest_hash())
        run=dict(state.get_run(manifest.run_id)); run["manifest_hash"]=manifest.manifest_hash(); return reply(True,"OK",run,run["revision"],["manifest:"+run["manifest_hash"]])
    if op == "record-evidence":
        stored = EvidenceIndex(state).record(EvidenceRecord(**payload["evidence"]))
        return reply(True, "OK", stored)
    if op == "heartbeat":
        updated = LeaseStore(state).heartbeat(
            payload["lease_id"], request.get("expected_revision", payload.get("expected_revision")),
            actor, request.get("controller_epoch", payload.get("controller_epoch")), payload["fencing_token"])
        return reply(True, "OK", updated, updated["revision"])
    if op == "confirm-stop":
        result = LeaseStore(state).confirm_stop_bundle(
            payload["task_id"], payload["stop_evidence"], actor,
            request.get("controller_epoch", payload.get("controller_epoch")),
            payload["fencing_tokens"], payload["expected_revisions"])
        return reply(True, "OK", result)
    if op=="plan":
        added=state.add_tasks(payload["run_id"],payload["task_specs"],idem); return reply(True,"OK",added)
    if op=="dispatch-next":
        takeover=bool(request.get("takeover") or payload.get("takeover"))
        epoch=int(request["controller_epoch"]) if request.get("controller_epoch") is not None else state.acquire_controller(actor,takeover=takeover)
        run=state.get_run(payload["run_id"])
        if run["state"]=="DISPATCHABLE": state.transition_run(payload["run_id"],run["revision"],"RUNNING",actor,"dispatch_started",{},epoch,run["manifest_hash"])
        leases=LeaseStore(state); items=Scheduler(state,leases).dispatch_next(payload["run_id"],actor,epoch); return reply(True,"OK",{"controller_epoch":epoch,"items":items})
    if op in {"bind-start","checkpoint","handoff","cancel"}:
        task_id=payload["task_id"]; task=state.get_task(task_id)
        if not task: raise StateError("unknown task")
        expected=int(request.get("expected_revision",payload.get("expected_revision",task["revision"])))
        epoch=request.get("controller_epoch",payload.get("controller_epoch")); fence=payload.get("fencing_token"); fences=payload.get("fencing_tokens") or payload.get("lease_fencing_tokens")
        if payload.get("lease_id") and (epoch is None or fence is None): raise ContractError("controller epoch and fencing token are required")
        manifest_hash=task["spec"].get("manifest_hash")
        last = task.get("result") or {}
        bound_attempt = last.get("attempt_id") or last.get("packet", {}).get("attempt_id")
        if op == "bind-start":
            attempt_id = payload.get("attempt_id") or bound_attempt or "attempt-1"
        else:
            attempt_id = bound_attempt or "attempt-1"
            if payload.get("attempt_id", attempt_id) != attempt_id:
                raise ContractError("operation does not match the bound attempt")
        value = {**payload, "attempt_id":attempt_id}
        if op=="handoff":
            packet=packet_from_dict(payload["packet"]); run=state.get_run(task["run_id"])
            fences=fences or packet.lease_fencing_tokens
            required_namespaces=list(task["spec"].get("namespace") or ["task:"+task_id])
            if len(required_namespaces)>1 and (not fences or set(fences)!=set(required_namespaces)): raise ContractError("multi-namespace handoff requires complete fencing bundle")
            if packet.task_id!=task_id or packet.run_id!=task["run_id"]: raise ContractError("handoff task or run binding mismatch")
            if packet.manifest_hash!=run["manifest_hash"] or packet.lease_id!=payload.get("lease_id") or packet.lease_id!=task.get("lease_id"): raise ContractError("handoff manifest or lease binding mismatch")
            if packet.base_revision != json.loads(run["manifest_json"])["base_revision"]:
                raise ContractError("handoff base revision mismatch")
            if packet.state_revision!=expected: raise StaleRevision("handoff state revision mismatch")
            if packet.attempt_id!=attempt_id: raise ContractError("handoff attempt binding mismatch")
            for row in state.list_receipts(task_id):
                if (row["decision"] == "REJECT" or json.loads(row["receipt_json"])["required_corrections"]):
                    if row["result_revision"] == packet.result_revision:
                        raise ContractError("rework requires a new result revision")
            if set(packet.changed_paths)-set(task["spec"].get("write_set",())): raise ContractError("handoff changed path escapes frozen write_set")
            frozen_packet=HandoffPacket(**{**packet.__dict__,"write_set":tuple(task["spec"].get("write_set",())),"lease_fencing_tokens":dict(fences) if fences else packet.lease_fencing_tokens})
            guard=inspect_handoff(frozen_packet,run["manifest_hash"],int(payload.get("retry_count",0))); value={"packet":frozen_packet.as_dict(),"guard":guard.as_dict()}
            if guard.decision in {"BLOCK","NEEDS_USER_DECISION"}: return reply(False,"GATE_HOLD",value,task["revision"],list(packet.evidence_refs))
            raw_idem={"operation":"handoff","payload":payload,"actor_id":actor,"expected_revision":expected,"controller_epoch":epoch}
            if idem:
                replay=state.replay_idempotency(idem,raw_idem)
                if replay is not None:
                    replay_data={"task_id":task_id,"state":replay["state"],"revision":replay["revision"],"handoff":replay.get("handoff",value),"transition":replay}
                    return reply(True,"OK",replay_data,replay.get("revision"),list(packet.evidence_refs))
            current=task["state"]
            chains={"RUNNING":["CHECKPOINTED","WAITING_HANDOFF","AUDIT_PENDING"],"CHECKPOINTED":["WAITING_HANDOFF","AUDIT_PENDING"],"WAITING_HANDOFF":["AUDIT_PENDING"]}
            chain=chains.get(current)
            if not chain: raise StateError("handoff requires a non-terminal task state")
            result=state.transition_task_chain(task_id,expected,chain,actor,"handoff",value,idem,raw_idem,payload.get("lease_id"),int(epoch) if epoch is not None else None,int(fence) if fence is not None else None,manifest_hash,fences)
            return reply(True,"OK",{"task_id":task_id,"state":result["state"],"revision":result["revision"],"handoff":value,"transition":result},result["revision"],list(packet.evidence_refs))
        new_state={"bind-start":"RUNNING","checkpoint":"CHECKPOINTED","cancel":"CANCELLED"}[op]
        result=state.transition_task(task_id,expected,new_state,actor,op,value,idem,payload.get("lease_id"),"none",int(epoch) if epoch is not None else None,int(fence) if fence is not None else None,manifest_hash,fences); return reply(True,"OK",result,result["revision"],payload.get("evidence_refs",[]))
    if op == "attach-receipt":
        receipt = payload["receipt"]
        if receipt["target_task_id"] != payload["task_id"]:
            raise ContractError("audit task binding mismatch")
        result = state.store_audit_receipt(
            receipt, idem, actor=request.get("actor_id"), expected_revision=request.get("expected_revision", payload.get("expected_revision")),
            controller_epoch=request.get("controller_epoch", payload.get("controller_epoch")),
            fencing_token=payload.get("fencing_token"), lease_id=payload.get("lease_id"),
            fencing_tokens=payload.get("fencing_tokens") or payload.get("lease_fencing_tokens"))
        ok = result["state"] == "ACCEPTED"
        return reply(ok, "OK" if ok else "GATE_HOLD", result, result["revision"],
                     payload.get("evidence_refs", []) if ok else receipt["findings"])
    if op=="retry":
        task=state.get_task(payload["task_id"])
        if not task: raise StateError("unknown task")
        attempts=int(state.db.execute("SELECT COUNT(*) AS n FROM attempts WHERE task_id=?",(task["task_id"],)).fetchone()["n"])
        attempt_id=payload.get("attempt_id") or ("retry-"+uuid.uuid4().hex if not idem else "retry-"+idem)
        retry_payload={"task_id":task["task_id"],"actor":actor,"reason":payload.get("reason",""),"evidence_refs":list(payload.get("evidence_refs",[])),"attempt_id":attempt_id,"controller_epoch":request.get("controller_epoch"),"fencing_token":payload.get("fencing_token"),"manifest_hash":task["spec"].get("manifest_hash"),"fencing_tokens":payload.get("fencing_tokens") or payload.get("lease_fencing_tokens")}
        replay=state.replay_idempotency(idem,retry_payload)
        if replay is not None: return reply(True,"OK",replay,replay.get("revision"),payload.get("evidence_refs",[]))
        max_retries=int(task["spec"].get("max_retries",0))
        if attempts>=max_retries: return reply(False,"GATE_HOLD",{"reason":"BUDGET_EXHAUSTED","attempts":attempts},task["revision"])
        if attempts and not payload.get("evidence_refs"): return reply(False,"GATE_HOLD",{"reason":"RETRY_WITHOUT_NEW_EVIDENCE"},task["revision"])
        result=state.retry_task(task["task_id"],actor,payload.get("reason",""),payload.get("evidence_refs",[]),attempt_id,idem,request.get("controller_epoch"),payload.get("fencing_token"),task["spec"].get("manifest_hash"),payload.get("fencing_tokens") or payload.get("lease_fencing_tokens"))
        return reply(True,"OK",result,result["revision"],payload.get("evidence_refs",[]))
    if op=="status":
        run=state.get_run(payload["run_id"]); return reply(True,"OK",{"run":run,"tasks":state.list_tasks(payload["run_id"]),"leases":LeaseStore(state).outstanding(payload["run_id"])},run["revision"] if run else None)
    if op=="recover":
        count=LeaseStore(state).expire(); return reply(True,"OK",{"expired":count})
    if op=="integrate-check":
        run=state.get_run(payload["run_id"])
        if not run: raise StateError("unknown run")
        if run["state"] not in {"RUNNING","EVIDENCE_COLLECTION"}:
            return reply(False,"GATE_HOLD",{"ready":False,"blockers":["run:"+run["state"]]},run["revision"])
        ok,blockers=Scheduler(state,LeaseStore(state)).can_ready_to_merge(payload["run_id"]); run_manifest_hash=run["manifest_hash"]
        if not ok:
            return reply(False, "GATE_HOLD", {"ready": False, "blockers": blockers}, run["revision"])
        epoch=int(request["controller_epoch"]) if request.get("controller_epoch") is not None else state.acquire_controller(actor,takeover=bool(payload.get("takeover")))
        if run["state"]=="RUNNING": run=state.transition_run(payload["run_id"],run["revision"],"EVIDENCE_COLLECTION",actor,"evidence_collection_started",{},epoch,run_manifest_hash)
        if ok and run["state"]=="EVIDENCE_COLLECTION": result=state.transition_run(payload["run_id"],run["revision"],"READY_TO_MERGE",actor,"all_required_tasks_accepted",{},epoch,run_manifest_hash); return reply(True,"OK",result,result["revision"])
        return reply(ok,"OK" if ok else "GATE_HOLD",{"ready":ok,"blockers":blockers},run["revision"])
    raise ContractError("unknown operation")

def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("operation",choices=["init","plan","dispatch-next","bind-start","checkpoint","handoff","attach-receipt","retry","status","cancel","recover","integrate-check","runtime-gate","record-evidence","heartbeat","confirm-stop"]); parser.add_argument("--state-dir",default="")
    args=parser.parse_args(argv)
    try:
        request=strict_loads(sys.stdin.read().strip() or "{}")
        if not isinstance(request,dict): raise ContractError("request must be an object")
    except (TypeError,json.JSONDecodeError,ContractError) as exc: print(json.dumps(reply(False,"SCHEMA",{"error":str(exc)}),separators=(",",":"))); return EXIT["schema"]
    state_path=Path(args.state_dir or (Path(tempfile.gettempdir())/"multi-agent-dev-v2"/"state.sqlite3")); state=StateStore(state_path)
    try: result=handle(state,args.operation,request); print(json.dumps(result,ensure_ascii=False,separators=(",",":"))); return EXIT["ok"] if result["ok"] else EXIT["gate"]
    except (ContractError,KeyError,TypeError,ValueError,json.JSONDecodeError) as exc: print(json.dumps(reply(False,"SCHEMA",{"error":str(exc)},None)),file=sys.stdout); return EXIT["schema"]
    except (StaleRevision,IdempotencyConflict,LeaseError) as exc: print(json.dumps(reply(False,"CONFLICT",{"error":str(exc)},None)),file=sys.stdout); return EXIT["conflict"]
    except (StateError,OSError) as exc: print(json.dumps(reply(False,"INTERNAL",{"error":str(exc)},None)),file=sys.stdout); return EXIT["internal"]
    finally: state.close()

if __name__=="__main__": raise SystemExit(main())
