"""
app/llm/schema.py
-----------------
The structured output contract every LLM provider must return.

One JSON schema is shared by all providers (Claude structured outputs, OpenAI
strict json_schema, Gemini response schema), and one Pydantic model validates
whatever comes back, so a malformed reply can never reach the scoring code.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import List, Type

from pydantic import BaseModel, Field, ValidationError, field_validator


class LLMOutputError(ValueError):
    """Raised when a provider reply is not valid JSON matching the schema."""


def _clamp_score(value: float) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    return round(max(0.0, min(10.0, value)), 2)


# ─────────────────────────────────────────────
# Answer evaluation output
# ─────────────────────────────────────────────

class CriterionAssessment(BaseModel):
    score: float
    evidence: str = ""
    reason: str = ""

    @field_validator("score", mode="before")
    @classmethod
    def clamp_score(cls, value):
        return _clamp_score(value)


class CriteriaBlock(BaseModel):
    correctness: CriterionAssessment
    completeness: CriterionAssessment
    technical_depth: CriterionAssessment
    relevance: CriterionAssessment
    clarity: CriterionAssessment
    examples: CriterionAssessment
    originality: CriterionAssessment


class KeyPointAssessment(BaseModel):
    point: str
    status: str = "missing"
    evidence: str = ""

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value):
        value = str(value or "").strip().lower()
        return value if value in ("covered", "partial", "missing") else "missing"


class LLMEvaluation(BaseModel):
    """Validated rubric evaluation returned by an LLM provider."""

    criteria: CriteriaBlock
    key_points: List[KeyPointAssessment] = Field(default_factory=list)
    verdict: str = "partially_correct"
    verdict_reason: str = ""
    strengths: List[str] = Field(default_factory=list)
    weaknesses: List[str] = Field(default_factory=list)
    improvements: List[str] = Field(default_factory=list)
    feedback: str = ""
    model_answer: str = ""
    manipulation_detected: bool = False
    manipulation_note: str = ""

    @field_validator("verdict", mode="before")
    @classmethod
    def normalize_verdict(cls, value):
        from app.rubric import LLM_VERDICTS

        value = str(value or "").strip().lower().replace(" ", "_").replace("-", "_")
        return value if value in LLM_VERDICTS else "partially_correct"

    def criterion_scores(self) -> dict:
        from app.rubric import CRITERION_KEYS

        return {k: getattr(self.criteria, k).score for k in CRITERION_KEYS}

    def to_result_dict(self, weights: dict) -> dict:
        """Shape used by the pipeline. `score` is the weighted rubric total (0-10)."""
        from app.rubric import CRITERIA, weighted_total

        criteria = []
        for c in CRITERIA:
            item = getattr(self.criteria, c.key)
            criteria.append({
                "key": c.key,
                "criterion": c.label,
                "weight": weights.get(c.key, 0),
                "score": item.score,
                "max_score": 10.0,
                "evidence": item.evidence,
                "reason": item.reason,
            })
        key_points = [kp.model_dump() for kp in self.key_points if kp.point.strip()]
        return {
            "score": weighted_total(self.criterion_scores(), weights),
            "criteria_scores": criteria,
            "key_points": key_points,
            "missing_concepts": [kp["point"] for kp in key_points if kp["status"] != "covered"],
            "llm_verdict": self.verdict,
            "verdict_reason": self.verdict_reason,
            "rubric_feedback": self.verdict_reason,
            "strengths": [x for x in self.strengths if x.strip()],
            "weaknesses": [x for x in self.weaknesses if x.strip()],
            "improvements": [x for x in self.improvements if x.strip()],
            "feedback": self.feedback,
            "model_answer": self.model_answer.strip(),
            "manipulation_detected": self.manipulation_detected,
            "manipulation_note": self.manipulation_note,
        }


# Gemini builds its response schema from a plain model (no validators/defaults).
class _GCriterion(BaseModel):
    score: float
    evidence: str
    reason: str


class _GCriteria(BaseModel):
    correctness: _GCriterion
    completeness: _GCriterion
    technical_depth: _GCriterion
    relevance: _GCriterion
    clarity: _GCriterion
    examples: _GCriterion
    originality: _GCriterion


class _GKeyPoint(BaseModel):
    point: str
    status: str
    evidence: str


class GeminiEvaluationSchema(BaseModel):
    criteria: _GCriteria
    key_points: List[_GKeyPoint]
    verdict: str
    verdict_reason: str
    strengths: List[str]
    weaknesses: List[str]
    improvements: List[str]
    feedback: str
    model_answer: str
    manipulation_detected: bool
    manipulation_note: str


_STRING = {"type": "string"}
_STRING_LIST = {"type": "array", "items": {"type": "string"}}
_CRITERION_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "number", "description": "0 to 10."},
        "evidence": {"type": "string", "description": "Short verbatim quote from the student answer, or empty."},
        "reason": _STRING,
    },
    "required": ["score", "evidence", "reason"],
    "additionalProperties": False,
}
_CRITERIA_KEYS = ["correctness", "completeness", "technical_depth", "relevance", "clarity", "examples", "originality"]

# Strict-mode compatible: every property required, no additional properties.
EVALUATION_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "criteria": {
            "type": "object",
            "properties": {k: _CRITERION_SCHEMA for k in _CRITERIA_KEYS},
            "required": _CRITERIA_KEYS,
            "additionalProperties": False,
        },
        "key_points": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "point": _STRING,
                    "status": {"type": "string", "enum": ["covered", "partial", "missing"]},
                    "evidence": _STRING,
                },
                "required": ["point", "status", "evidence"],
                "additionalProperties": False,
            },
        },
        "verdict": {"type": "string", "enum": ["correct", "partially_correct", "incomplete", "incorrect",
                                               "irrelevant", "generic"]},
        "verdict_reason": _STRING,
        "strengths": _STRING_LIST,
        "weaknesses": _STRING_LIST,
        "improvements": _STRING_LIST,
        "feedback": _STRING,
        "model_answer": _STRING,
        "manipulation_detected": {"type": "boolean"},
        "manipulation_note": _STRING,
    },
    "required": ["criteria", "key_points", "verdict", "verdict_reason", "strengths", "weaknesses",
                 "improvements", "feedback", "model_answer", "manipulation_detected", "manipulation_note"],
    "additionalProperties": False,
}


# ─────────────────────────────────────────────
# Rubric generation output
# ─────────────────────────────────────────────

class RubricCriterion(BaseModel):
    criterion: str
    marks: float
    description: str = ""

    @field_validator("marks", mode="before")
    @classmethod
    def non_negative(cls, value):
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return 0.0


class GeneratedRubric(BaseModel):
    criteria: List[RubricCriterion] = Field(default_factory=list)


class _GeminiRubricCriterion(BaseModel):
    criterion: str
    marks: float
    description: str


class GeminiRubricSchema(BaseModel):
    criteria: List[_GeminiRubricCriterion]


RUBRIC_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "criteria": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "criterion": {"type": "string", "description": "Short name of what earns marks."},
                    "marks": {"type": "number", "description": "Marks for this criterion."},
                    "description": {"type": "string", "description": "What a full-credit answer shows."},
                },
                "required": ["criterion", "marks", "description"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["criteria"],
    "additionalProperties": False,
}


class DraftedReference(BaseModel):
    model_answer: str
    key_points: List[str] = Field(default_factory=list)


class GeminiReferenceSchema(BaseModel):
    model_answer: str
    key_points: List[str]


REFERENCE_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "model_answer": {"type": "string", "description": "Concise model answer a strong candidate would give."},
        "key_points": {"type": "array", "items": {"type": "string"},
                       "description": "3 to 6 points a full answer must contain."},
    },
    "required": ["model_answer", "key_points"],
    "additionalProperties": False,
}


# ─────────────────────────────────────────────
# Output specs and parsing
# ─────────────────────────────────────────────

@dataclass(frozen=True)
class OutputSpec:
    """Everything a provider needs to request and validate one JSON shape."""

    name: str
    json_schema: dict
    model: Type[BaseModel]          # validates the reply
    gemini_model: Type[BaseModel]   # Gemini builds its schema from a plain model


EVALUATION_SPEC = OutputSpec("answer_evaluation", EVALUATION_JSON_SCHEMA, LLMEvaluation, GeminiEvaluationSchema)
RUBRIC_SPEC = OutputSpec("generated_rubric", RUBRIC_JSON_SCHEMA, GeneratedRubric, GeminiRubricSchema)
REFERENCE_SPEC = OutputSpec("drafted_reference", REFERENCE_JSON_SCHEMA, DraftedReference, GeminiReferenceSchema)


def parse_structured(raw: str, model: Type[BaseModel]) -> BaseModel:
    """Parse a provider's raw text reply and validate it against `model`."""
    if not raw or not raw.strip():
        raise LLMOutputError("Provider returned an empty response.")

    text = raw.strip()
    # Tolerate Markdown fences from providers without native structured output.
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMOutputError(f"Provider returned invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise LLMOutputError("Provider returned JSON that is not an object.")

    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise LLMOutputError(f"Provider JSON does not match the schema: {exc}") from exc


def parse_evaluation(raw: str) -> LLMEvaluation:
    """Parse and validate a grading reply."""
    return parse_structured(raw, LLMEvaluation)
