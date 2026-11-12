"""Letter text from templates (config/letters/*.txt). A letter never composes a figure: every figure is copied from
the draft's terms. Letters are drafts; nothing in this package can send one."""
from __future__ import annotations

from string import Template

from loss_mit.audit.wrap import audited
from loss_mit.graph.settings import LETTER_DIR

TEMPLATES = {"OFFER": "offer.txt", "REQUEST_ITEMS": "request_items.txt", "DENIAL_NOTICE": "denial.txt",
             "CANNOT_DECIDE_NOTICE": "cannot_decide.txt"}


def pick_letter_type(outcome: str, needs_items: bool) -> str:
    if needs_items:
        return "REQUEST_ITEMS"
    return {"RECOMMENDED": "OFFER", "NO_RETENTION_OPTION": "DENIAL_NOTICE"}.get(outcome, "CANNOT_DECIDE_NOTICE")


@audited("render_letter")
def render_letter(letter_type: str, case_id: str, loan_number: str, option: str | None, rule_set: str | None,
                  terms: list[dict], items: list[str], reason: str | None) -> dict:
    text = (LETTER_DIR / TEMPLATES[letter_type]).read_text()
    figures = {t["name"]: str(t["value"]) for t in terms} if letter_type == "OFFER" else {}
    figure_lines = "\n".join(f"  - {t['name'].replace('_', ' ')}: {t['value']}" for t in terms) \
        if letter_type == "OFFER" else ""
    item_lines = "\n".join(f"  - {i.replace('_', ' ').title()}" for i in items)
    body = Template(text).safe_substitute(
        case_id=case_id, loan_number=loan_number, option=(option or "").replace("_", " ").title(),
        rule_set=rule_set or "not stated", figure_lines=figure_lines, item_lines=item_lines,
        reason=(reason or "not stated").replace("_", " ").lower(),
        unverified_note="rule values are illustrative and unverified")
    return {"letter_type": letter_type, "body": body, "figures": figures}
