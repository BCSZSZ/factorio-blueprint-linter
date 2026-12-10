import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from draftsman.error import MalformedBlueprintStringError
from draftsman.utils import decode_version, string_to_JSON

JsonObject = dict[str, Any]


@dataclass(frozen=True)
class Blueprint:
    path: str
    data: JsonObject


def load_document(raw: str) -> JsonObject:
    raw = raw.lstrip("\ufeff").strip()
    try:
        if raw.startswith("{"):
            document = json.loads(raw)
        elif raw.startswith("0"):
            document = string_to_JSON(raw)
        else:
            raise ValueError(
                "Expected a Factorio blueprint string (prefix 0) or a JSON object."
            )
    except (MalformedBlueprintStringError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("Could not decode the Factorio blueprint.") from exc
    if not isinstance(document, dict):
        raise ValueError("Expected a Factorio blueprint or blueprint book object.")
    return document


def walk_blueprints(document: JsonObject, path: str = "root") -> Iterator[Blueprint]:
    if not isinstance(document, dict):
        raise ValueError(f"{path}: expected a blueprint or blueprint book object.")
    if "blueprint" in document:
        data = document["blueprint"]
        version = data.get("version") if isinstance(data, dict) else None
        if type(version) is not int or not 0 <= version < 2**64:
            raise ValueError(f"{path}: expected a packed Factorio blueprint version.")
        decoded = decode_version(version)
        if decoded[:2] not in {(2, 0), (2, 1)}:
            raise ValueError(
                f"{path}: only Factorio 2.0 and 2.1 blueprints are supported."
            )
        yield Blueprint(path, data)
    elif "blueprint_book" in document:
        book = document["blueprint_book"]
        entries = book.get("blueprints", []) if isinstance(book, dict) else None
        if not isinstance(entries, list):
            raise ValueError(f"{path}: expected a list of book entries.")
        indices = set()
        for entry in entries:
            index = entry.get("index") if isinstance(entry, dict) else None
            if type(index) is not int or index < 0 or index in indices:
                raise ValueError(
                    f"{path}: expected a unique nonnegative index for each book entry."
                )
            indices.add(index)
            entry_path = str(index) if path == "root" else f"{path}/{index}"
            if "deconstruction_planner" in entry or "upgrade_planner" in entry:
                continue
            yield from walk_blueprints(entry, entry_path)
    else:
        raise ValueError(f"{path}: expected a blueprint or blueprint book.")
