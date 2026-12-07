"""Interface en ligne de commande (CLI) Typer pour invocheck."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer

from invocheck.core import AuditStatus, PipelineResult, process_invoice
from invocheck.extractors import (
    SUPPORTED_EXTENSIONS,
    BaseExtractor,
    ExtractorError,
    GeminiExtractor,
    MockExtractor,
    OpenAICompatibleExtractor,
)
from invocheck.storage import PostgresInvoiceRepository

app = typer.Typer(
    name="invocheck",
    help=(
        "Extraction structurée et audit comptable déterministe de factures (OHADA & International)."
    ),
    no_args_is_help=True,
)


def _build_extractor(
    provider: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    ground_truth_dir: Path | None = None,
) -> BaseExtractor:
    """Instancie l'extracteur correspondant au provider demandé."""
    normalized = provider.strip().lower()
    if normalized == "mock":
        return MockExtractor(ground_truth_dir=ground_truth_dir)
    if normalized == "gemini":
        return GeminiExtractor(model_name=model or "gemini-3.5-flash-lite")
    if normalized in {"openai-compat", "openai", "ollama"}:
        if not model or not model.strip():
            raise ValueError("L'option --model est requise pour le provider 'openai-compat'.")
        return OpenAICompatibleExtractor(
            model_name=model.strip(),
            base_url=base_url,
            provider_label=normalized,
        )
    raise typer.BadParameter(
        f"Provider inconnu '{provider}'. Valeurs attendues : mock, gemini, openai-compat."
    )


def _open_repo(
    save_db: bool,
    database_url: str | None,
) -> PostgresInvoiceRepository | None:
    """Initialise le dépôt PostgreSQL uniquement si --save-db est activé."""
    if not save_db:
        return None
    repo = PostgresInvoiceRepository(database_url=database_url)
    repo.init_schema()
    return repo


@app.command("check")
def check_command(
    file_path: Annotated[
        Path,
        typer.Argument(help="Chemin vers la facture (PDF, PNG, JPG, WEBP)."),
    ],
    profile: Annotated[
        str,
        typer.Option(
            "--profile",
            "-p",
            help="Profil fiscal ('ohada', 'fr' ou fichier .yaml).",
        ),
    ] = "ohada",
    provider: Annotated[
        str,
        typer.Option(
            "--provider",
            help="Backend d'extraction : 'mock', 'gemini', 'openai-compat'.",
        ),
    ] = "mock",
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help="Nom du modèle IA (optionnel)."),
    ] = None,
    base_url: Annotated[
        str | None,
        typer.Option("--base-url", help="URL de base OpenAI-compatible (optionnel)."),
    ] = None,
    ground_truth_dir: Annotated[
        Path | None,
        typer.Option(
            "--ground-truth-dir",
            help="Dossier JSON vérité terrain (pour provider=mock).",
        ),
    ] = None,
    save_db: Annotated[
        bool,
        typer.Option(
            "--save-db",
            help="Enregistrer le résultat dans PostgreSQL (DATABASE_URL).",
        ),
    ] = False,
    database_url: Annotated[
        str | None,
        typer.Option(
            "--database-url",
            help="Chaîne de connexion PostgreSQL (défaut: DATABASE_URL).",
        ),
    ] = None,
) -> None:
    """Extrait et audite une facture unique."""
    repo: PostgresInvoiceRepository | None = None
    try:
        repo = _open_repo(save_db, database_url)
        known_hashes: set[str] | None = repo.get_known_hashes() if repo is not None else None
        extractor = _build_extractor(
            provider,
            model=model,
            base_url=base_url,
            ground_truth_dir=ground_truth_dir,
        )
        result: PipelineResult = process_invoice(
            file_path,
            extractor,
            profile,
            known_hashes=known_hashes,
        )
        if repo is not None:
            repo.save_result(result)
    except (FileNotFoundError, ValueError, ExtractorError) as exc:
        typer.echo(f"Erreur : {exc}", err=True)
        raise typer.Exit(code=1) from exc
    finally:
        if repo is not None:
            repo.close()

    typer.echo(result.model_dump_json(indent=2))
    if result.audit.status != AuditStatus.VALID:
        raise typer.Exit(code=2)


