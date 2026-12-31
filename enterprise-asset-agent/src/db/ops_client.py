"""JSON/SQLite reader for work orders and maintenance logs."""
import json
from pathlib import Path
from typing import Any

DEFAULT_DATA_PATH = Path(__file__).resolve().parents[2] / "data" / "operational_data.json"


class OpsClient:
    def __init__(self, data_path: Path = DEFAULT_DATA_PATH) -> None:
        self.data_path = data_path
        if not self.data_path.exists():
            raise FileNotFoundError(f"Operational data file not found at: {self.data_path}")

    def _load_data(self) -> dict[str, list[dict[str, Any]]]:
        with self.data_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def get_work_orders(
        self, asset_id: str, status: str | None = None
    ) -> list[dict[str, Any]]:
        """Fetches work orders for a given asset_id, optionally filtered by status."""
        records = self._load_data().get("work_orders", [])
        results = [r for r in records if r.get("asset_id") == asset_id.upper()]
        if status:
            results = [r for r in results if r.get("status") == status.upper()]
        return results

    def get_maintenance_logs(self, asset_id: str) -> list[dict[str, Any]]:
        """Fetches historical maintenance logs for a given asset_id."""
        records = self._load_data().get("maintenance_logs", [])
        return [r for r in records if r.get("asset_id") == asset_id.upper()]
