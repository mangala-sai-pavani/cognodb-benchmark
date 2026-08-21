"""
FalkorDB Cloud benchmark adapter.

FalkorDB uses openCypher through the Redis/FalkorDB Python client.

The benchmark operations mirror the logical workloads used by the other
graph database adapters:
    - node ingestion
    - edge ingestion
    - 1/2/3-hop traversal
    - point lookup
    - aggregation
    - mixed read/write workload
    - footprint information
"""

import time
from typing import List, Tuple

from falkordb import FalkorDB

from .base import PlatformAdapter


class FalkorDBAdapter(PlatformAdapter):
    name = "falkordb"

    def __init__(
        self,
        host: str,
        port: int,
        username: str,
        password: str,
        graph_name: str = "benchmark",
    ):
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._graph_name = graph_name

        self._db = None
        self._graph = None

    # =========================================================
    # CONNECTION
    # =========================================================

    def connect(self) -> None:
        self._db = FalkorDB(
            host=self._host,
            port=self._port,
            username=self._username,
            password=self._password,
        )

        self._graph = self._db.select_graph(
            self._graph_name
        )

    def close(self) -> None:
        self._graph = None
        self._db = None

    # =========================================================
    # DATABASE SETUP
    # =========================================================

    def wipe(self) -> None:
        """
        Remove all nodes and relationships from the benchmark graph.
        """

        try:
            result = self._graph.query(
                """
                MATCH (n)
                DETACH DELETE n
                """
            )

            # Force the result to be processed.
            _ = result.result_set

        except Exception:
            # Safe for an empty/new graph.
            pass

    def ensure_index(self) -> None:
        """
        Create an index on Person.node_id.

        FalkorDB may report an error if the index already exists, so
        that specific situation is ignored.
        """

        try:
            result = self._graph.query(
                """
                CREATE INDEX FOR (n:Person) ON (n.node_id)
                """
            )

            _ = result.result_set

        except Exception as exc:
            message = str(exc).lower()

            if "already exists" not in message:
                raise

    # =========================================================
    # LOAD NODES
    # =========================================================

    def load_nodes(
        self,
        node_ids: List[int],
        batch_size: int = 5000,
    ) -> float:

        start = time.perf_counter()

        for i in range(
            0,
            len(node_ids),
            batch_size,
        ):

            batch = node_ids[
                i:i + batch_size
            ]

            result = self._graph.query(
                """
                UNWIND $ids AS id
                CREATE (:Person {
                    node_id: id
                })
                """,
                {
                    "ids": batch
                },
            )

            _ = result.result_set

        return time.perf_counter() - start

    # =========================================================
    # LOAD EDGES
    # =========================================================

    def load_edges(
        self,
        edges: List[Tuple[int, int]],
        batch_size: int = 5000,
    ) -> float:

        start = time.perf_counter()

        for i in range(
            0,
            len(edges),
            batch_size,
        ):

            batch = [
                {
                    "src": src,
                    "dst": dst,
                }
                for src, dst in edges[
                    i:i + batch_size
                ]
            ]

            result = self._graph.query(
                """
                UNWIND $rows AS row

                MATCH (
                    a:Person {
                        node_id: row.src
                    }
                )

                MATCH (
                    b:Person {
                        node_id: row.dst
                    }
                )

                CREATE (a)-[:KNOWS]->(b)
                """,
                {
                    "rows": batch
                },
            )

            _ = result.result_set

        return time.perf_counter() - start

    # =========================================================
    # TRAVERSAL
    # =========================================================

    def traversal_query(
        self,
        start_id: int,
        hops: int,
    ) -> int:

        result = self._graph.query(
            f"""
            MATCH (
                start:Person {{
                    node_id: $id
                }}
            )

            MATCH (
                start
            )-[:KNOWS*1..{hops}]->(
                reached
            )

            RETURN count(
                DISTINCT reached
            ) AS c
            """,
            {
                "id": start_id
            },
        )

        rows = result.result_set

        if not rows:
            return 0

        return int(rows[0][0])

    # =========================================================
    # POINT LOOKUP
    # =========================================================

    def point_lookup(
        self,
        node_id: int,
    ) -> bool:

        result = self._graph.query(
            """
            MATCH (
                n:Person {
                    node_id: $id
                }
            )

            RETURN n
            LIMIT 1
            """,
            {
                "id": node_id
            },
        )

        return len(result.result_set) > 0

    # =========================================================
    # AGGREGATION
    # =========================================================

    def aggregation_query(self) -> int:
        """
        Calculate outgoing degree for nodes that have outgoing KNOWS
        relationships.

        This avoids OPTIONAL MATCH, which can create a very large
        intermediate result on FalkorDB Cloud.

        The query groups nodes by their outgoing degree and returns
        the number of resulting degree groups.
        """

        result = self._graph.query(
            """
            MATCH (
                p:Person
            )-[:KNOWS]->(
                other
            )

            RETURN
                p.node_id,
                count(other) AS out_degree
            """,
        )

        return len(result.result_set)

    # =========================================================
    # MIXED WORKLOAD
    # =========================================================

    def mixed_write(
        self,
        node_id: int,
    ) -> None:

        result = self._graph.query(
            """
            MATCH (
                n:Person {
                    node_id: $id
                }
            )

            SET n.last_seen = timestamp()
            """,
            {
                "id": node_id
            },
        )

        _ = result.result_set

    def mixed_read(
        self,
        node_id: int,
    ) -> bool:

        return self.point_lookup(node_id)

    # =========================================================
    # FOOTPRINT
    # =========================================================

    def footprint(self) -> dict:

        try:
            result = self._graph.query(
                """
                CALL dbms.info()
                """
            )

            return {
                "note": "from FalkorDB dbms.info()",
                "raw": str(
                    result.result_set
                ),
            }

        except Exception:
            return {
                "note": "not observable"
            }