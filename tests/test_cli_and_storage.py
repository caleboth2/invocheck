"""Tests unitaires pour la CLI Typer (check, batch, eval) et PostgresInvoiceRepository."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from invocheck.cli.main import app
from invocheck.core import AuditStatus, RawInvoiceExtraction, process_invoice
from invocheck.extractors import MockExtractor
from invocheck.storage import PostgresInvoiceRepository

runner = CliRunner()
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "samples"
GROUND_TRUTH_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "ground_truth"


def test_cli_check_valid_invoice_returns_exit_0() -> None:
    sample = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    result = runner.invoke(
        app,
        [
            "check",
            str(sample),
            "--profile",
            "ohada",
            "--provider",
            "mock",
            "--ground-truth-dir",
            str(GROUND_TRUTH_DIR),
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["audit"]["status"] == "VALID"


def test_cli_check_quarantine_invoice_returns_exit_2() -> None:
    trap = SAMPLES_DIR / "inv_26_trap_math_xaf.pdf"
    result = runner.invoke(
        app,
        [
            "check",
            str(trap),
            "--profile",
            "ohada",
            "--provider",
            "mock",
            "--ground-truth-dir",
            str(GROUND_TRUTH_DIR),
        ],
    )
    assert result.exit_code == 2
    payload = json.loads(result.stdout)
    assert payload["audit"]["status"] == "QUARANTINE"


def test_cli_check_openai_compat_requires_model() -> None:
    sample = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    result = runner.invoke(
        app,
        ["check", str(sample), "--provider", "openai-compat"],
    )
    assert result.exit_code == 1
    assert "--model" in result.stderr


def test_cli_batch_processes_directory_and_detects_duplicates(tmp_path: Path) -> None:
    f1 = tmp_path / "a.pdf"
    f2 = tmp_path / "b_copy.pdf"
    f1.write_bytes(b"%PDF-1.4 identical bytes")
    f2.write_bytes(b"%PDF-1.4 identical bytes")

    result = runner.invoke(
        app,
        ["batch", str(tmp_path), "--profile", "ohada", "--provider", "mock"],
    )
    assert result.exit_code == 0
    summary = json.loads(result.stdout)
    assert summary["total_files"] == 2
    assert summary["counts"]["VALID"] == 1
    assert summary["counts"]["REJECTED"] == 1


def test_cli_eval_runs_full_30_invoice_benchmark_with_mock() -> None:
    result = runner.invoke(
        app,
        [
            "eval",
            "--samples-dir",
            str(SAMPLES_DIR),
            "--ground-truth-dir",
            str(GROUND_TRUTH_DIR),
            "--provider",
            "mock",
        ],
    )
    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["total_documents"] == 30
    assert report["verdict_accuracy_pct"] == 100.0
    assert report["mismatches"] == []


def test_postgres_repository_persists_valid_invoice_and_lines(
    tmp_path: Path, valid_xaf_raw: RawInvoiceExtraction
) -> None:
    pdf_file = tmp_path / "eneo.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 test db persistence")
    pipeline_res = process_invoice(
        pdf_file,
        MockExtractor(canned_extraction=valid_xaf_raw),
        "ohada",
    )
    assert pipeline_res.audit.status == AuditStatus.VALID

    fake_cursor = MagicMock()
    fake_cursor.fetchone.return_value = (42,)
    fake_cursor.fetchall.return_value = [(pipeline_res.audit.file_hash,)]

    fake_conn = MagicMock()
    fake_conn.cursor.return_value.__enter__.return_value = fake_cursor

    repo = PostgresInvoiceRepository(connection=fake_conn)
    repo.init_schema()
    repo.save_result(pipeline_res)
    hashes = repo.get_known_hashes()

    # 1 log + 1 invoice + 1 line = 3 INSERTs après init_schema
    assert fake_cursor.execute.call_count == 5
    assert pipeline_res.audit.file_hash in hashes
    assert fake_conn.commit.call_count == 2


def test_postgres_repository_skips_invoices_table_when_quarantined(
    tmp_path: Path, valid_xaf_raw: RawInvoiceExtraction
) -> None:
    pdf_file = tmp_path / "broken.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 broken math")
    broken_raw = valid_xaf_raw.model_copy(update={"total_ttc": valid_xaf_raw.total_ttc + 500})
    pipeline_res = process_invoice(
        pdf_file,
        MockExtractor(canned_extraction=broken_raw),
        "ohada",
    )
    assert pipeline_res.audit.status == AuditStatus.QUARANTINE

    fake_cursor = MagicMock()
    fake_conn = MagicMock()
    fake_conn.cursor.return_value.__enter__.return_value = fake_cursor

    repo = PostgresInvoiceRepository(connection=fake_conn)
    repo.save_result(pipeline_res)

    # Uniquement l'insertion dans extraction_logs, jamais dans invoices
    assert fake_cursor.execute.call_count == 1
    executed_sql = fake_cursor.execute.call_args[0][0]
    assert "INSERT INTO extraction_logs" in executed_sql


def test_cli_check_with_save_db_uses_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    sample = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    fake_repo = MagicMock()
    fake_repo.get_known_hashes.return_value = set()

    monkeypatch.setattr("invocheck.cli.main._open_repo", lambda save_db, db_url: fake_repo)

    result = runner.invoke(
        app,
        [
            "check",
            str(sample),
            "--provider",
            "mock",
            "--ground-truth-dir",
            str(GROUND_TRUTH_DIR),
            "--save-db",
        ],
    )
    assert result.exit_code == 0
    fake_repo.save_result.assert_called_once()
    fake_repo.close.assert_called_once()
