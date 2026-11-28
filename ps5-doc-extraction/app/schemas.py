"""Pydantic schemas enforcing field-level status, evidence grounding, and uncertainty visibility."""

from __future__ import annotations

from enum import Enum
from typing import Generic, List, Optional, TypeVar
from pydantic import BaseModel, Field

T = TypeVar("T")


class FieldStatus(str, Enum):
    EXTRACTED = "extracted"
    MISSING = "missing"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


class ExtractionField(BaseModel, Generic[T]):
    value: Optional[T] = None
    status: FieldStatus
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    source_quote: Optional[str] = Field(None, description="Exact substring from document supporting value")
    warning: Optional[str] = None


class InvoiceLineItem(BaseModel):
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    line_total: Optional[float] = None


class InvoiceExtraction(BaseModel):
    vendor_name: ExtractionField[str]
    invoice_number: ExtractionField[str]
    invoice_date: ExtractionField[str]
    due_date: ExtractionField[str]
    currency: ExtractionField[str]
    subtotal: ExtractionField[float]
    tax_amount: ExtractionField[float]
    total_amount: ExtractionField[float]
    customer_name: ExtractionField[str]
    payment_terms: ExtractionField[str]
    line_items: List[InvoiceLineItem] = Field(default_factory=list)


class DocumentMetadata(BaseModel):
    filename: str
    size_bytes: int
    page_count: int
    extraction_mode: str  # "native_text" | "multimodal_ocr_fallback" | "mixed"
    ocr_triggered: bool
    extracted_char_count: int


class ValidationSummary(BaseModel):
    schema_valid: bool
    arithmetic_consistent: Optional[bool] = None
    grounded_fields_count: int
    ungrounded_warnings: List[str] = Field(default_factory=list)
    missing_or_not_found_fields: List[str] = Field(default_factory=list)
    ambiguous_fields: List[str] = Field(default_factory=list)
    overall_confidence: float = Field(0.0, ge=0.0, le=1.0)


class DocumentExtractionResponse(BaseModel):
    document: DocumentMetadata
    data: InvoiceExtraction
    validation: ValidationSummary
    llm_provider_used: str
    processing_time_sec: float
    warnings: List[str] = Field(default_factory=list)
