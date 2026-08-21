"""
SurrealDB Cloud benchmark adapter.

Uses SurrealDB's native graph model:

    person:<node_id>
        |
      knows
        |
    person:<node_id>

Designed for surrealdb==2.0.0.

Important:
- surrealdb==2.0.0 returns an already-created blocking WebSocket
  connection from Surreal(url), so we do NOT call .connect().
- Nodes use deterministic record IDs: person:<node_id>.
- Edges use native RELATE statements.
"""

import time
from typing import List, Tuple

from surrealdb import Surreal, RecordID

from .base import PlatformAdapter


class SurrealDBAdapter(PlatformAdapter):
    name = "surrealdb"

    def __init__(
        self,
        url: str,
        namespace: str,
        database: str,
        user: str,
        password: str,
    ):
        self._url = url
        self._namespace = namespace
        self._database = database
        self._user = user
        self._password = password
        self._db = None

    # ---------------------------------------------------------
    # CONNECTION
    # ---------------------------------------------------------

    def connect(self) -> None:
        """
        Connect and authenticate.

        surrealdb==2.0.0:
            Surreal(url) returns a ready blocking WebSocket
            connection object.

        Therefore calling .connect() here would fail with:
            'BlockingWsSurrealConnection' object has no attribute 'connect'
        """

        self._db = Surreal(self._url)

        # Select namespace/database before schema operations.
        self._db.use(
            self._namespace,
            self._database,
        )

        # Authenticate.
        self._db.signin(
            {
                "username": self._user,
                "password": self._password,
            }
        )

    def close(self) -> None:
        if self._db is not None:
            try:
                self._db.close()
            finally:
                self._db = None

    # ---------------------------------------------------------
    # SCHEMA / RESET
    # ---------------------------------------------------------

    def wipe(self) -> None:
        """
        Create benchmark tables if they don't exist, then clear them.

        This is intentionally called before ensure_index() because
        run_benchmark.py executes:

            connect()
            wipe()
            ensure_index()

        A fresh SurrealDB database therefore needs the tables created
        inside wipe().
        """

        self._db.query(
            """
            DEFINE TABLE IF NOT EXISTS person
                SCHEMALESS;

            DEFINE TABLE IF NOT EXISTS knows
                TYPE RELATION
                IN person
                OUT person;
            """
        )

        # Delete edges first, then nodes.
        self._db.query("DELETE FROM knows;")
        self._db.query("DELETE FROM person;")

    def ensure_index(self) -> None:
        """
        Index node_id for lookup operations.
        """

        self._db.query(
            """
            DEFINE INDEX IF NOT EXISTS node_id_idx
            ON TABLE person
            COLUMNS node_id
            UNIQUE;
            """
        )

    # ---------------------------------------------------------
    # NODE INGEST
    # ---------------------------------------------------------

    def load_nodes(
        self,
        node_ids: List[int],
        batch_size: int = 1000,
    ) -> float:
        """
        Insert nodes using deterministic record IDs:

            person:1
            person:2
            person:3
            ...

        This avoids searching the table for every edge later.
        """

        start = time.perf_counter()

        for i in range(0, len(node_ids), batch_size):
            batch = node_ids[i:i + batch_size]

            statements = []

            for node_id in batch:
                statements.append(
                    f"CREATE person:{node_id} "
                    f"CONTENT {{node_id: {node_id}}}"
                )

            query = ";\n".join(statements) + ";"

            self._db.query(query)

        return time.perf_counter() - start

    # ---------------------------------------------------------
    # EDGE INGEST
    # ---------------------------------------------------------

    def load_edges(
        self,
        edges: List[Tuple[int, int]],
        batch_size: int = 500,
    ) -> float:
        """
        Create native SurrealDB graph relations.

        Example:

            RELATE person:1->knows->person:2;
        """

        start = time.perf_counter()

        for i in range(0, len(edges), batch_size):
            batch = edges[i:i + batch_size]

            statements = []

            for src, dst in batch:
                statements.append(
                    f"RELATE person:{src}->knows->person:{dst}"
                )

            query = ";\n".join(statements) + ";"

            self._db.query(query)

        return time.perf_counter() - start

    # ---------------------------------------------------------
    # TRAVERSALS
    # ---------------------------------------------------------

    def traversal_query(
        self,
        start_id: int,
        hops: int,
    ) -> int:
        """
        Count distinct nodes reachable from the starting node.

        Uses SurrealDB graph traversal syntax.

        For example, for 1 hop:

            ->knows->person

        For 2 hops:

            ->knows->{1..2}->person

        The recursive path syntax is supported by modern SurrealDB.
        """

        query = f"""
        SELECT count(
            array::distinct(
                ->knows{{1..{hops}}}->person
            )
        ) AS count
        FROM person:{start_id};
        """

        result = self._db.query(query)

        if not result:
            return 0

        # SurrealDB Python SDK normally returns a list of result rows.
        try:
            row = result[0]

            if isinstance(row, dict):
                value = row.get("count", 0)

                if isinstance(value, dict):
                    return int(value.get("count", 0))

                return int(value)

        except (IndexError, TypeError, ValueError):
            pass

        return 0

    # ---------------------------------------------------------
    # POINT LOOKUP
    # ---------------------------------------------------------

    def point_lookup(self, node_id: int) -> bool:
        """
        Direct record lookup.

        person:<node_id> is deterministic, so no table scan is
        necessary.
        """

        result = self._db.select(
            RecordID("person", str(node_id))
        )

        return result is not None

    # ---------------------------------------------------------
    # AGGREGATION
    # ---------------------------------------------------------

    def aggregation_query(self) -> int:
        """
        Group nodes by outgoing KNOWS degree.

        Returns the number of degree buckets.
        """

        result = self._db.query(
            """
            SELECT
                count(->knows->person) AS out_degree,
                count() AS bucket_count
            FROM person
            GROUP BY out_degree;
            """
        )

        if not result:
            return 0

        try:
            return len(result)
        except TypeError:
            return 0

    # ---------------------------------------------------------
    # MIXED WORKLOAD
    # ---------------------------------------------------------

    def mixed_write(self, node_id: int) -> None:
        """
        Update one node.
        """

        self._db.query(
            f"""
            UPDATE person:{node_id}
            SET last_seen = time::now();
            """
        )

    def mixed_read(self, node_id: int) -> bool:
        return self.point_lookup(node_id)

    # ---------------------------------------------------------
    # STORAGE FOOTPRINT
    # ---------------------------------------------------------

    def footprint(self) -> dict:
        """
        Try to retrieve database information.

        Storage size is not guaranteed to be exposed through the
        client, so failure is reported rather than fabricated.
        """

        try:
            info = self._db.query("INFO FOR DB;")

            return {
                "note": "from SurrealDB INFO FOR DB",
                "raw": str(info),
            }

        except Exception as exc:
            return {
                "note": "not observable",
                "error": str(exc),
            }