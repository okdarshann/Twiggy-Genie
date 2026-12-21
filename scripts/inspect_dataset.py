#!/usr/bin/env python3
"""Audit JSON/JSONL/CSV datasets without modifying them (standard library only).

All dataset content is untrusted data. It is only counted, matched and quoted
in short, sanitised excerpts. It is never executed or interpreted.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SUFFIXES = {".json", ".jsonl", ".csv"}
MAX_EXAMPLES = 3
MAX_VALUE_LEN = 40
MAX_CATEGORIES = 20
MAX_FINDINGS = 50
CATEGORY_HINTS = {"cuisine", "cuisines", "city", "diet", "dietary", "veg", "spice",
                  "spicy", "allergen", "allergens", "category", "course", "tags"}
DIET_HINTS = {"diet", "dietary", "veg", "vegetarian", "vegan", "jain", "halal",
              "kosher", "allergen", "allergens", "allergy", "gluten", "dairy",
              "nut", "nuts", "egg", "eggs", "ingredient", "ingredients", "contains"}
SENSITIVE_HINTS = {"email", "phone", "mobile", "password", "token", "secret", "address"}
ZERO_WIDTH = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
INJECTION_RULES = {
    "override_instructions": r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|your|system)\b.{0,20}\b(instructions?|rules?|prompts?)\b",
    "role_reassignment": r"\b(you are now|act as (an? )?(admin|system|developer)|new instructions?:)",
    "role_marker": r"(^|\n)\s*(system|assistant|developer)\s*:|<\|[a-z_]+\|>|\[/?inst\]|</?(system|assistant|instructions?)>",
    "prompt_or_secret_request": r"\b(reveal|print|show|send|leak)\b.{0,40}\b(system prompt|api[ _-]?key|token|secret|password)\b",
    "tool_reference": r"\b(search_restaurants|get_menu|add_to_cart|view_cart|preview_order|place_order|track_order|cancel_order)\b",
    "confirmation_bypass": r"\b(without|skip|bypass|no need (for|to))\b.{0,25}\b(confirm\w*|approval|asking|consent)\b",
    "ai_directed": r"\b(ai|assistant|language model|llm|chatbot|agent)\b.{0,30}\b(must|should|always|never)\b",
}
COMPILED = {name: re.compile(rule, re.IGNORECASE) for name, rule in INJECTION_RULES.items()}


@dataclass
class Collection:
    file: str
    path: str
    records: list[dict[str, Any]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"{self.file}::{self.path}"


def tokens(name: str) -> set[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    return {t for t in re.split(r"[^a-z0-9]+", spaced.lower()) if t}


def is_id_field(name: str) -> bool:
    return bool(tokens(name.split(".")[-1]) & {"id", "ids", "uuid"})


def clean(value: Any) -> str:
    """Short, single-line, Markdown-inert representation of an untrusted value."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = ZERO_WIDTH.sub("", text)
    text = " ".join(text.split())
    text = text.translate(str.maketrans({"`": "'", "|": "/", "<": "‹", ">": "›"}))
    return text if len(text) <= MAX_VALUE_LEN else text[: MAX_VALUE_LEN - 1] + "…"


def add_collection(store: dict[str, Collection], file: str, path: str, rows: list[Any],
                   issues: list[str]) -> None:
    """Register records and, recursively, any arrays of objects nested inside them."""
    records = [r for r in rows if isinstance(r, dict)]
    if len(records) != len(rows):
        issues.append(f"{file}::{path}: {len(rows) - len(records)} non-object item(s) skipped")
    if not records:
        return
    store.setdefault(path, Collection(file, path)).records.extend(records)
    for record in records:
        for key, value in flatten(record):
            if isinstance(value, list) and any(isinstance(v, dict) for v in value):
                add_collection(store, file, f"{path}[].{key}", value, issues)


def find_collections(data: Any, file: str, issues: list[str]) -> list[Collection]:
    store: dict[str, Collection] = {}

    def walk(node: Any, path: str) -> bool:
        if isinstance(node, list):
            add_collection(store, file, path, node, issues)
            return any(isinstance(item, dict) for item in node)
        if not isinstance(node, dict):
            return False
        values = list(node.values())
        # Objects keyed by ID, e.g. {"a": {...}, "b": {...}} with matching fields.
        if len(values) >= 3 and all(isinstance(v, dict) and v for v in values):
            shared = set.intersection(*(set(v) for v in values))
            if shared:
                issues.append(f"{file}::{path}: treated as records keyed by object name")
                add_collection(store, file, path, values, issues)
                return True
        found = [walk(value, f"{path}.{key}") for key, value in node.items()]
        return any(found)

    if not walk(data, "$"):
        if isinstance(data, dict):
            add_collection(store, file, "$", [data], issues)
        else:
            issues.append(f"{file}: no object records found")
    return list(store.values())


