import json
from pathlib import Path
from typing import Any
from fastmcp import FastMCP
from src.db.neo4j_client import CypherValidationError
from src.tools.asset_tools import AssetTools

ONTOLOGY_PATH = Path(__file__).resolve().parents[2] / "data" / "ontology.json"

# Initialize FastMCP Server
mcp = FastMCP("Enterprise-Asset-Intelligence-MCP")
tools = AssetTools()

@mcp.tool()
def get_plant_ontology() -> dict[str, Any]:
    """
    Returns the formal graph ontology (node labels, properties, and relationships)
    so agents can construct valid, schema-grounded Cypher queries.
    """
    with ONTOLOGY_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)

@mcp.tool()
def get_asset_topology(asset_id: str) -> dict[str, Any]:
    """
    Deterministic graph lookup: fetches an asset's location, components,
    upstream drivers, and downstream connected equipment from Neo4j.
    """
    return tools.get_asset_topology(asset_id=asset_id)

@mcp.tool()
def query_graph_with_cypher(cypher_query: str) -> dict[str, Any]:
    """
    Executes an ad-hoc read-only Cypher query against Neo4j after passing
    the 3-layer security & syntax validation gate (Blocklist + EXPLAIN + Read-Only).
    """
    try:
        records = tools.neo4j.validate_and_execute_cypher(cypher_query)
        return {
            "success": True,
            "count": len(records),
            "records": records,
        }
    except CypherValidationError as exc:
        return {
            "success": False,
            "error": str(exc),
            "records": [],
        }

@mcp.tool()
def get_open_work_orders(asset_id: str, user_role: str = "operator") -> dict[str, Any]:
    """
    Fetches OPEN SAP work orders for an asset, applying RBAC field redaction
    for the requesting user's role.
    """
    return tools.get_open_work_orders(asset_id=asset_id, user_role=user_role)

@mcp.tool()
def get_maintenance_history(asset_id: str, user_role: str = "operator") -> dict[str, Any]:
    """
    Fetches historical SAP maintenance logs for an asset, applying RBAC field
    redaction for the requesting user's role.
    """
    return tools.get_maintenance_history(asset_id=asset_id, user_role=user_role)

if __name__ == "__main__":
    # Runs the MCP server over stdio transport by default
    mcp.run()
