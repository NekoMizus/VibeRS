#!/usr/bin/env python3
"""Print the startup aliases with their original and recovered JVM symbols."""
import argparse
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAP = HERE.parents[1] / "build/reports/map.tsv"
NAMES = HERE / "names.tsv"
KEY = ("kind", "original_owner", "original_name", "original_desc")
TARGET = ("owner", "name", "desc")
ANNOTATION = ("semantic_name", "evidence", "confidence")


def rows(stream, columns):
    reader = csv.reader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
    if next(reader, None) != list(KEY + columns):
        raise ValueError(f"Expected TSV header {' '.join(KEY + columns)}")
    for number, row in enumerate(reader, 2):
        if len(row) != len(KEY + columns):
            raise ValueError(f"Wrong column count on line {number}")
        yield tuple(row[:4]), row[4:]


def symbol(kind, owner, name, desc):
    if kind == "class" and owner and not name and not desc:
        return owner
    if kind in ("field", "method") and owner and name and desc:
        return f"{owner}.{name}{' ' if kind == 'field' else ''}{desc}"
    raise ValueError(f"Invalid {kind} symbol {(owner, name, desc)}")


def resolve(mapping, names):
    targets = {}
    for key, target in rows(mapping, TARGET):
        if key in targets:
            raise ValueError(f"Ambiguous map symbol {key}")
        targets[key] = symbol(key[0], *target)

    seen = set()
    index = {}
    for key, (alias, evidence, confidence) in rows(names, ANNOTATION):
        if key not in targets:
            raise ValueError(f"Missing map symbol {key}")
        if key in seen:
            raise ValueError(f"Duplicate key {key}")
        seen.add(key)
        if not alias.strip() or alias != alias.strip():
            raise ValueError(f"Invalid semantic name for {key}")
        if alias in index:
            raise ValueError(f"Conflicting alias {alias} for {key}")
        if not evidence.strip():
            raise ValueError(f"Missing evidence for {alias}")
        if not confidence.strip():
            raise ValueError(f"Missing confidence for {alias}")
        index[alias] = (key[0], symbol(*key), targets[key], evidence, confidence)
    if not index:
        raise ValueError("No aliases in names table")
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", type=Path, default=MAP, help="defaults to build/reports/map.tsv")
    parser.add_argument("--names", type=Path, default=NAMES, help="defaults to names.tsv beside this script")
    args = parser.parse_args()
    try:
        with (
            args.map.open(encoding="utf-8", newline="") as mapping,
            args.names.open(encoding="utf-8", newline="") as names,
        ):
            index = resolve(mapping, names)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    for alias, (kind, original, recovered, evidence, confidence) in index.items():
        print(f"{alias} [{kind}, {confidence}]  {original} -> {recovered}")
        print(f"    {evidence}")


if __name__ == "__main__":
    main()
