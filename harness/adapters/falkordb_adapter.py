"""
FalkorDB Cloud adapter. FalkorDB speaks openCypher but over the Redis
protocol (GRAPH.QUERY commands) rather than Bolt, so it needs its own
client library — but note the query STRINGS below are intentionally
identical to bolt_adapter.py wherever FalkorDB's Cypher dialect allows it.
That's the fairness argument: same logical query, same query language,
different transport/engine.
"""
import time
from typing import List, Tuple

from falkordb import FalkorDB

from .base import PlatformAdapter


class FalkorDBAdapter(PlatformAdapter):
    name = "falkordb"

    def __init__(self, host: str, port: int, username: str, password: str, graph_name: str = "benchmark"):
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._graph_name = graph_name
        self._db = None
        self._graph = None

    def connect(self) -> None:
        self._db = FalkorDB(host=self._host, port=self._port,
                             username=self._username, password=self._password)
        self._graph = self._db.select_graph(self._graph_name)

    def close(self) -> None:
        pass  # falkordb client has no explicit close

    def wipe(self) -> None:
        try:
            self._graph.query("MATCH (n) DETACH DELETE n")
        except Exception:
            pass  # graph may not exist yet on first run

    def ensure_index(self) -> None:
        self._graph.query("CREATE INDEX FOR (n:Person) ON (n.node_id)")

    def load_nodes(self, node_ids: List[int], batch_size: int = 5000) -> float:
        start = time.perf_counter()
        for i in range(0, len(node_ids), batch_size):
            batch = node_ids[i:i + batch_size]
            self._graph.query(
                "UNWIND $ids AS id CREATE (:Person {node_id: id})",
                {"ids": batch},
            )
        return time.perf_counter() - start

    def load_edges(self, edges: List[Tuple[int, int]], batch_size: int = 5000) -> float:
        start = time.perf_counter()
        for i in range(0, len(edges), batch_size):
            batch = [{"src": a, "dst": b} for a, b in edges[i:i + batch_size]]
            self._graph.query(
                """
                UNWIND $rows AS row
                MATCH (a:Person {node_id: row.src}), (b:Person {node_id: row.dst})
                CREATE (a)-[:KNOWS]->(b)
                """,
                {"rows": batch},
            )
        return time.perf_counter() - start

    def traversal_query(self, start_id: int, hops: int) -> int:
        result = self._graph.query(
            f"""
            MATCH (start:Person {{node_id: $id}})
            MATCH (start)-[:KNOWS*1..{hops}]->(reached)
            RETURN count(DISTINCT reached) AS c
            """,
            {"id": start_id},
        )
        return result.result_set[0][0]

    def point_lookup(self, node_id: int) -> bool:
        result = self._graph.query(
            "MATCH (n:Person {node_id: $id}) RETURN n LIMIT 1", {"id": node_id}
        )
        return len(result.result_set) > 0

    def aggregation_query(self) -> int:
        result = self._graph.query(
            """
            MATCH (p:Person)
            OPTIONAL MATCH (p)-[r:KNOWS]->()
            WITH p, count(r) AS out_degree
            RETURN out_degree, count(p) AS bucket_count
            ORDER BY out_degree
            """
        )
        return len(result.result_set)

    def mixed_write(self, node_id: int) -> None:
        self._graph.query(
            "MATCH (n:Person {node_id: $id}) SET n.last_seen = timestamp()",
            {"id": node_id},
        )

    def mixed_read(self, node_id: int) -> bool:
        return self.point_lookup(node_id)

    def footprint(self) -> dict:
        try:
            info = self._graph.query("CALL dbms.info()")
            return {"note": "from FalkorDB dbms.info()", "raw": str(info.result_set)}
        except Exception:
            return {"note": "not observable"}
