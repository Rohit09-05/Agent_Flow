"""
keyword_match tool: compare a resume against a job description.

Pure Python — no LLM calls. Returns:
- matched_skills: skills found in both texts
- missing_skills: skills from the job not found in resume
- score: 0-100 based on overlap ratio
"""
from __future__ import annotations

import json
import re

from app.tools.registry import tool_registry

# Common tech skills and role keywords to look for
_SKILL_PATTERNS = [
    # Languages
    r"\bpython\b", r"\bjava\b", r"\bjavascript\b", r"\btypescript\b", r"\bc\+\+\b",
    r"\bc#\b", r"\bruby\b", r"\bgo\b", r"\brust\b", r"\bscala\b", r"\bkotlin\b",
    r"\bswift\b", r"\bphp\b", r"\br\b",
    # Web
    r"\breact\b", r"\bvue\b", r"\bangular\b", r"\bnext\.?js\b", r"\bnode\.?js\b",
    r"\bfastapi\b", r"\bdjango\b", r"\bflask\b", r"\bexpress\b",
    # Data
    r"\bsql\b", r"\bpostgresql\b", r"\bmysql\b", r"\bmongodb\b", r"\bredis\b",
    r"\bpandas\b", r"\bnumpy\b", r"\bscikit.learn\b", r"\btensorflow\b", r"\bpytorch\b",
    r"\bspark\b", r"\bkafka\b", r"\bairflow\b", r"\bdbt\b",
    # Cloud / DevOps
    r"\baws\b", r"\bgcp\b", r"\bazure\b", r"\bdocker\b", r"\bkubernetes\b",
    r"\bterraform\b", r"\bci/cd\b", r"\bjenkins\b", r"\bgithub actions\b",
    # Soft skills / roles
    r"\bagile\b", r"\bscrum\b", r"\bml\b", r"\bmachine learning\b",
    r"\bdeep learning\b", r"\bdata analysis\b", r"\bdata engineering\b",
    r"\bdata science\b", r"\bllm\b", r"\bapi\b", r"\brest\b", r"\bgraphql\b",
    r"\bmicroservices\b", r"\bsystem design\b",
    # Degrees / certs
    r"\bbachelor\b", r"\bmaster\b", r"\bphd\b", r"\bmba\b",
]

# Compile once
_COMPILED = [(p, re.compile(p, re.IGNORECASE)) for p in _SKILL_PATTERNS]


def _extract_keywords(text: str) -> set[str]:
    """Return canonical keyword strings found in text."""
    found: set[str] = set()
    for pattern, regex in _COMPILED:
        if regex.search(text):
            # Use the raw pattern word as the canonical label
            label = pattern.strip(r"\b").replace(r"\.", ".").replace(r"\+", "+")
            found.add(label)
    return found


@tool_registry.register
def keyword_match(resume_text: str, job_text: str) -> str:
    """Compare resume text against job description; return skill overlap and score as JSON.

    resume_text: Plain text of the candidate's resume.
    job_text: Plain text of the job posting.
    """
    resume_kw = _extract_keywords(resume_text)
    job_kw = _extract_keywords(job_text)

    if not job_kw:
        return json.dumps({
            "score": 0,
            "matched_skills": [],
            "missing_skills": [],
            "note": "No recognisable skills found in job description.",
        })

    matched = sorted(resume_kw & job_kw)
    missing = sorted(job_kw - resume_kw)
    score = int(round(len(matched) / len(job_kw) * 100))

    return json.dumps({
        "score": score,
        "matched_skills": matched,
        "missing_skills": missing,
        "total_job_skills": len(job_kw),
        "total_resume_skills": len(resume_kw),
    })
