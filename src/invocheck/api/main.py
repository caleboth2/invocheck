"""API REST FastAPI pour l'extraction et l'audit comptable de factures."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status

from invocheck import __version__
from invocheck.core import PipelineResult, process_invoice
from invocheck.extractors import SUPPORTED_EXTENSIONS, ExtractorError, build_extractor
from invocheck.profiles.loader import load_profile
from invocheck.storage import PostgresInvoiceRepository

MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 Mo

app = FastAPI(
    title="invocheck API",
    description=(
        "Service REST d'extraction structurée et d'audit comptable déterministe "
        "(OHADA & International)."
    ),
    version=__version__,
)


def _open_repository(save_db: bool, db_url: str | None) -> PostgresInvoiceRepository | None:
    if not save_db:
        return None
    repo = PostgresInvoiceRepository(dsn=db_url)
    repo.init_schema()
    return repo


@app.get("/health", tags=["System"])
def health_check() -> dict[str, Any]:
    """Vérifie la disponibilité du service et liste les formats acceptés."""
    return {
        "status": "ok",
        "service": "invocheck",
        "version": __version__,
        "supported_extensions": sorted(SUPPORTED_EXTENSIONS),
    }


@app.post(
    "/v1/extract",
    response_model=PipelineResult,
    tags=["Audit"],
    summary="Extraire et auditer une facture (PDF ou image)",
)
async def extract_invoice_endpoint(
    file: Annotated[UploadFile, File(description="Facture ou reçu (PDF, PNG, JPG, WEBP).")],
    profile: Annotated[
        str, Form(description="Profil fiscal intégré ('ohada', 'fr') ou chemin YAML.")
    ] = "ohada",
    provider: Annotated[
        str, Form(description="Backend d'extraction : 'mock', 'gemini' ou 'openai-compat'.")
    ] = "mock",
    model: Annotated[
        str | None, Form(description="Nom du modèle IA (ex: 'gemini-2.5-flash', 'gpt-4o-mini').")
    ] = None,
    base_url: Annotated[
        str | None, Form(description="URL de base pour le provider 'openai-compat'.")
    ] = None,
    api_key: Annotated[
        str | None, Form(description="Clé API optionnelle (sinon variable d'environnement).")
    ] = None,
    ground_truth_dir: Annotated[
        str | None, Form(description="Dossier vérité terrain (uniquement pour provider='mock').")
    ] = None,
    save_db: Annotated[
        bool, Form(description="Persister le résultat d'audit dans PostgreSQL.")
    ] = False,
    db_url: Annotated[str | None, Form(description="DSN PostgreSQL (sinon DATABASE_URL).")] = None,
) -> PipelineResult:
    """Ingère un fichier facture, exécute l'extraction puis applique les règles comptables."""
    safe_name = Path(file.filename or "upload.bin").name
    suffix = Path(safe_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Extension '{suffix}' non supportée. Formats acceptés : {allowed}.",
        )

    raw_bytes = await file.read()
    await file.close()

    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Le fichier envoyé est vide (0 octet).",
        )
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fichier trop volumineux (limite : {MAX_UPLOAD_BYTES // (1024 * 1024)} Mo).",
        )

    try:
        resolved_profile = load_profile(profile)
        extractor = build_extractor(
            provider=provider,
            model_name=model,
            base_url=base_url,
            api_key=api_key,
            ground_truth_dir=ground_truth_dir,
        )
    except (FileNotFoundError, ValueError, ImportError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    repo: PostgresInvoiceRepository | None = None
    try:
        repo = _open_repository(save_db, db_url)
        known_hashes = repo.get_known_hashes() if repo is not None else None

        with tempfile.TemporaryDirectory() as tmp_dir:
            temp_file = Path(tmp_dir) / safe_name
            temp_file.write_bytes(raw_bytes)
            result = process_invoice(
                temp_file,
                extractor,
                profile=resolved_profile,
                known_hashes=known_hashes,
            )

        if repo is not None:
            repo.save_result(result)
        return result
    except ExtractorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Échec du fournisseur d'extraction : {exc}",
        ) from exc
    except (ValueError, ImportError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    finally:
        if repo is not None:
            repo.close()
