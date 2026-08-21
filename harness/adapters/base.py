"""
Common interface every platform adapter implements. The harness (run_benchmark.py)
only talks to this interface, so adding a 6th platform later means writing one
new adapter file, not touching the benchmark logic.

All adapters model the graph the same way regardless of underlying query
language: nodes have a single integer property `node_id` (indexed), and a
single relationship type `KNOWS` (directed, src -> dst). This keeps the
"same logical query" requirement honest across Cypher / AQL / GSQL.
"""
from abc import ABC, abstractmethod
from typing import List, Tuple


class PlatformAdapter(ABC):
    name: str  # short id used in results, e.g. "cognodb"

    @abstractmethod
    def connect(self) -> None:
        ...

    @abstractmethod
    def close(self) -> None:
        ...

    @abstractmethod
    def wipe(self) -> None:
        """Clear any existing data so re-runs start clean."""

    @abstractmethod
    def ensure_index(self) -> None:
        """Create the index on node_id used for indexed lookups. Record
        in the README which properties end up indexed on each platform —
        defaults/behavior differ (e.g. some auto-index primary keys)."""

    @abstractmethod
    def load_nodes(self, node_ids: List[int], batch_size: int = 5000) -> float:
        """Bulk-load nodes. Returns wall-clock seconds."""

    @abstractmethod
    def load_edges(self, edges: List[Tuple[int, int]], batch_size: int = 5000) -> float:
        """Bulk-load edges. Returns wall-clock seconds."""

    @abstractmethod
    def traversal_query(self, start_id: int, hops: int) -> int:
        """Return count of distinct nodes reached within `hops` KNOWS edges."""

    @abstractmethod
    def point_lookup(self, node_id: int) -> bool:
        """Fetch a single node by node_id (indexed). Returns found/not found."""

    @abstractmethod
    def aggregation_query(self) -> int:
        """COUNT nodes grouped by out-degree bucket, or equivalent. Returns
        a row count / scalar so timing is comparable."""

    @abstractmethod
    def mixed_write(self, node_id: int) -> None:
        """A single small write used in the mixed read/write workload
        (e.g. touch a 'last_seen' property on an existing node)."""

    @abstractmethod
    def mixed_read(self, node_id: int) -> bool:
        """A single small read used in the mixed read/write workload."""

    @abstractmethod
    def footprint(self) -> dict:
        """Whatever the platform's API exposes about stored size / memory.
        Return {'stored_bytes': ..., 'note': ...} or {'note': 'not observable'}."""
