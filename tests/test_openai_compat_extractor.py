"""Tests unitaires hors-ligne pour OpenAICompatibleExtractor (Ollama, OpenAI, Groq, Mistral...)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from reportlab.pdfgen import canvas

from invocheck.core import AnomalyCode, AuditStatus, process_invoice
from invocheck.extractors import ExtractorError, OpenAICompatibleExtractor

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "samples"


def _fake_chat_response(
    json_content: str, prompt_tokens: int = 350, completion_tokens: int = 110
) -> object:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json_content))],
        usage=SimpleNamespace(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        ),
    )


def test_openai_compat_allows_local_base_url_without_api_key() -> None:
    mock_client = MagicMock()
    extractor = OpenAICompatibleExtractor(
        model_name="qwen2.5:3b",
        base_url="http://localhost:11434/v1",
        provider_label="ollama",
        client=mock_client,
    )
    assert extractor.provider_name == "ollama"


def test_openai_compat_requires_api_key_when_no_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAICompatibleExtractor(model_name="gpt-4o-mini")


def test_openai_compat_extracts_native_pdf_and_metrics() -> None:
    sample_pdf = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    payload = """
    {
      "vendor_name": "ENEO CAMEROUN SA",
      "vendor_tax_id": "M059400001234A",
      "invoice_number": "FAC-2026-1001",
      "issue_date": "2026-04-12",
      "currency": "XAF",
      "lines": [],
      "subtotal_ht": "150000",
      "tax_rate": "19.25",
      "tax_amount": "28875",
      "total_ttc": "178875"
    }
    """

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _fake_chat_response(payload)

    extractor = OpenAICompatibleExtractor(
        model_name="llama-3.3-70b",
        api_key="fake-key",
        provider_label="groq",
        client=mock_client,
    )
    output = extractor.extract(sample_pdf)

    assert output.provider == "groq"
    assert output.model_name == "llama-3.3-70b"
    assert output.input_tokens == 350
    assert output.output_tokens == 110
    assert output.extraction.total_ttc == Decimal("178875")

    sent_messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
    assert "FAC-2026-1001" in sent_messages[1]["content"]


def test_openai_compat_encodes_image_as_base64_data_url() -> None:
    sample_png = SAMPLES_DIR / "inv_09_xaf_receipt.png"
    payload = '{"vendor_name": "BOULANGERIE", "total_ttc": "15000"}'

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _fake_chat_response(payload)

    extractor = OpenAICompatibleExtractor(
        model_name="gpt-4o-mini",
        api_key="fake-key",
        client=mock_client,
    )
    output = extractor.extract(sample_png)

    assert output.extraction.total_ttc == Decimal("15000")
    user_content = mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert isinstance(user_content, list)
    assert user_content[1]["type"] == "image_url"
    assert user_content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_openai_compat_scanned_pdf_uses_injected_ocr_fn(tmp_path: Path) -> None:
    scanned_pdf = tmp_path / "scan.pdf"
    pdf_canvas = canvas.Canvas(str(scanned_pdf))
    pdf_canvas.showPage()
    pdf_canvas.save()

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _fake_chat_response(
        '{"vendor_name": "SCAN SARL", "total_ttc": "50000"}'
    )

    with pytest.raises(ExtractorError, match="ocr_fn"):
        OpenAICompatibleExtractor(
            model_name="qwen2.5:3b",
            base_url="http://localhost:11434/v1",
            client=mock_client,
        ).extract(scanned_pdf)

    extractor_with_ocr = OpenAICompatibleExtractor(
        model_name="qwen2.5:3b",
        base_url="http://localhost:11434/v1",
        ocr_fn=lambda _: "FACTURE SCAN SARL TOTAL TTC 50000 XAF",
        client=mock_client,
    )
    output = extractor_with_ocr.extract(scanned_pdf)
    assert output.extraction.vendor_name == "SCAN SARL"


def test_pipeline_end_to_end_with_openai_compat_extractor() -> None:
    trap_pdf = SAMPLES_DIR / "inv_26_trap_math_xaf.pdf"
    trap_json = """
    {
      "vendor_name": "SOCIÉTÉ GÉNÉRALE TRAVAUX DLA",
      "vendor_tax_id": "M061100998877Z",
      "invoice_number": "FAC-2026-9026",
      "issue_date": "2026-10-14",
      "currency": "XAF",
      "lines": [],
      "subtotal_ht": "100000",
      "tax_rate": "19.25",
      "tax_amount": "19250",
      "total_ttc": "125000"
    }
    """
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _fake_chat_response(trap_json)

    extractor = OpenAICompatibleExtractor(
        model_name="mistral-small-latest",
        base_url="https://api.mistral.ai/v1",
        api_key="fake-key",
        provider_label="mistral",
        client=mock_client,
    )
    result = process_invoice(trap_pdf, extractor, "ohada")

    assert result.audit.status == AuditStatus.QUARANTINE
    assert [a.code for a in result.audit.anomalies] == [AnomalyCode.MATH_MISMATCH]
