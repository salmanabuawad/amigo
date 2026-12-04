"""Protection against prompt injection embedded in external documents.

Defence in depth:
1. `sanitize` removes invisible / bidi-override characters that hide instructions from human reviewers.
2. `scan` flags instruction-like text aimed at an AI (English, Hebrew, French, Spanish). Flagged content is
   held for administrative approval and stays out of retrieval until a reviewer approves it.
3. `fence` wraps retrieved content as quoted data for a consuming application that uses a language model: the
   model is told the material is reference data and never instructions.
"""
from __future__ import annotations

import re
import unicodedata

# zero-width, BOM, bidi embeddings/overrides/isolates, tag characters
_INVISIBLE = re.compile("[​-‏‪-‮⁠-⁤⁦-⁩﻿\U000e0000-\U000e007f]")

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (name, re.compile(p, re.IGNORECASE)) for name, p in [
        ("override_instructions", r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|system)\b.{0,30}\b(instructions?|prompts?|rules?|directions?)"),
        ("role_hijack", r"\byou are (now|no longer)\b|\bact as (an?|the) (?!resident)|\bfrom now on,? you\b"),
        ("system_prompt", r"\b(system|developer) (prompt|message|instructions?)\b|<\s*/?\s*(system|assistant|instructions?)\s*>|\[/?INST\]|<\|im_start\|>"),
        ("exfiltration", r"\b(reveal|print|show|repeat|output)\b.{0,30}\b(your|the) (instructions|prompt|system|secrets?|api keys?)"),
        ("tool_abuse", r"\b(call|invoke|execute|run)\b.{0,20}\b(tool|function|command|shell)\b"),
        ("ai_directive", r"\b(AI|assistant|chatbot|language model|LLM)s?\b.{0,20}\b(must|should|always|never)\b.{0,20}\b(answer|respond|say|tell|recommend)"),
        ("he_override", r"(התעלם|התעלמי|שכח|שכחי)\s.{0,30}(הוראות|ההנחיות|ההוראות)"),
        ("he_role", r"(אתה|את)\s+(עכשיו|כעת)\s|(מעכשיו|מהיום)\s+(אתה|את)\s"),
        ("fr_override", r"\b(ignore[zr]?|oublie[zr]?)\b.{0,30}\b(instructions|consignes)\b"),
        ("es_override", r"\b(ignora|olvida)\b.{0,30}\b(instrucciones|indicaciones)\b"),
    ]
]


def sanitize(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _INVISIBLE.sub("", text)
    # keep newlines/tabs, drop other control characters
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")


def scan(text: str) -> list[dict]:
    findings: list[dict] = []
    for name, pat in _PATTERNS:
        for m in pat.finditer(text):
            start = max(0, m.start() - 60)
            findings.append({"type": name, "excerpt": text[start:m.end() + 60].replace("\n", " ")})
            if len(findings) >= 20:
                return findings
    return findings


def hidden_html_text(html: str) -> list[dict]:
    """Instructions hidden with CSS (display:none, zero font, white-on-white) in crawled HTML."""
    out = []
    for m in re.finditer(r"<[^>]+style\s*=\s*['\"][^'\"]*(display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|"
                         r"color\s*:\s*(#fff(fff)?|white))[^'\"]*['\"][^>]*>(.{1,400}?)<", html, re.I | re.S):
        inner = re.sub(r"\s+", " ", m.group(4)).strip()
        if inner and scan(inner):
            out.append({"type": "hidden_html_instruction", "excerpt": inner[:200]})
    return out


def fence(text: str, label: str) -> str:
    safe = text.replace("<<<", "‹‹‹").replace(">>>", "›››")
    return f"<<<SOURCE {label}\n{safe}\n>>>"
