"""Stable, unique, ASCII-safe identifiers for every exported format.

Names in a manifest are free text ("Discharge summary", "Bed occupancy (live)",
"Пациент"). Open formats need identifiers: Cedar and LinkML want ASCII, SQL
wants short lower-case names, OWL wants valid local names. One allocator gives
every format the same names, so the exports line up with each other.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from . import model as m

SQL_MAX = 63  # PostgreSQL's identifier limit in bytes
RESERVED_CLASSES = frozenset({"User", "Group", "Dataset", "ActionType", "Action"})


def words(text: str) -> list[str]:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return [w for w in re.split(r"[^A-Za-z0-9]+", ascii_text) if w]


def pascal(text: str, fallback: str) -> str:
    parts = words(text) or words(fallback)
    name = "".join(p[0].upper() + p[1:] for p in parts)
    return name if name[0].isalpha() else "T" + name


def snake(text: str, fallback: str) -> str:
    parts = words(text) or words(fallback)
    name = "_".join(p.lower() for p in parts)
    return name if name[0].isalpha() else "x_" + name


def kebab(text: str, fallback: str) -> str:
    return snake(text, fallback).replace("_", "-")


def camel(text: str, fallback: str) -> str:
    name = pascal(text, fallback)
    return name[0].lower() + name[1:]


def sql_limit(name: str) -> str:
    if len(name.encode("ascii")) <= SQL_MAX:
        return name
    digest = hashlib.sha256(name.encode("ascii")).hexdigest()[:8]
    return name[: SQL_MAX - 9] + "_" + digest


class NamePool:
    """Hands out unique names, adding a numeric suffix on collision."""

    def __init__(self, reserved=(), sep: str = "_", limit=None) -> None:
        self.used = set(reserved)
        self.sep = sep
        self.limit = limit

    def take(self, base: str) -> str:
        candidate = self.limit(base) if self.limit else base
        n = 2
        while candidate in self.used:
            candidate = f"{base}{self.sep}{n}"
            if self.limit:
                candidate = self.limit(candidate)
            n += 1
        self.used.add(candidate)
        return candidate


class Names:
    def __init__(self, estate: m.Estate) -> None:
        self.slug = kebab(estate.name, "estate")
        self.schema = snake(estate.name, "estate")
        self.iri = f"urn:postern:{self.slug}:"

        classes = NamePool(RESERVED_CLASSES, sep="")
        tables = NamePool(sep="_", limit=sql_limit)
        self._cls: dict[str, str] = {}
        self._table: dict[str, str] = {}
        self._slot: dict[tuple[str, str], str] = {}
        self._column: dict[tuple[str, str], str] = {}
        self._link_slot: dict[str, str] = {}
        self._slot_pools: dict[str, NamePool] = {}

        for ot in sorted(estate.object_types, key=lambda o: o.id):
            self._cls[ot.id] = classes.take(pascal(ot.name, ot.id))
            self._table[ot.id] = tables.take(snake(ot.name, ot.id))
            slots = NamePool()
            columns = NamePool(limit=sql_limit)
            for prop in ot.properties:
                self._slot[(ot.id, prop.name)] = slots.take(snake(prop.name, "property"))
                self._column[(ot.id, prop.name)] = columns.take(snake(prop.name, "property"))
            self._slot_pools[ot.id] = slots

        self._join_table: dict[str, str] = {}
        for lt in sorted(estate.link_types, key=lambda l: l.id):
            pool = self._slot_pools.get(lt.source)
            if pool is not None:
                self._link_slot[lt.id] = pool.take(snake(lt.name, lt.id))
            if lt.cardinality == "many-to-many":
                self._join_table[lt.id] = tables.take(snake(lt.name, lt.id))

        paths = NamePool(sep="-")
        operations = NamePool(sep="")
        requests = NamePool(sep="")
        self._path: dict[str, str] = {}
        self._operation: dict[str, str] = {}
        self._request: dict[str, str] = {}
        for at in sorted(estate.action_types, key=lambda a: a.id):
            self._path[at.id] = paths.take(kebab(at.name, at.id))
            self._operation[at.id] = operations.take(camel(at.name, at.id))
            base = self._cls.get(at.object_type, "") + pascal(at.name, at.id) + "Request"
            self._request[at.id] = requests.take(base)

    def cls(self, object_type_id: str) -> str:
        return self._cls[object_type_id]

    def table(self, object_type_id: str) -> str:
        return self._table[object_type_id]

    def slot(self, object_type_id: str, prop: str) -> str:
        return self._slot[(object_type_id, prop)]

    def column(self, object_type_id: str, prop: str) -> str:
        return self._column[(object_type_id, prop)]

    def link_slot(self, link_id: str) -> str:
        return self._link_slot[link_id]

    def join_table(self, link_id: str) -> str:
        return self._join_table[link_id]

    def action_path(self, action_id: str) -> str:
        return self._path[action_id]

    def operation(self, action_id: str) -> str:
        return self._operation[action_id]

    def request_schema(self, action_id: str) -> str:
        return self._request[action_id]
