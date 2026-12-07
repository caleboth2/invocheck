"""Schéma JSON de transport partagé par tous les extracteurs IA."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from invocheck.core.models import LineItem, RawInvoiceExtraction

EXTRACTION_SYSTEM_PROMPT = (
    "Tu es un système d'extraction comptable de haute précision. "
    "Extrais fidèlement les informations visibles sur cette facture ou ce reçu. "
    "Ne corrige JAMAIS une erreur de calcul du document : recopie exactement les montants "
    "inscrits (HT, TVA, TTC) sans symbole de devise et avec le point comme séparateur décimal. "
    "Si un champ est absent ou illisible, renvoie null."
)


class LineItemTransportSchema(BaseModel):
    description: str = Field(description="Libellé de la ligne de facture")
    quantity: str = Field(description="Quantité numérique exacte (ex: '2' ou '1.5')")
    unit_price: str = Field(description="Prix unitaire HT exact sans devise")
    line_total: str = Field(description="Montant total HT de la ligne sans devise")


class InvoiceTransportSchema(BaseModel):
    """Schéma JSON plat compatible avec tous les fournisseurs LLM."""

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
    lines: list[LineItemTransportSchema] = Field(default_factory=list)
    subtotal_ht: str | None = Field(default=None, description="Montant total hors taxes (HT)")
    tax_rate: str | None = Field(default=None, description="Taux de TVA en pourcentage (ex: 19.25)")
    tax_amount: str | None = Field(default=None, description="Montant total de la TVA")
    total_ttc: str | None = Field(default=None, description="Montant total toutes taxes comprises")


def parse_decimal_str(value: str | None) -> Decimal | None:
    if value is None:
        return None
    cleaned = value.strip().replace(" ", "").replace(",", ".")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def transport_to_raw_extraction(parsed: InvoiceTransportSchema) -> RawInvoiceExtraction:
    lines: list[LineItem] = []
    for item in parsed.lines:
        qty = parse_decimal_str(item.quantity)
        unit_price = parse_decimal_str(item.unit_price)
        line_total = parse_decimal_str(item.line_total)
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
        subtotal_ht=parse_decimal_str(parsed.subtotal_ht),
        tax_rate=parse_decimal_str(parsed.tax_rate),
        tax_amount=parse_decimal_str(parsed.tax_amount),
        total_ttc=parse_decimal_str(parsed.total_ttc),
    )
