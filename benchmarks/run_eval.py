"""Script d'évaluation déterministe sur les 30 factures de benchmark.

Mesure la précision des verdicts, le rappel sur les cas pièges, la fidélité
champ par champ, la latence (moyenne, P50, P95), la consommation de tokens
et génère automatiquement le rapport Markdown BENCHMARK.md.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from invocheck.core import RawInvoiceExtraction, process_invoice
from invocheck.extractors import ExtractorError, build_extractor

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SAMPLES_DIR = ROOT_DIR / "benchmarks" / "samples"
DEFAULT_GT_DIR = ROOT_DIR / "benchmarks" / "ground_truth"
DEFAULT_REPORT_PATH = ROOT_DIR / "BENCHMARK.md"

EVALUATED_FIELDS: tuple[str, ...] = (
    "vendor_name",
    "vendor_tax_id",
    "invoice_number",
    "issue_date",
    "currency",
    "subtotal_ht",
    "tax_rate",
    "tax_amount",
    "total_ttc",
    "lines_count",
)

DECIMAL_FIELDS: frozenset[str] = frozenset({"subtotal_ht", "tax_rate", "tax_amount", "total_ttc"})


@dataclass
class EvalSummary:
    provider: str
    model_name: str
    total_documents: int = 0
    extracted_documents: int = 0
    api_errors: int = 0
    verdict_matches: int = 0
    anomaly_matches: int = 0
    trap_total: int = 0
    trap_caught: int = 0
    field_hits: dict[str, int] = field(default_factory=lambda: dict.fromkeys(EVALUATED_FIELDS, 0))
    field_totals: dict[str, int] = field(default_factory=lambda: dict.fromkeys(EVALUATED_FIELDS, 0))
    latencies_ms: list[float] = field(default_factory=list)
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    mismatches: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)


def _normalize_str(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().upper().split())
    return cleaned if cleaned else None


def _normalize_date_str(value: str | None) -> str | None:
    cleaned = _normalize_str(value)
    if cleaned is None:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return cleaned


def _to_decimal_or_none(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation:
        return None


def _fields_equal(field_name: str, expected_gt: dict[str, Any], raw: RawInvoiceExtraction) -> bool:
    if field_name == "lines_count":
        expected_lines = expected_gt.get("lines") or []
        return len(raw.lines) == len(expected_lines)

    exp_val = expected_gt.get(field_name)
    act_val = getattr(raw, field_name)

    if field_name in DECIMAL_FIELDS:
        return _to_decimal_or_none(exp_val) == _to_decimal_or_none(act_val)

    if field_name == "issue_date":
        return _normalize_date_str(exp_val) == _normalize_date_str(act_val)

    return _normalize_str(exp_val) == _normalize_str(act_val)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1)
    return round(ordered[max(0, idx)], 2)


def run_benchmark(
    *,
    provider: str = "mock",
    model_name: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    samples_dir: Path = DEFAULT_SAMPLES_DIR,
    ground_truth_dir: Path = DEFAULT_GT_DIR,
    delay_seconds: float = 0.0,
) -> EvalSummary:
    """Exécute le benchmark complet et retourne les métriques agrégées."""
    gt_files = sorted(ground_truth_dir.glob("*.json"))
    if not gt_files:
        raise FileNotFoundError(f"Aucun fichier vérité terrain dans {ground_truth_dir}")

    extractor = build_extractor(
        provider=provider,
        model_name=model_name,
        base_url=base_url,
        api_key=api_key,
        ground_truth_dir=ground_truth_dir,
    )
    resolved_model = model_name or ("mock-v1" if provider == "mock" else "gemini-2.5-flash")
    summary = EvalSummary(provider=provider, model_name=resolved_model)

    known_hashes: set[str] = set()

    for idx, gt_path in enumerate(gt_files):
        payload = json.loads(gt_path.read_text(encoding="utf-8"))
        file_name: str = payload["file_name"]
        sample_path = samples_dir / file_name
        expected_status: str = payload["expected_status"]
        expected_anomalies: list[str] = payload["expected_anomalies"]
        expected_gt: dict[str, Any] = payload["ground_truth"]

        summary.total_documents += 1
        is_trap = expected_status != "VALID"
        if is_trap:
            summary.trap_total += 1

        try:
            res = process_invoice(
                sample_path,
                extractor,
                profile=payload["profile"],
                known_hashes=known_hashes,
            )
        except ExtractorError as exc:
            summary.api_errors += 1
            summary.errors.append({"file_name": file_name, "error": str(exc)})
            if delay_seconds > 0 and idx < len(gt_files) - 1:
                time.sleep(delay_seconds)
            continue

        actual_status = res.audit.status.value
        actual_anomalies = [a.code.value for a in res.audit.anomalies]

        if actual_status == expected_status:
            summary.verdict_matches += 1
        if sorted(actual_anomalies) == sorted(expected_anomalies):
            summary.anomaly_matches += 1
        if is_trap and actual_status in {"QUARANTINE", "REJECTED"}:
            summary.trap_caught += 1

        if actual_status != expected_status or sorted(actual_anomalies) != sorted(
            expected_anomalies
        ):
            summary.mismatches.append(
                {
                    "file_name": file_name,
                    "expected_status": expected_status,
                    "actual_status": actual_status,
                    "expected_anomalies": expected_anomalies,
                    "actual_anomalies": actual_anomalies,
                }
            )

        if not res.skipped_extraction:
            summary.extracted_documents += 1
            if res.extraction_meta is not None:
                summary.latencies_ms.append(res.extraction_meta.latency_ms)
                summary.total_input_tokens += res.extraction_meta.input_tokens or 0
                summary.total_output_tokens += res.extraction_meta.output_tokens or 0

            for fname in EVALUATED_FIELDS:
                summary.field_totals[fname] += 1
                if _fields_equal(fname, expected_gt, res.audit.raw_extraction):
                    summary.field_hits[fname] += 1

        if delay_seconds > 0 and idx < len(gt_files) - 1 and not res.skipped_extraction:
            time.sleep(delay_seconds)

    return summary


def render_markdown_report(
    summary: EvalSummary,
    *,
    input_cost_per_1m: float = 0.0,
    output_cost_per_1m: float = 0.0,
) -> str:
    """Formate les résultats de l'évaluation en rapport Markdown lisible sur GitHub."""
    total = max(1, summary.total_documents)
    extracted = max(1, summary.extracted_documents)
    traps = max(1, summary.trap_total)

    verdict_pct = round((summary.verdict_matches / total) * 100, 2)
    anomaly_pct = round((summary.anomaly_matches / total) * 100, 2)
    trap_recall_pct = round((summary.trap_caught / traps) * 100, 2)

    total_field_hits = sum(summary.field_hits.values())
    total_field_checks = max(1, sum(summary.field_totals.values()))
    overall_field_pct = round((total_field_hits / total_field_checks) * 100, 2)

    mean_latency = (
        round(sum(summary.latencies_ms) / len(summary.latencies_ms), 2)
        if summary.latencies_ms
        else 0.0
    )
    p50_latency = _percentile(summary.latencies_ms, 50)
    p95_latency = _percentile(summary.latencies_ms, 95)

    avg_in_tokens = summary.total_input_tokens / extracted
    avg_out_tokens = summary.total_output_tokens / extracted
    cost_per_1k = round(
        ((avg_in_tokens * 1000) / 1_000_000) * input_cost_per_1m
        + ((avg_out_tokens * 1000) / 1_000_000) * output_cost_per_1m,
        4,
    )
    total_tokens = summary.total_input_tokens + summary.total_output_tokens

    lines: list[str] = [
        "# Benchmark officiel — `invocheck`",
        "",
        f"* **Provider :** `{summary.provider}`",
        f"* **Modèle :** `{summary.model_name}`",
        f"* **Dataset :** {summary.total_documents} factures & reçus "
        f"(OHADA/XAF & FR/EUR, dont {summary.trap_total} cas pièges)",
        "",
        "## 1. Synthèse des performances",
        "",
        "| Métrique | Résultat | Détail |",
        "| :--- | :--- | :--- |",
        f"| **Précision des verdicts (`VALID`/`QUARANTINE`/`REJECTED`)** | **{verdict_pct}%** "
        f"| {summary.verdict_matches}/{summary.total_documents} documents |",
        f"| **Précision exacte des codes d'anomalies** | **{anomaly_pct}%** "
        f"| {summary.anomaly_matches}/{summary.total_documents} documents |",
        f"| **Rappel sur les cas pièges (fraude/erreurs bloquées)** | **{trap_recall_pct}%** "
        f"| {summary.trap_caught}/{summary.trap_total} pièges interceptés |",
        f"| **Fidélité moyenne d'extraction (champ par champ)** | **{overall_field_pct}%** "
        f"| {total_field_hits}/{total_field_checks} champs exacts "
        f"({summary.extracted_documents} docs extraits) |",
        f"| **Latence moyenne / P50 / P95** | **{mean_latency} ms** "
        f"| P50 : {p50_latency} ms — P95 : {p95_latency} ms |",
        f"| **Tokens consommés (Total)** | **{total_tokens}** "
        f"| Entrée : {summary.total_input_tokens} — Sortie : {summary.total_output_tokens} |",
        f"| **Coût estimé pour 1 000 factures** | **${cost_per_1k:.4f}** "
        f"| Tarif configuré : ${input_cost_per_1m}/1M in, ${output_cost_per_1m}/1M out |",
        f"| **Erreurs techniques API non récupérées** | **{summary.api_errors}** "
        f"| Timeouts ou indisponibilités fournisseur |",
        "",
        "## 2. Précision détaillée par champ",
        "",
        "| Champ extrait | Réussites | Total évalué | Précision |",
        "| :--- | :---: | :---: | :---: |",
    ]

    for fname in EVALUATED_FIELDS:
        hits = summary.field_hits[fname]
        tot = summary.field_totals[fname]
        pct = round((hits / max(1, tot)) * 100, 2)
        lines.append(f"| `{fname}` | {hits} | {tot} | **{pct}%** |")

    lines.extend(["", "## 3. Analyse des écarts et erreurs", ""])
    if not summary.mismatches and not summary.errors:
        lines.append("Aucun écart de verdict ni erreur technique détecté sur les 30 documents.")
    else:
        if summary.mismatches:
            lines.append("### Écarts de verdict ou d'anomalies")
            lines.append("")
            lines.append(
                "| Fichier | Attendu | Obtenu | Anomalies attendues | Anomalies obtenues |"
            )
            lines.append("| :--- | :--- | :--- | :--- | :--- |")
            for item in summary.mismatches:
                lines.append(
                    f"| `{item['file_name']}` | `{item['expected_status']}` "
                    f"| `{item['actual_status']}` | `{item['expected_anomalies']}` "
                    f"| `{item['actual_anomalies']}` |"
                )
            lines.append("")
        if summary.errors:
            lines.append("### Erreurs techniques fournisseur")
            lines.append("")
            for err in summary.errors:
                lines.append(f"* **`{err['file_name']}` :** {err['error']}")
            lines.append("")

    lines.extend(
        [
            "## 4. Reproduire ce benchmark",
            "",
            "```bash",
            f"uv run python benchmarks/run_eval.py --provider {summary.provider} "
            f"--model {summary.model_name}",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Exécute l'évaluation complète sur les 30 factures et génère BENCHMARK.md."
    )
    parser.add_argument("--provider", default="mock", help="mock, gemini ou openai-compat")
    parser.add_argument("--model", default=None, help="Nom du modèle IA à évaluer")
    parser.add_argument("--base-url", default=None, help="URL de base pour openai-compat")
    parser.add_argument("--api-key", default=None, help="Clé API (sinon variable d'environnement)")
    parser.add_argument(
        "--delay",
        type=float,
        default=0.0,
        help="Pause en secondes entre chaque appel API (utile pour éviter les 429/503)",
    )
    parser.add_argument(
        "--input-cost-per-1m",
        type=float,
        default=0.0,
        help="Coût en USD pour 1M de tokens d'entrée (défaut: 0.0 pour free tier)",
    )
    parser.add_argument(
        "--output-cost-per-1m",
        type=float,
        default=0.0,
        help="Coût en USD pour 1M de tokens de sortie (défaut: 0.0 pour free tier)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Chemin du rapport Markdown généré (défaut: BENCHMARK.md)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    summary = run_benchmark(
        provider=args.provider,
        model_name=args.model,
        base_url=args.base_url,
        api_key=args.api_key,
        delay_seconds=args.delay,
    )
    report_md = render_markdown_report(
        summary,
        input_cost_per_1m=args.input_cost_per_1m,
        output_cost_per_1m=args.output_cost_per_1m,
    )
    args.output.write_text(report_md, encoding="utf-8")
    print(f"Rapport généré : {args.output}")
    print(
        f"Verdicts : {summary.verdict_matches}/{summary.total_documents} | "
        f"Pièges bloqués : {summary.trap_caught}/{summary.trap_total} | "
        f"Erreurs API : {summary.api_errors}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
