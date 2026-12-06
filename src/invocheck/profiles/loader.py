"""Chargement et validation des profils fiscaux YAML."""

from __future__ import annotations

from decimal import Decimal
from importlib import resources
from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class FiscalProfile(BaseModel):
    """Configuration fiscale pilotant le moteur d'audit."""

    name: str
    description: str = ""
    allowed_currencies: list[str] = Field(min_length=1)
    allowed_tax_rates: list[Decimal] = Field(default_factory=list)
    rounding_tolerance: Decimal = Field(default=Decimal("0.01"), ge=Decimal("0"))
    require_tax_id: bool = False


def load_profile(profile_name_or_path: str | Path) -> FiscalProfile:
    """Charge un profil intégré ('ohada', 'fr') ou un fichier YAML externe."""
    candidate = Path(profile_name_or_path)
    if candidate.suffix in {".yaml", ".yml"} or candidate.exists():
        if not candidate.is_file():
            raise FileNotFoundError(f"Profil YAML introuvable : {candidate}")
        raw_content = candidate.read_text(encoding="utf-8")
    else:
        resource_name = f"{profile_name_or_path}.yaml"
        package_files = resources.files("invocheck.profiles")
        target = package_files.joinpath(resource_name)
        if not target.is_file():
            raise ValueError(
                f"Profil intégré inconnu : '{profile_name_or_path}'. "
                "Utilisez 'ohada', 'fr' ou un chemin vers un fichier .yaml."
            )
        raw_content = target.read_text(encoding="utf-8")

    data = yaml.safe_load(raw_content)
    if not isinstance(data, dict):
        raise ValueError("Le fichier de profil YAML doit contenir un objet clé-valeur.")
    return FiscalProfile.model_validate(data)
