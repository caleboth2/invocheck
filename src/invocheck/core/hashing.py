"""Calcul d'empreinte cryptographique pour la déduplication de fichiers."""

from __future__ import annotations

import hashlib
from pathlib import Path

CHUNK_SIZE = 65536


def compute_file_sha256(file_path: str | Path) -> str:
    """Calcule le hash SHA-256 hexadécimal d'un fichier en lecture par blocs."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {path}")

    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            hasher.update(chunk)
    return hasher.hexdigest()
