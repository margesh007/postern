"""Small, dependency-free writers for YAML, Turtle literals, CSV and JSON.

Everything here is deterministic: the same input always produces the same bytes,
which is what lets a bundle be re-generated and compared byte for byte.
"""

from __future__ import annotations

import csv
import io
import json
import re

_PLAIN_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def dump_json(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=False) + "\n"


def yaml_scalar(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, str):
        # A JSON string is a valid YAML double-quoted scalar.
        return json.dumps(value, ensure_ascii=False)
    raise TypeError(f"cannot write {type(value).__name__} as YAML")


def _yaml_key(key: str) -> str:
    return key if _PLAIN_KEY.match(key) and key not in {"true", "false", "null", "yes", "no", "on", "off"} else json.dumps(key, ensure_ascii=False)


def dump_yaml(data, indent: int = 0) -> str:
    """Write nested dicts, lists and scalars as block-style YAML."""
    pad = " " * indent
    lines: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            k = _yaml_key(key)
            if isinstance(value, dict) and value:
                lines.append(f"{pad}{k}:")
                lines.append(dump_yaml(value, indent + 2).rstrip("\n"))
            elif isinstance(value, list) and value:
                lines.append(f"{pad}{k}:")
                lines.append(dump_yaml(value, indent + 2).rstrip("\n"))
            elif isinstance(value, dict):
                lines.append(f"{pad}{k}: {{}}")
            elif isinstance(value, list):
                lines.append(f"{pad}{k}: []")
            else:
                lines.append(f"{pad}{k}: {yaml_scalar(value)}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)) and item:
                body = dump_yaml(item, indent + 2).rstrip("\n")
                lines.append(f"{pad}- {body.lstrip()}")
            else:
                lines.append(f"{pad}- {yaml_scalar(item) if not isinstance(item, (dict, list)) else ('{}' if isinstance(item, dict) else '[]')}")
    else:
        lines.append(pad + yaml_scalar(data))
    return "\n".join(lines) + "\n"


def turtle_string(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def dump_csv(header: list[str], rows: list[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()
