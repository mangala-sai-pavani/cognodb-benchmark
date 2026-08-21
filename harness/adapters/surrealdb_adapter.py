"""
SurrealDB Cloud adapter (SurrealQL). SurrealDB models graph edges natively
via RELATE/graph-edge syntax rather than a separate query language layered
on top, which makes it a genuinely different point of comparison from
Cypher (pattern-matching), AQL (multi-model+AQL), and each other.

VERIFY BEFORE YOUR REAL RUN: the recursive multi-hop traversal syntax below
uses SurrealDB's `{1..N}` recursive-path operator, added in SurrealDB 2.2
(early 2025) for exactly this use case (see SurrealDB's "graph path
algorithms" release notes). Confirm the exact syntax against
https://surrealdb.com/docs/surrealql/statements/select#recursive-selects
for whatever version your Surreal Cloud instance is running — this is the
one query in this repo I'd budget real debugging time for.
"""
import time
from typing import List, Tuple

from surrealdb import Surreal

from .base import PlatformAdapter


class SurrealDBAdapter(PlatformAdapter):
    name = "surrealdb"

    def __init__(self, url: str, namespace: str, database: str, user: str, password: str):
        self._url = url  # e.g. wss://<instance>.surreal.cloud/rpc
        self._namespace = namespace
        self._database = database
        self._user = user
        self._password = password
        self._db = None

    def connect(self) -> None:
        self._db = Surreal(self._url)
        self._db.connect()
        self._db.signin({"username": self._user, "password": self._password})
        self._db.use(self._namespace, self._database)

    def close(self) -> None:
        if self._db:
            self._db.close()

    def wipe(self) -> None:
        self._db.query("DELETE person; DELETE knows;")

    def ensure_index(self) -> None:
        self._db.query("DEFINE INDEX node_id_idx ON TABLE person COLUMNS node_id UNIQUE")

    def load_nodes(self, node_ids: List[int], batch_size: int = 1000) -> float:
        start = time.perf_counter()
        for i in range(0, len(node_ids), batch_size):
            batch = node_ids[i:i + batch_size]
            rows = ", ".join(f'{{node_id: {nid}}}' for nid in batch)
            self._db.query(f"INSERT INTO person [{rows}]")
        return time.perf_counter() - start

    def load_edges(self, edges: List[Tuple[int, int]], batch_size: int = 500) -> float:
        # RELATE doesn't have a documented bulk-array form as of SurrealDB 2.x,
        # so edges are batched as one multi-statement query per batch instead
        # of one statement per edge — still far fewer round trips than
        # one-request-per-edge. Re-check for a native bulk RELATE if you're
        # on a newer version by the time you run this.
        start = time.perf_counter()
        for i in range(0, len(edges), batch_size):
            batch = edges[i:i + batch_size]
            stmts = "; ".join(
                f"RELATE (SELECT * FROM person WHERE node_id = {a} LIMIT 1)"
                f"->knows->(SELECT * FROM person WHERE node_id = {b} LIMIT 1)"
                for a, b in batch
            )
            self._db.query(stmts)
        return time.perf_counter() - start

    def traversal_query(self, start_id: int, hops: int) -> int:
        # See module docstring — verify this syntax against current docs.
        result = self._db.query(
            f"""
            LET $start = (SELECT * FROM person WHERE node_id = $id LIMIT 1)[0].id;
            RETURN count(array::distinct((SELECT VALUE ->knows.{{1..{hops}}}->person FROM $start)));
            """,
            {"id": start_id},
        )
        return result[-1] if result else 0

    def point_lookup(self, node_id: int) -> bool:
        result = self._db.query("SELECT * FROM person WHERE node_id = $id LIMIT 1", {"id": node_id})
        rows = result[0] if result else []
        return len(rows) > 0

    def aggregation_query(self) -> int:
        result = self._db.query(
            """
            SELECT count(->knows->person) AS out_degree, count() AS bucket_count
            FROM person GROUP BY out_degree
            """
        )
        return len(result[0]) if result else 0

    def mixed_write(self, node_id: int) -> None:
        self._db.query(
            "UPDATE person SET last_seen = time::now() WHERE node_id = $id",
            {"id": node_id},
        )

    def mixed_read(self, node_id: int) -> bool:
        return self.point_lookup(node_id)

    def footprint(self) -> dict:
        try:
            info = self._db.query("INFO FOR DB")
            return {"note": "from SurrealDB INFO FOR DB", "raw": str(info)}
        except Exception:
            return {"note": "not observable"}
