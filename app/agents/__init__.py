"""
app/agents/__init__.py
----------------------
Agentic AI pipeline for ExplainGrade-AI.
"""

from app.agents.base import Agent, AgentResult
from app.agents.pipeline import AgenticPipeline

__all__ = ["Agent", "AgentResult", "AgenticPipeline"]
