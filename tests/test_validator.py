"""Tests unitaires du moteur d'audit comptable déterministe."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from invocheck.core import (
    AnomalyCode,
    AuditStatus,
    LineItem,
    RawInvoiceExtraction,
    audit_invoice,
)
from invocheck.profiles.loader import FiscalProfile


def test_valid_xaf_invoice(
    valid_xaf_raw: RawInvoiceExtraction, ohada_profile: FiscalProfile
) -> None:
    result = audit_invoice(valid_xaf_raw, ohada_profile, file_hash="abc123")
    assert result.status == AuditStatus.VALID
    assert result.anomalies == []
    assert result.invoice is not None
    assert result.invoice.issue_date == date(2026, 5, 14)
    assert result.invoice.total_ttc == Decimal("119250")


def test_valid_eur_invoice(valid_eur_raw: RawInvoiceExtraction, fr_profile: FiscalProfile) -> None:
    result = audit_invoice(valid_eur_raw, fr_profile)
    assert result.status == AuditStatus.VALID
    assert result.anomalies == []
    assert result.invoice is not None
    assert result.invoice.total_ttc == Decimal("120.00")


def test_duplicate_file_rejected_immediately(
    valid_xaf_raw: RawInvoiceExtraction, ohada_profile: FiscalProfile
) -> None:
    result = audit_invoice(valid_xaf_raw, ohada_profile, file_hash="deadbeef", is_duplicate=True)
    assert result.status == AuditStatus.REJECTED
    assert result.invoice is None
    assert [a.code for a in result.anomalies] == [AnomalyCode.DUPLICATE_FILE]


@pytest.mark.parametrize(
    ("total_ttc", "expected_status"),
    [
        (Decimal("119250"), AuditStatus.VALID),
        (Decimal("119251"), AuditStatus.VALID),  # Écart 1 FCFA = tolérance OHADA
        (Decimal("119249"), AuditStatus.VALID),  # Écart -1 FCFA = tolérance OHADA
        (Decimal("119252"), AuditStatus.QUARANTINE),  # Écart 2 FCFA = bloqué
    ],
)
def test_rounding_tolerance_boundary_xaf(
    valid_xaf_raw: RawInvoiceExtraction,
    ohada_profile: FiscalProfile,
    total_ttc: Decimal,
    expected_status: AuditStatus,
) -> None:
    raw = valid_xaf_raw.model_copy(update={"total_ttc": total_ttc})
    result = audit_invoice(raw, ohada_profile)
    assert result.status == expected_status


@pytest.mark.parametrize(
    ("total_ttc", "expected_status"),
    [
        (Decimal("120.00"), AuditStatus.VALID),
        (Decimal("120.01"), AuditStatus.VALID),  # Écart 0.01 EUR = tolérance FR
        (Decimal("120.02"), AuditStatus.QUARANTINE),  # Écart 0.02 EUR = bloqué
    ],
)
def test_rounding_tolerance_boundary_eur(
    valid_eur_raw: RawInvoiceExtraction,
    fr_profile: FiscalProfile,
    total_ttc: Decimal,
    expected_status: AuditStatus,
) -> None:
    raw = valid_eur_raw.model_copy(update={"total_ttc": total_ttc})
    result = audit_invoice(raw, fr_profile)
    assert result.status == expected_status


def test_lines_sum_mismatch_triggers_quarantine(
    valid_xaf_raw: RawInvoiceExtraction, ohada_profile: FiscalProfile
) -> None:
    wrong_line = LineItem(
        description="Article modifié",
        quantity=Decimal("1"),
        unit_price=Decimal("80000"),
        line_total=Decimal("80000"),
    )
    raw = valid_xaf_raw.model_copy(update={"lines": [wrong_line]})
    result = audit_invoice(raw, ohada_profile)

    assert result.status == AuditStatus.QUARANTINE
    assert any(
        a.code == AnomalyCode.MATH_MISMATCH and a.field == "subtotal_ht" for a in result.anomalies
    )


def test_tax_amount_mismatch_triggers_quarantine(
    valid_eur_raw: RawInvoiceExtraction, fr_profile: FiscalProfile
) -> None:
    raw = valid_eur_raw.model_copy(
        update={"tax_amount": Decimal("25.00"), "total_ttc": Decimal("125.00")}
    )
    result = audit_invoice(raw, fr_profile)

    assert result.status == AuditStatus.QUARANTINE
    assert [a.code for a in result.anomalies] == [AnomalyCode.MATH_MISMATCH]
    assert result.anomalies[0].field == "tax_amount"


@pytest.mark.parametrize("field_name", ["vendor_name", "invoice_number", "currency"])
@pytest.mark.parametrize("bad_value", [None, "", "   "])
def test_missing_required_text_fields(
    valid_xaf_raw: RawInvoiceExtraction,
    ohada_profile: FiscalProfile,
    field_name: str,
    bad_value: str | None,
) -> None:
    raw = valid_xaf_raw.model_copy(update={field_name: bad_value})
    result = audit_invoice(raw, ohada_profile)

    assert result.status == AuditStatus.QUARANTINE
    assert any(
        a.code == AnomalyCode.MISSING_REQUIRED_FIELD and a.field == field_name
        for a in result.anomalies
    )


@pytest.mark.parametrize("field_name", ["subtotal_ht", "tax_amount", "total_ttc"])
def test_missing_required_amount_fields(
    valid_eur_raw: RawInvoiceExtraction,
    fr_profile: FiscalProfile,
    field_name: str,
) -> None:
    raw = valid_eur_raw.model_copy(update={field_name: None})
    result = audit_invoice(raw, fr_profile)

    assert result.status == AuditStatus.QUARANTINE
    assert any(
        a.code == AnomalyCode.MISSING_REQUIRED_FIELD and a.field == field_name
        for a in result.anomalies
    )


def test_tax_id_requirement_controlled_by_profile(
    valid_xaf_raw: RawInvoiceExtraction, ohada_profile: FiscalProfile
) -> None:
    raw_without_tax_id = valid_xaf_raw.model_copy(update={"vendor_tax_id": None})

    strict_result = audit_invoice(raw_without_tax_id, ohada_profile)
    assert strict_result.status == AuditStatus.QUARANTINE
    assert any(a.field == "vendor_tax_id" for a in strict_result.anomalies)

    relaxed_profile = ohada_profile.model_copy(update={"require_tax_id": False})
    relaxed_result = audit_invoice(raw_without_tax_id, relaxed_profile)
    assert relaxed_result.status == AuditStatus.VALID


@pytest.mark.parametrize("date_str", ["2026-05-14", "14/05/2026", "14-05-2026"])
def test_supported_date_formats_normalized(
    valid_xaf_raw: RawInvoiceExtraction,
    ohada_profile: FiscalProfile,
    date_str: str,
) -> None:
    raw = valid_xaf_raw.model_copy(update={"issue_date": date_str})
    result = audit_invoice(raw, ohada_profile)

    assert result.status == AuditStatus.VALID
    assert result.invoice is not None
    assert result.invoice.issue_date == date(2026, 5, 14)


@pytest.mark.parametrize("bad_date", [None, "", "32/13/2026", "2026/05/14", "date-illisible"])
def test_invalid_dates_trigger_quarantine(
    valid_eur_raw: RawInvoiceExtraction,
    fr_profile: FiscalProfile,
    bad_date: str | None,
) -> None:
    raw = valid_eur_raw.model_copy(update={"issue_date": bad_date})
    result = audit_invoice(raw, fr_profile)

    assert result.status == AuditStatus.QUARANTINE
    assert any(a.code == AnomalyCode.INVALID_DATE for a in result.anomalies)


def test_unsupported_currency_triggers_quarantine(
    valid_eur_raw: RawInvoiceExtraction, ohada_profile: FiscalProfile
) -> None:
    # Facture EUR auditée avec le profil OHADA (XAF/XOF uniquement)
    result = audit_invoice(valid_eur_raw, ohada_profile)
    assert result.status == AuditStatus.QUARANTINE
    assert any(a.code == AnomalyCode.UNSUPPORTED_CURRENCY for a in result.anomalies)


def test_invalid_tax_rate_triggers_quarantine(
    valid_xaf_raw: RawInvoiceExtraction, ohada_profile: FiscalProfile
) -> None:
    # Taux 20% invalide en zone OHADA (où la TVA est 19.25%, 18% ou 0%)
    raw = valid_xaf_raw.model_copy(
        update={
            "tax_rate": Decimal("20"),
            "tax_amount": Decimal("20000"),
            "total_ttc": Decimal("120000"),
        }
    )
    result = audit_invoice(raw, ohada_profile)
    assert result.status == AuditStatus.QUARANTINE
    assert any(a.code == AnomalyCode.INVALID_TAX_RATE for a in result.anomalies)


def test_multiple_anomalies_accumulated_in_single_pass(
    ohada_profile: FiscalProfile,
) -> None:
    corrupted = RawInvoiceExtraction(
        vendor_name="FOURNISSEUR DOUTEUX",
        vendor_tax_id="M000000000001A",
        invoice_number="ERR-99",
        issue_date="31/02/2026",  # Date impossible
        currency="USD",  # Devise interdite
        subtotal_ht=Decimal("10000"),
        tax_rate=Decimal("19.25"),
        tax_amount=Decimal("1925"),
        total_ttc=Decimal("99999"),  # Calcul faux
    )
    result = audit_invoice(corrupted, ohada_profile)

    codes = {a.code for a in result.anomalies}
    assert result.status == AuditStatus.QUARANTINE
    assert codes == {
        AnomalyCode.INVALID_DATE,
        AnomalyCode.UNSUPPORTED_CURRENCY,
        AnomalyCode.MATH_MISMATCH,
    }
