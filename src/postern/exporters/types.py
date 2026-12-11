"""How each Postern property type is written in each open format, and what is lost."""

from __future__ import annotations

JSON_SCHEMA = {
    "string": {"type": "string"},
    "integer": {"type": "integer"},
    "double": {"type": "number"},
    "boolean": {"type": "boolean"},
    "date": {"type": "string", "format": "date"},
    "timestamp": {"type": "string", "format": "date-time"},
    "json": {},
    "geopoint": {
        "type": "object",
        "properties": {"lat": {"type": "number"}, "lon": {"type": "number"}},
        "required": ["lat", "lon"],
    },
    "geoshape": {"type": "object", "description": "A GeoJSON geometry."},
    "media": {"type": "string", "description": "Reference to a media item. The media itself is exported separately, not by this schema."},
    "timeseries": {"type": "string", "description": "Reference to a time series. Its points are exported separately, not by this schema."},
    "vector": {"type": "array", "items": {"type": "number"}},
}

LINKML = {
    "string": ("string", False),
    "integer": ("integer", False),
    "double": ("double", False),
    "boolean": ("boolean", False),
    "date": ("date", False),
    "timestamp": ("datetime", False),
    "json": ("string", False),
    "geopoint": ("string", False),
    "geoshape": ("string", False),
    "media": ("uri", False),
    "timeseries": ("string", False),
    "vector": ("double", True),  # (range, multivalued)
}

XSD = {
    "string": "xsd:string",
    "integer": "xsd:integer",
    "double": "xsd:double",
    "boolean": "xsd:boolean",
    "date": "xsd:date",
    "timestamp": "xsd:dateTime",
    "json": "xsd:string",
    "geopoint": "xsd:string",
    "geoshape": "xsd:string",
    "media": "xsd:anyURI",
    "timeseries": "xsd:string",
    "vector": "xsd:string",
}

SQL = {
    "string": "TEXT",
    "integer": "BIGINT",
    "double": "DOUBLE PRECISION",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "timestamp": "TIMESTAMP WITH TIME ZONE",
    "json": "JSONB",
    "geopoint": "JSONB",
    "geoshape": "JSONB",
    "media": "TEXT",
    "timeseries": "TEXT",
    "vector": "JSONB",
}

LOSS_NOTES = {
    "json": "free-form JSON: structure is not described",
    "geopoint": "stored as {lat, lon} JSON; spatial indexing must be rebuilt",
    "geoshape": "stored as GeoJSON; spatial indexing must be rebuilt",
    "media": "only a reference is kept; media files must be copied separately",
    "timeseries": "only a reference is kept; points must be exported separately",
    "vector": "stored as a JSON array; similarity indexes must be rebuilt",
}
