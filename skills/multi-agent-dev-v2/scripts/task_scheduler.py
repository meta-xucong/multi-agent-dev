#!/usr/bin/env python3
"""Deterministic dependency scheduler; only the controller calls write methods."""
from __future__ import annotations
import json
from typing import Any
from lease_store import LeaseStore, LeaseError, conflicts
from state_store import StateStore, StateError

_ACTIVE={"LEASED","RUNNING","CHECKPOINTED","WAITING_HANDOFF","AUDIT_PENDING"}

class Scheduler:
    def __init__(self, state: StateStore, leases: LeaseStore): self.state,self.leases=state,leases
    def ready(self, run_id: str) -> list[dict[str,Any]]:
        run=self.state.get_run(run_id)
        if not run: raise StateError("unknown run")
        if run["state"] not in {"DISPATCHABLE","RUNNING"}:
            raise StateError("run is not dispatchable")
        tasks=self.state.list_tasks(run_id); by={t["task_id"]:t for t in tasks}
        active_items=[t for t in tasks if t["state"] in _ACTIVE]
        active=len(active_items)
        manifest=json.loads(run["manifest_json"]); limit=min(int(manifest.get("concurrency_limit",2)),int(manifest.get("total_agent_limit",4)))
        if active>=limit: return []
        reserved = [t["spec"] for t in active_items]
        ready=[]
        for item in tasks:
            if item["state"] not in {"PLANNED","RETRYABLE"}: continue
            deps=item["spec"].get("dependency_ids",[])
            if not all(d in by and by[d]["state"]=="ACCEPTED" for d in deps): continue
            if any(conflicts(item["spec"], held) for held in reserved):
                continue
            ready.append(item)
            reserved.append(item["spec"])
            if len(ready)>=max(0,limit-active): break
        return ready

    def dispatch_next(self, run_id: str, owner: str, controller_epoch: int) -> list[dict[str,Any]]:
        results=[]
        for item in self.ready(run_id):
            namespaces=item["spec"].get("namespace") or ["task:"+item["task_id"]]
            try:
                bundle=self.leases.acquire_many(run_id,item["task_id"],namespaces,owner,controller_epoch)
            except LeaseError:
                continue
            results.append({"task_id":item["task_id"],"lease":bundle[0],"leases":bundle,"spec":item["spec"]})
        return results

    def can_ready_to_merge(self, run_id: str) -> tuple[bool,list[str]]:
        return self.state.can_ready_to_merge(run_id)
