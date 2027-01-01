"""Fail closed on Vesper bootstrap-4 lint JSON (schema version 1)."""
import json
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(value, expected):
    require(type(value) is dict and set(value) == set(expected.split()),
            "unexpected or missing lint report fields")


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate JSON field: {key}")
        obj[key] = value
    return obj


def zero(value):
    return type(value) is int and value == 0


def clean(report):
    fields(report, "schema_version status diagnostics skipped changed applied_edits semver work policy outcome")
    require(type(report["schema_version"]) is int and report["schema_version"] == 1,
            "unsupported lint schema")
    require(report["status"] == "checked", "lint analysis was not checked")
    require(report["diagnostics"] == [], "lint diagnostics present")
    require(report["skipped"] == [], "lint analyses skipped")
    require(report["changed"] is False and zero(report["applied_edits"]),
            "lint unexpectedly edited source")
    fields(report["outcome"], "remaining_denied remaining_warnings suppressed excluded_generated_bodies excluded_generated_spans scoped_policy unavailable_denied_rules")
    outcome = report["outcome"]
    for key in ("remaining_denied", "remaining_warnings", "suppressed",
                "excluded_generated_bodies"):
        require(zero(outcome[key]), f"nonzero {key}")
    for key in ("excluded_generated_spans", "scoped_policy", "unavailable_denied_rules"):
        require(outcome[key] == [], f"nonempty {key}")


def validate(target, document):
    if target.is_file():
        clean(document)
        return
    fields(document, "schema_version status root manifest partial_files changed_files files")
    require(type(document["schema_version"]) is int and document["schema_version"] == 1,
            "unsupported package lint schema")
    require(document["status"] == "passed", "package lint did not pass")
    require(zero(document["partial_files"]) and zero(document["changed_files"]),
            "partial or altered package lint")
    require(Path(document["root"]).resolve() == target.resolve(), "wrong package root")
    require(Path(document["manifest"]).resolve() == (target / "Loom.toml").resolve(),
            "wrong package manifest")
    require(type(document["files"]) is list and bool(document["files"]),
            "package lint checked no files")
    expected = {p.resolve() for p in (target / "src").rglob("*.ves")}
    actual = set()
    for entry in document["files"]:
        fields(entry, "path report")
        path = Path(entry["path"]).resolve()
        require(path not in actual, "duplicate package file report")
        actual.add(path)
        clean(entry["report"])
    require(bool(expected) and actual == expected, "package lint file coverage mismatch")


def invalid_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def main():
    try:
        target = Path(sys.argv[1])
        with open(sys.argv[2], encoding="utf-8") as report:
            validate(target, json.load(report, object_pairs_hook=unique_object,
                                      parse_constant=invalid_constant))
    except (ValueError, TypeError, OSError) as error:
        print(f"lint gate failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
