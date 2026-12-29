"""Neo4j driver wrapper and read-only Cypher executor."""
import os
from typing import Any
from dotenv import load_dotenv
from neo4j import GraphDatabase, Driver

load_dotenv()


class Neo4jClient:
    def __init__(self) -> None:
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = os.getenv("NEO4J_USER", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "password@123")
        self._driver: Driver = GraphDatabase.driver(uri, auth=(user, password))

    def verify_connection(self) -> None:
        self._driver.verify_connectivity()

    def execute_read(
        self, query: str, parameters: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Executes a parameterized Cypher query inside a read-only transaction."""
        with self._driver.session() as session:
            return session.execute_read(
                lambda tx: [record.data() for record in tx.run(query, parameters or {})]
            )

    def close(self) -> None:
        self._driver.close()


if __name__ == "__main__":
    client = Neo4jClient()
    client.verify_connection()
    result = client.execute_read(
        "MATCH (a:Asset {id: $id}) RETURN a.id AS id, a.name AS name, a.status AS status",
        {"id": "P-101"},
    )
    print("Connected! Sample record:", result)
    client.close()
