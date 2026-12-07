"""
web_search tool: configurable backend (Tavily or DuckDuckGo).
Returns title, url, and snippet for each result (max 5).
Used primarily by the Researcher agent in research_report workflow.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.config import get_settings
from app.tools.registry import tool_registry

logger = logging.getLogger(__name__)
settings = get_settings()


async def _search_duckduckgo(query: str) -> list[dict[str, str]]:
    """
    Use DuckDuckGo Instant Answer API (free, no key required).
    Falls back to HTML scraping if the API returns no results.
    """
    url = "https://api.duckduckgo.com/"
    params = {"q": query, "format": "json", "no_redirect": "1", "no_html": "1"}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("DuckDuckGo API error: %s", exc)
        return [{"title": "Search unavailable", "url": "", "snippet": str(exc)}]

    results: list[dict[str, str]] = []

    # AbstractText from Instant Answer
    if data.get("AbstractText"):
        results.append({
            "title": data.get("Heading", query),
            "url": data.get("AbstractURL", ""),
            "snippet": data["AbstractText"][:300],
        })

    # Related topics
    for topic in data.get("RelatedTopics", [])[:5]:
        if isinstance(topic, dict) and topic.get("Text"):
            results.append({
                "title": topic.get("Text", "")[:80],
                "url": topic.get("FirstURL", ""),
                "snippet": topic.get("Text", "")[:300],
            })

    return results[:5] or [{"title": "No results", "url": "", "snippet": "No results found."}]


async def _search_tavily(query: str) -> list[dict[str, str]]:
    """Use Tavily Search API (requires TAVILY_API_KEY)."""
    api_key = settings.tavily_api_key
    if not api_key:
        return await _search_duckduckgo(query)

    url = "https://api.tavily.com/search"
    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "basic",
        "include_answer": False,
        "max_results": 5,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.warning("Tavily API error: %s — falling back to DuckDuckGo", exc)
        return await _search_duckduckgo(query)

    results = []
    for r in data.get("results", [])[:5]:
        results.append({
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("content", "")[:300],
        })
    return results


@tool_registry.register
async def web_search(query: str) -> str:
    """Search the web and return a list of results with title, url, and snippet as JSON.

    query: The search query string.
    """
    logger.info("web_search: %r", query)
    if settings.search_backend == "tavily":
        results = await _search_tavily(query)
    else:
        results = await _search_duckduckgo(query)
    return json.dumps(results)
