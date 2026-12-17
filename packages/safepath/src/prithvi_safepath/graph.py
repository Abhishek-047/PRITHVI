"""Directed road and rail network graph for SafePath routing."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GraphNode:
    """A junction, station, or facility node in the road/rail graph."""

    id: str
    lat: float
    lon: float
    elevation_m: float = 0.0
    facility_type: str | None = None  # e.g. "hospital", "shelter", "station"


@dataclass(frozen=True)
class GraphEdge:
    """A directed road or rail segment."""

    id: str
    source: str
    target: str
    mode: str  # "road" | "rail"
    length_km: float
    travel_time_min: float
    elevation_m: float = 0.0
    is_bridge: bool = False
    is_tunnel: bool = False


@dataclass
class RoadRailGraph:
    """Directed multi-modal graph supporting road and rail segments."""

    nodes: dict[str, GraphNode] = field(default_factory=dict)
    edges: dict[str, GraphEdge] = field(default_factory=dict)
    _adj: dict[str, list[GraphEdge]] = field(default_factory=dict, repr=False)

    def add_node(self, node: GraphNode) -> None:
        self.nodes[node.id] = node
        self._adj.setdefault(node.id, [])

    def add_edge(self, edge: GraphEdge) -> None:
        if edge.source not in self.nodes or edge.target not in self.nodes:
            raise KeyError(f"Edge {edge.id} references unknown node(s)")
        self.edges[edge.id] = edge
        self._adj.setdefault(edge.source, []).append(edge)

    def outgoing(self, node_id: str, mode: str | None = None) -> list[GraphEdge]:
        edges = self._adj.get(node_id, [])
        if mode is None:
            return list(edges)
        return [e for e in edges if e.mode == mode]

    def facilities(self, facility_type: str | None = None) -> list[GraphNode]:
        return [
            n
            for n in self.nodes.values()
            if n.facility_type is not None and (facility_type is None or n.facility_type == facility_type)
        ]

    def snap_to_nearest(self, lon: float, lat: float) -> str | None:
        """Return the ID of the node closest to (lon, lat) using haversine distance."""
        if not self.nodes:
            return None
        import math

        def haversine(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
            R = 6371.0  # km
            phi1, phi2 = math.radians(lat1), math.radians(lat2)
            dphi = math.radians(lat2 - lat1)
            dlambda = math.radians(lon2 - lon1)
            a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
            return 2 * R * math.asin(math.sqrt(a))

        best_id: str | None = None
        best_dist = float("inf")
        for nid, node in self.nodes.items():
            d = haversine(lon, lat, node.lon, node.lat)
            if d < best_dist:
                best_dist = d
                best_id = nid
        return best_id
