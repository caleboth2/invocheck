"""Connecteur PostgreSQL optionnel pour la persistance idempotente des audits."""

from __future__ import annotations

import json
import os
from typing import Any

from invocheck.core.models import AuditStatus
from invocheck.core.pipeline import PipelineResult

try:
    import psycopg
except ImportError:  # pragma: no cover
    psycopg = None  # type: ignore[assignment]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS invoices (
    id SERIAL PRIMARY KEY,
    file_hash VARCHAR(64) UNIQUE NOT NULL,
    file_name TEXT NOT NULL,
    profile VARCHAR(32) NOT NULL,
    vendor_name TEXT NOT NULL,
    vendor_tax_id VARCHAR(64),
    invoice_number VARCHAR(128) NOT NULL,
    issue_date DATE NOT NULL,
    currency VARCHAR(8) NOT NULL,
    subtotal_ht NUMERIC(18, 2) NOT NULL,
    tax_rate NUMERIC(6, 2) NOT NULL,
    tax_amount NUMERIC(18, 2) NOT NULL,
    total_ttc NUMERIC(18, 2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS invoice_lines (
    id SERIAL PRIMARY KEY,
    invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    line_index INTEGER NOT NULL,
    description TEXT NOT NULL,
    quantity NUMERIC(18, 4) NOT NULL,
    unit_price NUMERIC(18, 2) NOT NULL,
    line_total NUMERIC(18, 2) NOT NULL,
    UNIQUE (invoice_id, line_index)
);

CREATE TABLE IF NOT EXISTS extraction_logs (
    id SERIAL PRIMARY KEY,
    file_hash VARCHAR(64),
    file_name TEXT NOT NULL,
    profile VARCHAR(32) NOT NULL,
    status VARCHAR(16) NOT NULL,
    provider VARCHAR(64),
    model_name VARCHAR(128),
    latency_ms DOUBLE PRECISION,
    input_tokens INTEGER,
    output_tokens INTEGER,
    anomalies JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


class PostgresInvoiceRepository:
    """Persistance transactionnelle des factures validées et des journaux d'audit."""

    def __init__(
        self,
        dsn: str | None = None,
        *,
        connection: Any = None,
    ) -> None:
        self._conn = connection
        self._owns_connection = connection is None

        if self._conn is None:
            if psycopg is None:
                raise ImportError(
                    "Le pilote 'psycopg' est requis pour --save-db. "
                    "Installez-le avec : uv add 'invocheck[postgres]'."
                )
            resolved_dsn = dsn or os.getenv("DATABASE_URL")
            if not resolved_dsn:
                raise ValueError(
                    "DSN PostgreSQL manquant : passez --db-url ou définissez DATABASE_URL."
                )
            self._conn = psycopg.connect(resolved_dsn)

    def close(self) -> None:
        if self._owns_connection and self._conn is not None:
            self._conn.close()

    def __enter__(self) -> PostgresInvoiceRepository:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def init_schema(self) -> None:
        with self._conn.cursor() as cur:
            cur.execute(SCHEMA_SQL)
        self._conn.commit()

    def get_known_hashes(self) -> set[str]:
        with self._conn.cursor() as cur:
            cur.execute("SELECT file_hash FROM invoices")
            rows = cur.fetchall()
        return {str(row[0]) for row in rows if row and row[0]}

    def save_result(self, result: PipelineResult) -> None:
        """Enregistre le journal d'audit et, si VALID, la facture + ses lignes."""
        audit = result.audit
        meta = result.extraction_meta
        anomalies_json = json.dumps(
            [a.model_dump(mode="json") for a in audit.anomalies],
            ensure_ascii=False,
        )

        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO extraction_logs (
                    file_hash, file_name, profile, status, provider, model_name,
                    latency_ms, input_tokens, output_tokens, anomalies
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                """,
                (
                    audit.file_hash,
                    result.file_name,
                    audit.profile,
                    audit.status.value,
                    meta.provider if meta else None,
                    meta.model_name if meta else None,
                    meta.latency_ms if meta else None,
                    meta.input_tokens if meta else None,
                    meta.output_tokens if meta else None,
                    anomalies_json,
                ),
            )

            if audit.status == AuditStatus.VALID and audit.invoice is not None and audit.file_hash:
                inv = audit.invoice
                cur.execute(
                    """
                    INSERT INTO invoices (
                        file_hash, file_name, profile, vendor_name, vendor_tax_id,
                        invoice_number, issue_date, currency, subtotal_ht,
                        tax_rate, tax_amount, total_ttc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (file_hash) DO NOTHING
                    RETURNING id
                    """,
                    (
                        audit.file_hash,
                        result.file_name,
                        audit.profile,
                        inv.vendor_name,
                        inv.vendor_tax_id,
                        inv.invoice_number,
                        inv.issue_date,
                        inv.currency,
                        inv.subtotal_ht,
                        inv.tax_rate,
                        inv.tax_amount,
                        inv.total_ttc,
                    ),
                )
                inserted = cur.fetchone()
                if inserted is not None:
                    invoice_id = inserted[0]
                    for idx, line in enumerate(inv.lines):
                        cur.execute(
                            """
                            INSERT INTO invoice_lines (
                                invoice_id, line_index, description,
                                quantity, unit_price, line_total
                            )
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (invoice_id, line_index) DO NOTHING
                            """,
                            (
                                invoice_id,
                                idx,
                                line.description,
                                line.quantity,
                                line.unit_price,
                                line.line_total,
                            ),
                        )

        self._conn.commit()