@app.command("batch")
def batch_command(
    input_dir: Annotated[
        Path,
        typer.Argument(help="Dossier contenant les factures à traiter."),
    ],
    profile: Annotated[
        str,
        typer.Option(
            "--profile",
            "-p",
            help="Profil fiscal ('ohada', 'fr' ou fichier .yaml).",
        ),
    ] = "ohada",
    provider: Annotated[
        str,
        typer.Option(
            "--provider",
            help="Backend d'extraction : 'mock', 'gemini', 'openai-compat'.",
        ),
    ] = "mock",
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help="Nom du modèle IA (optionnel)."),
    ] = None,
    base_url: Annotated[
        str | None,
        typer.Option("--base-url", help="URL de base OpenAI-compatible (optionnel)."),
    ] = None,
    ground_truth_dir: Annotated[
        Path | None,
        typer.Option(
            "--ground-truth-dir",
            help="Dossier JSON vérité terrain (pour provider=mock).",
        ),
    ] = None,
    save_db: Annotated[
        bool,
        typer.Option(
            "--save-db",
            help="Enregistrer les résultats dans PostgreSQL.",
        ),
    ] = False,
    database_url: Annotated[
        str | None,
        typer.Option(
            "--database-url",
            help="Chaîne de connexion PostgreSQL.",
        ),
    ] = None,
) -> None:
    """Traite un lot complet de factures dans un dossier."""
    if not input_dir.is_dir():
        typer.echo(f"Erreur : dossier introuvable : {input_dir}", err=True)
        raise typer.Exit(code=1)

    repo: PostgresInvoiceRepository | None = None
    try:
        repo = _open_repo(save_db, database_url)
        extractor = _build_extractor(
            provider,
            model=model,
            base_url=base_url,
            ground_truth_dir=ground_truth_dir,
        )

        known_hashes: set[str] = repo.get_known_hashes() if repo is not None else set()

        counts = {
            AuditStatus.VALID.value: 0,
            AuditStatus.QUARANTINE.value: 0,
            AuditStatus.REJECTED.value: 0,
        }
        errors: list[dict[str, str]] = []
        items: list[dict[str, Any]] = []

        files = sorted(
            p
            for p in input_dir.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )

        for file_path in files:
            try:
                result = process_invoice(
                    file_path,
                    extractor,
                    profile,
                    known_hashes=known_hashes,
                )
                if repo is not None:
                    repo.save_result(result)
                counts[result.audit.status.value] += 1
                items.append(
                    {
                        "file_name": result.file_name,
                        "status": result.audit.status.value,
                        "file_hash": result.audit.file_hash,
                        "anomalies": [a.code.value for a in result.audit.anomalies],
                    }
                )
            except Exception as exc:  # noqa: BLE001
                errors.append({"file_name": file_path.name, "error": str(exc)})
    except (ValueError, ExtractorError) as exc:
        typer.echo(f"Erreur : {exc}", err=True)
        raise typer.Exit(code=1) from exc
    finally:
        if repo is not None:
            repo.close()

    summary = {
        "total_files": len(files),
        "counts": counts,
        "items": items,
        "errors": errors,
    }
    typer.echo(json.dumps(summary, indent=2, ensure_ascii=False))


