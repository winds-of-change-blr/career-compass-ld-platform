"""Field-level RBAC views (DPDP purpose limitation + HR governance). Every access is written to access_audit."""

from __future__ import annotations

import json

from ..common import load_yaml, now_iso
from ..stage3_storage.stores import oltp

POLICY = load_yaml("rbac_policy.yaml")


def view(bundle: dict, role: str) -> dict:
    pol = POLICY["roles"][role]
    allowed, masked, out, denied = set(pol.get("allow", [])), set(pol.get("mask", [])), {}, []
    for k, v in bundle.items():
        if k in allowed:
            out[k] = v
        elif k in masked:
            out[k] = "[MASKED - summary only for this role]"
        else:
            denied.append(k)
    con = oltp()
    con.execute(
        "insert into access_audit(actor_role, pid, fields_returned, fields_denied, at) values (?,?,?,?,?)",
        (role, bundle.get("_pid"), json.dumps(sorted(out)), json.dumps(sorted(denied)), now_iso()),
    )
    con.commit()
    con.close()
    return {
        "role": role,
        "visible": sorted(out),
        "masked": sorted(k for k in out if out[k] == "[MASKED - summary only for this role]"),
        "denied": sorted(denied),
    }
