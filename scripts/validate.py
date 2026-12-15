"""Check the project files without Power BI Desktop.

1. Every JSON file parses.
2. Report files validate against Microsoft's published PBIR JSON schemas
   (fetched once from github.com/microsoft/json-schemas into .schema-cache/).
3. The report theme validates against Microsoft's report theme schema
   (fetched once from github.com/microsoft/powerbi-desktop-samples).
4. Every table, column and measure a visual uses exists in the TMDL model.
5. Every measure in the model has a description and a display folder.

The TMDL itself is checked with Microsoft's own parser in tools/TmdlCheck (needs .NET 8).
    python scripts/validate.py
"""
from __future__ import annotations

import json
import posixpath
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".schema-cache"
MS_PREFIX = "https://developer.microsoft.com/json-schemas/fabric/"
RAW = "https://raw.githubusercontent.com/microsoft/json-schemas/main/fabric/"
errors: list[str] = []


def fail(msg: str) -> None:
    errors.append(msg)


def schema_file(url: str) -> Path:
    rel = url.split("#")[0].removeprefix(MS_PREFIX)
    path = CACHE / rel
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(urllib.request.urlopen(RAW + rel, timeout=30).read())
    return path


def validate_schemas(files: list[Path]) -> int:
    try:
        from jsonschema import Draft7Validator
        from referencing import Registry, Resource
    except ImportError:
        print("  (skipped schema checks: pip install jsonschema)")
        return 0

    def retrieve(uri: str):
        return Resource.from_contents(json.loads(schema_file(uri).read_text(encoding="utf-8")))

    registry = Registry(retrieve=retrieve)
    checked = 0
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        url = doc.get("$schema", "")
        if not url.startswith(MS_PREFIX) or "/pbip/" in url:
            continue
        schema = json.loads(schema_file(url).read_text(encoding="utf-8"))
        for e in Draft7Validator(schema, registry=registry).iter_errors(doc):
            fail(f"{f.relative_to(ROOT)}: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
        checked += 1
    return checked


THEME_SCHEMA = ("https://raw.githubusercontent.com/microsoft/powerbi-desktop-samples/main/"
                "Report%20Theme%20JSON%20Schema/reportThemeSchema-2.149.json")


def validate_theme() -> int:
    try:
        from jsonschema import validators
    except ImportError:
        print("  (skipped theme check: pip install jsonschema)")
        return 0
    cached = CACHE / "reportThemeSchema-2.149.json"
    if not cached.exists():
        CACHE.mkdir(exist_ok=True)
        cached.write_bytes(urllib.request.urlopen(THEME_SCHEMA, timeout=30).read())
    schema = json.loads(cached.read_text(encoding="utf-8"))
    themes = sorted((ROOT / "RidgelineSales.Report" / "StaticResources" / "RegisteredResources").glob("*.json"))
    for f in themes:
        doc = json.loads(f.read_text(encoding="utf-8"))
        for e in validators.validator_for(schema)(schema).iter_errors(doc):
            fail(f"{f.relative_to(ROOT)}: {'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
    return len(themes)


def model_fields() -> dict[str, set[str]]:
    """Table name -> set of column, measure and hierarchy names, read from the TMDL files."""
    def unquote(n: str) -> str:
        n = n.strip()
        return n[1:-1].replace("''", "'") if n.startswith("'") else n

    fields: dict[str, set[str]] = {}
    for f in (ROOT / "RidgelineSales.SemanticModel" / "definition" / "tables").glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        table = unquote(re.search(r"^table (.+)$", text, re.M).group(1))
        names = {unquote(m) for m in re.findall(r"^\t(?:column|measure|hierarchy) ('(?:[^']|'')+'|[^\s=]+)", text, re.M)}
        fields[table] = names
        # every measure needs /// description and displayFolder (except in hidden helper tables)
        blocks = re.split(r"\n(?=\t(?:///|measure|column|partition|hierarchy|annotation))", text)
        prev = ""
        for b in blocks:
            if b.startswith("\tmeasure"):
                name = unquote(re.match(r"\tmeasure ('(?:[^']|'')+'|[^\s=]+)", b).group(1))
                if not prev.startswith("\t///"):
                    fail(f"measure [{name}] has no description")
                if "displayFolder:" not in b:
                    fail(f"measure [{name}] has no display folder")
            prev = b
    return fields


def check_field_refs(files: list[Path], fields: dict[str, set[str]]) -> int:
    refs = 0

    def walk(node, where):
        nonlocal refs
        if isinstance(node, dict):
            for kind in ("Measure", "Column", "Hierarchy"):
                if kind in node and isinstance(node[kind], dict) and "Property" in node[kind]:
                    ent = node[kind]["Expression"].get("SourceRef", {}).get("Entity")
                    prop = node[kind]["Property"]
                    refs += 1
                    if ent not in fields:
                        fail(f"{where}: table '{ent}' is not in the model")
                    elif prop not in fields[ent]:
                        fail(f"{where}: '{ent}'[{prop}] is not in the model")
            for v in node.values():
                walk(v, where)
        elif isinstance(node, list):
            for v in node:
                walk(v, where)

    for f in files:
        walk(json.loads(f.read_text(encoding="utf-8")), f.relative_to(ROOT))
    return refs


def main() -> int:
    json_files = sorted(p for p in ROOT.rglob("*.json") if ".schema-cache" not in p.parts) + \
                 sorted(ROOT.rglob("*.pbir")) + sorted(ROOT.rglob("*.pbism")) + sorted(ROOT.rglob("*.pbip"))
    for f in json_files:
        try:
            json.loads(f.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            fail(f"{f.relative_to(ROOT)}: not valid JSON ({e})")
    print(f"  {len(json_files)} JSON files parse")
    n = validate_schemas(json_files)
    print(f"  {n} files checked against Microsoft's schemas")
    print(f"  {validate_theme()} report theme checked against Microsoft's theme schema")
    fields = model_fields()
    print(f"  model: {len(fields)} tables, {sum(len(v) for v in fields.values())} fields")
    refs = check_field_refs([f for f in json_files if "visuals" in f.parts], fields)
    print(f"  {refs} field references in visuals checked against the model")
    if errors:
        print(f"\n{len(errors)} problem(s):")
        for e in errors:
            print("  - " + e)
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
