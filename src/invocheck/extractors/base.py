"""Contrat abstrait pour tous les extracteurs de factures (Mock, Cloud, Local)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, Field

from invocheck.core.models import RawInvoiceExtraction

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".webp"})


class ExtractorError(RuntimeError):
    """Erreur levée lorsqu'un backend d'extraction échoue ou expire."""


class ExtractionOutput(BaseModel):
    """Résultat brut d'un extracteur accompagné de ses métriques d'exécution."""

    extraction: RawInvoiceExtraction
    provider: str
    model_name: str
    latency_ms: float = Field(ge=0.0)
    input_tokens: int | None = None
    output_tokens: int | None = None


class BaseExtractor(ABC):
    """Interface commune que tout adaptateur d'extraction doit implémenter."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifiant court du fournisseur (ex: 'mock', 'gemini', 'ollama')."""

    def validate_file(self, file_path: str | Path) -> Path:
        """Vérifie l'existence, le format et le contenu non vide du document."""
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"Document introuvable : {path}")
        if path.stat().st_size == 0:
            raise ValueError(f"Le fichier est vide (0 octet) : {path}")
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            allowed = ", ".join(sorted(SUPPORTED_EXTENSIONS))
            raise ValueError(
                f"Extension '{path.suffix}' non supportée. Formats acceptés : {allowed}."
            )
        return path

    @abstractmethod
    def extract(self, file_path: str | Path) -> ExtractionOutput:
        """Extrait les données structurées brutes depuis un fichier facture."""
