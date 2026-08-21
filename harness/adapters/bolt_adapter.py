"""
One adapter class, two platforms: CognoDB Cloud and Neo4j AuraDB Free both
speak Bolt + Cypher, so a single parametrized class keeps
the query logic byte-for-byte identical across them — which is exactly the
"same logical query on every platform" requirement in section 5.3.

Differences that DO exist between them (e.g. index syntax, or procedures
available on one platform but not the other) are isolated behind small flags rather
than duplicated query strings, and should be called out in the README.
"""
import time
from typing import List, Tuple

from neo4j import GraphDatabase

from .base import PlatformAdapter


class BoltAdapter(PlatformAdapter):
    def __init__(self, name: str, uri: str, user: str, password: str):
        self.name = name
        self._uri = uri
        self._auth = (user, password)
        self._driver = None

    def connect(self) -> None:
        self._driver = GraphDatabase.driver(self._uri, auth=self._auth)
        self._driver.verify_connectivity()

    def close(self) -> None:
        if self._driver:
            self._driver.close()

    def wipe(self) -> None:
        with self._driver.session() as s:
            s.run("MATCH (n) DETACH DELETE n")

    def ensure_index(self) -> None:
        with self._driver.session() as s:
            # IF NOT EXISTS syntax is supported by Neo4j 4.x+/Aura.
            # CognoDB documents itself as Neo4j-driver-compatible; if this
            # statement fails on it, fall back to the platform's native
            # index DDL and note the deviation in the README.
            s.run("CREATE INDEX node_id_index IF NOT EXISTS FOR (n:Person) ON (n.node_id)")

    def load_nodes(self, node_ids: List[int], batch_size: int = 5000) -> float:
        start = time.perf_counter()
        with self._driver.session() as s:
            for i in range(0, len(node_ids), batch_size):
                batch = node_ids[i:i + batch_size]
                s.run(
                    "UNWIND $ids AS id CREATE (:Person {node_id: id})",
                    ids=batch,
                )
        return time.perf_counter() - start

    def load_edges(self, edges: List[Tuple[int, int]], batch_size: int = 5000) -> float:
        start = time.perf_counter()
        with self._driver.session() as s:
            for i in range(0, len(edges), batch_size):
                batch = [{"src": a, "dst": b} for a, b in edges[i:i + batch_size]]
                s.run(
                    """
                    UNWIND $rows AS row
                    MATCH (a:Person {node_id: row.src}), (b:Person {node_id: row.dst})
                    CREATE (a)-[:KNOWS]->(b)
                    """,
                    rows=batch,
                )
        return time.perf_counter() - start

    def traversal_query(self, start_id: int, hops: int) -> int:
        with self._driver.session() as s:
            result = s.run(
                f"""
                MATCH (start:Person {{node_id: $id}})
                MATCH (start)-[:KNOWS*1..{hops}]->(reached)
                RETURN count(DISTINCT reached) AS c
                """,
                id=start_id,
            )
            return result.single()["c"]

    def point_lookup(self, node_id: int) -> bool:
        with self._driver.session() as s:
            result = s.run("MATCH (n:Person {node_id: $id}) RETURN n LIMIT 1", id=node_id)
            return result.single() is not None

    def aggregation_query(self) -> int:
        with self._driver.session() as s:
            result = s.run(
                """
                MATCH (p:Person)
                OPTIONAL MATCH (p)-[r:KNOWS]->()
                WITH p, count(r) AS out_degree
                RETURN out_degree, count(p) AS bucket_count
                ORDER BY out_degree
                """
            )
            return len(list(result))

    def mixed_write(self, node_id: int) -> None:
        with self._driver.session() as s:
            s.run(
                "MATCH (n:Person {node_id: $id}) SET n.last_seen = timestamp()",
                id=node_id,
            )

    def mixed_read(self, node_id: int) -> bool:
        return self.point_lookup(node_id)

    def footprint(self) -> dict:
        # Aura/CognoDB don't uniformly expose store size over Bolt.
        # Where a platform has an admin HTTP API for this, extend here and
        # note the source in the README; otherwise report "not observable".
        return {"note": "not observable via Bolt driver on this platform"}
