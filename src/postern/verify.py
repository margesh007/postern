"""Verify a bundle: the exit rehearsal you can run every quarter.

Checks, in order: the manifest is a Postern manifest; every file matches its
recorded SHA-256 and nothing was added; SHA256SUMS agrees; the source manifest
is valid and matches its recorded hash; rebuilding from the source gives the
same bytes; every asset is accounted for; the SQL loads; every JSON file
parses; every marking and grant has a policy.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .bundle import CONTROL_FILES, build_files, sha256
from .errors import ManifestError
from .exporters.cedar import has_resources
from .manifest import parse_manifest

# The two kinds of ALTER TABLE statement the SQL exporter writes.
ALTER = re.compile(
    r'ALTER TABLE "(?P<table>[^"]+)" ADD CONSTRAINT "(?P<name>[^"]+)" '
    r'(?:UNIQUE \("(?P<column>[^"]+)"\)'
    r'|FOREIGN KEY \("(?P<fk>[^"]+)"\) REFERENCES "(?P<ref_table>[^"]+)" \("(?P<ref_column>[^"]+)"\))'
)


@dataclass
class Check:
    name: str
    status: str  # "pass", "fail" or "skip"
    detail: str = ""


@dataclass
class VerifyResult:
    path: str
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c.status != "fail" for c in self.checks)

    def add(self, name: str, problems: list[str], passed: str) -> None:
        if problems:
            shown = problems[:8] + ([f"... and {len(problems) - 8} more"] if len(problems) > 8 else [])
            self.checks.append(Check(name, "fail", "; ".join(shown)))
        else:
            self.checks.append(Check(name, "pass", passed))

    def to_dict(self) -> dict:
        return {"path": self.path, "ok": self.ok, "checks": [c.__dict__ for c in self.checks]}


def _read(folder: Path, rel: str) -> str:
    return (folder / rel).read_bytes().decode("utf-8")


def verify_bundle(path: str | Path) -> VerifyResult:
    folder = Path(path)
    result = VerifyResult(str(folder))
    if not folder.is_dir():
        result.checks.append(Check("bundle folder", "fail", f"{folder} is not a folder"))
        return result

    # 1. Manifest
    try:
        manifest = json.loads(_read(folder, "MANIFEST.json"))
    except FileNotFoundError:
        result.checks.append(Check("manifest", "fail", "MANIFEST.json is missing"))
        return result
    except (ValueError, UnicodeDecodeError):
        manifest = None
    if not (isinstance(manifest, dict) and manifest.get("tool") == "postern" and isinstance(manifest.get("files"), list)):
        result.checks.append(Check("manifest", "fail", "MANIFEST.json is not a Postern bundle manifest"))
        return result
    problems = [p for i, entry in enumerate(manifest["files"]) if (p := _entry_problem(i, entry))]
    paths = [entry["path"] for entry in manifest["files"] if isinstance(entry, dict) and isinstance(entry.get("path"), str)]
    problems += [f"{p} is listed more than once" for p in sorted({p for p in paths if paths.count(p) > 1})]
    if problems:
        result.add("manifest", problems, "")
        return result
    listed = {entry["path"]: entry for entry in manifest["files"]}
    result.checks.append(Check("manifest", "pass", f"Postern {manifest.get('version')} bundle, {len(listed)} files listed"))

    # 2. Hashes and unlisted files
    problems = []
    for rel, entry in sorted(listed.items()):
        target = folder / rel
        if not target.is_file():
            problems.append(f"missing {rel}")
            continue
        data = target.read_bytes()
        if len(data) != entry.get("bytes") or _hash_bytes(data) != entry.get("sha256"):
            problems.append(f"changed {rel}")
    on_disk = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    for rel in sorted(on_disk - set(listed) - set(CONTROL_FILES)):
        problems.append(f"unlisted file {rel}")
    result.add("file hashes", problems, f"all {len(listed)} files match MANIFEST.json and no files were added")

    # 3. SHA256SUMS
    problems = []
    try:
        sums = {}
        for line in _read(folder, "SHA256SUMS").splitlines():
            digest, _, rel = line.partition("  ")
            sums[rel] = digest
        for rel in sorted(set(listed) | {"MANIFEST.json"}):
            target = folder / rel
            if rel not in sums:
                problems.append(f"{rel} missing from SHA256SUMS")
            elif target.is_file() and _hash_bytes(target.read_bytes()) != sums[rel]:
                problems.append(f"{rel} does not match SHA256SUMS")
    except FileNotFoundError:
        problems.append("SHA256SUMS is missing")
    result.add("SHA256SUMS", problems, "agrees with every file, including MANIFEST.json")

    # 4. Source manifest
    try:
        source_text = _read(folder, "source/estate.json")
        source_data = json.loads(source_text)
        estate = parse_manifest(source_data, source="source/estate.json")
    except FileNotFoundError:
        result.checks.append(Check("source manifest", "fail", "source/estate.json is missing"))
        return result
    except (ValueError, UnicodeDecodeError) as exc:
        result.checks.append(Check("source manifest", "fail", f"source/estate.json is not valid JSON: {exc}"))
        return result
    except ManifestError as exc:
        result.checks.append(Check("source manifest", "fail", "; ".join(exc.problems[:5])))
        return result
    problems = [] if sha256(source_text) == manifest.get("input_sha256") else ["hash differs from MANIFEST.json input_sha256"]
    result.add("source manifest", problems, f"valid, {estate.name}")

    # 5. Rebuild and compare. Without a rebuild, the hashes only show the files
    # agree with each other, so a bundle that cannot be rebuilt does not pass.
    if manifest.get("version") != __version__:
        result.checks.append(Check(
            "rebuild", "fail",
            f"bundle says it was made by Postern {manifest.get('version')}; this is {__version__}, so it cannot be rebuilt "
            "and compared. Verify it with the matching version, or export it again with this one.",
        ))
    else:
        rebuilt = build_files(estate, source_data)
        problems = []
        for rel, text in sorted(rebuilt.items()):
            target = folder / rel
            if not target.is_file() or target.read_bytes() != text.encode("utf-8"):
                problems.append(f"{rel} differs from a fresh build")
        result.add("rebuild", problems, f"a fresh build from source/estate.json matches all {len(rebuilt)} files byte for byte")

    # 6. Coverage: every asset in the estate appears in the assessment
    problems = []
    try:
        score = json.loads(_read(folder, "assessment/score.json"))
        scored = {a["id"] for layer in score["layers"] for a in layer["assets"]}
        for asset_id in estate.all_ids():
            if asset_id not in scored:
                problems.append(f"{asset_id} is not in the assessment")
    except (FileNotFoundError, ValueError, KeyError, TypeError) as exc:
        problems.append(f"assessment/score.json unreadable: {exc}")
    result.add("coverage", problems, f"all {len(estate.all_ids())} assets are scored")

    # 7. SQL: CREATE TABLE statements load in SQLite; every ALTER TABLE
    # constraint is checked structurally (SQLite cannot run them).
    problems = []
    constraint_count = 0
    try:
        sql = _read(folder, "meaning/schema.sql")
        db = sqlite3.connect(":memory:")
        columns: dict[str, set[str]] = {}
        names_seen: set[str] = set()
        for statement in _statements(sql):
            if statement.startswith("CREATE TABLE"):
                db.execute(statement)
                table = re.match(r'CREATE TABLE "([^"]+)"', statement).group(1)
                columns[table] = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")')}
                continue
            alter = ALTER.fullmatch(statement)
            if alter is None:
                problems.append(f"unexpected statement: {statement[:60]}")
                continue
            constraint_count += 1
            table, name, ref_table, ref_column = alter.group("table", "name", "ref_table", "ref_column")
            column = alter.group("column") or alter.group("fk")
            if name in names_seen:
                problems.append(f"constraint name {name} is used twice")
            names_seen.add(name)
            if column not in columns.get(table, ()):
                problems.append(f"constraint {name} names unknown column {table}.{column}")
            if ref_table is not None and ref_column not in columns.get(ref_table, ()):
                problems.append(f"constraint {name} references unknown column {ref_table}.{ref_column}")
        expected = len(estate.object_types) + sum(1 for lt in estate.link_types if lt.cardinality == "many-to-many")
        if len(columns) != expected:
            problems.append(f"{len(columns)} tables created, expected {expected}")
        db.close()
    except FileNotFoundError:
        problems.append("meaning/schema.sql is missing")
    except sqlite3.Error as exc:
        problems.append(f"SQLite rejected the schema: {exc}")
    result.add(
        "SQL schema", problems,
        f"tables load in SQLite; {constraint_count} constraints have unique names and point at real columns",
    )

    # 8. JSON and JSON Lines parse
    problems = []
    for rel in sorted(listed):
        if not (folder / rel).is_file():
            continue
        try:
            if rel.endswith(".json"):
                json.loads(_read(folder, rel))
            elif rel.endswith(".jsonl"):
                for line in _read(folder, rel).splitlines():
                    json.loads(line)
        except ValueError as exc:
            problems.append(f"{rel}: {exc}")
    result.add("JSON files", problems, "every .json and .jsonl file parses")

    # 9. A policy for every marking and every grant
    problems = []
    try:
        policies = _read(folder, "permissions/policies.cedar")
        if has_resources(estate):
            if '@postern("require-markings")' not in policies:
                problems.append("no fail-closed policy for resources without markings")
            for mk in estate.markings:
                if f'@postern("marking:{mk.id}")' not in policies:
                    problems.append(f"no forbid policy for marking {mk.id}")
        for g in estate.groups:
            for perm in g.permissions:
                if f'@postern("grant:{g.id}:{perm.resource}")' not in policies:
                    problems.append(f"no permit policy for {g.id} on {perm.resource}")
    except FileNotFoundError:
        problems.append("permissions/policies.cedar is missing")
    result.add("policies", problems, f"{len(estate.markings)} marking and {sum(len(g.permissions) for g in estate.groups)} grant policies present")
    return result


def _entry_problem(i: int, entry) -> str | None:
    """A MANIFEST.json file entry must name a file inside the bundle, with a hash and size."""
    if not isinstance(entry, dict):
        return f"files[{i}] is not an object"
    path, digest, size = entry.get("path"), entry.get("sha256"), entry.get("bytes")
    if not isinstance(path, str) or not path:
        return f"files[{i}] has no path"
    parts = path.split("/")
    if path.startswith("/") or "\\" in path or ":" in path or any(p in ("", ".", "..") for p in parts):
        return f"files[{i}] path {path!r} is not a plain relative path inside the bundle"
    if not (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
        return f"files[{i}] ({path}) has no valid sha256"
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        return f"files[{i}] ({path}) has no valid byte count"
    return None


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _statements(sql: str) -> list[str]:
    """Split Postern's DDL into statements. Comments go first: they may contain ';'.

    Generated identifiers are limited to letters, digits and underscores, so a
    ';' outside a comment always ends a statement.
    """
    code = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
    return [part.strip() for part in code.split(";") if part.strip()]
