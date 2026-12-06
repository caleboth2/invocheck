"""Orchestration complète du pipeline d'extraction et d'audit."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from invocheck.core.hashing import compute_file_sha256
from invocheck.core.models import AuditResult, RawInvoiceExtraction
from invocheck.core.validator import audit_invoice
from invocheck.extractors.base import BaseExtractor, ExtractionOutput
from invocheck.profiles.loader import FiscalProfile, load_profile


class PipelineResult(BaseModel):
    """Résultat complet d'une exécution du pipeline sur un fichier."""

    file_name: str
    audit: AuditResult
    extraction_meta: ExtractionOutput | None = None
    skipped_extraction: bool = False


def process_invoice(
    file_path: str | Path,
    extractor: BaseExtractor,
    profile: str | Path | FiscalProfile = "ohada",
    *,
    known_hashes: set[str] | None = None,
) -> PipelineResult:
    """Exécute le flux complet : validation fichier -> SHA-256 -> extracteur -> audit."""
    validated_path = extractor.validate_file(file_path)
    resolved_profile = profile if isinstance(profile, FiscalProfile) else load_profile(profile)

    file_hash = compute_file_sha256(validated_path)
    if known_hashes is not None and file_hash in known_hashes:
        audit = audit_invoice(
            RawInvoiceExtraction(),
            resolved_profile,
            file_hash=file_hash,
            is_duplicate=True,
        )
        return PipelineResult(
            file_name=validated_path.name,
            audit=audit,
            extraction_meta=None,
            skipped_extraction=True,
        )

    extraction_output = extractor.extract(validated_path)
    audit = audit_invoice(
        extraction_output.extraction,
        resolved_profile,
        file_hash=file_hash,
        is_duplicate=False,
    )

    if known_hashes is not None:
        known_hashes.add(file_hash)

    return PipelineResult(
        file_name=validated_path.name,
        audit=audit,
        extraction_meta=extraction_output,
        skipped_extraction=False,
    )
