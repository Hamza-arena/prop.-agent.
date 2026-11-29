"""Pydantic schemas for Risk Agent and Document Completeness & Red-Flag Extraction."""

from typing import Literal

from pydantic import BaseModel, Field


class RiskSignal(BaseModel):
    """Individual investigation signal (never a claim of fraud)."""

    flag_type: str
    severity: Literal["low", "medium", "high"]
    score: float = Field(ge=0.0, le=1.0)
    reason: str
    evidence_ids: list[str] = Field(default_factory=list)


class RiskAgentOutput(BaseModel):
    """Structured output of the Risk Agent."""

    property_id: int
    overall_risk_score: float = Field(ge=0.0, le=1.0)
    risk_level: Literal["low", "medium", "high"]
    needs_human_review: bool
    signals: list[RiskSignal] = Field(default_factory=list)
    limitation_note: str


class ExtractedField(BaseModel):
    """OCR-extracted document field with confidence."""

    field_name: str
    field_value: str
    ocr_confidence: float = Field(ge=0.0, le=1.0)


class DocumentReviewOutput(BaseModel):
    """Output of Document Completeness & Red-Flag Extraction."""

    document_id: int
    filename: str
    document_type: str
    completeness_score: float = Field(ge=0.0, le=1.0)
    extracted_fields: list[ExtractedField] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    red_flags: list[str] = Field(default_factory=list)
    injection_detected: bool = False
    limitation_note: str
