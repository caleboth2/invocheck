"""Tests de régression automatisés sur les 30 vérités terrain du benchmark."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from invocheck.core import RawInvoiceExtraction, audit_invoice
from invocheck.profiles.loader import load_profile

GROUND_TRUTH_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "ground_truth"
GROUND_TRUTH_FILES = sorted(GROUND_TRUTH_DIR.glob("*.json"))


def test_ground_truth_dataset_is_complete() -> None:
    assert len(GROUND_TRUTH_FILES) == 30


@pytest.mark.parametrize("gt_path", GROUND_TRUTH_FILES, ids=lambda p: p.stem)
def test_ground_truth_audit_decision(gt_path: Path) -> None:
    payload = json.loads(gt_path.read_text(encoding="utf-8"))
    profile = load_profile(payload["profile"])
    raw = RawInvoiceExtraction.model_validate(payload["ground_truth"])

    expected_anomalies: list[str] = payload["expected_anomalies"]
    is_duplicate = "DUPLICATE_FILE" in expected_anomalies

    result = audit_invoice(raw, profile, is_duplicate=is_duplicate)

    assert result.status.value == payload["expected_status"]
    assert [a.code.value for a in result.anomalies] == expected_anomalies
