"""Générateur déterministe d'un benchmark de 30 factures/reçus (OHADA/XAF & EUR)
et de leurs fichiers JSON de vérité terrain pour invocheck.
"""

from __future__ import annotations

import json
import random
import shutil
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

BASE_DIR = Path(__file__).resolve().parent
SAMPLES_DIR = BASE_DIR / "samples"
GROUND_TRUTH_DIR = BASE_DIR / "ground_truth"

XAF_VENDORS = [
    ("ENEO CAMEROUN SA", "M059400001234A", "Douala - Koumassi"),
    ("QUINCAILLERIE MODERNE AKWA", "P088700192837B", "Douala - Akwa"),
    ("CAMTEL BUSINESS", "M099800045612C", "Yaoundé - Centre"),
    ("BOULANGERIE PATISSERIE BONAPRISO", "P041200887766D", "Douala - Bonapriso"),
    ("LOGISTIQUE DU WOURI SARL", "M071500334455E", "Douala - Bonabéri"),
]

EUR_VENDORS = [
    ("OVHCLOUD SAS", "FR22424761419", "Roubaix, France"),
    ("LIBRAIRIE TECHNIQUE PARISIENNE", "FR81398765432", "Paris, France"),
    ("ATELIER NUMÉRIQUE LYON", "FR14512349876", "Lyon, France"),
    ("TRANSPORT EXPRESS RHÔNE", "FR65987654321", "Lyon, France"),
]

CATALOG_XAF = [
    ("Maintenance serveur & réseau", Decimal("75000")),
    ("Câble RJ45 Cat6 (rouleau 100m)", Decimal("32500")),
    ("Onduleur 1500VA", Decimal("85000")),
    ("Fournitures de bureau", Decimal("18500")),
    ("Prestation audit IT", Decimal("150000")),
]

CATALOG_EUR = [
    ("Hébergement Cloud VPS (mensuel)", Decimal("49.90")),
    ("Licence logiciel supervision", Decimal("120.00")),
    ("Support technique niveau 2", Decimal("250.00")),
    ("Documentation architecture", Decimal("85.50")),
]


@dataclass
class InvoiceSpec:
    doc_id: str
    fmt: str  # "pdf" ou "png"
    profile: str  # "ohada" ou "fr"
    currency: str  # "XAF" ou "EUR"
    vendor_name: str
    vendor_tax_id: str
    vendor_address: str
    invoice_number: str | None
    issue_date: str | None
    raw_date_display: str
    lines: list[dict[str, str]]
    subtotal_ht: str
    tax_rate: str
    tax_amount: str
    total_ttc: str
    expected_status: str
    expected_anomalies: list[str]
    degrade: bool = False
    blur_radius: float = 0.0
    angle: float = 0.0
    copy_from: str | None = None


def _quantize(amount: Decimal, currency: str) -> Decimal:
    unit = Decimal("1") if currency == "XAF" else Decimal("0.01")
    return amount.quantize(unit, rounding=ROUND_HALF_UP)


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def render_pdf(spec: InvoiceSpec, output_path: Path) -> None:
    """Génère une facture PDF structurée propre."""
    c = canvas.Canvas(str(output_path), pagesize=A4)
    _, height = A4

    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, height - 60, spec.vendor_name)

    c.setFont("Helvetica", 10)
    c.drawString(50, height - 78, f"Adresse : {spec.vendor_address}")
    c.drawString(50, height - 93, f"Identifiant Fiscal (NIU/TVA) : {spec.vendor_tax_id}")

    c.setFont("Helvetica-Bold", 12)
    inv_label = spec.invoice_number if spec.invoice_number else "[ILLISIBLE]"
    c.drawString(360, height - 60, f"FACTURE N° {inv_label}")
    c.setFont("Helvetica", 10)
    c.drawString(360, height - 78, f"Date : {spec.raw_date_display}")
    c.drawString(360, height - 93, f"Devise : {spec.currency}")

    y = height - 145
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Désignation")
    c.drawString(290, y, "Qté")
    c.drawString(340, y, "PU HT")
    c.drawString(440, y, "Total HT")
    c.line(50, y - 5, 530, y - 5)

    y -= 24
    c.setFont("Helvetica", 10)
    for line in spec.lines:
        c.drawString(50, y, line["description"])
        c.drawString(290, y, line["quantity"])
        c.drawString(340, y, f"{line['unit_price']} {spec.currency}")
        c.drawString(440, y, f"{line['line_total']} {spec.currency}")
        y -= 20

    y -= 20
    c.line(300, y + 10, 530, y + 10)
    c.drawString(310, y - 8, f"Total HT : {spec.subtotal_ht} {spec.currency}")
    c.drawString(310, y - 26, f"TVA ({spec.tax_rate}%) : {spec.tax_amount} {spec.currency}")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(310, y - 48, f"NET À PAYER TTC : {spec.total_ttc} {spec.currency}")

    c.save()


