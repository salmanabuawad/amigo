"""Extraction of *potential* eligibility rules from documents.

Candidates are found with multilingual cue patterns and their numeric conditions (age, percentage, income) are read
with patterns; no AI is involved. Every rule is created as `pending_approval` and never becomes active without an
explicit reviewer decision (see pipeline / approvals).
"""
from __future__ import annotations

import re

_CUES = re.compile(
    r"(eligib|entitled|qualif|must (be|have)|requirements?|conditions? for|only (residents|applicants)|"
    r"זכא|זכאות|זכאים|רשאי|רשאים|בתנאי|תנאי|תנאים|מי שעומד|יהיה זכאי|הנחה|פטור|"
    r"éligib|ont droit|a droit|conditions d|"
    r"elegib|tienen derecho|tiene derecho|requisitos|"
    r"የሚያሟሉ|መብት)",
    re.IGNORECASE)

_NUM_CONDITION = re.compile(
    r"(age|aged|גיל|בני|âge|edad)\D{0,15}(\d{1,3})|(\d{1,3})\s*(%|percent|אחוז)|(income|הכנסה|revenu|ingreso)\D{0,25}([\d,\.]+)",
    re.IGNORECASE)


def candidate_sentences(text: str, limit: int = 25) -> list[str]:
    sents = re.split(r"(?<=[\.\!\?。])\s+|\n+", text)
    out = []
    for s in sents:
        s = s.strip()
        if 25 <= len(s) <= 700 and _CUES.search(s):
            out.append(s)
            if len(out) >= limit:
                break
    return out


def _heuristic(sentence: str) -> dict:
    conds = []
    for m in _NUM_CONDITION.finditer(sentence):
        if m.group(2):
            conds.append({"field": "age", "op": "mentioned", "value": m.group(2)})
        elif m.group(3):
            conds.append({"field": "percentage", "op": "mentioned", "value": m.group(3)})
        elif m.group(6):
            conds.append({"field": "income", "op": "mentioned", "value": m.group(6)})
    return {"benefit": "", "conditions": conds, "rule_text": sentence, "method": "heuristic"}


def extract_rules(text: str, title: str = "", *, mode: str = "heuristic", limit: int = 25) -> list[dict]:
    """mode: "heuristic" (cue patterns) or "off". Every result is only a *candidate* for review."""
    if mode == "off":
        return []
    return [_heuristic(c) for c in candidate_sentences(text, limit)]