@app.command("eval")
def eval_command(
    samples_dir: Annotated[
        Path,
        typer.Option(
            "--samples-dir",
            help="Dossier des factures d'évaluation.",
        ),
    ] = Path("benchmarks/samples"),
    ground_truth_dir: Annotated[
        Path,
        typer.Option(
            "--ground-truth-dir",
            help="Dossier des JSON de vérité terrain.",
        ),
    ] = Path("benchmarks/ground_truth"),
    provider: Annotated[
        str,
        typer.Option(
            "--provider",
            help="Backend à évaluer : 'mock', 'gemini', 'openai-compat'.",
        ),
    ] = "mock",
    model: Annotated[
        str | None,
        typer.Option("--model", "-m", help="Nom du modèle IA à évaluer."),
    ] = None,
    base_url: Annotated[
        str | None,
        typer.Option("--base-url", help="URL de base OpenAI-compatible."),
    ] = None,
    output_json: Annotated[
        Path | None,
        typer.Option(
            "--output",
            "-o",
            help="Chemin optionnel pour sauvegarder le rapport JSON.",
        ),
    ] = None,
) -> None:
    """Évalue la précision d'un extracteur sur le jeu de vérité terrain."""
    if not ground_truth_dir.is_dir():
        typer.echo(
            f"Erreur : dossier vérité terrain introuvable : {ground_truth_dir}",
            err=True,
        )
        raise typer.Exit(code=1)

    gt_files = sorted(ground_truth_dir.glob("*.json"))
    if not gt_files:
        typer.echo(
            "Erreur : aucun fichier JSON trouvé dans ground_truth_dir.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        extractor = _build_extractor(
            provider,
            model=model,
            base_url=base_url,
            ground_truth_dir=ground_truth_dir,
        )
    except (ValueError, ExtractorError) as exc:
        typer.echo(f"Erreur : {exc}", err=True)
        raise typer.Exit(code=1) from exc

    known_hashes: set[str] = set()
    verdict_matches = 0
    anomaly_matches = 0
    extracted_count = 0
    total_latency_ms = 0.0
    total_input_tokens = 0
    total_output_tokens = 0
    errors: list[dict[str, str]] = []
    details: list[dict[str, Any]] = []

    for gt_path in gt_files:
        payload = json.loads(gt_path.read_text(encoding="utf-8"))
        sample_path = samples_dir / payload["file_name"]
        profile_name: str = payload["profile"]
        expected_status: str = payload["expected_status"]
        expected_anomalies: list[str] = payload["expected_anomalies"]

        try:
            result = process_invoice(
                sample_path,
                extractor,
                profile_name,
                known_hashes=known_hashes,
            )
            actual_status = result.audit.status.value
            actual_anomalies = [a.code.value for a in result.audit.anomalies]

            status_ok = actual_status == expected_status
            anomalies_ok = actual_anomalies == expected_anomalies
            if status_ok:
                verdict_matches += 1
            if anomalies_ok:
                anomaly_matches += 1

            if result.extraction_meta is not None and not result.skipped_extraction:
                extracted_count += 1
                total_latency_ms += result.extraction_meta.latency_ms
                total_input_tokens += result.extraction_meta.input_tokens or 0
                total_output_tokens += result.extraction_meta.output_tokens or 0

            details.append(
                {
                    "file_name": payload["file_name"],
                    "expected_status": expected_status,
                    "actual_status": actual_status,
                    "status_match": status_ok,
                    "expected_anomalies": expected_anomalies,
                    "actual_anomalies": actual_anomalies,
                    "anomalies_match": anomalies_ok,
                }
            )
        except Exception as exc:  # noqa: BLE001
            errors.append({"file_name": payload["file_name"], "error": str(exc)})

    mismatches = [
        item for item in details if not item["status_match"] or not item["anomalies_match"]
    ]
    total_docs = len(gt_files)
    successful_docs = len(details)
    extracted_accuracy_pct = (
        round((verdict_matches / successful_docs) * 100, 2) if successful_docs > 0 else 0.0
    )
    avg_latency_ms = round(total_latency_ms / extracted_count, 3) if extracted_count > 0 else 0.0

    report: dict[str, Any] = {
        "provider": provider,
        "model": getattr(extractor, "_model_name", model or "mock-v1"),
        "total_documents": total_docs,
        "extracted_documents": extracted_count,
        "verdict_matches": verdict_matches,
        "verdict_accuracy_pct": round((verdict_matches / total_docs) * 100, 2),
        "extracted_accuracy_pct": extracted_accuracy_pct,
        "anomaly_matches": anomaly_matches,
        "anomaly_accuracy_pct": round((anomaly_matches / total_docs) * 100, 2),
        "total_latency_ms": round(total_latency_ms, 3),
        "avg_latency_ms": avg_latency_ms,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "errors": errors,
        "mismatches": mismatches,
        "details": details,
    }

    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    typer.echo(json.dumps(report, indent=2, ensure_ascii=False))
    if errors:
        raise typer.Exit(code=2)


if __name__ == "__main__":
    app()
