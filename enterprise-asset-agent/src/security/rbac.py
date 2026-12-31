"""Role-to-permission mapping and post-retrieval field filters."""
from copy import deepcopy
from typing import Any

ROLE_REDACTED_FIELDS: dict[str, set[str]] = {
    "operator": {
        "cost_estimate_usd",
        "cost_usd",
        "restricted_safety_note",
        "vendor_contract_ref",
    },
    "maintenance_engineer": {
        "vendor_contract_ref",
    },
    "plant_manager": set(),
}

VALID_ROLES = set(ROLE_REDACTED_FIELDS.keys())


def apply_rbac(
    records: list[dict[str, Any]], user_role: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    Strips restricted fields from a list of records based on user_role.
    Returns (sanitized_records, list_of_redacted_field_names).
    """
    role = user_role.lower().strip()
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role '{user_role}'. Must be one of: {sorted(VALID_ROLES)}")

    forbidden_fields = ROLE_REDACTED_FIELDS[role]
    if not forbidden_fields:
        return deepcopy(records), []

    sanitized: list[dict[str, Any]] = []
    redacted_found: set[str] = set()

    for record in records:
        clean_record = {}
        for key, value in record.items():
            if key in forbidden_fields and value is not None:
                redacted_found.add(key)
                clean_record[key] = "[REDACTED - INSUFFICIENT PERMISSIONS]"
            else:
                clean_record[key] = value
        sanitized.append(clean_record)

    return sanitized, sorted(redacted_found)
