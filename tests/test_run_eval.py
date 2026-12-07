"""Tests unitaires pour le script d'évaluation benchmarks/run_eval.py."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmarks.run_eval import main, render_markdown_report, run_benchmark  # noqa: E402


def test_run_benchmark_with_mock_achieves_100_percent_and_excludes_duplicate_from_fields() -> None:
    summary = run_benchmark(provider="mock")

    assert summary.total_documents == 30
    # inv_28 est un doublon SHA-256 : 29 documents réellement extraits
    assert summary.extracted_documents == 29
    assert summary.verdict_matches == 30
    assert summary.anomaly_matches == 30
    assert summary.trap_total == 5
    assert summary.trap_caught == 5
    assert all(hits == 29 for hits in summary.field_hits.values())


def test_render_markdown_report_contains_all_sections(tmp_path: Path) -> None:
    output_md = tmp_path / "BENCHMARK_TEST.md"
    exit_code = main(["--provider", "mock", "--output", str(output_md)])

    assert exit_code == 0
    content = output_md.read_text(encoding="utf-8")
    assert "# Benchmark officiel" in content
    assert "## 1. Synthèse des performances" in content
    assert "## 2. Précision détaillée par champ" in content
    assert "5/5 pièges interceptés" in content

    summary = run_benchmark(provider="mock")
    paid_report = render_markdown_report(summary, input_cost_per_1m=0.15, output_cost_per_1m=0.60)
    assert "Coût estimé pour 1 000 factures" in paid_report
