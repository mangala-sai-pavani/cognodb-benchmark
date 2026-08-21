import os
from dotenv import load_dotenv

from .adapters.bolt_adapter import BoltAdapter
from .adapters.arangodb_adapter import ArangoDBAdapter
from .adapters.falkordb_adapter import FalkorDBAdapter
from .adapters.surrealdb_adapter import SurrealDBAdapter

load_dotenv()


def get_all_adapters():
    """Returns the list of configured adapters. Comment out any platform
    you haven't provisioned yet, e.g. while iterating locally."""
    return [
        BoltAdapter(
            name="cognodb",
            uri=os.environ["COGNODB_URI"],
            user=os.environ["COGNODB_USER"],
            password=os.environ["COGNODB_PASSWORD"],
        ),
        BoltAdapter(
            name="neo4j_aura",
            uri=os.environ["AURA_URI"],
            user=os.environ["AURA_USER"],
            password=os.environ["AURA_PASSWORD"],
        ),
        FalkorDBAdapter(
            host=os.environ["FALKORDB_HOST"],
            port=int(os.environ.get("FALKORDB_PORT", "6379")),
            username=os.environ.get("FALKORDB_USER", ""),
            password=os.environ["FALKORDB_PASSWORD"],
        ),
        ArangoDBAdapter(
            url=os.environ["ARANGO_URL"],
            user=os.environ["ARANGO_USER"],
            password=os.environ["ARANGO_PASSWORD"],
            db_name=os.environ.get("ARANGO_DB", "benchmark"),
        ),
        SurrealDBAdapter(
            url=os.environ["SURREALDB_URL"],
            namespace=os.environ.get("SURREALDB_NAMESPACE", "benchmark"),
            database=os.environ.get("SURREALDB_DATABASE", "benchmark"),
            user=os.environ["SURREALDB_USER"],
            password=os.environ["SURREALDB_PASSWORD"],
        ),
    ]
