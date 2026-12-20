"""System-owned external approval record helpers.

Approval is never stored inside AI-generated Construction JSON. It is recorded
externally and bound to proposal_id, proposal_version, and the canonical
SHA-256 content hash of the exact construction proposal.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Tuple


def compute_proposal_hash(construction: dict[str, Any]) -> str:
    canonical = json.dumps(
        construction, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def create_approval_record(
    construction: dict[str, Any],
    approved_by: str,
    note: str | None = None,
) -> dict[str, Any]:
    if not approved_by or not approved_by.strip():
        raise ValueError("approved_by must be a non-empty string")
    project = construction.get("project", {})
    record: dict[str, Any] = {
        "proposal_id": project["proposal_id"],
        "proposal_version": project["proposal_version"],
        "content_hash": compute_proposal_hash(construction),
        "approved_by": approved_by.strip(),
        "approved_at": datetime.now(timezone.utc).isoformat(),
    }
    if note:
        record["note"] = note
    return record


def verify_approval_record(
    construction: dict[str, Any],
    approval_record: dict[str, Any] | None,
) -> Tuple[bool, str]:
    if approval_record is None:
        return False, "Missing external approval record for construction proposal."

    if "approval_status" in construction:
        return False, "Construction JSON must not contain an embedded approval_status."

    project = construction.get("project", {})
    expected_id = project.get("proposal_id")
    expected_version = project.get("proposal_version")
    expected_hash = compute_proposal_hash(construction)

    if approval_record.get("proposal_id") != expected_id:
        return (
            False,
            f"Approval proposal_id mismatch: expected '{expected_id}', got '{approval_record.get('proposal_id')}'.",
        )
    if approval_record.get("proposal_version") != expected_version:
        return (
            False,
            f"Approval proposal_version mismatch: expected {expected_version}, got {approval_record.get('proposal_version')}.",
        )
    if approval_record.get("content_hash") != expected_hash:
        return (
            False,
            "Approval content_hash mismatch: proposal was modified after approval.",
        )
    if not approval_record.get("approved_by"):
        return False, "Approval record is missing approved_by."

    return True, "Approval record verified."
