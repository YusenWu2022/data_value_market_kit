"""Local/HTTP tabular dataset adapter using only the Python standard library."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

from dvmk.distribution.base import BaseDistribution, DistributionBatch
from dvmk.distribution.registry import register_distribution


def _read_bytes(location: str, timeout: float) -> bytes:
    if location.startswith(("http://", "https://")):
        request = Request(location, headers={"User-Agent": "dvmk/0.1"})
        with urlopen(request, timeout=timeout) as response:  # noqa: S310 - explicit user URL
            return response.read()
    return Path(location).read_bytes()


def _provenance_location(location: str) -> str:
    if not location.startswith(("http://", "https://")):
        return location
    parsed = urlsplit(location)
    host = parsed.hostname or ""
    if parsed.port:
        host = f"{host}:{parsed.port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _infer_scalar(value: str) -> Any:
    stripped = value.strip()
    if stripped == "":
        return None
    lowered = stripped.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"null", "none", "na", "nan"}:
        return None
    try:
        return int(stripped)
    except ValueError:
        pass
    try:
        return float(stripped)
    except ValueError:
        return value


def _as_record(value: Any, field_name: str) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {field_name: value}


@register_distribution("dataset.local")
class LocalDatasetDistribution(BaseDistribution):
    """Read JSONL, JSON, CSV, TSV, or text from disk or an HTTP(S) URL."""

    name = "dataset.local"

    def __init__(
        self,
        path: str | None = None,
        paths: list[str] | None = None,
        format: str | None = None,
        encoding: str = "utf-8",
        records_key: str | None = None,
        text_field: str = "text",
        delimiter: str | None = None,
        infer_types: bool = True,
        field_mapping: dict[str, str] | None = None,
        select_fields: list[str] | None = None,
        add_fields: dict[str, Any] | None = None,
        limit: int | None = None,
        expected_sha256: str | None = None,
        timeout: float = 30.0,
    ):
        locations = ([path] if path else []) + list(paths or [])
        if not locations:
            raise ValueError("dataset.local requires 'path' or non-empty 'paths'")
        if expected_sha256 and len(locations) != 1:
            raise ValueError("expected_sha256 can only be used with a single local/HTTP location")
        if limit is not None and limit < 0:
            raise ValueError("limit must be non-negative")
        self.locations = locations
        self.format = format
        self.encoding = encoding
        self.records_key = records_key
        self.text_field = text_field
        self.delimiter = delimiter
        self.infer_types = infer_types
        self.field_mapping = field_mapping or {}
        self.select_fields = select_fields
        self.add_fields = add_fields or {}
        self.limit = limit
        self.expected_sha256 = expected_sha256
        self.timeout = timeout

    def _decode(self, raw: bytes, location: str) -> list[dict[str, Any]]:
        suffix = Path(location.split("?", 1)[0]).suffix.lower().lstrip(".")
        data_format = (self.format or suffix or "jsonl").lower()
        text = raw.decode(self.encoding)
        if data_format in {"jsonl", "ndjson"}:
            return [
                _as_record(json.loads(line), self.text_field)
                for line in text.splitlines()
                if line.strip()
            ]
        if data_format == "json":
            payload = json.loads(text)
            if self.records_key:
                for key in self.records_key.split("."):
                    payload = payload[key]
            if isinstance(payload, list):
                return [_as_record(row, self.text_field) for row in payload]
            if isinstance(payload, dict):
                return [payload]
            return [{self.text_field: payload}]
        if data_format in {"csv", "tsv"}:
            delimiter = self.delimiter or ("\t" if data_format == "tsv" else ",")
            rows = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
            if self.infer_types:
                return [{key: _infer_scalar(value) for key, value in row.items()} for row in rows]
            return [dict(row) for row in rows]
        if data_format in {"txt", "text"}:
            return [{self.text_field: line} for line in text.splitlines() if line.strip()]
        raise ValueError(
            f"Unsupported local dataset format '{data_format}'; use jsonl, json, csv, tsv, or text"
        )

    def generate(
        self,
        *,
        rng: random.Random,
        context: dict[str, Any] | None = None,
    ) -> DistributionBatch:
        del rng, context
        records: list[dict[str, Any]] = []
        digests: list[str] = []
        for location in self.locations:
            raw = _read_bytes(location, self.timeout)
            digest = hashlib.sha256(raw).hexdigest()
            digests.append(digest)
            if self.expected_sha256 and len(self.locations) == 1 and digest != self.expected_sha256:
                raise ValueError(
                    f"SHA-256 mismatch for {location}: expected {self.expected_sha256}, got {digest}"
                )
            records.extend(self._decode(raw, location))
        normalized = []
        for row in records:
            mapped = {self.field_mapping.get(key, key): value for key, value in row.items()}
            if self.select_fields is not None:
                mapped = {key: mapped.get(key) for key in self.select_fields}
            mapped.update(self.add_fields)
            normalized.append(mapped)
        if self.limit is not None:
            normalized = normalized[: self.limit]
        return DistributionBatch(
            records=normalized,
            metadata={
                "source_kind": "real_dataset",
                "locations": [_provenance_location(location) for location in self.locations],
                "input_sha256": digests,
            },
        )
