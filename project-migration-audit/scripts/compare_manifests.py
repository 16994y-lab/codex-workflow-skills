"""Compare two local UTF-8 CSV inventories without opening any listed files."""
import csv
import json
from pathlib import Path
import re
import sys


class InvalidManifest(Exception):
    """Only constant diagnostic codes are safe to include in output."""


def path_nodes(path, names):
    # Share spelling checks across both inventories, including directory names.
    # Only split strings here. Never resolve a listed path against the filesystem.
    parent = 0
    for part in path.replace("\\", "/").split("/"):
        if (not part or part.endswith((" ", "."))
                or re.search(r'[\x00-\x1f\x7f<>:"|?*]', part)
                or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]",
                                part.split(".", 1)[0].rstrip(), re.IGNORECASE)):
            raise InvalidManifest("invalid_relative_path")
        key = (parent, part.casefold())
        spelling, parent = names.setdefault(key, (part, len(names) + 1))
        if spelling != part:
            raise InvalidManifest("case_conflict")
        yield parent


def inventory(stream, names):
    rows = csv.reader(stream, strict=True)
    header = next(rows, [])
    if len(header) != 3 or set(header) != {"path", "size", "sha256"}:
        raise InvalidManifest("invalid_header")
    files, directories = {}, set()
    for row in rows:
        if len(row) != 3:
            raise InvalidManifest("invalid_row")
        values = dict(zip(header, row))
        *parents, entry = path_nodes(values["path"], names)
        if entry in files:
            raise InvalidManifest("duplicate_path")
        if entry in directories or any(p in files for p in parents):
            raise InvalidManifest("file_directory_conflict")
        directories.update(parents)
        size = values["size"]
        if not re.fullmatch(r"[0-9]{1,19}", size) or int(size) > 2**63 - 1:
            raise InvalidManifest("invalid_size")
        digest = values["sha256"]
        if not re.fullmatch(r"[0-9A-Fa-f]{64}", digest):
            raise InvalidManifest("invalid_sha256")
        files[entry] = (int(size), digest.lower())
    if not files:
        raise InvalidManifest("empty_manifest")
    return files


def compare(source, destination):
    names = {}
    left = inventory(source, names)
    right = inventory(destination, names)
    common = left.keys() & right.keys()
    mismatched = sum(left[key] != right[key] for key in common)
    return {
        "result": "equal" if left == right else "different",
        "source_count": len(left),
        "source_bytes": sum(size for size, _ in left.values()),
        "destination_count": len(right),
        "destination_bytes": sum(size for size, _ in right.values()),
        "missing_count": len(left) - len(common),
        "extra_count": len(right) - len(common),
        "mismatch_count": mismatched,
    }


def local_file(name):
    if name.replace("\\", "/").startswith("//") or "://" in name:
        raise InvalidManifest("local_file_required")
    path = Path(name)
    if not path.is_file():
        raise InvalidManifest("local_file_required")
    return path


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        if len(args) != 2:
            raise InvalidManifest("expected_two_local_csv_files")
        source, destination = map(local_file, args)
        if source.samefile(destination):
            raise InvalidManifest("same_manifest_file")
        options = {"mode": "r", "encoding": "utf-8-sig", "newline": ""}
        with source.open(**options) as left, destination.open(**options) as right:
            result = compare(left, right)
    except InvalidManifest as error:
        result = {"result": "invalid", "error": str(error)}
    except (OSError, ValueError, csv.Error):
        result = {"result": "invalid", "error": "unreadable_or_malformed_csv"}
    print(json.dumps(result))
    return {"equal": 0, "different": 1, "invalid": 2}[result["result"]]


if __name__ == "__main__":
    raise SystemExit(main())
