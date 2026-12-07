"""Adaptateur universel compatible OpenAI (Ollama, vLLM, OpenAI, Groq, Mistral, etc.)."""

from __future__ import annotations

import base64
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from invocheck.extractors.base import BaseExtractor, ExtractionOutput, ExtractorError
from invocheck.extractors.schema import (
    EXTRACTION_SYSTEM_PROMPT,
    InvoiceTransportSchema,
    transport_to_raw_extraction,
)

try:
    from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore[assignment,misc]
    APIStatusError = Exception  # type: ignore[assignment,misc]
    APIConnectionError = Exception  # type: ignore[assignment,misc]
    APITimeoutError = Exception  # type: ignore[assignment,misc]

try:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError
except ImportError:  # pragma: no cover
    PdfReader = None  # type: ignore[assignment,misc]
    PdfReadError = Exception  # type: ignore[assignment,misc]

IMAGE_MIME_BY_EXTENSION: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

TRANSIENT_HTTP_CODES: frozenset[int] = frozenset({408, 429, 500, 502, 503, 504})
MIN_NATIVE_PDF_CHARS = 20


def _extract_pdf_text(pdf_path: Path) -> str:
    if PdfReader is None:
        raise ImportError(
            "Le package 'pypdf' est requis pour lire les PDF. "
            "Installez-le avec : uv add 'invocheck[openai-compat]'."
        )
    try:
        reader = PdfReader(str(pdf_path))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip()
    except PdfReadError:
        return ""

    reader = PdfReader(str(pdf_path))
    return "\n".join(page.extract_text() or "" for page in reader.pages).strip()


class OpenAICompatibleExtractor(BaseExtractor):
    """Extracteur universel pour tout endpoint compatible /v1/chat/completions."""

    def __init__(
        self,
        *,
        model_name: str,
        api_key: str | None = None,
        base_url: str | None = None,
        provider_label: str = "openai-compatible",
        timeout_seconds: float = 45.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 1.0,
        ocr_fn: Callable[[Path], str] | None = None,
        client: Any = None,
    ) -> None:
        if OpenAI is None and client is None:
            raise ImportError(
                "Le SDK 'openai' est requis pour OpenAICompatibleExtractor. "
                "Installez-le avec : uv add 'invocheck[openai-compat]'."
            )

        self._model_name = model_name
        self._provider_label = provider_label
        self._max_retries = max(0, max_retries)
        self._retry_backoff = max(0.0, retry_backoff_seconds)
        self._ocr_fn = ocr_fn

        if client is not None:
            self._client = client
        else:
            resolved_url = base_url or os.getenv("OPENAI_BASE_URL")
            resolved_key = api_key or os.getenv("OPENAI_API_KEY")
            # Ollama / vLLM / LM Studio locaux n'exigent pas de vraie clé API
            if not resolved_key and resolved_url:
                resolved_key = "not-required"
            if not resolved_key:
                raise ValueError(
                    "Clé API manquante : définissez OPENAI_API_KEY ou passez api_key / base_url."
                )
            self._client = OpenAI(
                api_key=resolved_key,
                base_url=resolved_url,
                timeout=timeout_seconds,
                max_retries=0,
            )

    @property
    def provider_name(self) -> str:
        return self._provider_label

    def extract(self, file_path: str | Path) -> ExtractionOutput:
        path = self.validate_file(file_path)
        user_content = self._build_user_content(path)

        schema_json = json.dumps(InvoiceTransportSchema.model_json_schema(), ensure_ascii=False)
        system_prompt = (
            f"{EXTRACTION_SYSTEM_PROMPT}\n\n"
            "Réponds EXCLUSIVEMENT avec un objet JSON valide respectant ce schéma :\n"
            f"{schema_json}"
        )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        start = time.perf_counter()
        response = self._call_with_retries(messages)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)

        parsed = self._parse_response(response)
        raw_extraction = transport_to_raw_extraction(parsed)

        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "prompt_tokens", None)
        output_tokens = getattr(usage, "completion_tokens", None)

        return ExtractionOutput(
            extraction=raw_extraction,
            provider=self.provider_name,
            model_name=self._model_name,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def _build_user_content(self, path: Path) -> str | list[dict[str, Any]]:
        suffix = path.suffix.lower()
        if suffix in IMAGE_MIME_BY_EXTENSION:
            mime_type = IMAGE_MIME_BY_EXTENSION[suffix]
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            return [
                {
                    "type": "text",
                    "text": "Extrais les données structurées de cette image de facture/reçu.",
                },
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
                },
            ]

        # Traitement des fichiers PDF
        text = _extract_pdf_text(path)
        if len(text) < MIN_NATIVE_PDF_CHARS and self._ocr_fn is not None:
            text = self._ocr_fn(path).strip()

        if len(text) < MIN_NATIVE_PDF_CHARS:
            raise ExtractorError(
                f"Le PDF '{path.name}' ne contient pas de texte extractible (scan image). "
                "Utilisez GeminiExtractor ou injectez une fonction ocr_fn."
            )

        return f"Extrais les données structurées de cette facture :\n\n{text}"

    def _call_with_retries(self, messages: list[dict[str, Any]]) -> Any:
        attempts = self._max_retries + 1
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                return self._client.chat.completions.create(
                    model=self._model_name,
                    messages=messages,
                    temperature=0.0,
                    response_format={"type": "json_object"},
                )
            except APIStatusError as exc:
                last_error = exc
                status_code = getattr(exc, "status_code", None)
                if status_code not in TRANSIENT_HTTP_CODES or attempt == attempts - 1:
                    raise ExtractorError(f"Échec API LLM (code={status_code}) : {exc}") from exc
            except (
                APIConnectionError,
                APITimeoutError,
                TimeoutError,
                ConnectionError,
                OSError,
            ) as exc:
                last_error = exc
                if attempt == attempts - 1:
                    raise ExtractorError(
                        f"Erreur réseau/timeout LLM après {attempts} tentatives : {exc}"
                    ) from exc

            sleep_seconds = self._retry_backoff * (2**attempt)
            if sleep_seconds > 0:
                time.sleep(sleep_seconds)

        raise ExtractorError(f"Échec inattendu de l'extraction LLM : {last_error}")

    @staticmethod
    def _parse_response(response: Any) -> InvoiceTransportSchema:
        choices = getattr(response, "choices", None)
        if not choices:
            raise ExtractorError("Réponse LLM vide : aucun choix retourné.")
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if not content or not isinstance(content, str):
            raise ExtractorError("Réponse LLM vide : aucun contenu JSON retourné.")

        try:
            return InvoiceTransportSchema.model_validate_json(content)
        except Exception as exc:
            raise ExtractorError(f"JSON retourné invalide : {exc}") from exc
