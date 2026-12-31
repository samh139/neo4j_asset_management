"""Deterministic specialist functions + guarded Text-to-Cypher tool."""
from typing import Any
from src.db.neo4j_client import Neo4jClient
from src.db.ops_client import OpsClient
from src.security.rbac import apply_rbac


class AssetTools:
    def __init__(self) -> None:
        self.neo4j = Neo4jClient()
        self.ops = OpsClient()

    def close(self) -> None:
        self.neo4j.close()

    def get_asset_topology(self, asset_id: str) -> dict[str, Any]:
        """Fetches asset metadata, location, components, and connected assets from Neo4j."""
        clean_id = asset_id.strip().upper()
        query = """
        MATCH (a:Asset {id: $asset_id})
        OPTIONAL MATCH (a)-[:LOCATED_IN]->(l:Location)
        OPTIONAL MATCH (a)-[:HAS_COMPONENT]->(c:Component)
        OPTIONAL MATCH (a)-[rel_out]->(downstream:Asset)
        OPTIONAL MATCH (upstream:Asset)-[rel_in]->(a)
        RETURN
            a {.* } AS asset,
            l {.* } AS location,
            collect(DISTINCT c {.* }) AS components,
            collect(DISTINCT {
                relation: type(rel_out),
                id: downstream.id,
                name: downstream.name,
                status: downstream.status
            }) AS downstream_assets,
            collect(DISTINCT {
                relation: type(rel_in),
                id: upstream.id,
                name: upstream.name,
                status: upstream.status
            }) AS upstream_assets
        """
        rows = self.neo4j.execute_read(query, {"asset_id": clean_id})
        if not rows or not rows[0].get("asset"):
            return {
                "found": False,
                "asset_id": clean_id,
                "evidence_ids": [],
                "message": f"Asset '{clean_id}' not found in graph database.",
            }

        data = rows[0]
        # Filter out null entries produced by OPTIONAL MATCH when no neighbor exists
        downstream = [d for d in data["downstream_assets"] if d.get("id")]
        upstream = [u for u in data["upstream_assets"] if u.get("id")]
        components = [c for c in data["components"] if c.get("id")]

        evidence_ids = [clean_id]
        if data["location"] and data["location"].get("id"):
            evidence_ids.append(data["location"]["id"])
        evidence_ids.extend(c["id"] for c in components)
        evidence_ids.extend(d["id"] for d in downstream)
        evidence_ids.extend(u["id"] for u in upstream)

        return {
            "found": True,
            "asset": data["asset"],
            "location": data["location"],
            "components": components,
            "upstream_assets": upstream,
            "downstream_assets": downstream,
            "evidence_ids": sorted(set(evidence_ids)),
        }

    def get_open_work_orders(self, asset_id: str, user_role: str) -> dict[str, Any]:
        """Fetches OPEN work orders for an asset and applies RBAC redaction."""
        clean_id = asset_id.strip().upper()
        raw_orders = self.ops.get_work_orders(clean_id, status="OPEN")
        safe_orders, redacted = apply_rbac(raw_orders, user_role)

        return {
            "asset_id": clean_id,
            "count": len(safe_orders),
            "work_orders": safe_orders,
            "redacted_fields": redacted,
            "evidence_ids": [wo["work_order_id"] for wo in safe_orders],
        }

    def get_maintenance_history(self, asset_id: str, user_role: str) -> dict[str, Any]:
        """Fetches maintenance logs for an asset and applies RBAC redaction."""
        clean_id = asset_id.strip().upper()
        raw_logs = self.ops.get_maintenance_logs(clean_id)
        safe_logs, redacted = apply_rbac(raw_logs, user_role)

        return {
            "asset_id": clean_id,
            "count": len(safe_logs),
            "maintenance_logs": safe_logs,
            "redacted_fields": redacted,
            "evidence_ids": [log["log_id"] for log in safe_logs],
        }


# if __name__ == "__main__":
#     import json

#     tools = AssetTools()
#     try:
#         print("=== 1. TOPOLOGY FOR P-101 ===")
#         print(json.dumps(tools.get_asset_topology("P-101"), indent=2))

#         print("\n=== 2. OPEN WORK ORDERS (AS OPERATOR - SHOULD REDACT) ===")
#         print(json.dumps(tools.get_open_work_orders("P-101", user_role="operator"), indent=2))

#         print("\n=== 3. MAINTENANCE HISTORY (AS PLANT MANAGER - FULL ACCESS) ===")
#         print(json.dumps(tools.get_maintenance_history("P-101", user_role="plant_manager"), indent=2))
#     finally:
#         tools.close()
