"""
Operational Intelligence Analytics for Project 07.
Computes MITRE ATT&CK coverage matrices and Host/Entity Pivot Topology graphs
from stored CommonEventEnvelope telemetry and LifecycleTracker state.
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional, Set, Tuple

from engine.tracker import EntityState
from models.base import resolve_event_provenance
from models.envelope import CommonEventEnvelope

_DEFAULT_TACTIC_BY_SOURCE = {
    "p4_c2": "Command and Control",
    "p5_shell": "Execution",
    "p6_exfil": "Exfiltration",
    "p7_analytics": "Watchdog Telemetry",
}


def _str_val(val: Any) -> str:
    return val.value if hasattr(val, "value") else str(val)


def build_mitre_matrix(
    events: List[CommonEventEnvelope],
    entities: List[EntityState],
    campaign_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Aggregates MITRE ATT&CK tactics and techniques observed across operational events
    (P4, P5, P6), enriched with live entity outcome statuses.
    """
    entity_status_map: Dict[Tuple[str, str, str], str] = {
        (e.campaign_id, e.run_id, e.entity_id): e.current_status
        for e in entities
    }

    tech_buckets: Dict[Tuple[str, str], Dict[str, Any]] = {}
    analyzed_events = 0

    for ev in events:
        source = _str_val(ev.source)
        if source == "p7_analytics":
            continue

        analyzed_events += 1
        attack_id = ev.technique.attack_id or ev.technique.id
        tactic = ev.technique.tactic or _DEFAULT_TACTIC_BY_SOURCE.get(source, "Uncategorized")
        attack_name = ev.technique.attack_name or ev.technique.internal_name

        key = (tactic, attack_id)
        if key not in tech_buckets:
            tech_buckets[key] = {
                "tactic": tactic,
                "attack_id": attack_id,
                "attack_name": attack_name,
                "internal_names": set(),
                "sources": set(),
                "entity_keys": set(),
                "event_count": 0,
                "real_events": 0,
                "simulated_events": 0,
                "verified_external_events": 0,
                "unverified_external_events": 0,
            }

        bucket = tech_buckets[key]
        bucket["internal_names"].add(ev.technique.internal_name)
        bucket["sources"].add(source)
        bucket["entity_keys"].add((ev.campaign_id, ev.run_id, ev.correlation.entity_id))
        bucket["event_count"] += 1
        prov = resolve_event_provenance(
            is_simulated=ev.metadata.is_simulated,
            generator=ev.metadata.generator,
            explicit_provenance=ev.metadata.provenance,
        ).value
        if prov == "simulated":
            bucket["simulated_events"] += 1
        elif prov == "verified_external":
            bucket["verified_external_events"] += 1
            bucket["real_events"] += 1
        else:
            bucket["unverified_external_events"] += 1
            bucket["real_events"] += 1

    tactics_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    flat_techniques: List[Dict[str, Any]] = []

    for (_, _), b in sorted(tech_buckets.items(), key=lambda x: (x[0][0], x[0][1])):
        status_counts: Dict[str, int] = defaultdict(int)
        for e_key in b["entity_keys"]:
            st = entity_status_map.get(e_key, "unknown")
            status_counts[st] += 1

        entry = {
            "tactic": b["tactic"],
            "attack_id": b["attack_id"],
            "attack_name": b["attack_name"],
            "internal_names": sorted(b["internal_names"]),
            "sources": sorted(b["sources"]),
            "event_count": b["event_count"],
            "entity_count": len(b["entity_keys"]),
            "real_events": b["real_events"],
            "simulated_events": b["simulated_events"],
            "verified_external_events": b["verified_external_events"],
            "unverified_external_events": b["unverified_external_events"],
            "status_breakdown": dict(sorted(status_counts.items())),
        }
        tactics_map[b["tactic"]].append(entry)
        flat_techniques.append(entry)

    tactics_list = [
        {
            "tactic": tactic,
            "technique_count": len(techs),
            "event_count": sum(t["event_count"] for t in techs),
            "techniques": techs,
        }
        for tactic, techs in sorted(tactics_map.items())
    ]

    return {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "total_events_analyzed": analyzed_events,
        "unique_tactics_count": len(tactics_list),
        "unique_techniques_count": len(flat_techniques),
        "tactics": tactics_list,
        "techniques": flat_techniques,
    }


