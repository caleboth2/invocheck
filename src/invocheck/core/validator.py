"""Moteur d'audit comptable déterministe piloté par profil fiscal."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from invocheck.core.models import (
    Anomaly,
    AnomalyCode,
    AuditResult,
    AuditStatus,
    RawInvoiceExtraction,
    ValidatedInvoice,
)
from invocheck.profiles.loader import FiscalProfile


def _parse_invoice_date(raw_date: str | None) -> date | None:
    """Normalise une date ISO (YYYY-MM-DD) ou francophone (DD/MM/YYYY)."""
    if not raw_date or not raw_date.strip():
        return None
    cleaned = raw_date.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def audit_invoice(
    raw: RawInvoiceExtraction,
    profile: FiscalProfile,
    *,
    file_hash: str | None = None,
    is_duplicate: bool = False,
) -> AuditResult:
    """Évalue une extraction brute selon les règles d'un profil fiscal."""
    if is_duplicate:
        return AuditResult(
            status=AuditStatus.REJECTED,
            profile=profile.name,
            file_hash=file_hash,
            anomalies=[
                Anomaly(
                    code=AnomalyCode.DUPLICATE_FILE,
                    field="file_hash",
                    message="Fichier déjà traité (empreinte SHA-256 identique).",
                    actual=file_hash,
                )
            ],
            raw_extraction=raw,
        )

    anomalies: list[Anomaly] = []

    # 1. Contrôle des champs obligatoires
    required_text = {
        "vendor_name": raw.vendor_name,
        "invoice_number": raw.invoice_number,
        "currency": raw.currency,
    }
    for field_name, value in required_text.items():
        if not value or not value.strip():
            anomalies.append(
                Anomaly(
                    code=AnomalyCode.MISSING_REQUIRED_FIELD,
                    field=field_name,
                    message=f"Champ obligatoire manquant ou vide : {field_name}.",
                )
            )

    if profile.require_tax_id and (not raw.vendor_tax_id or not raw.vendor_tax_id.strip()):
        anomalies.append(
            Anomaly(
                code=AnomalyCode.MISSING_REQUIRED_FIELD,
                field="vendor_tax_id",
                message="Identifiant fiscal fournisseur requis par ce profil.",
            )
        )

    required_amounts = {
        "subtotal_ht": raw.subtotal_ht,
        "tax_amount": raw.tax_amount,
        "total_ttc": raw.total_ttc,
    }
    for field_name, amount in required_amounts.items():
        if amount is None:
            anomalies.append(
                Anomaly(
                    code=AnomalyCode.MISSING_REQUIRED_FIELD,
                    field=field_name,
                    message=f"Montant obligatoire manquant : {field_name}.",
                )
            )

    # 2. Contrôle et normalisation de la date
    parsed_date = _parse_invoice_date(raw.issue_date)
    if parsed_date is None:
        anomalies.append(
            Anomaly(
                code=AnomalyCode.INVALID_DATE,
                field="issue_date",
                message="Date absente ou invalide.",
                actual=raw.issue_date,
            )
        )

    # 3. Contrôle de la devise
    currency = raw.currency.strip().upper() if raw.currency else ""
    if currency and currency not in profile.allowed_currencies:
        anomalies.append(
            Anomaly(
                code=AnomalyCode.UNSUPPORTED_CURRENCY,
                field="currency",
                message=f"Devise '{currency}' non autorisée pour le profil '{profile.name}'.",
                expected=", ".join(profile.allowed_currencies),
                actual=currency,
            )
        )

    # 4. Contrôle du taux de TVA
    if (
        raw.tax_rate is not None
        and profile.allowed_tax_rates
        and raw.tax_rate not in profile.allowed_tax_rates
    ):
        anomalies.append(
            Anomaly(
                code=AnomalyCode.INVALID_TAX_RATE,
                field="tax_rate",
                message=f"Taux de TVA {raw.tax_rate}% non reconnu pour '{profile.name}'.",
                expected=", ".join(str(r) for r in profile.allowed_tax_rates),
                actual=str(raw.tax_rate),
            )
        )

    # 5. Contrôles arithmétiques stricts (Decimal + tolérance d'arrondi)
    tol = profile.rounding_tolerance
    if raw.subtotal_ht is not None and raw.lines:
        lines_sum = sum((item.line_total for item in raw.lines), Decimal("0"))
        if abs(lines_sum - raw.subtotal_ht) > tol:
            anomalies.append(
                Anomaly(
                    code=AnomalyCode.MATH_MISMATCH,
                    field="subtotal_ht",
                    message="La somme des lignes ne correspond pas au Total HT.",
                    expected=str(lines_sum),
                    actual=str(raw.subtotal_ht),
                )
            )

    if raw.subtotal_ht is not None and raw.tax_rate is not None and raw.tax_amount is not None:
        expected_tax = raw.subtotal_ht * raw.tax_rate / Decimal("100")
        if abs(expected_tax - raw.tax_amount) > tol:
            anomalies.append(
                Anomaly(
                    code=AnomalyCode.MATH_MISMATCH,
                    field="tax_amount",
                    message="Montant de TVA incohérent avec le HT et le taux.",
                    expected=str(expected_tax),
                    actual=str(raw.tax_amount),
                )
            )

    if raw.subtotal_ht is not None and raw.tax_amount is not None and raw.total_ttc is not None:
        expected_ttc = raw.subtotal_ht + raw.tax_amount
        if abs(expected_ttc - raw.total_ttc) > tol:
            anomalies.append(
                Anomaly(
                    code=AnomalyCode.MATH_MISMATCH,
                    field="total_ttc",
                    message="Erreur arithmétique : HT + TVA différent du TTC.",
                    expected=str(expected_ttc),
                    actual=str(raw.total_ttc),
                )
            )

    if anomalies:
        return AuditResult(
            status=AuditStatus.QUARANTINE,
            profile=profile.name,
            file_hash=file_hash,
            anomalies=anomalies,
            raw_extraction=raw,
        )

    validated = ValidatedInvoice(
        vendor_name=raw.vendor_name.strip(),  # type: ignore[union-attr]
        vendor_tax_id=raw.vendor_tax_id.strip() if raw.vendor_tax_id else None,
        invoice_number=raw.invoice_number.strip(),  # type: ignore[union-attr]
        issue_date=parsed_date,  # type: ignore[arg-type]
        currency=currency,
        lines=raw.lines,
        subtotal_ht=raw.subtotal_ht,  # type: ignore[arg-type]
        tax_rate=raw.tax_rate if raw.tax_rate is not None else Decimal("0"),
        tax_amount=raw.tax_amount,  # type: ignore[arg-type]
        total_ttc=raw.total_ttc,  # type: ignore[arg-type]
    )

    return AuditResult(
        status=AuditStatus.VALID,
        profile=profile.name,
        file_hash=file_hash,
        anomalies=[],
        invoice=validated,
        raw_extraction=raw,
    )