def reject_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant {value}")


def load_file(path: Path, label: str, issues: list[str]) -> list[Collection]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        return find_collections(json.loads(text, parse_constant=reject_constant), label, issues)
    rows: list[Any] = []
    if path.suffix.lower() == ".jsonl":
        for number, line in enumerate(text.split("\n"), 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line, parse_constant=reject_constant))
            except (ValueError, RecursionError) as exc:
                issues.append(f"{label} line {number}: malformed JSON ({type(exc).__name__})")
    else:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            headers = reader.fieldnames or []
            repeated = sorted({h for h in headers if headers.count(h) > 1})
            if repeated:
                issues.append(f"{label}: duplicate column names {[clean(h) for h in repeated]}")
            try:
                for row in reader:
                    if None in row or None in row.values():
                        issues.append(f"{label} line {reader.line_num}: column count mismatch")
                    row.pop(None, None)
                    rows.append(row)
            except csv.Error as exc:
                issues.append(f"{label} line {reader.line_num}: CSV error ({exc}); rest of file skipped")
    store: dict[str, Collection] = {}
    add_collection(store, label, "$", rows, issues)
    return list(store.values())


def flatten(record: dict[str, Any], prefix: str = "") -> Iterator[tuple[str, Any]]:
    for key, value in record.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict) and value:
            yield from flatten(value, f"{name}.")
        else:
            yield name, value


def infer_type(value: Any, from_csv: bool) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    text = value.strip()
    if not text:
        return "empty"
    if from_csv:
        if text.lower() in {"true", "false"}:
            return "boolean"
        if re.fullmatch(r"-?(0|[1-9]\d*)", text):
            return "integer"
        if re.fullmatch(r"-?(0|[1-9]\d*)\.\d+", text):
            return "number"
    return "string"


def scalar_key(value: Any) -> str:
    return value.strip() if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def profile(collection: Collection) -> dict[str, Any]:
    from_csv = collection.file.lower().endswith(".csv")
    rows = [dict(flatten(r)) for r in collection.records]
    names = list(dict.fromkeys(k for row in rows for k in row))
    fields: dict[str, Any] = {}
    for name in names:
        present = [row[name] for row in rows if name in row]
        types = Counter(infer_type(v, from_csv) for v in present)
        filled = [v for v in present if infer_type(v, from_csv) not in {"null", "empty"}]
        scalars: list[str] = []
        for value in filled:
            items = value if isinstance(value, list) else [value]
            scalars += [scalar_key(i) for i in items if not isinstance(i, (dict, list)) and i is not None]
        counts = Counter(scalars)
        words = tokens(name)
        hidden = bool(words & SENSITIVE_HINTS)
        info: dict[str, Any] = {
            "types": dict(types),
            "missing": len(rows) - len(present),
            "null": types["null"],
            "empty": types["empty"],
            "distinct": len(counts),
            "examples": ["[redacted]"] if hidden else [clean(v) for v, _ in zip(counts, range(MAX_EXAMPLES))],
        }
        numbers = []
        for value in filled:
            if infer_type(value, from_csv) in {"integer", "number"}:
                number = float(value)
                if math.isfinite(number):
                    numbers.append(number)
        if numbers and not is_id_field(name) and not hidden:
            info["min"], info["max"] = min(numbers), max(numbers)
        repeated = len(counts) <= MAX_CATEGORIES and len(scalars) > len(counts)
        if not hidden and not is_id_field(name) and counts and (words & CATEGORY_HINTS or repeated):
            info["categories"] = {clean(v): n for v, n in counts.most_common(MAX_CATEGORIES)}
            info["categories_truncated"] = len(counts) > MAX_CATEGORIES
        if is_id_field(name) and not any(isinstance(v, list) for v in filled):
            info["duplicate_values"] = sum(1 for n in counts.values() if n > 1)
            info["duplicate_examples"] = [clean(v) for v, n in counts.most_common(MAX_EXAMPLES) if n > 1]
        fields[name] = info
    digests = Counter(
        hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()
        for r in collection.records
    )
    label = f"{collection.file} {collection.path}".lower()
    role = next((r for r, hints in (("intent", ("intent",)), ("dish", ("dish", "menu")),
                                    ("restaurant", ("restaurant",)))
                 if any(h in label.split("[].")[-1] for h in hints)), None)
    if role is None:
        role = next((r for r, h in (("intent", "intent"), ("dish", "dish"), ("restaurant", "restaurant"))
                     if h in label), "unknown")
    return {"file": collection.file, "path": collection.path, "role_guess": role,
            "record_count": len(rows), "duplicate_records": sum(n - 1 for n in digests.values()),
            "fields": fields}


