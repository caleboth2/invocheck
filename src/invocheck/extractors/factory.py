"""Fabrique centralisée pour instancier l'extracteur demandé."""

from __future__ import annotations

from pathlib import Path

from invocheck.extractors.base import BaseExtractor
from invocheck.extractors.gemini import GeminiExtractor
from invocheck.extractors.mock import MockExtractor
from invocheck.extractors.openai_compat import OpenAICompatibleExtractor

VALID_PROVIDERS: tuple[str, ...] = ("mock", "gemini", "openai-compat")


def build_extractor(
    provider: str = "mock",
    *,
    model_name: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    ground_truth_dir: str | Path | None = None,
) -> BaseExtractor:
    """Construit un extracteur prêt à l'emploi selon le fournisseur choisi."""
    normalized = provider.strip().lower()

    if normalized == "mock":
        return MockExtractor(ground_truth_dir=ground_truth_dir)

    if normalized == "gemini":
        return GeminiExtractor(
            api_key=api_key,
            model_name=model_name or "gemini-2.5-flash",
        )

    if normalized == "openai-compat":
        if not model_name:
            raise ValueError(
                "Le paramètre --model est obligatoire avec --provider openai-compat "
                "(ex: 'gpt-4o-mini', 'mistral-small-latest', 'qwen2.5:3b')."
            )
        return OpenAICompatibleExtractor(
            model_name=model_name,
            api_key=api_key,
            base_url=base_url,
        )

    allowed = ", ".join(VALID_PROVIDERS)
    raise ValueError(f"Fournisseur inconnu : '{provider}'. Valeurs acceptées : {allowed}.")
