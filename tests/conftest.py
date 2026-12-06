"""Fixtures partagées pour la suite de tests invocheck."""

from __future__ import annotations

from decimal import Decimal

import pytest

from invocheck.core import LineItem, RawInvoiceExtraction
from invocheck.profiles.loader import FiscalProfile, load_profile


@pytest.fixture
def ohada_profile() -> FiscalProfile:
    return load_profile("ohada")


@pytest.fixture
def fr_profile() -> FiscalProfile:
    return load_profile("fr")


@pytest.fixture
def valid_xaf_raw() -> RawInvoiceExtraction:
    return RawInvoiceExtraction(
        vendor_name="ENEO CAMEROUN SA",
        vendor_tax_id="M059400001234A",
        invoice_number="FAC-2026-0001",
        issue_date="2026-05-14",
        currency="XAF",
        lines=[
            LineItem(
                description="Maintenance réseau",
                quantity=Decimal("2"),
                unit_price=Decimal("50000"),
                line_total=Decimal("100000"),
            )
        ],
        subtotal_ht=Decimal("100000"),
        tax_rate=Decimal("19.25"),
        tax_amount=Decimal("19250"),
        total_ttc=Decimal("119250"),
    )


@pytest.fixture
def valid_eur_raw() -> RawInvoiceExtraction:
    return RawInvoiceExtraction(
        vendor_name="OVHCLOUD SAS",
        vendor_tax_id="FR22424761419",
        invoice_number="FR-2026-0042",
        issue_date="14/05/2026",
        currency="EUR",
        lines=[
            LineItem(
                description="Hébergement VPS",
                quantity=Decimal("1"),
                unit_price=Decimal("100.00"),
                line_total=Decimal("100.00"),
            )
        ],
        subtotal_ht=Decimal("100.00"),
        tax_rate=Decimal("20.00"),
        tax_amount=Decimal("20.00"),
        total_ttc=Decimal("120.00"),
    )
