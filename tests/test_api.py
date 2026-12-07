"""Tests d'intégration de l'API FastAPI via TestClient."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from invocheck.api.main import app

from invocheck.extractors import ExtractorError

client = TestClient(app)
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "samples"
GROUND_TRUTH_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "ground_truth"


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "invocheck"
    assert ".pdf" in body["supported_extensions"]


def test_extract_valid_invoice_preserves_filename() -> None:
    sample_path = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    with sample_path.open("rb") as handle:
        response = client.post(
            "/v1/extract",
            files={"file": ("inv_01_xaf_clean.pdf", handle, "application/pdf")},
            data={
                "profile": "ohada",
                "provider": "mock",
                "ground_truth_dir": str(GROUND_TRUTH_DIR),
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["file_name"] == "inv_01_xaf_clean.pdf"
    assert body["audit"]["status"] == "VALID"
    assert body["audit"]["invoice"]["currency"] == "XAF"


def test_extract_math_trap_returns_200_with_quarantine_verdict() -> None:
    trap_path = SAMPLES_DIR / "inv_26_trap_math_xaf.pdf"
    with trap_path.open("rb") as handle:
        response = client.post(
            "/v1/extract",
            files={"file": ("inv_26_trap_math_xaf.pdf", handle, "application/pdf")},
            data={
                "profile": "ohada",
                "provider": "mock",
                "ground_truth_dir": str(GROUND_TRUTH_DIR),
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["audit"]["status"] == "QUARANTINE"
    assert body["audit"]["anomalies"][0]["code"] == "MATH_MISMATCH"


def test_extract_rejects_unsupported_extension() -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("notes.txt", b"contenu texte", "text/plain")},
        data={"profile": "ohada", "provider": "mock"},
    )
    assert response.status_code == 400
    assert "non supportée" in response.json()["detail"]


def test_extract_rejects_empty_file() -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("vide.pdf", b"", "application/pdf")},
        data={"profile": "ohada", "provider": "mock"},
    )
    assert response.status_code == 400
    assert "vide" in response.json()["detail"]


def test_extract_rejects_unknown_profile() -> None:
    response = client.post(
        "/v1/extract",
        files={"file": ("facture.pdf", b"%PDF-1.4 contenu", "application/pdf")},
        data={"profile": "profil_inexistant", "provider": "mock"},
    )
    assert response.status_code == 400
    assert "Profil intégré inconnu" in response.json()["detail"]


def test_extract_maps_extractor_error_to_502(monkeypatch: pytest.MonkeyPatch) -> None:
    broken_extractor = MagicMock()
    broken_extractor.validate_file.side_effect = lambda p: p
    broken_extractor.extract.side_effect = ExtractorError("Quota API dépassé")

    monkeypatch.setattr("invocheck.api.main.build_extractor", lambda **_: broken_extractor)

    response = client.post(
        "/v1/extract",
        files={"file": ("facture.pdf", b"%PDF-1.4 contenu", "application/pdf")},
        data={"profile": "ohada", "provider": "gemini"},
    )
    assert response.status_code == 502
    assert "Quota API dépassé" in response.json()["detail"]


def test_extract_with_save_db_persists_result(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_repo = MagicMock()
    fake_repo.get_known_hashes.return_value = set()
    monkeypatch.setattr("invocheck.api.main._open_repository", lambda save_db, db_url: fake_repo)

    sample_path = SAMPLES_DIR / "inv_01_xaf_clean.pdf"
    with sample_path.open("rb") as handle:
        response = client.post(
            "/v1/extract",
            files={"file": ("inv_01_xaf_clean.pdf", handle, "application/pdf")},
            data={
                "profile": "ohada",
                "provider": "mock",
                "ground_truth_dir": str(GROUND_TRUTH_DIR),
                "save_db": "true",
            },
        )

    assert response.status_code == 200
    fake_repo.save_result.assert_called_once()
    fake_repo.close.assert_called_once()
