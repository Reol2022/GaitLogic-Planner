"""Read-only projection of the assessed request, never an authorization."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError


class DecisionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: str
    source_kind: str
    fact_key: str
    source_ref: str
    observed_at: str | None = None
    semantic_value: str | None = None
    usability: str


class DecisionKnowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    source_id: str
    version: str
    evidence_level: str


class CoachingDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["1.0"] = "1.0"
    decision_type: Literal["TODAY_TRAINING","TRAINING_ANALYSIS","PLAN_DISCUSSION","ABILITY_ASSESSMENT"]
    status: Literal["ADVISORY"] = "ADVISORY"
    assessment: dict[str, JsonValue]
    observations: list[DecisionEvidence] = Field(default_factory=list,max_length=16)
    derived_metrics: list[DecisionEvidence] = Field(default_factory=list,max_length=16)
    scientific_evidence: list[DecisionKnowledge] = Field(default_factory=list,max_length=6)
    evidence_refs: list[str] = Field(default_factory=list,max_length=32)
    coaching_inferences: list[str] = Field(default_factory=list,max_length=4)
    recommendations: list[str] = Field(default_factory=list,max_length=4)
    uncertainties: list[str] = Field(default_factory=list,max_length=20)
    warnings: list[str] = Field(default_factory=list,max_length=20)
    reevaluation_condition: str
    proposal_ref: str | None = None


def read_coaching_decision(value):
    try:
        return CoachingDecision.model_validate(value) if value is not None else None
    except ValidationError:
        return None
