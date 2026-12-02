"""
app/agents/base.py
------------------
Base class and result dataclass for all evaluation agents.
Each agent is one step of the evaluation pipeline.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger("ExplainGrade.pipeline")


class SkipAgent(Exception):
    """Raised by an agent that has nothing to do for this input."""


@dataclass
class AgentResult:
    """Structured output from a single agent execution."""

    agent_name: str
    agent_icon: str = "🔧"
    description: str = ""
    status: str = "completed"  # "completed" | "failed" | "skipped"
    duration_ms: float = 0.0
    output: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    error: Optional[str] = None
    exception: Optional[BaseException] = field(default=None, repr=False)

    def to_dict(self) -> dict:
        result = {
            "agent_name": self.agent_name,
            "agent_icon": self.agent_icon,
            "description": self.description,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "metadata": self.metadata,
        }
        if self.error:
            result["error"] = self.error
        return result


class Agent(ABC):
    """
    Abstract base class for evaluation pipeline agents.

    Each agent receives the shared pipeline context, does one task, writes its
    outputs back into the context, and returns an AgentResult for the trace.
    If a `critical` agent fails, the pipeline stops instead of producing a
    grade from incomplete data.
    """

    name: str = "BaseAgent"
    icon: str = "🔧"
    description: str = "Base agent"
    critical: bool = False

    def execute(self, context: dict) -> AgentResult:
        start = time.perf_counter()

        def _elapsed() -> float:
            return round((time.perf_counter() - start) * 1000, 1)

        try:
            output = self.run(context) or {}
        except SkipAgent as skip:
            return AgentResult(
                agent_name=self.name,
                agent_icon=self.icon,
                description=self.description,
                status="skipped",
                duration_ms=_elapsed(),
                metadata={"reason": str(skip)},
            )
        except Exception as exc:
            logger.warning("Agent '%s' failed: %s", self.name, exc, exc_info=not self.critical)
            return AgentResult(
                agent_name=self.name,
                agent_icon=self.icon,
                description=self.description,
                status="failed",
                duration_ms=_elapsed(),
                error=str(exc),
                exception=exc,
            )

        return AgentResult(
            agent_name=self.name,
            agent_icon=self.icon,
            description=self.description,
            status="completed",
            duration_ms=_elapsed(),
            output=output,
            metadata=self._get_metadata(context, output),
        )

    @abstractmethod
    def run(self, context: dict) -> dict:
        """Core agent logic. Returns outputs for the trace."""

    def _get_metadata(self, context: dict, output: dict) -> dict:
        """Override to provide agent-specific metadata for tracing."""
        return {}
