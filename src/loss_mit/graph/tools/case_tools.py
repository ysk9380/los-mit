"""Case data tools. The only way the graph reads case facts is through spec 001's read functions."""
from __future__ import annotations

from loss_mit.audit.wrap import audited


@audited("get_case_snapshot")
def get_case_snapshot_tool(case_id: str) -> dict:
    from loss_mit.data.case_repository import CaseRepository
    from loss_mit.data.reads import get_case_snapshot
    repo = CaseRepository(caller="graph.intake")
    try:
        return get_case_snapshot(case_id, repo).model_dump(mode="json")
    finally:
        repo.close()


def case_visible(case_id: str) -> bool:
    """True if the case exists and may be shown (a held-out case without evaluation mode looks unknown)."""
    from loss_mit.data.case_repository import CaseNotFound, CaseRepository
    repo = CaseRepository(caller="api")
    try:
        repo.require_case(case_id)
        return True
    except CaseNotFound:
        return False
    finally:
        repo.close()
