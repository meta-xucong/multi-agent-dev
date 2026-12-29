"""Single route policy for Main, role markers, controller tasks and live requests."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import tomllib


class ContractError(ValueError):
    pass


MODEL = "gpt-6.3-astra"
MAIN_EFFORT = "max"
IMPLEMENTATION = {"I0": "low", "I1": "high", "I2": "xhigh", "I3": "max"}
AUDIT = {"A0": "high", "A1": "xhigh", "A2": "max"}


@dataclass(frozen=True)
class Route:
    role: str
    effort: str
    sandbox_mode: str = "read-only"
    tier: str = ""
    stage: str = ""
    model: str = MODEL

    @property
    def profile_id(self):
        suffix = "_" + self.tier.lower() if self.tier else ""
        return f"madv2_{self.role}{suffix}_astra_{self.effort}"

    def check_template(self):
        if self.role not in {"think", "execute", "audit"}:
            return
        path = Path(__file__).resolve().parents[1] / "profiles" / (self.profile_id + ".toml")
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ContractError(f"cannot load profile {self.profile_id}") from exc
        keys = ("name", "model", "model_reasoning_effort", "sandbox_mode")
        if tuple(data.get(k) for k in keys) != (self.profile_id, self.model, self.effort, self.sandbox_mode):
            raise ContractError(f"profile disagrees with policy: {self.profile_id}")


ROUTES = (
    Route("main", MAIN_EFFORT, "host"),
    Route("integrate", MAIN_EFFORT, "workspace-write", stage="INTEGRATION"),
    Route("think", "max", stage="PRE_CONTRACT"),
    Route("scope_monitor", "high"),
    Route("plan", "high"),
    Route("test", "high", stage="INTEGRATION"),
    *(Route("execute", effort, "workspace-write", tier, "CONTRACT_FROZEN")
      for tier, effort in IMPLEMENTATION.items()),
    *(Route("audit", effort, "read-only", tier, "VERSION_FROZEN")
      for tier, effort in AUDIT.items()),
    *(Route("guard", effort, "read-only", tier) for tier, effort in AUDIT.items()),
)
BY_PROFILE = {r.profile_id: r for r in ROUTES}
BY_ROLE = {(r.role, r.tier): r for r in ROUTES}


def route_for(role, tier=""):
    route = BY_ROLE.get((role, tier))
    if not route:
        raise ContractError("unknown role or tier")
    route.check_template()
    return route


def task_route(role, implementation, audit_risk):
    tier = implementation if role == "execute" else audit_risk if role in {"audit", "guard"} else ""
    return route_for(role, tier)


def check_task(task):
    route = task_route(task.role, task.I, task.A)
    if (task.requested_model, task.requested_effort, task.sandbox_mode) != (
            route.model, route.effort, route.sandbox_mode):
        raise ContractError("task model, effort or sandbox disagrees with role policy")
    if route.stage and task.stage != route.stage:
        raise ContractError("task stage disagrees with role policy")
    if task.role in {"think", "execute", "audit"} and task.D != ("D1" if task.role == "think" else "D0"):
        raise ContractError("task design stage disagrees with role policy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=sorted({r.role for r in ROUTES}))
    parser.add_argument("tier", nargs="?", default="")
    parser.add_argument("--observed-model")
    parser.add_argument("--observed-effort")
    args = parser.parse_args()
    try:
        route = route_for(args.role, args.tier)
    except ContractError as exc:
        parser.error(str(exc))
    observed = (args.observed_model, args.observed_effort)
    required = (route.model, route.effort)
    mismatch = any(value and value != expected for value, expected in zip(observed, required))
    status = "mismatch" if mismatch else "match" if all(observed) else "unverified"
    print(json.dumps(dict(asdict(route), profile_id=route.profile_id, observation=status)))
    return 1 if mismatch else 0


if __name__ == "__main__":
    raise SystemExit(main())
