"""Modèles de données typés pour l'extraction et l'audit de factures."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field


class AuditStatus(StrEnum):
    VALID = "VALID"
    QUARANTINE = "QUARANTINE"
    REJECTED = "REJECTED"


class AnomalyCode(StrEnum):
    MATH_MISMATCH = "MATH_MISMATCH"
    MISSING_REQUIRED_FIELD = "MISSING_REQUIRED_FIELD"
    INVALID_DATE = "INVALID_DATE"
    UNSUPPORTED_CURRENCY = "UNSUPPORTED_CURRENCY"
    INVALID_TAX_RATE = "INVALID_TAX_RATE"
    DUPLICATE_FILE = "DUPLICATE_FILE"


class Anomaly(BaseModel):
    code: AnomalyCode
    field: str
    message: str
    expected: str | None = None
    actual: str | None = None


class LineItem(BaseModel):
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal


class RawInvoiceExtraction(BaseModel):
    """Schéma brut produit par un extracteur (OCR / VLM) avant audit."""

    vendor_name: str | None = None
    vendor_tax_id: str | None = None
    invoice_number: str | None = None
    issue_date: str | None = None
    currency: str | None = None
    lines: list[LineItem] = Field(default_factory=list)
    subtotal_ht: Decimal | None = None
    tax_rate: Decimal | None = None
    tax_amount: Decimal | None = None
    total_ttc: Decimal | None = None


class ValidatedInvoice(BaseModel):
    """Facture certifiée conforme après passage des règles déterministes."""

    vendor_name: str
    vendor_tax_id: str | None = None
    invoice_number: str
    issue_date: date
    currency: str
    lines: list[LineItem]
    subtotal_ht: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    total_ttc: Decimal


class AuditResult(BaseModel):
    """Résultat complet d'un passage dans le moteur d'audit."""

    status: AuditStatus
    profile: str
    file_hash: str | None = None
    anomalies: list[Anomaly] = Field(default_factory=list)
    invoice: ValidatedInvoice | None = None
    raw_extraction: RawInvoiceExtraction
