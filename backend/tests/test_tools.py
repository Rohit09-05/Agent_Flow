"""
Tests for the tool registry, SSRF guard, safe calculator, and resume parser.
"""
from __future__ import annotations

import json
import pytest


# ── ToolRegistry ──────────────────────────────────────────────────────────────

def test_tool_registry_registration():
    from app.tools.loader import load_all_tools
    from app.tools.registry import tool_registry
    load_all_tools()
    names = tool_registry.all_names()
    assert "fetch_job_posting" in names
    assert "keyword_match" in names
    assert "calculator" in names
    assert "web_search" in names
    assert "parse_resume" in names


def test_tool_schema_generation():
    from app.tools.loader import load_all_tools
    from app.tools.registry import tool_registry
    load_all_tools()
    schema = tool_registry.schema_for("calculator")
    assert schema is not None
    assert schema["function"]["name"] == "calculator"
    assert "expression" in schema["function"]["parameters"]["properties"]


def test_tool_whitelist_via_registry():
    """schema_for returns None for unregistered tools."""
    from app.tools.registry import tool_registry
    assert tool_registry.schema_for("nonexistent_tool") is None


# ── SSRF guard ────────────────────────────────────────────────────────────────

def test_ssrf_blocks_localhost():
    from app.tools.web import _ssrf_check
    with pytest.raises(ValueError, match="private/loopback"):
        _ssrf_check("http://127.0.0.1/secret")


def test_ssrf_blocks_private_ip():
    from app.tools.web import _ssrf_check
    with pytest.raises(ValueError, match="private/loopback"):
        _ssrf_check("http://192.168.1.1/api")


def test_ssrf_blocks_non_http():
    from app.tools.web import _ssrf_check
    with pytest.raises(ValueError, match="Disallowed scheme"):
        _ssrf_check("ftp://files.example.com/data")


def test_ssrf_allows_public_url():
    """Public URLs should not raise (DNS resolution aside)."""
    from app.tools.web import _ssrf_check
    # We can't actually resolve in CI, so just check it doesn't raise on scheme check
    try:
        _ssrf_check("https://example.com/jobs")
    except ValueError as e:
        # Only acceptable error is DNS resolution failure, not SSRF block
        assert "SSRF blocked" not in str(e)
        assert "Disallowed scheme" not in str(e)


# ── Calculator ────────────────────────────────────────────────────────────────

def test_calculator_basic():
    from app.tools.calc import calculator
    assert calculator("2 + 2") == "4"
    assert calculator("10 * 3") == "30"
    assert calculator("100 / 4") == "25.0"


def test_calculator_power():
    from app.tools.calc import calculator
    assert calculator("2 ** 10") == "1024"


def test_calculator_math_functions():
    from app.tools.calc import calculator
    result = float(calculator("sqrt(16)"))
    assert abs(result - 4.0) < 1e-9


def test_calculator_blocks_eval():
    """Must not execute arbitrary Python."""
    from app.tools.calc import calculator
    result = calculator("__import__('os').system('echo hi')")
    assert result.startswith("ERROR")


def test_calculator_blocks_giant_exponent():
    from app.tools.calc import calculator
    result = calculator("2 ** 10000")
    assert result.startswith("ERROR")


def test_calculator_error_on_bad_expression():
    from app.tools.calc import calculator
    result = calculator("not_a_number + 5")
    assert result.startswith("ERROR")


# ── Keyword matching ──────────────────────────────────────────────────────────

def test_keyword_match_basic():
    from app.tools.matching import keyword_match
    resume = "Expert in Python, SQL, and data analysis with pandas and numpy."
    job = "We need Python and SQL skills plus experience with data analysis."
    result = json.loads(keyword_match(resume, job))
    assert result["score"] > 0
    assert len(result["matched_skills"]) > 0


def test_keyword_match_empty_job():
    from app.tools.matching import keyword_match
    result = json.loads(keyword_match("Python developer", "Looking for a great person."))
    assert "note" in result or result["score"] == 0


def test_keyword_match_perfect():
    from app.tools.matching import keyword_match
    text = "Python SQL React"
    result = json.loads(keyword_match(text, text))
    assert result["score"] == 100
    assert result["missing_skills"] == []


# ── Resume parsing ────────────────────────────────────────────────────────────

def test_parse_resume_txt():
    from app.tools.resume import parse_resume_sync
    text = b"John Doe\nSoftware Engineer\nPython, Go, Kubernetes"
    result = parse_resume_sync(text, "resume.txt")
    assert "John Doe" in result
    assert "Python" in result


def test_parse_resume_oversized():
    from app.tools.resume import parse_resume_sync
    big = b"x" * (6 * 1024 * 1024)
    result = parse_resume_sync(big, "big.txt")
    assert "ERROR" in result


# ── JSON repair ───────────────────────────────────────────────────────────────

def test_extract_json_direct():
    from app.llm.client import extract_json
    assert extract_json('{"key": "value"}') == {"key": "value"}


def test_extract_json_with_fences():
    from app.llm.client import extract_json
    raw = "```json\n{\"steps\": []}\n```"
    assert extract_json(raw) == {"steps": []}


def test_extract_json_embedded():
    from app.llm.client import extract_json
    raw = "Here is the plan: {\"steps\": [1, 2, 3]} - done"
    assert extract_json(raw) == {"steps": [1, 2, 3]}


def test_extract_json_raises_on_garbage():
    from app.llm.client import extract_json
    with pytest.raises(ValueError):
        extract_json("This is not JSON at all.")
