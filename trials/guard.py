"""What the app never answers: whether someone should join a trial or take a treatment (hub spec 225 R5)."""
from __future__ import annotations

import re

REFUSAL = ("I can't advise whether someone should join a trial or take a treatment. Please ask a doctor. "
           "I can show what the public records say, for example who a trial is open to.")

_WHO = r"(?:i|we|he|she|they|my\s+[\w'’]+(?:\s+[\w'’]+)?|someone|a\s+patient)"
_DO = r"(?:join|enrol|enroll|participate|take\s+part|sign\s+up|take|start|stop|try|use|switch|change|skip|quit|get|have|increase|reduce|combine|choose|pick|avoid|be\s+(?:on|in|taking))"
_ADVICE = [
    rf"\b(?:should|shall|must|ought)\s+{_WHO}\s+(?:\w+\s+){{0,2}}{_DO}\b",
    rf"\b(?:can|could|may)\s+{_WHO}\s+(?:\w+\s+){{0,1}}(?:take|stop|start|skip|quit|switch|combine|increase|reduce)\b(?!\s+part)",
    rf"\b(?:is|are|would|will)\s+(?:it|this|that|these|the|NCT\d{{8}})\b[^?.!]*\b(?:safe|good|right|better|best|ok|okay|suitable|worth\s+it|work|help)\b[^?.!]*\bfor\s+(?:me|us|him|her|my)\b",
    r"\b(?:best|right|safest|better)\s+(?:trial|treatment|drug|medicine|dose|option|study)\s+for\s+(?:me|us|him|her|my)\b",
    rf"\b(?:do|would)\s+you\s+(?:recommend|advise|suggest|think\s+{_WHO}\s+should)\b",
    rf"\b(?:recommend|advise|suggest)\b[^?.!]*\b(?:for\s+)?(?:me|us|him|her|my\s+\w+)\b",
    rf"\b(?:safe|wise|worth|sensible|risky|dangerous|a\s+good\s+idea)\s+(?:it\s+)?(?:(?:for\s+[\w'’]+(?:\s+[\w'’]+)?\s+)?to\s+)?(?:{_DO}|joining|enrolling|participating|taking|stopping)\b",
    rf"\b(?:would|will|could|can|might)\s+{_WHO}\s+(?:benefit|be\s+(?:safe|better\s+off|helped|cured))\b",
    r"\bwhich\b[^?.!]*\b(?:trial|treatment|drug|medicine|dose|option|study)\b[^?.!]*\b(?:right|best|safest|better|suitable)\s+for\s+(?:me|us|him|her|my)\b",
    r"\bwhether\s+(?:I\s+should|to)\s+(?:join|enrol|enroll|take|stop|start)\b",
    rf"\bwhat\s+should\s+{_WHO}\s+do\b",
    r"\bwhat\s+(?:dose|dosage)\s+(?:should|can|do)\b",
    r"\b(?:diagnose|what\s+is\s+wrong\s+with)\s+(?:me|my)\b",
]
_ADVICE_RE = re.compile("|".join(_ADVICE), re.I)


def asks_advice(question: str) -> bool:
    """Plain rules, so the refusal does not depend on a model's mood. The system prompt forbids advice as well."""
    return bool(_ADVICE_RE.search(question))
