"""
ResearcherAgent: specialised agent for the research_report workflow.

Can search the web and fetch pages to gather cited sources.
Shares the same BaseAgent loop; just configured with different tools.
"""
from __future__ import annotations

from app.agents.base import BaseAgent


class ResearcherAgent(BaseAgent):
    """
    Researcher role: search + read sources; return structured findings with citations.
    Configuration comes from agents.yaml (tools: [web_search, fetch_page]).
    """
    # No extra methods — behaviour is entirely driven by the system_prompt
    # and tool access in agents.yaml.
    pass
