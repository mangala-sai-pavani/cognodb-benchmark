"""
ArangoDB Oasis adapter (AQL). Models the same node/edge shape as the Bolt
adapters: `persons` document collection with `node_id`, `knows` edge
collection. Query *logic* mirrors the Cypher versions 1:1 even though the
syntax differs — that mapping is the point of comparing across query
languages honestly.
"""
import time
from typing import List, Tuple

from arango import ArangoClient

from .base import PlatformAdapter


class ArangoDBAdapter(PlatformAdapter):
    name = "arangodb"

    def __init__(self, url: str, user: str, password: str, db_name: str):
        self._url = url
        self._user = user
        self._password = password
        self._db_name = db_name
        self._db = None

    def connect(self) -> None:
        client = ArangoClient(hosts=self._url)
        sys_db = client.db("_system", username=self._user, password=self._password)
        if not sys_db.has_database(self._db_name):
            sys_db.create_database(self._db_name)
        self._db = client.db(self._db_name, username=self._user, password=self._password)
        if not self._db.has_collection("persons"):
            self._db.create_collection("persons")
        if not self._db.has_collection("knows"):
            self._db.create_collection("knows", edge=True)

    def close(self) -> None:
        pass  # python-arango has no persistent connection object to close

    def wipe(self) -> None:
        self._db.collection("persons").truncate()
        self._db.collection("knows").truncate()

    def ensure_index(self) -> None:
        self._db.collection("persons").add_persistent_index(fields=["node_id"], unique=True)

    def load_nodes(self, node_ids: List[int], batch_size: int = 5000) -> float:
        col = self._db.collection("persons")
        start = time.perf_counter()
        for i in range(0, len(node_ids), batch_size):
            batch = [{"_key": str(nid), "node_id": nid} for nid in node_ids[i:i + batch_size]]
            col.import_bulk(batch, on_duplicate="ignore")
        return time.perf_counter() - start

    def load_edges(self, edges: List[Tuple[int, int]], batch_size: int = 5000) -> float:
        col = self._db.collection("knows")
        start = time.perf_counter()
        for i in range(0, len(edges), batch_size):
            batch = [
                {"_from": f"persons/{a}", "_to": f"persons/{b}"}
                for a, b in edges[i:i + batch_size]
            ]
            col.import_bulk(batch, on_duplicate="ignore")
        return time.perf_counter() - start

    def traversal_query(self, start_id: int, hops: int) -> int:
        aql = f"""
        FOR v IN 1..{hops} OUTBOUND @start_vertex knows
          OPTIONS {{uniqueVertices: "global", bfs: true}}
          COLLECT WITH COUNT INTO c
          RETURN c
        """
        cursor = self._db.aql.execute(aql, bind_vars={"start_vertex": f"persons/{start_id}"})
        result = list(cursor)
        return result[0] if result else 0

    def point_lookup(self, node_id: int) -> bool:
        cursor = self._db.aql.execute(
            "FOR p IN persons FILTER p.node_id == @id LIMIT 1 RETURN p",
            bind_vars={"id": node_id},
        )
        return len(list(cursor)) > 0

    def aggregation_query(self) -> int:
        aql = """
        FOR p IN persons
          LET out_degree = LENGTH(FOR e IN knows FILTER e._from == p._id RETURN 1)
          COLLECT deg = out_degree WITH COUNT INTO bucket_count
          RETURN {deg, bucket_count}
        """
        cursor = self._db.aql.execute(aql)
        return len(list(cursor))

    def mixed_write(self, node_id: int) -> None:
        self._db.aql.execute(
            "FOR p IN persons FILTER p.node_id == @id UPDATE p WITH {last_seen: DATE_NOW()} IN persons",
            bind_vars={"id": node_id},
        )

    def mixed_read(self, node_id: int) -> bool:
        return self.point_lookup(node_id)

    def footprint(self) -> dict:
        stats = self._db.collection("persons").statistics()
        return {
            "stored_bytes": stats.get("figures", {}).get("documentsSize"),
            "note": "from ArangoDB collection statistics API",
        }
