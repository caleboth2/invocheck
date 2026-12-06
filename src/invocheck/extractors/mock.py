"""Extracteur simulé déterministe pour tests hors-ligne et développement."""

from __future__ import annotations

import json
import time
from decimal import Decimal
from pathlib import Path

from invocheck.core.models import LineItem, RawInvoiceExtraction
from invocheck.extractors.base import BaseExtractor, ExtractionOutput


def _default_mock_extraction() -> RawInvoiceExtraction:
    return RawInvoiceExtraction(
        vendor_name="MOCK FOURNISSEUR SARL",
        vendor_tax_id="M059400009999X",
        invoice_number="MOCK-2026-001",
        issue_date="2026-06-01",
        currency="XAF",
        lines=[
            LineItem(
                description="Prestation de test",
                quantity=Decimal("1"),
                unit_price=Decimal("100000"),
                line_total=Decimal("100000"),
            )
        ],
        subtotal_ht=Decimal("100000"),
        tax_rate=Decimal("19.25"),
        tax_amount=Decimal("19250"),
        total_ttc=Decimal("119250"),
    )


class MockExtractor(BaseExtractor):
    """Extracteur déterministe ne nécessitant ni réseau ni modèle IA."""

    def __init__(
        self,
        *,
        canned_extraction: RawInvoiceExtraction | None = None,
        ground_truth_dir: str | Path | None = None,
    ) -> None:
        self._canned = canned_extraction
        self._gt_dir = Path(ground_truth_dir) if ground_truth_dir else None
        self.call_count = 0

    @property
    def provider_name(self) -> str:
        return "mock"

    def extract(self, file_path: str | Path) -> ExtractionOutput:
        start = time.perf_counter()
        path = self.validate_file(file_path)
        self.call_count += 1

        if self._canned is not None:
            raw = self._canned
        elif self._gt_dir is not None:
            gt_file = self._gt_dir / f"{path.stem}.json"
            if not gt_file.is_file():
                raise FileNotFoundError(f"Vérité terrain absente pour {path.name} : {gt_file}")
            payload = json.loads(gt_file.read_text(encoding="utf-8"))
            raw = RawInvoiceExtraction.model_validate(payload["ground_truth"])
        else:
            raw = _default_mock_extraction()

        elapsed_ms = round((time.perf_counter() - start) * 1000, 3)
        return ExtractionOutput(
            extraction=raw,
            provider=self.provider_name,
            model_name="mock-v1",
            latency_ms=elapsed_ms,
            input_tokens=0,
            output_tokens=0,
        )
