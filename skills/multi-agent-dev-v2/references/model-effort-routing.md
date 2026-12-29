# Optional model and effort routing

Use only for requested route selection or the optional V2.2 controller workflow. This table is not a default requirement for ordinary implementation. The parent `SKILL.md` Scope discipline controls, and missing route evidence does not block unrelated work.

Resolve requests with [role_policy.py](../scripts/role_policy.py). The requested route is data in the TaskSpec. It is not proof of runtime use. A live runtime result must separately provide observed model and effort; otherwise the route status is ROUTE_UNVERIFIED.

| Responsibility | Default route |
| --- | --- |
| Main session / integration | gpt-6.3-astra / max |
| Scope monitor | gpt-6.3-astra / high |
| Controller state machine | no LLM |
| Controller plan suggestion | gpt-6.3-astra / high |
| Think | gpt-6.3-astra / max |
| Execute I0 | gpt-6.3-astra / low |
| Execute I1 | gpt-6.3-astra / high |
| Execute I2 | gpt-6.3-astra / xhigh |
| Execute I3 | gpt-6.3-astra / max |
| Test | gpt-6.3-astra / high |
| Semantic Guard A0/A1/A2 | gpt-6.3-astra / high, xhigh, max |
| Independent Audit A0/A1/A2 | gpt-6.3-astra / high, xhigh, max |

A requested model or effort may be changed only by a new manifest revision. Observed mismatch is ROUTE_MISMATCH and requires a gate hold.