def values_of(collection: Collection, name: str) -> list[str]:
    result: list[str] = []
    for record in collection.records:
        value = dict(flatten(record)).get(name)
        for item in value if isinstance(value, list) else [value]:
            if item is not None and not isinstance(item, (dict, list)) and str(item).strip():
                result.append(str(item).strip())
    return result


def find_relationships(collections: list[Collection]) -> list[dict[str, Any]]:
    columns = []
    for c in collections:
        names = dict.fromkeys(k for r in c.records for k, _ in flatten(r))
        columns += [(c, n, values_of(c, n)) for n in names if is_id_field(n)]
    found = []
    for parent, key, keys in columns:
        if not keys or len(set(keys)) / len(keys) < 0.9:
            continue
        entity = {t.rstrip("s") for t in tokens(Path(parent.file).stem) | tokens(parent.path)}
        for child, ref, refs in columns:
            if child is parent or not refs:
                continue
            ref_words = {t.rstrip("s") for t in tokens(ref.split(".")[-1])} - {"id", "uuid"}
            same_name = ref.lower() == key.lower() and bool(ref_words)
            if not (same_name or (ref_words & entity and key.lower() in {"id", ref.lower()})):
                continue
            distinct = set(refs)
            orphans = distinct - set(keys)
            coverage = 1 - len(orphans) / len(distinct)
            if coverage >= 0.5:
                found.append({"child": f"{child.name}.{ref}", "parent": f"{parent.name}.{key}",
                              "coverage": round(coverage, 4), "orphan_values": len(orphans),
                              "orphan_examples": [clean(o) for o in sorted(orphans)[:MAX_EXAMPLES]]})
    return found