def build_attack_topology(
    events: List[CommonEventEnvelope],
    entities: List[EntityState],
    campaign_id: Optional[str] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Reconstructs the Host/Destination/Entity topology graph and pivot relationships.
    """
    nodes: Dict[str, Dict[str, Any]] = {}
    flow_edges: Dict[Tuple[str, str], Dict[str, Any]] = {}
    structural_edges: Set[Tuple[str, str, str]] = set()
    ip_to_host_node: Dict[Tuple[str, str, str], str] = {}

    real_events = 0
    simulated_events = 0
    verified_external_events = 0
    unverified_external_events = 0

    for ev in events:
        prov = resolve_event_provenance(
            is_simulated=ev.metadata.is_simulated,
            generator=ev.metadata.generator,
            explicit_provenance=ev.metadata.provenance,
        ).value
        if prov == "simulated":
            simulated_events += 1
        elif prov == "verified_external":
            verified_external_events += 1
            real_events += 1
        else:
            unverified_external_events += 1
            real_events += 1

        # 1) Source host node (deduplicated within the same (campaign_id, run_id) by host_ip or host_id)
        host_role = _str_val(ev.host.role)
        host_ip = str(ev.host.ip) if ev.host.ip is not None else None
        ip_key = (ev.campaign_id, ev.run_id, host_ip) if host_ip else None
        if ip_key and ip_key in ip_to_host_node:
            host_node_id = ip_to_host_node[ip_key]
        else:
            host_node_id = f"host:{ev.host.host_id}"
            if ip_key:
                ip_to_host_node[ip_key] = host_node_id

        if host_node_id not in nodes:
            nodes[host_node_id] = {
                "id": host_node_id,
                "node_type": "host",
                "label": ev.host.hostname or host_ip or ev.host.host_id,
                "host_id": ev.host.host_id,
                "ip": host_ip,
                "hostname": ev.host.hostname,
                "role": host_role,
                "roles_observed": [host_role],
            }
        else:
            roles_obs = nodes[host_node_id]["roles_observed"]
            if host_role not in roles_obs:
                roles_obs.append(host_role)
            if host_role == "pivot":
                nodes[host_node_id]["role"] = "pivot"

        # Entity -> Host structural link (multiple agents on same host share the single host node)
        entity_node_id = f"entity:{ev.correlation.entity_id}"
        structural_edges.add((entity_node_id, host_node_id, "runs_on"))

        # 2) Destination host node + Network Flow edge
        if ev.destination is not None:
            dst_ip = str(ev.destination.ip) if ev.destination.ip is not None else None
            dst_label = ev.destination.hostname or dst_ip or "unknown-dst"
            dst_role = _str_val(ev.destination.role)
            dst_node_id = f"dst:{dst_label}:{dst_role}"

            if dst_node_id not in nodes:
                nodes[dst_node_id] = {
                    "id": dst_node_id,
                    "node_type": "destination",
                    "label": dst_label,
                    "ip": dst_ip,
                    "hostname": ev.destination.hostname,
                    "role": dst_role,
                }

            edge_key = (host_node_id, dst_node_id)
            if edge_key not in flow_edges:
                flow_edges[edge_key] = {
                    "source": host_node_id,
                    "target": dst_node_id,
                    "edge_type": "network_flow",
                    "protocols": set(),
                    "ports": set(),
                    "sources": set(),
                    "attack_ids": set(),
                    "event_count": 0,
                    "bytes_transferred": 0,
                }
            fe = flow_edges[edge_key]
            fe["protocols"].add(_str_val(ev.destination.protocol))
            if ev.destination.port is not None:
                fe["ports"].add(ev.destination.port)
            fe["sources"].add(_str_val(ev.source))
            if ev.technique.attack_id:
                fe["attack_ids"].add(ev.technique.attack_id)
            fe["event_count"] += 1
            if ev.bytes_transferred_delta:
                fe["bytes_transferred"] += ev.bytes_transferred_delta

    # 3) Tracked Entity nodes + Parent->Child correlation edges
    for ent in entities:
        ent_node_id = f"entity:{ent.entity_id}"
        nodes[ent_node_id] = {
            "id": ent_node_id,
            "node_type": "entity",
            "label": ent.entity_id,
            "entity_id": ent.entity_id,
            "entity_type": ent.entity_type,
            "parent_id": ent.parent_id,
            "status": ent.current_status,
            "is_stalled": ent.is_stalled,
            "is_terminal": ent.is_terminal,
            "bytes_transferred_total": ent.bytes_transferred_total,
        }
        if ent.parent_id:
            structural_edges.add((f"entity:{ent.parent_id}", ent_node_id, "spawned"))

    edges: List[Dict[str, Any]] = [
        {
            "source": src,
            "target": dst,
            "edge_type": etype,
        }
        for src, dst, etype in sorted(structural_edges)
    ]

    for fe in flow_edges.values():
        edges.append(
            {
                "source": fe["source"],
                "target": fe["target"],
                "edge_type": fe["edge_type"],
                "protocols": sorted(fe["protocols"]),
                "ports": sorted(fe["ports"]),
                "sources": sorted(fe["sources"]),
                "attack_ids": sorted(fe["attack_ids"]),
                "event_count": fe["event_count"],
                "bytes_transferred": fe["bytes_transferred"],
            }
        )

    node_list = sorted(nodes.values(), key=lambda n: (n["node_type"], n["id"]))
    host_nodes = [n for n in node_list if n["node_type"] == "host"]
    pivot_hosts = [n["host_id"] for n in host_nodes if n.get("role") == "pivot"]

    return {
        "campaign_id": campaign_id,
        "run_id": run_id,
        "summary": {
            "total_nodes": len(node_list),
            "total_hosts": len(host_nodes),
            "pivot_hosts": pivot_hosts,
            "total_entities": sum(1 for n in node_list if n["node_type"] == "entity"),
            "total_edges": len(edges),
            "real_telemetry_events": real_events,
            "simulated_events": simulated_events,
            "verified_external_events": verified_external_events,
            "unverified_external_events": unverified_external_events,
        },
        "nodes": node_list,
        "edges": edges,
    }