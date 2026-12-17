"""In-memory Context Fabric (reference only). Production: a graph store with the same contract."""
from __future__ import annotations

import copy
from typing import Iterable

from .guardrail import content_hash, guardrail_ref
from .schemas import validate


class FabricError(Exception):
    pass


def _semver(v: str) -> tuple[int, int, int]:
    a, b, c = v.split(".")
    return int(a), int(b), int(c)


class ContextFabric:
    def __init__(self) -> None:
        self.definitions: dict[str, dict] = {}            # data node definitions
        self.values: dict[tuple[str, str | None], dict] = {}  # (node_id, entity_ref) -> value record
        self.guardrails: dict[str, list[dict]] = {}       # node_id -> all versions (immutable)
        self.edges: list[tuple[str, str, str]] = []       # (from, rel, to)
        self.events: list[dict] = []
        self._seq = 0

    @property
    def version(self) -> str:
        return f"fv-{self._seq:06d}"

    def _event(self, kind: str, **kw) -> None:
        self._seq += 1
        self.events.append({"fabric_version": self.version, "kind": kind, **kw})

    # ---- data nodes -------------------------------------------------------
    def define(self, node_id: str, node_type: str, node_version: str, sla_hours: int, owner: str, source_system: str) -> None:
        self.definitions[node_id] = {"node_id": node_id, "node_type": node_type, "node_version": node_version,
                                     "sla_hours": sla_hours, "owner": owner, "source_system": source_system}
        self._event("define", node_id=node_id)

    def put_value(self, node_id: str, entity_ref: str | None, value, as_of: str, record_version: str, verified: bool = True) -> None:
        key = (node_id, entity_ref)
        prev = self.values.get(key)
        rec = {"value": value, "as_of": as_of, "record_version": record_version, "status": "active",
               "last_verified": {"value": value, "record_version": record_version} if verified else (prev or {}).get("last_verified")}
        self.values[key] = rec
        self._event("put_value", node_id=node_id, entity_ref=entity_ref, record_version=record_version)

    def value(self, node_id: str, entity_ref: str | None) -> dict:
        return self.values[(node_id, entity_ref)]

    def quarantine(self, node_id: str, entity_ref: str | None, incident_id: str, reason: str) -> None:
        self.values[(node_id, entity_ref)]["status"] = "quarantined"
        self._event("quarantine", node_id=node_id, entity_ref=entity_ref, incident_id=incident_id, reason=reason)

    # ---- guardrail nodes --------------------------------------------------
    def embed_guardrail(self, candidate: dict, report: dict) -> dict:
        if report["decision"] != "PROMOTE":
            raise FabricError("forge report is not PROMOTE")
        if report["guardrail_id"] != guardrail_ref(candidate) or report["guardrail_hash"] != content_hash(candidate):
            raise FabricError("forge report does not match this guardrail content")
        versions = self.guardrails.setdefault(candidate["node_id"], [])
        if any(v["version"] == candidate["version"] for v in versions):
            raise FabricError(f"immutable: {guardrail_ref(candidate)} already exists; publish a new version")
        node = copy.deepcopy(candidate)
        node["status"] = "active"
        node["lineage"]["forge_report_hash"] = report["report_hash"]
        active = [v for v in versions if v["status"] == "active"]
        if active:
            prev = active[0]
            if node["lineage"]["supersedes"] != guardrail_ref(prev):
                raise FabricError(f"must declare supersedes={guardrail_ref(prev)}")
            if _semver(node["version"]) <= _semver(prev["version"]):
                raise FabricError("new version must be greater than the active version")
            missing = set(prev["lineage"]["origin_incident_ids"]) - set(node["lineage"]["origin_incident_ids"])
            if missing:
                raise FabricError(f"new version must carry forward origin incidents {sorted(missing)}")
        validate("guardrail-node", node)
        if active:
            active[0]["status"] = "superseded"
            active[0]["superseded_by"] = guardrail_ref(node)
        versions.append(node)
        for nid in node["applies_to"]["node_ids"]:
            self.edges.append((guardrail_ref(node), "CONSTRAINS", nid))
        self.edges.append((guardrail_ref(node), "DERIVED_FROM", node["lineage"]["incident_id"]))
        self._event("embed_guardrail", guardrail_id=guardrail_ref(node), incident_id=node["lineage"]["incident_id"])
        return node

    def guardrails_for(self, action_type: str, node_ids: Iterable[str] = (), tool_ids: Iterable[str] = ()) -> list[dict]:
        nids, tids = set(node_ids), set(tool_ids)
        out = []
        for versions in self.guardrails.values():
            for g in versions:
                a = g["applies_to"]
                if g["status"] == "active" and action_type in a["action_types"] and (nids & set(a["node_ids"]) or tids & set(a["tool_ids"])):
                    out.append(g)
        return sorted(out, key=guardrail_ref)
