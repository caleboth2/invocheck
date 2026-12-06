"""Tests unitaires pour BaseExtractor, le hash SHA-256, MockExtractor et le pipeline."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from invocheck.core import (
    AnomalyCode,
    AuditStatus,
    RawInvoiceExtraction,
    compute_file_sha256,
    process_invoice,
)
from invocheck.extractors import BaseExtractor, MockExtractor

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "samples"
GROUND_TRUTH_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "ground_truth"


def test_base_extractor_cannot_be_instantiated_directly() -> None:
    with pytest.raises(TypeError):
        BaseExtractor()  # type: ignore[abstract]


def test_compute_file_sha256_matches_standard_digest(tmp_path: Path) -> None:
    sample = tmp_path / "facture.pdf"
    content = b"%PDF-1.4 contenu de test deterministe"
    sample.write_bytes(content)

    expected_digest = hashlib.sha256(content).hexdigest()
    assert compute_file_sha256(sample) == expected_digest


def test_compute_file_sha256_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        compute_file_sha256(tmp_path / "inexistant.pdf")


def test_extractor_rejects_empty_and_unsupported_files(tmp_path: Path) -> None:
    extractor = MockExtractor()

    empty_pdf = tmp_path / "vide.pdf"
    empty_pdf.write_bytes(b"")
    with pytest.raises(ValueError, match="vide"):
        extractor.extract(empty_pdf)

    unsupported = tmp_path / "notes.txt"
    unsupported.write_text("pas une facture", encoding="utf-8")
    with pytest.raises(ValueError, match="non supportée"):
        extractor.extract(unsupported)


def test_mock_extractor_with_canned_extraction(
    tmp_path: Path, valid_eur_raw: RawInvoiceExtraction
) -> None:
    fake_pdf = tmp_path / "ovh.pdf"
    fake_pdf.write_bytes(b"%PDF-1.4 fake")

    extractor = MockExtractor(canned_extraction=valid_eur_raw)
    output = extractor.extract(fake_pdf)

    assert output.provider == "mock"
    assert output.extraction.invoice_number == "FR-2026-0042"
    assert extractor.call_count == 1


def test_pipeline_end_to_end_and_duplicate_short_circuit(
    tmp_path: Path, valid_xaf_raw: RawInvoiceExtraction
) -> None:
    invoice_file = tmp_path / "eneo.pdf"
    invoice_file.write_bytes(b"%PDF-1.4 eneo facture 001")

    extractor = MockExtractor(canned_extraction=valid_xaf_raw)
    seen_hashes: set[str] = set()

    # 1er passage : extrait et validé
    first = process_invoice(invoice_file, extractor, "ohada", known_hashes=seen_hashes)
    assert first.audit.status == AuditStatus.VALID
    assert first.skipped_extraction is False
    assert extractor.call_count == 1
    assert first.audit.file_hash in seen_hashes

    # 2e passage sur le même fichier : bloqué avant même d'appeler l'extracteur
    second = process_invoice(invoice_file, extractor, "ohada", known_hashes=seen_hashes)
    assert second.audit.status == AuditStatus.REJECTED
    assert second.skipped_extraction is True
    assert extractor.call_count == 1  # Aucun nouvel appel IA
    assert [a.code for a in second.audit.anomalies] == [AnomalyCode.DUPLICATE_FILE]


def test_pipeline_with_mock_ground_truth_on_benchmark_sample() -> None:
    sample_file = SAMPLES_DIR / "inv_26_trap_math_xaf.pdf"
    extractor = MockExtractor(ground_truth_dir=GROUND_TRUTH_DIR)

    result = process_invoice(sample_file, extractor, "ohada")

    assert result.audit.status == AuditStatus.QUARANTINE
    assert [a.code for a in result.audit.anomalies] == [AnomalyCode.MATH_MISMATCH]
