import time
from typing import List, Tuple

from neo4j import GraphDatabase

from .base import PlatformAdapter


class BoltAdapter(PlatformAdapter):
    """
    Generic Neo4j-compatible Bolt adapter.

    Used by:
      - CognoDB
      - Neo4j Aura

    Each query uses a short-lived session and fully consumes the
    result before the session is closed. This avoids reusing a
    defunct Bolt connection/session across benchmark operations.
    """

    def __init__(
        self,
        name: str,
        uri: str,
        user: str,
        password: str,
    ):
        self.name = name
        self.uri = uri
        self.user = user
        self.password = password
        self.driver = None

    # =========================================================
    # CONNECTION
    # =========================================================

    def connect(self) -> None:
        print("Connecting...")

        self.driver = GraphDatabase.driver(
            self.uri,
            auth=(self.user, self.password),
            connection_timeout=30,
            max_connection_lifetime=300,
            max_connection_pool_size=10,
        )

        self.driver.verify_connectivity()

        print("Connected.")

    def close(self) -> None:
        if self.driver is not None:
            print("Closing connection...")
            self.driver.close()
            self.driver = None

    # =========================================================
    # QUERY HELPER
    # =========================================================

    def _run(self, query: str, **params):
        """
        Execute a query using a fresh session and consume the
        complete result immediately.

        This is particularly important for CognoDB Cloud because
        a previously-used Bolt connection can become defunct.
        """

        if self.driver is None:
            raise RuntimeError(
                f"{self.name}: driver is not connected"
            )

        with self.driver.session() as session:
            result = session.run(query, **params)

            # Fully consume the result while the session is alive.
            return result.data()

    # =========================================================
    # DATABASE PREPARATION
    # =========================================================

    def wipe(self) -> None:
        print("Preparing database...")

        self._run(
            """
            MATCH (n:Person)
            DETACH DELETE n
            """
        )

    def ensure_index(self) -> None:
        try:
            self._run(
                """
                CREATE INDEX person_node_id IF NOT EXISTS
                FOR (n:Person)
                ON (n.node_id)
                """
            )
        except Exception as exc:
            print(f"Index note: {exc}")

    # =========================================================
    # NODE LOADING
    # =========================================================

    def load_nodes(
        self,
        node_ids: List[int],
        batch_size: int = 5000,
    ) -> float:

        start = time.perf_counter()

        for i in range(0, len(node_ids), batch_size):

            batch = node_ids[i:i + batch_size]

            rows = [
                {"node_id": int(nid)}
                for nid in batch
            ]

            self._run(
                """
                UNWIND $rows AS row
                CREATE (:Person {
                    node_id: row.node_id
                })
                """,
                rows=rows,
            )

        return time.perf_counter() - start

    # =========================================================
    # EDGE LOADING
    # =========================================================

    def load_edges(
        self,
        edges: List[Tuple[int, int]],
        batch_size: int = 2000,
    ) -> float:

        start = time.perf_counter()

        for i in range(0, len(edges), batch_size):

            batch = edges[i:i + batch_size]

            rows = [
                {
                    "src": int(src),
                    "dst": int(dst),
                }
                for src, dst in batch
            ]

            self._run(
                """
                UNWIND $rows AS row

                MATCH (a:Person {node_id: row.src})
                MATCH (b:Person {node_id: row.dst})

                CREATE (a)-[:KNOWS]->(b)
                """,
                rows=rows,
            )

        return time.perf_counter() - start

    # =========================================================
    # GRAPH TRAVERSAL
    # =========================================================

    def traversal_query(
        self,
        start_id: int,
        hops: int,
    ) -> int:

        hops = int(hops)

        if hops < 1:
            return 0

        query = f"""
        MATCH (start:Person {{node_id: $start_id}})
        MATCH (start)-[:KNOWS*1..{hops}]->(reached)
        RETURN count(DISTINCT reached) AS count
        """

        rows = self._run(
            query,
            start_id=int(start_id),
        )

        if not rows:
            return 0

        return int(rows[0]["count"])

    # =========================================================
    # POINT LOOKUP
    # =========================================================

    def point_lookup(self, node_id: int) -> bool:

        rows = self._run(
            """
            MATCH (n:Person {node_id: $node_id})
            RETURN n
            LIMIT 1
            """,
            node_id=int(node_id),
        )

        return bool(rows)

    # =========================================================
    # AGGREGATION
    # =========================================================

    def aggregation_query(self) -> int:

        rows = self._run(
            """
            MATCH (n:Person)
            OPTIONAL MATCH (n)-[:KNOWS]->(m:Person)

            WITH n, count(m) AS out_degree

            RETURN out_degree, count(*) AS bucket_count
            """
        )

        return len(rows)

    # =========================================================
    # MIXED WORKLOAD
    # =========================================================

    def mixed_write(self, node_id: int) -> None:

        self._run(
            """
            MATCH (n:Person {node_id: $node_id})
            SET n.last_seen = datetime()
            """,
            node_id=int(node_id),
        )

    def mixed_read(self, node_id: int) -> bool:
        return self.point_lookup(node_id)

    # =========================================================
    # FOOTPRINT
    # =========================================================

    def footprint(self) -> dict:

        return {
            "note": (
                "not observable via Bolt driver on this platform"
            )
        }