def render_dirty_receipt_png(spec: InvoiceSpec, output_path: Path, rng: random.Random) -> None:
    """Génère un reçu thermique ou scan image dégradé (rotation, bruit, flou)."""
    width, height = 760, 1020
    bg_color = (244, 241, 232) if spec.degrade else (255, 255, 255)
    img = Image.new("RGB", (width, height), color=bg_color)
    draw = ImageDraw.Draw(img)

    font_title = _load_font(26)
    font_bold = _load_font(20)
    font_body = _load_font(18)

    y = 50
    draw.text((50, y), spec.vendor_name, fill=(20, 20, 20), font=font_title)
    y += 38
    draw.text((50, y), f"Adr: {spec.vendor_address}", fill=(50, 50, 50), font=font_body)
    y += 28
    draw.text((50, y), f"ID Fiscal: {spec.vendor_tax_id}", fill=(50, 50, 50), font=font_body)
    y += 42

    inv_label = spec.invoice_number if spec.invoice_number else "---"
    draw.text((50, y), f"REÇU / FACTURE : {inv_label}", fill=(15, 15, 15), font=font_bold)
    y += 30
    draw.text((50, y), f"DATE : {spec.raw_date_display}", fill=(15, 15, 15), font=font_body)
    y += 35
    draw.line((50, y, width - 50, y), fill=(80, 80, 80), width=2)
    y += 20

    for line in spec.lines:
        desc = f"{line['quantity']}x {line['description']}"
        amount = f"{line['line_total']} {spec.currency}"
        draw.text((50, y), desc, fill=(25, 25, 25), font=font_body)
        draw.text((500, y), amount, fill=(25, 25, 25), font=font_body)
        y += 32

    y += 15
    draw.line((50, y, width - 50, y), fill=(80, 80, 80), width=2)
    y += 25
    draw.text(
        (340, y),
        f"TOTAL HT : {spec.subtotal_ht} {spec.currency}",
        fill=(20, 20, 20),
        font=font_body,
    )
    y += 30
    draw.text(
        (340, y),
        f"TVA ({spec.tax_rate}%) : {spec.tax_amount} {spec.currency}",
        fill=(20, 20, 20),
        font=font_body,
    )
    y += 38
    draw.text(
        (340, y),
        f"TOTAL TTC : {spec.total_ttc} {spec.currency}",
        fill=(10, 10, 10),
        font=font_bold,
    )

    if spec.degrade:
        # Simulation de grain papier thermique
        pixels = img.load()
        if pixels is not None:
            for _ in range(3500):
                px = rng.randint(0, width - 1)
                py = rng.randint(0, height - 1)
                delta = rng.randint(-35, 25)
                r, g, b = pixels[px, py]
                pixels[px, py] = (
                    max(0, min(255, r + delta)),
                    max(0, min(255, g + delta)),
                    max(0, min(255, b + delta)),
                )
        if spec.angle != 0.0:
            img = img.rotate(spec.angle, expand=True, fillcolor=bg_color)
        if spec.blur_radius > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(radius=spec.blur_radius))

    img.save(output_path, format="PNG")


