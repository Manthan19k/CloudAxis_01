"""Service deriving scoped infrastructure topology graph from persisted resources & links."""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from app.core.source_filter import LIVE_PROVIDERS, SIMULATED_PROVIDERS, get_source_badge_label, normalize_source_mode
from app.repositories.connection import ConnectionRepository
from app.repositories.network import NetworkRepository
from app.repositories.server import ServerRepository
from app.repositories.storage import StorageRepository
from app.repositories.topology import TopologyRepository
from app.repositories.vm import VMRepository
from app.schemas.topology import TopologyEdge, TopologyNode, TopologyResponse


class TopologyService:
    def __init__(
        self,
        *,
        connection_repo: ConnectionRepository,
        server_repo: ServerRepository,
        vm_repo: VMRepository,
        storage_repo: StorageRepository,
        network_repo: NetworkRepository,
        topology_repo: TopologyRepository,
    ):
        self.connection_repo = connection_repo
        self.server_repo = server_repo
        self.vm_repo = vm_repo
        self.storage_repo = storage_repo
        self.network_repo = network_repo
        self.topology_repo = topology_repo

    @staticmethod
    def _connection_matches_mode(provider_type: Optional[str], mode: str) -> bool:
        if mode == "all":
            return True
        norm = (provider_type or "").strip().lower()
        if mode == "simulation":
            return norm in SIMULATED_PROVIDERS
        if mode == "live":
            return norm in LIVE_PROVIDERS
        return True

    async def get_topology(self, *, source_mode: Optional[str] = None) -> TopologyResponse:
        mode = normalize_source_mode(source_mode)
        badge = get_source_badge_label(mode)

        connections = [
            c
            for c in await self.connection_repo.list_connections(limit=200)
            if self._connection_matches_mode(c.provider_type, mode)
        ]
        servers = await self.server_repo.list_servers(limit=500, source_mode=mode)
        vms = await self.vm_repo.list_vms(limit=500, source_mode=mode)
        datastores = await self.storage_repo.list_datastores(limit=500, source_mode=mode)
        networks = await self.network_repo.list_devices(limit=500, source_mode=mode)
        persisted_links = await self.topology_repo.list_links(source_mode=mode)

        nodes: List[TopologyNode] = []
        edges: List[TopologyEdge] = []
        node_ids: Set[str] = set()
        edge_keys: Set[Tuple[str, str, str]] = set()

        def add_node(node: TopologyNode) -> None:
            if node.id not in node_ids:
                node_ids.add(node.id)
                nodes.append(node)

        def add_edge(src: str, tgt: str, rel: str, provider: Optional[str]) -> None:
            if src not in node_ids or tgt not in node_ids:
                return
            key = (src, tgt, rel)
            if key in edge_keys:
                return
            edge_keys.add(key)
            edges.append(
                TopologyEdge(
                    id=f"{src}->{tgt}:{rel}",
                    source=src,
                    target=tgt,
                    relationship=rel,
                    provider=provider,
                )
            )

        conn_by_id: Dict[int, str] = {}
        for c in connections:
            nid = f"connection:{c.connection_id}"
            conn_by_id[c.id] = nid
            add_node(
                TopologyNode(
                    id=nid,
                    resource_id=c.connection_id,
                    resource_type="connection",
                    label=c.name,
                    status=c.status,
                    provider=c.provider_type,
                    connection_id=c.id,
                    metrics={"endpoint": c.endpoint, "enabled": c.enabled},
                )
            )

        server_by_pk: Dict[int, str] = {}
        server_by_res: Dict[Tuple[Optional[int], str], str] = {}
        for s in servers:
            nid = f"host:{s.server_id}"
            server_by_pk[s.id] = nid
            if s.provider_resource_id:
                server_by_res[(s.connection_id, s.provider_resource_id)] = nid
            server_by_res[(s.connection_id, s.server_id)] = nid
            add_node(
                TopologyNode(
                    id=nid,
                    resource_id=s.server_id,
                    resource_type="host",
                    label=s.name,
                    status=s.status,
                    provider=s.provider,
                    connection_id=s.connection_id,
                    metrics={
                        "ip": s.ip,
                        "cpuPct": round(s.cpu, 2),
                        "memoryPct": round(s.memory, 2),
                        "vmCount": s.vm_count,
                        "location": s.location,
                        "department": s.department,
                    },
                )
            )
            if s.connection_id and s.connection_id in conn_by_id:
                add_edge(conn_by_id[s.connection_id], nid, "manages_host", s.provider)

        vm_by_res: Dict[Tuple[Optional[int], str], str] = {}
        for v in vms:
            nid = f"vm:{v.vm_id}"
            if v.provider_resource_id:
                vm_by_res[(v.connection_id, v.provider_resource_id)] = nid
            vm_by_res[(v.connection_id, v.vm_id)] = nid
            add_node(
                TopologyNode(
                    id=nid,
                    resource_id=v.vm_id,
                    resource_type="vm",
                    label=v.name,
                    status=v.status,
                    provider=v.provider,
                    connection_id=v.connection_id,
                    metrics={
                        "ip": v.ip,
                        "os": v.os,
                        "vCpu": v.v_cpu,
                        "memoryGb": v.memory_gb,
                        "cpuPct": round(v.cpu, 2),
                        "memoryPct": round(v.memory, 2),
                        "hostName": v.host_name,
                        "department": v.department,
                    },
                )
            )
            if v.host_id and v.host_id in server_by_pk:
                add_edge(server_by_pk[v.host_id], nid, "hosts_vm", v.provider)
            elif v.connection_id and v.connection_id in conn_by_id:
                add_edge(conn_by_id[v.connection_id], nid, "manages_vm", v.provider)

        ds_by_res: Dict[Tuple[Optional[int], str], str] = {}
        for d in datastores:
            nid = f"datastore:{d.ds_id}"
            if d.provider_resource_id:
                ds_by_res[(d.connection_id, d.provider_resource_id)] = nid
            ds_by_res[(d.connection_id, d.ds_id)] = nid
            pct = round((d.used_tb / d.capacity_tb) * 100.0, 2) if d.capacity_tb > 0 else 0.0
            add_node(
                TopologyNode(
                    id=nid,
                    resource_id=d.ds_id,
                    resource_type="datastore",
                    label=d.name,
                    status=d.status,
                    provider=d.provider,
                    connection_id=d.connection_id,
                    metrics={
                        "type": d.type,
                        "capacityTb": round(d.capacity_tb, 2),
                        "usedTb": round(d.used_tb, 2),
                        "utilizationPct": pct,
                    },
                )
            )
            if d.connection_id and d.connection_id in conn_by_id:
                add_edge(conn_by_id[d.connection_id], nid, "manages_datastore", d.provider)

        net_by_res: Dict[Tuple[Optional[int], str], str] = {}
        for n in networks:
            nid = f"network:{n.dev_id}"
            if n.provider_resource_id:
                net_by_res[(n.connection_id, n.provider_resource_id)] = nid
            net_by_res[(n.connection_id, n.dev_id)] = nid
            add_node(
                TopologyNode(
                    id=nid,
                    resource_id=n.dev_id,
                    resource_type="network",
                    label=n.name,
                    status=n.status,
                    provider=n.provider,
                    connection_id=n.connection_id,
                    metrics={
                        "type": n.type,
                        "vendor": n.vendor,
                        "ip": n.ip,
                        "throughputGbps": round(n.throughput_gbps, 2),
                        "latencyMs": round(n.latency_ms, 2),
                    },
                )
            )
            if n.connection_id and n.connection_id in conn_by_id:
                add_edge(conn_by_id[n.connection_id], nid, "manages_network", n.provider)

        # Resolve persisted ResourceLink edges cleanly
        lookup_map = {
            "host": server_by_res,
            "vm": vm_by_res,
            "datastore": ds_by_res,
            "network": net_by_res,
        }
        for link in persisted_links:
            src_nid = lookup_map.get(link.source_type, {}).get((link.connection_id, link.source_resource_id))
            tgt_nid = lookup_map.get(link.target_type, {}).get((link.connection_id, link.target_resource_id))
            if src_nid and tgt_nid:
                add_edge(src_nid, tgt_nid, link.relationship, link.provider)

        return TopologyResponse(
            nodes=nodes,
            edges=edges,
            summary={
                "connections": len(connections),
                "hosts": len(servers),
                "vms": len(vms),
                "datastores": len(datastores),
                "networks": len(networks),
                "edges": len(edges),
            },
            source_mode=mode,
            source_badge=badge,
            has_data=len(nodes) > 0,
        )
