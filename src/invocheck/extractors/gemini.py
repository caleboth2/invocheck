"""Adaptateur d'extraction multimodale via le SDK officiel google-genai."""

from __future__ import annotations

import os
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from invocheck.core.models import LineItem, RawInvoiceExtraction
from invocheck.extractors.base import BaseExtractor, ExtractionOutput, ExtractorError

try:
    from google import genai
    from google.genai import types
    from google.genai.errors import APIError
except ImportError:  # pragma: no cover
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]
    APIError = Exception  # type: ignore[assignment,misc]

MIME_BY_EXTENSION: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

TRANSIENT_HTTP_CODES: frozenset[int] = frozenset({408, 429, 500, 502, 503, 504})

EXTRACTION_PROMPT = (
    "Tu es un système d'extraction comptable de haute précision. "
    "Extrais fidèlement les informations visibles sur cette facture ou ce reçu. "
    "Ne corrige JAMAIS une erreur de calcul du document : recopie exactement les montants "
    "inscrits (HT, TVA, TTC) sans symbole de devise et avec le point comme séparateur décimal. "
    "Si un champ est absent ou illisible, renvoie null."
)


class _GeminiLineItemSchema(BaseModel):
    description: str = Field(description="Libellé de la ligne de facture")
    quantity: str = Field(description="Quantité numérique exacte (ex: '2' ou '1.5')")
    unit_price: str = Field(description="Prix unitaire HT exact sans devise")
    line_total: str = Field(description="Montant total HT de la ligne sans devise")


class _GeminiInvoiceSchema(BaseModel):
    """Schéma de transport compatible avec Gemini Structured Outputs."""

    vendor_name: str | None = Field(
        default=None, description="Nom ou raison sociale du fournisseur"
    )
    vendor_tax_id: str | None = Field(
        default=None, description="Identifiant fiscal (NIU, RCCM, N° TVA intracommunautaire)"
    )
    invoice_number: str | None = Field(default=None, description="Numéro de facture ou de reçu")
    issue_date: str | None = Field(
        default=None,
        description="Date d'émission au format YYYY-MM-DD si valide, sinon texte brut tel que lu",
    )
    currency: str | None = Field(
        default=None, description="Code devise ISO 4217 (ex: XAF, XOF, EUR). Convertir FCFA en XAF."
    )
    lines: list[_GeminiLineItemSchema] = Field(default_factory=list)
    subtotal_ht: str | None = Field(default=None, description="Montant total hors taxes (HT)")
    tax_rate: str | None = Field(default=None, description="Taux de TVA en pourcentage (ex: 19.25)")
    tax_amount: str | None = Field(default=None, description="Montant total de la TVA")
    total_ttc: str | None = Field(default=None, description="Montant total toutes taxes comprises")


def _to_decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    cleaned = value.strip().replace(" ", "").replace(",", ".")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _map_to_raw_extraction(parsed: _GeminiInvoiceSchema) -> RawInvoiceExtraction:
    lines: list[LineItem] = []
    for item in parsed.lines:
        qty = _to_decimal(item.quantity)
        unit_price = _to_decimal(item.unit_price)
        line_total = _to_decimal(item.line_total)
        if qty is not None and unit_price is not None and line_total is not None:
            lines.append(
                LineItem(
                    description=item.description,
                    quantity=qty,
                    unit_price=unit_price,
                    line_total=line_total,
                )
            )

    return RawInvoiceExtraction(
        vendor_name=parsed.vendor_name,
        vendor_tax_id=parsed.vendor_tax_id,
        invoice_number=parsed.invoice_number,
        issue_date=parsed.issue_date,
        currency=parsed.currency,
        lines=lines,
        subtotal_ht=_to_decimal(parsed.subtotal_ht),
        tax_rate=_to_decimal(parsed.tax_rate),
        tax_amount=_to_decimal(parsed.tax_amount),
        total_ttc=_to_decimal(parsed.total_ttc),
    )


class GeminiExtractor(BaseExtractor):
    """Extracteur multimodal utilisant Gemini avec Structured Outputs."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_name: str = "gemini-3.5-flash-lite",
        timeout_seconds: float = 45.0,
        max_retries: int = 4,
        retry_backoff_seconds: float = 2.0,
        client: Any = None,
    ) -> None:
        if genai is None or types is None:
            raise ImportError(
                "Le SDK 'google-genai' est requis pour GeminiExtractor. "
                "Installez-le avec : uv add 'invocheck[gemini]'."
            )

        self._model_name = model_name
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._retry_backoff = max(0.0, retry_backoff_seconds)

        if client is not None:
            self._client = client
        else:
            resolved_key = api_key or os.getenv("GEMINI_API_KEY")
            if not resolved_key:
                raise ValueError(
                    "Clé API manquante : passez api_key=... ou définissez GEMINI_API_KEY."
                )
            timeout_ms = int(timeout_seconds * 1000)
            self._client = genai.Client(
                api_key=resolved_key,
                http_options=types.HttpOptions(timeout=timeout_ms),
            )

    @property
    def provider_name(self) -> str:
        return "gemini"

    def extract(self, file_path: str | Path) -> ExtractionOutput:
        path = self.validate_file(file_path)
        mime_type = MIME_BY_EXTENSION[path.suffix.lower()]
        file_part = types.Part.from_bytes(data=path.read_bytes(), mime_type=mime_type)

        config = types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=_GeminiInvoiceSchema,
        )

        start = time.perf_counter()
        response = self._call_with_retries(file_part=file_part, config=config)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)

        parsed = self._parse_response(response)
        raw_extraction = _map_to_raw_extraction(parsed)

        usage = getattr(response, "usage_metadata", None)
        input_tokens = getattr(usage, "prompt_token_count", None)
        output_tokens = getattr(usage, "candidates_token_count", None)

        return ExtractionOutput(
            extraction=raw_extraction,
            provider=self.provider_name,
            model_name=self._model_name,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    def _call_with_retries(self, *, file_part: Any, config: Any) -> Any:
        attempts = self._max_retries + 1
        last_error: Exception | None = None

        for attempt in range(attempts):
            try:
                return self._client.models.generate_content(
                    model=self._model_name,
                    contents=[file_part, EXTRACTION_PROMPT],
                    config=config,
                )
            except APIError as exc:
                last_error = exc
                status_code = getattr(exc, "code", None)
                if status_code not in TRANSIENT_HTTP_CODES or attempt == attempts - 1:
                    raise ExtractorError(f"Échec API Gemini (code={status_code}) : {exc}") from exc
            except (TimeoutError, ConnectionError, OSError) as exc:
                last_error = exc
                if attempt == attempts - 1:
                    raise ExtractorError(
                        f"Erreur réseau/timeout Gemini après {attempts} tentatives : {exc}"
                    ) from exc

            sleep_seconds = self._retry_backoff * (2**attempt)
            if sleep_seconds > 0:
                time.sleep(sleep_seconds)

        raise ExtractorError(f"Échec inattendu de l'extraction Gemini : {last_error}")

    @staticmethod
    def _parse_response(response: Any) -> _GeminiInvoiceSchema:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, _GeminiInvoiceSchema):
            return parsed

        raw_text = getattr(response, "text", None)
        if not raw_text:
            raise ExtractorError("Réponse Gemini vide : aucun JSON structuré retourné.")

        try:
            return _GeminiInvoiceSchema.model_validate_json(raw_text)
        except Exception as exc:
            raise ExtractorError(f"Impossible de décoder le JSON Gemini : {exc}") from exc