def build_specs(rng: random.Random) -> list[InvoiceSpec]:
    """Construit 25 documents valides (15 XAF, 10 EUR) + 5 cas pièges."""
    specs: list[InvoiceSpec] = []

    # 1 à 15 : Factures et reçus valides en XAF (zone OHADA, TVA 19.25% ou 0%)
    for idx in range(1, 16):
        vendor_name, tax_id, addr = rng.choice(XAF_VENDORS)
        is_image = idx > 8
        tax_rate = Decimal("0") if idx in (5, 12) else Decimal("19.25")
        chosen_items = rng.sample(CATALOG_XAF, k=rng.randint(1, 3))

        lines: list[dict[str, str]] = []
        subtotal = Decimal("0")
        for desc, unit_price in chosen_items:
            qty = Decimal(str(rng.randint(1, 4)))
            line_total = _quantize(qty * unit_price, "XAF")
            subtotal += line_total
            lines.append(
                {
                    "description": desc,
                    "quantity": str(qty),
                    "unit_price": str(unit_price),
                    "line_total": str(line_total),
                }
            )

        tax_amount = _quantize(subtotal * tax_rate / Decimal("100"), "XAF")
        total_ttc = _quantize(subtotal + tax_amount, "XAF")
        day = rng.randint(1, 28)
        month = rng.randint(1, 11)

        specs.append(
            InvoiceSpec(
                doc_id=f"inv_{idx:02d}_xaf_{'receipt' if is_image else 'clean'}",
                fmt="png" if is_image else "pdf",
                profile="ohada",
                currency="XAF",
                vendor_name=vendor_name,
                vendor_tax_id=tax_id,
                vendor_address=addr,
                invoice_number=f"FAC-2026-{1000 + idx}",
                issue_date=f"2026-{month:02d}-{day:02d}",
                raw_date_display=f"{day:02d}/{month:02d}/2026",
                lines=lines,
                subtotal_ht=str(subtotal),
                tax_rate=str(tax_rate),
                tax_amount=str(tax_amount),
                total_ttc=str(total_ttc),
                expected_status="VALID",
                expected_anomalies=[],
                degrade=is_image,
                blur_radius=0.8 if idx in (11, 14) else 0.0,
                angle=rng.uniform(-3.5, 4.0) if is_image else 0.0,
            )
        )

    # 16 à 25 : Factures et reçus valides en EUR (France, TVA 20%)
    for idx in range(16, 26):
        vendor_name, tax_id, addr = rng.choice(EUR_VENDORS)
        is_image = idx > 21
        tax_rate = Decimal("20.00")
        chosen_items = rng.sample(CATALOG_EUR, k=rng.randint(1, 3))

        lines = []
        subtotal = Decimal("0.00")
        for desc, unit_price in chosen_items:
            qty = Decimal(str(rng.randint(1, 3)))
            line_total = _quantize(qty * unit_price, "EUR")
            subtotal += line_total
            lines.append(
                {
                    "description": desc,
                    "quantity": str(qty),
                    "unit_price": f"{unit_price:.2f}",
                    "line_total": f"{line_total:.2f}",
                }
            )

        tax_amount = _quantize(subtotal * tax_rate / Decimal("100"), "EUR")
        total_ttc = _quantize(subtotal + tax_amount, "EUR")
        day = rng.randint(1, 28)
        month = rng.randint(1, 11)

        specs.append(
            InvoiceSpec(
                doc_id=f"inv_{idx:02d}_eur_{'receipt' if is_image else 'clean'}",
                fmt="png" if is_image else "pdf",
                profile="fr",
                currency="EUR",
                vendor_name=vendor_name,
                vendor_tax_id=tax_id,
                vendor_address=addr,
                invoice_number=f"FR-2026-{2000 + idx}",
                issue_date=f"2026-{month:02d}-{day:02d}",
                raw_date_display=f"{day:02d}/{month:02d}/2026",
                lines=lines,
                subtotal_ht=f"{subtotal:.2f}",
                tax_rate="20.00",
                tax_amount=f"{tax_amount:.2f}",
                total_ttc=f"{total_ttc:.2f}",
                expected_status="VALID",
                expected_anomalies=[],
                degrade=is_image,
                blur_radius=0.7 if idx == 24 else 0.0,
                angle=rng.uniform(-3.0, 3.0) if is_image else 0.0,
            )
        )

    # 26 : Piège arithmétique XAF (HT 100000 + TVA 19250 != TTC 125000)
    specs.append(
        InvoiceSpec(
            doc_id="inv_26_trap_math_xaf",
            fmt="pdf",
            profile="ohada",
            currency="XAF",
            vendor_name="SOCIÉTÉ GÉNÉRALE TRAVAUX DLA",
            vendor_tax_id="M061100998877Z",
            vendor_address="Douala - Bonanjo",
            invoice_number="FAC-2026-9026",
            issue_date="2026-10-14",
            raw_date_display="14/10/2026",
            lines=[
                {
                    "description": "Installation climatisation bureau",
                    "quantity": "1",
                    "unit_price": "100000",
                    "line_total": "100000",
                }
            ],
            subtotal_ht="100000",
            tax_rate="19.25",
            tax_amount="19250",
            total_ttc="125000",
            expected_status="QUARANTINE",
            expected_anomalies=["MATH_MISMATCH"],
        )
    )

    # 27 : Piège arithmétique EUR (HT 250.00 + TVA 50.00 != TTC 305.00)
    specs.append(
        InvoiceSpec(
            doc_id="inv_27_trap_math_eur",
            fmt="pdf",
            profile="fr",
            currency="EUR",
            vendor_name="CONSEIL DATA PARIS SAS",
            vendor_tax_id="FR44112233445",
            vendor_address="Paris, France",
            invoice_number="FR-2026-9027",
            issue_date="2026-10-18",
            raw_date_display="18/10/2026",
            lines=[
                {
                    "description": "Audit pipeline ETL",
                    "quantity": "1",
                    "unit_price": "250.00",
                    "line_total": "250.00",
                }
            ],
            subtotal_ht="250.00",
            tax_rate="20.00",
            tax_amount="50.00",
            total_ttc="305.00",
            expected_status="QUARANTINE",
            expected_anomalies=["MATH_MISMATCH"],
        )
    )

    # 28 : Piège doublon exact de la facture 01 (même hash SHA-256)
    first = specs[0]
    specs.append(
        InvoiceSpec(
            doc_id="inv_28_trap_duplicate_of_01",
            fmt=first.fmt,
            profile=first.profile,
            currency=first.currency,
            vendor_name=first.vendor_name,
            vendor_tax_id=first.vendor_tax_id,
            vendor_address=first.vendor_address,
            invoice_number=first.invoice_number,
            issue_date=first.issue_date,
            raw_date_display=first.raw_date_display,
            lines=first.lines,
            subtotal_ht=first.subtotal_ht,
            tax_rate=first.tax_rate,
            tax_amount=first.tax_amount,
            total_ttc=first.total_ttc,
            expected_status="REJECTED",
            expected_anomalies=["DUPLICATE_FILE"],
            copy_from=f"{first.doc_id}.{first.fmt}",
        )
    )

    # 29 : Piège numéro de facture manquant sur reçu thermique incliné
    specs.append(
        InvoiceSpec(
            doc_id="inv_29_trap_missing_number",
            fmt="png",
            profile="ohada",
            currency="XAF",
            vendor_name="STATION SERVICE MAKEPE",
            vendor_tax_id="M031200776655K",
            vendor_address="Douala - Makepe",
            invoice_number=None,
            issue_date="2026-11-03",
            raw_date_display="03/11/2026",
            lines=[
                {
                    "description": "Carburant Super 40L",
                    "quantity": "1",
                    "unit_price": "33600",
                    "line_total": "33600",
                }
            ],
            subtotal_ht="33600",
            tax_rate="0",
            tax_amount="0",
            total_ttc="33600",
            expected_status="QUARANTINE",
            expected_anomalies=["MISSING_REQUIRED_FIELD"],
            degrade=True,
            blur_radius=0.6,
            angle=4.5,
        )
    )

    # 30 : Piège date invalide (32/13/2026) + flou prononcé
    specs.append(
        InvoiceSpec(
            doc_id="inv_30_trap_invalid_date",
            fmt="png",
            profile="fr",
            currency="EUR",
            vendor_name="CAFÉ DE LA GARE",
            vendor_tax_id="FR99887766554",
            vendor_address="Bordeaux, France",
            invoice_number="TICKET-8841",
            issue_date=None,
            raw_date_display="32/13/2026",
            lines=[
                {
                    "description": "Repas client",
                    "quantity": "1",
                    "unit_price": "40.00",
                    "line_total": "40.00",
                }
            ],
            subtotal_ht="40.00",
            tax_rate="20.00",
            tax_amount="8.00",
            total_ttc="48.00",
            expected_status="QUARANTINE",
            expected_anomalies=["INVALID_DATE"],
            degrade=True,
            blur_radius=1.5,
            angle=-5.0,
        )
    )

    return specs


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)

    rng = random.Random(42)
    specs = build_specs(rng)

    for spec in specs:
        filename = f"{spec.doc_id}.{spec.fmt}"
        sample_path = SAMPLES_DIR / filename

        if spec.copy_from:
            shutil.copyfile(SAMPLES_DIR / spec.copy_from, sample_path)
        elif spec.fmt == "pdf":
            render_pdf(spec, sample_path)
        else:
            render_dirty_receipt_png(spec, sample_path, rng)

        ground_truth_payload: dict[str, Any] = {
            "file_name": filename,
            "profile": spec.profile,
            "expected_status": spec.expected_status,
            "expected_anomalies": spec.expected_anomalies,
            "ground_truth": {
                "vendor_name": spec.vendor_name,
                "vendor_tax_id": spec.vendor_tax_id,
                "invoice_number": spec.invoice_number,
                "issue_date": spec.issue_date,
                "currency": spec.currency,
                "lines": spec.lines,
                "subtotal_ht": spec.subtotal_ht,
                "tax_rate": spec.tax_rate,
                "tax_amount": spec.tax_amount,
                "total_ttc": spec.total_ttc,
            },
        }

        gt_path = GROUND_TRUTH_DIR / f"{spec.doc_id}.json"
        gt_path.write_text(
            json.dumps(ground_truth_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    print(f"Génération terminée : {len(specs)} échantillons dans {SAMPLES_DIR}")
    print(f"Vérités terrain écrites dans {GROUND_TRUTH_DIR}")


if __name__ == "__main__":
    main()
