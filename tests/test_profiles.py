"""Tests unitaires pour le chargement et la validation des profils YAML."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from invocheck.profiles.loader import load_profile


def test_load_builtin_ohada_profile() -> None:
    profile = load_profile("ohada")
    assert profile.name == "ohada"
    assert "XAF" in profile.allowed_currencies
    assert Decimal("19.25") in profile.allowed_tax_rates
    assert profile.rounding_tolerance == Decimal("1")


def test_load_builtin_fr_profile() -> None:
    profile = load_profile("fr")
    assert profile.name == "fr"
    assert profile.allowed_currencies == ["EUR"]
    assert Decimal("20") in profile.allowed_tax_rates
    assert profile.rounding_tolerance == Decimal("0.01")


def test_load_unknown_builtin_profile_raises() -> None:
    with pytest.raises(ValueError, match="Profil intégré inconnu"):
        load_profile("mars_colony")


def test_load_missing_yaml_file_raises(tmp_path: Path) -> None:
    missing = tmp_path / "absent.yaml"
    with pytest.raises(FileNotFoundError):
        load_profile(missing)


def test_load_custom_yaml_profile(tmp_path: Path) -> None:
    custom_yaml = tmp_path / "senegal.yaml"
    custom_yaml.write_text(
        """
name: senegal
description: Profil test XOF
allowed_currencies:
  - XOF
allowed_tax_rates:
  - "0"
  - "18"
rounding_tolerance: "1"
require_tax_id: false
""".strip(),
        encoding="utf-8",
    )

    profile = load_profile(custom_yaml)
    assert profile.name == "senegal"
    assert profile.allowed_currencies == ["XOF"]
    assert profile.require_tax_id is False


def test_load_invalid_yaml_schema_raises(tmp_path: Path) -> None:
    bad_yaml = tmp_path / "invalid.yaml"
    bad_yaml.write_text("name: broken\nallowed_currencies: []\n", encoding="utf-8")

    with pytest.raises(ValidationError):
        load_profile(bad_yaml)
