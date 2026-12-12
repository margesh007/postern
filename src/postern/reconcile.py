"""Reconcile two CSV extracts of the same table: did the migration keep every row?

Compares row counts, keys present on each side, every cell for keys in both,
and an order-independent checksum per column. Values are compared exactly as
text; normalise both files the same way before comparing if formats differ.
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ReconcileError

SAMPLE = 10


@dataclass
class Table:
    path: str
    columns: list[str]
    rows: dict[str, dict[str, str]]


@dataclass
class ReconcileResult:
    source: str
    target: str
    key: str
    source_rows: int
    target_rows: int
    missing_in_target: list[str]
    unexpected_in_target: list[str]
    columns_only_in_source: list[str]
    columns_only_in_target: list[str]
    mismatched_cells: dict[str, int]
    mismatch_examples: list[dict[str, str]]
    column_checksums: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not (
            self.missing_in_target
            or self.unexpected_in_target
            or self.columns_only_in_source
            or self.columns_only_in_target
            or any(self.mismatched_cells.values())
        )

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "source": self.source,
            "target": self.target,
            "key": self.key,
            "source_rows": self.source_rows,
            "target_rows": self.target_rows,
            "missing_in_target": {"count": len(self.missing_in_target), "sample": self.missing_in_target[:SAMPLE]},
            "unexpected_in_target": {"count": len(self.unexpected_in_target), "sample": self.unexpected_in_target[:SAMPLE]},
            "columns_only_in_source": self.columns_only_in_source,
            "columns_only_in_target": self.columns_only_in_target,
            "mismatched_cells": self.mismatched_cells,
            "mismatch_examples": self.mismatch_examples[:SAMPLE],
            "column_checksums": self.column_checksums,
        }


def read_table(path: str | Path, key: str) -> Table:
    path = Path(path)
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
            if header is None:
                raise ReconcileError(f"{path}: file is empty, expected a header row")
            if len(set(header)) != len(header):
                dupes = sorted({c for c in header if header.count(c) > 1})
                raise ReconcileError(f"{path}: duplicate column names {dupes}")
            if key not in header:
                raise ReconcileError(f"{path}: key column {key!r} not found; columns are {header}")
            rows: dict[str, dict[str, str]] = {}
            for line_no, record in enumerate(reader, start=2):
                if not record:
                    continue
                if len(record) != len(header):
                    raise ReconcileError(f"{path}, line {line_no}: expected {len(header)} values, found {len(record)}")
                row = dict(zip(header, record))
                k = row[key]
                if k in rows:
                    raise ReconcileError(f"{path}, line {line_no}: duplicate key {k!r}")
                rows[k] = row
    except FileNotFoundError:
        raise ReconcileError(f"{path}: file not found") from None
    except UnicodeDecodeError as exc:
        raise ReconcileError(f"{path}: not UTF-8 text ({exc.reason})") from None
    except csv.Error as exc:
        raise ReconcileError(f"{path}: not valid CSV ({exc})") from None
    return Table(str(path), header, rows)


def column_checksum(values) -> str:
    """Order-independent: the hash of the sorted, length-prefixed values."""
    digest = hashlib.sha256()
    for value in sorted(values):
        encoded = value.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return digest.hexdigest()


def reconcile(source_path: str | Path, target_path: str | Path, key: str) -> ReconcileResult:
    source = read_table(source_path, key)
    target = read_table(target_path, key)
    shared = [c for c in source.columns if c in target.columns]
    missing = sorted(set(source.rows) - set(target.rows))
    unexpected = sorted(set(target.rows) - set(source.rows))
    mismatched = {c: 0 for c in shared if c != key}
    examples = []
    for k in sorted(set(source.rows) & set(target.rows)):
        a, b = source.rows[k], target.rows[k]
        for column in mismatched:
            if a[column] != b[column]:
                mismatched[column] += 1
                if len(examples) < SAMPLE:
                    examples.append({"key": k, "column": column, "source": a[column], "target": b[column]})
    checksums = {
        c: {
            "source": column_checksum(r[c] for r in source.rows.values()),
            "target": column_checksum(r[c] for r in target.rows.values()),
        }
        for c in shared
    }
    return ReconcileResult(
        source=source.path,
        target=target.path,
        key=key,
        source_rows=len(source.rows),
        target_rows=len(target.rows),
        missing_in_target=missing,
        unexpected_in_target=unexpected,
        columns_only_in_source=[c for c in source.columns if c not in target.columns],
        columns_only_in_target=[c for c in target.columns if c not in source.columns],
        mismatched_cells=mismatched,
        mismatch_examples=examples,
        column_checksums=checksums,
    )
