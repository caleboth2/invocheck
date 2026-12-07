"""Tests unitaires hors-ligne pour GeminiExtractor (Structured Outputs, retries, télémétrie)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai.errors import APIError

from invocheck.core import AuditStatus, process_invoice
from invocheck.extractors import ExtractorError, GeminiExtractor

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "samples"


def _fake_response(json_text: str, prompt_tokens: int = 420, output_tokens: int = 135) -> object:
    return SimpleNamespace(
        text=json_text,
        parsed=None,
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=output_tokens,
        ),
    )


def test_gemini_extractor_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        GeminiExtractor()


def test_gemini_extractor_parses_structured_output_and_metrics() -> None:
    sample_pdf = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    payload = """
    {
      "vendor_name": "ENEO CAMEROUN SA",
      "vendor_tax_id": "M059400001234A",
      "invoice_number": "FAC-2026-1001",
      "issue_date": "2026-04-12",
      "currency": "XAF",
      "lines": [
        {
          "description": "Maintenance serveur & réseau",
          "quantity": "2",
          "unit_price": "75000",
          "line_total": "150000"
        }
      ],
      "subtotal_ht": "150000",
      "tax_rate": "19.25",
      "tax_amount": "28875",
      "total_ttc": "178875"
    }
    """

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = _fake_response(payload)

    extractor = GeminiExtractor(
        api_key="fake-key",
        model_name="gemini-3.5-flash-lite",
        client=mock_client,
    )
    output = extractor.extract(sample_pdf)

    assert output.provider == "gemini"
    assert output.model_name == "gemini-3.5-flash-lite"
    assert output.latency_ms >= 0.0
    assert output.input_tokens == 420
    assert output.output_tokens == 135
    assert output.extraction.subtotal_ht == Decimal("150000")
    assert output.extraction.total_ttc == Decimal("178875")
    assert len(output.extraction.lines) == 1
    assert output.extraction.lines[0].unit_price == Decimal("75000")


def test_gemini_extractor_retries_on_transient_rate_limit() -> None:
    sample_png = SAMPLES_DIR / "inv_09_xaf_receipt.png"
    valid_json = '{"vendor_name": "BOULANGERIE", "total_ttc": "10000"}'

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        APIError(429, {"error": {"message": "Resource exhausted"}}),
        _fake_response(valid_json, prompt_tokens=300, output_tokens=80),
    ]

    extractor = GeminiExtractor(
        api_key="fake-key",
        max_retries=2,
        retry_backoff_seconds=0.0,
        client=mock_client,
    )
    output = extractor.extract(sample_png)

    assert mock_client.models.generate_content.call_count == 2
    assert output.extraction.vendor_name == "BOULANGERIE"
    assert output.extraction.total_ttc == Decimal("10000")


def test_gemini_extractor_fails_fast_on_unauthorized_error() -> None:
    sample_pdf = SAMPLES_DIR / "inv_01_xaf_clean.pdf"

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = APIError(
        401, {"error": {"message": "Invalid API key"}}
    )

    extractor = GeminiExtractor(
        api_key="bad-key",
        max_retries=3,
        retry_backoff_seconds=0.0,
        client=mock_client,
    )

    with pytest.raises(ExtractorError, match="401"):
        extractor.extract(sample_pdf)

    assert mock_client.models.generate_content.call_count == 1


def test_gemini_extractor_raises_on_empty_response() -> None:
    sample_pdf = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        text="",
        parsed=None,
        usage_metadata=None,
    )

    extractor = GeminiExtractor(api_key="fake-key", client=mock_client)
    with pytest.raises(ExtractorError, match="vide"):
        extractor.extract(sample_pdf)


def test_pipeline_end_to_end_with_gemini_extractor_catches_math_trap() -> None:
    trap_pdf = SAMPLES_DIR / "inv_26_trap_math_xaf.pdf"
    trap_json = """
    {
      "vendor_name": "SOCIÉTÉ GÉNÉRALE TRAVAUX DLA",
      "vendor_tax_id": "M061100998877Z",
      "invoice_number": "FAC-2026-9026",
      "issue_date": "2026-10-14",
      "currency": "XAF",
      "lines": [
        {
          "description": "Installation climatisation bureau",
          "quantity": "1",
          "unit_price": "100000",
          "line_total": "100000"
        }
      ],
      "subtotal_ht": "100000",
      "tax_rate": "19.25",
      "tax_amount": "19250",
      "total_ttc": "125000"
    }
    """
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = _fake_response(trap_json)

    extractor = GeminiExtractor(api_key="fake-key", client=mock_client)
    result = process_invoice(trap_pdf, extractor, "ohada")

    assert result.audit.status == AuditStatus.QUARANTINE
    assert result.extraction_meta is not None
    assert result.extraction_meta.provider == "gemini"
