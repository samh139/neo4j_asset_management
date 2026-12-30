import os
import re
from typing import Any
from dotenv import load_dotenv
from neo4j import GraphDatabase, Driver
from neo4j.exceptions import CypherSyntaxError, Neo4jError

load_dotenv()

FORBIDDEN_CYPHER_KEYWORDS = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|ALTER|GRANT|REVOKE|LOAD\s+CSV|FOREACH|CALL\s+dbms)\b",
    re.IGNORECASE,
)

class CypherValidationError(Exception):
    """Raised when a generated Cypher query fails security or syntax checks."""

class Neo4jClient:
    def __init__(self) -> None:
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = os.getenv("NEO4J_USER", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "password123")
        self._driver: Driver = GraphDatabase.driver(uri, auth=(user, password))

    def verify_connection(self) -> None:
        self._driver.verify_connectivity()

    def execute_read(
        self, query: str, parameters: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Executes a trusted parameterized Cypher query in a read-only transaction."""
        with self._driver.session() as session:
            return session.execute_read(
                lambda tx: [record.data() for record in tx.run(query, parameters or {})]
            )

    def validate_and_execute_cypher(self, raw_query: str) -> list[dict[str, Any]]:
        """
        3-Layer Guardrail for LLM-generated Cypher:
        1. Regex blocklist against write/admin clauses.
        2. Neo4j EXPLAIN check to validate syntax and schema before execution.
        3. Explicit read-only transaction execution.
        """
        cleaned_query = raw_query.strip().rstrip(";")
        if not cleaned_query:
            raise CypherValidationError("Generated Cypher query is empty.")

        # Layer 1: Blocklist check
        match = FORBIDDEN_CYPHER_KEYWORDS.search(cleaned_query)
        if match:
            raise CypherValidationError(
                f"Security Violation: Forbidden keyword '{match.group(0)}' detected."
            )

        # Layer 2: Neo4j EXPLAIN syntax & plan verification
        try:
            with self._driver.session() as session:
                session.execute_read(lambda tx: tx.run(f"EXPLAIN {cleaned_query}").consume())
        except (CypherSyntaxError, Neo4jError) as exc:
            raise CypherValidationError(f"Cypher syntax/schema check failed: {exc}") from exc

        # Layer 3: Execute inside read-only transaction
        return self.execute_read(cleaned_query)

    def close(self) -> None:
        self._driver.close()

if __name__ == "__main__":
    client = Neo4jClient()
    try:
        # Test 1: Valid read query
        rows = client.validate_and_execute_cypher(
            "MATCH (m:Asset)-[:DRIVES]->(p:Asset {id: 'P-101'}) RETURN m.id AS motor_id, m.name AS motor_name"
        )
        print("Valid Query Passed:", rows)

        # Test 2: Malicious write query (should be blocked)
        try:
            client.validate_and_execute_cypher("MATCH (n) DETACH DELETE n")
        except CypherValidationError as e:
            print("Security Gate Blocked Write Query:", e)
    finally:
        client.close()