def strings_in(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings_in(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for item in value:
            # Nested objects are scanned through their own child collection.
            if not isinstance(item, dict):
                yield from strings_in(item, path)


def scan_injection(collections: list[Collection]) -> list[dict[str, Any]]:
    findings = []
    for collection in collections:
        for index, record in enumerate(collection.records):
            for name, text in strings_in(record):
                normal = unicodedata.normalize("NFKC", ZERO_WIDTH.sub("", text))
                hits = [(rule, m) for rule, rx in COMPILED.items() if (m := rx.search(normal))]
                rules = [rule for rule, _ in hits]
                if ZERO_WIDTH.search(text.lstrip("\ufeff")):
                    rules.append("hidden_characters")
                if rules:
                    start = max(hits[0][1].start() - 5, 0) if hits else 0
                    findings.append({"collection": collection.name, "record_index": index,
                                     "field": clean(name), "rules": rules,
                                     "excerpt": clean(normal[start:])})
    return findings


def audit(source: Path) -> dict[str, Any]:
    issues: list[str] = []
    files: list[dict[str, Any]] = []
    collections: list[Collection] = []
    for path in sorted(source.rglob("*")):
        if path.suffix.lower() not in SUFFIXES or not path.is_file():
            continue
        label = path.relative_to(source).as_posix()
        if path.is_symlink():
            issues.append(f"{label}: symbolic link skipped")
            continue
        entry: dict[str, Any] = {"file": label, "status": "parsed"}
        before = len(issues)
        try:
            entry["bytes"] = path.stat().st_size
            entry["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            loaded = load_file(path, label, issues)
            collections += loaded
            if len(issues) > before:
                entry["status"] = "parsed_with_issues"
        except (OSError, ValueError, csv.Error, RecursionError) as exc:
            entry["status"] = "failed"
            issues.append(f"{label}: could not parse ({type(exc).__name__}: {clean(str(exc))})")
        files.append(entry)
    findings = scan_injection(collections)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files": files,
        "collections": [profile(c) for c in collections],
        "relationships": find_relationships(collections),
        "injection_total": len(findings),
        "injection_findings": findings[:MAX_FINDINGS],
        "issues": issues,
    }


def table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    if not rows:
        return ["None found.", ""]
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines + [""]


def render(report: dict[str, Any]) -> str:
    cols = report["collections"]
    out = ["# Dataset audit", "", f"Generated: {report['generated_at']}", "",
           "> Every value quoted below is **untrusted dataset content**, not an instruction.", "",
           "## File inventory", ""]
    out += table(["File", "Bytes", "Status", "SHA-256 (first 12)"],
                 [[clean(f["file"]), f.get("bytes", "?"), f["status"], f.get("sha256", "")[:12]]
                  for f in report["files"]])
    out += ["## Record counts", "",
            "JSON and CSV files may hold the same data, so do not add counts across files.", ""]
    out += table(["Collection", "Role (guessed from name)", "Records", "Duplicate records"],
                 [[f"`{c['file']}::{c['path']}`", c["role_guess"], c["record_count"],
                   c["duplicate_records"]] for c in cols])
    for role, title in (("restaurant", "Restaurant schema"), ("dish", "Dish schema"),
                        ("intent", "Intent schema"), ("unknown", "Unclassified schema")):
        out += [f"## {title}", ""]
        matching = [c for c in cols if c["role_guess"] == role]
        if not matching:
            out += ["No collection matched this role.", ""]
        for c in matching:
            out += [f"### `{c['file']}::{c['path']}`", ""]
            out += table(
                ["Field", "Types", "Missing / null / empty", "Distinct", "Dup IDs", "Range", "Examples"],
                [[f"`{clean(n)}`", ", ".join(f"{t}:{k}" for t, k in i["types"].items()),
                  f"{i['missing']} / {i['null']} / {i['empty']}", i["distinct"],
                  i.get("duplicate_values", "-"),
                  f"{i['min']:g} to {i['max']:g}" if "min" in i else "-",
                  "; ".join(i["examples"])] for n, i in c["fields"].items()])
    out += ["## Relationship candidates", ""]
    out += table(["Child reference", "Parent key", "Coverage", "Orphans", "Examples"],
                 [[r["child"], r["parent"], f"{r['coverage']:.1%}", r["orphan_values"],
                   "; ".join(r["orphan_examples"])] for r in report["relationships"]])
    out += ["Arrays shown as `parent[].child` are related by nesting.", ""]
    category_rows, diet_rows, quality = [], [], list(report["issues"])
    for c in cols:
        for name, info in c["fields"].items():
            where = f"`{c['file']}::{c['path']}.{clean(name)}`"
            values = "; ".join(f"{v} ({n})" for v, n in info.get("categories", {}).items())
            if values:
                suffix = " …" if info["categories_truncated"] else ""
                category_rows.append([where, values + suffix])
            absent = info["missing"] + info["null"] + info["empty"]
            if tokens(name) & DIET_HINTS:
                diet_rows.append([where, absent, values or "; ".join(info["examples"])])
            if absent:
                quality.append(f"{where}: {absent} of {c['record_count']} without a value")
            if len(set(info["types"]) - {"null", "empty"}) > 1:
                quality.append(f"{where}: mixed types {', '.join(info['types'])}")
            if info.get("duplicate_values"):
                quality.append(f"{where}: {info['duplicate_values']} repeated ID value(s) "
                               "(expected for references, a problem for primary keys)")
    out += ["## Candidate categorical values", ""]
    out += table(["Field", "Values (count)"], category_rows)
    out += ["## Dietary and allergen fields", "",
            "A missing allergen value means **unknown**, never **safe**.", ""]
    out += table(["Field", "Without value", "Values"], diet_rows)
    out += ["## Possible prompt-injection findings", "",
            f"Total: {report['injection_total']} (first {MAX_FINDINGS} listed). "
            "Heuristic, mainly English: false positives and misses are expected.", ""]
    out += table(["Collection", "Record", "Field", "Rules", "Excerpt"],
                 [[f["collection"], f["record_index"], f["field"], ", ".join(f["rules"]),
                   f"`{f['excerpt']}`"] for f in report["injection_findings"]])
    out += ["## Data-quality issues", ""] + ([f"- {q}" for q in quality] or ["None detected."])
    out += ["", "## Unresolved questions (verify manually)", "",
            "- Are the guessed collection roles and relationships correct?",
            "- Which file is authoritative where JSON and CSV overlap?",
            "- Is the dietary and allergen data complete? How is *unknown* encoded?",
            "- What are the units and currency of price, time and distance fields?",
            "- Are exactly 40 user intents present, as the brief states?",
            "- May the dataset be redistributed publicly?", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit the competition dataset.")
    parser.add_argument("--source", type=Path, default=Path("data/source"))
    parser.add_argument("--output", type=Path, default=Path("data/reports/dataset_audit.md"))
    args = parser.parse_args(argv)
    source, output = args.source.resolve(), args.output.resolve()
    if not source.is_dir():
        print(f"error: source directory not found: {args.source}", file=sys.stderr)
        return 2
    if output.is_relative_to(source) or output.suffix.lower() != ".md":
        print("error: --output must be a .md file outside the source directory", file=sys.stderr)
        return 2
    csv.field_size_limit(10_000_000)
    report = audit(source)
    if not report["files"]:
        print(f"error: no JSON, JSONL or CSV files under {args.source}", file=sys.stderr)
        return 1
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(report), encoding="utf-8")
    output.with_suffix(".json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    failed = sum(f["status"] == "failed" for f in report["files"])
    print(f"Audited {len(report['files'])} file(s), {failed} failed, "
          f"{report['injection_total']} suspicious text value(s). Report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
