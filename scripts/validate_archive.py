#!/usr/bin/env python3
"""Validate editorial metadata and generated Gist archive invariants."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
HEX_ID_RE = re.compile(r"[0-9a-f]+")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
ALLOWED_OVERRIDE_FIELDS = {"title", "summary", "topics", "tags", "collections", "featured"}
LIST_FIELDS = ("topics", "tags", "collections")


def load_yaml(path: Path, label: str, errors: list[str]) -> Any:
    if not path.exists():
        errors.append(f"Missing {label}: {path}")
        return None
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Could not parse {label}: {exc}")
        return None


def load_json(path: Path, label: str, errors: list[str]) -> Any:
    if not path.exists():
        errors.append(f"Missing {label}: {path}")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        errors.append(f"Could not parse {label}: {exc}")
        return None


def valid_date(value: Any) -> bool:
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        return False
    try:
        dt.date.fromisoformat(value)
        return True
    except ValueError:
        return False


def validate_taxonomy(
    path: Path,
    label: str,
    errors: list[str],
) -> set[str]:
    data = load_yaml(path, label, errors)
    if data is None:
        return set()
    if not isinstance(data, list):
        errors.append(f"{label} must contain a list of entries")
        return set()
    slugs: set[str] = set()
    for index, item in enumerate(data, start=1):
        where = f"{label} entry #{index}"
        if not isinstance(item, dict):
            errors.append(f"{where} must be a mapping")
            continue
        slug = item.get("slug")
        if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug):
            errors.append(f"{where}: slug must be lowercase hyphenated text")
        elif slug in slugs:
            errors.append(f"{where}: duplicate slug '{slug}'")
        else:
            slugs.add(slug)
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{where}: name must be a non-empty string")
        description = item.get("description")
        if description is not None and not isinstance(description, str):
            errors.append(f"{where}: description must be a string")
    return slugs


def validate_overrides(
    path: Path,
    topic_slugs: set[str],
    collection_slugs: set[str],
    errors: list[str],
    warnings: list[str],
) -> dict:
    data = load_yaml(path, "_data/overrides.yml", errors)
    if data is None:
        return {}
    if not isinstance(data, dict):
        errors.append("_data/overrides.yml must contain a mapping keyed by Gist ID")
        return {}

    for raw_id, item in data.items():
        gid = str(raw_id)
        if not isinstance(raw_id, str) or not HEX_ID_RE.fullmatch(raw_id):
            errors.append(
                f"{raw_id!r}: override key must be a lowercase hexadecimal Gist ID "
                "(quote numeric-looking IDs)"
            )
            continue
        if not isinstance(item, dict):
            errors.append(f"{gid}: override must be a mapping")
            continue
        for field in sorted(set(item) - ALLOWED_OVERRIDE_FIELDS):
            errors.append(f"{gid}: unknown override field '{field}'")
        for field in ("title", "summary"):
            if field in item and (not isinstance(item[field], str) or not item[field].strip()):
                errors.append(f"{gid}: {field} must be a non-empty string")
        for field in LIST_FIELDS:
            value = item.get(field, [])
            if not isinstance(value, list) or not all(
                isinstance(entry, str) and entry.strip() for entry in value
            ):
                errors.append(f"{gid}: {field} must be a list of non-empty strings")
                continue
            if len(value) != len(set(value)):
                warnings.append(f"{gid}: {field} contains duplicate entries")
            if field == "topics":
                for topic in value:
                    if topic not in topic_slugs:
                        errors.append(f"{gid}: unknown topic '{topic}'")
            if field == "collections":
                for collection in value:
                    if collection not in collection_slugs:
                        errors.append(f"{gid}: unknown collection '{collection}'")
        if "featured" in item and not isinstance(item["featured"], bool):
            errors.append(f"{gid}: featured must be true or false")
    return data


def read_frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        raise ValueError("document does not start with YAML front matter")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError("document has unterminated YAML front matter")
    metadata = yaml.safe_load(parts[1])
    if not isinstance(metadata, dict):
        raise ValueError("YAML front matter is not a mapping")
    return metadata


def validate_index(
    path: Path,
    topics: set[str],
    collections: set[str],
    baseurl: str,
    errors: list[str],
) -> list[dict]:
    data = load_json(path, "_data/gists.json", errors)
    if data is None:
        return []
    if not isinstance(data, list):
        errors.append("_data/gists.json must contain a list")
        return []

    records: list[dict] = []
    ids: set[str] = set()
    urls: set[str] = set()
    for index, record in enumerate(data, start=1):
        where = f"_data/gists.json record #{index}"
        if not isinstance(record, dict):
            errors.append(f"{where} must be an object")
            continue
        gid = record.get("id")
        if not isinstance(gid, str) or not HEX_ID_RE.fullmatch(gid):
            errors.append(f"{where}: invalid Gist ID {gid!r}")
            continue
        where = f"{gid}"
        if gid in ids:
            errors.append(f"{where}: duplicate Gist ID in gists.json")
        ids.add(gid)
        if not isinstance(record.get("title"), str) or not record["title"].strip():
            errors.append(f"{where}: title must be a non-empty string")
        if not isinstance(record.get("summary"), str):
            errors.append(f"{where}: summary must be a string")
        if not valid_date(record.get("date")):
            errors.append(f"{where}: date must be YYYY-MM-DD")
        if not valid_date(record.get("updated")):
            errors.append(f"{where}: updated must be YYYY-MM-DD")
        url = record.get("url")
        expected_prefix = (baseurl + "/") if baseurl else "/"
        if not isinstance(url, str) or not url.startswith(expected_prefix) or not url.endswith("/"):
            errors.append(f"{where}: URL must start with {expected_prefix} and end with '/'")
        elif url in urls:
            errors.append(f"{where}: duplicate URL {url}")
        else:
            urls.add(url)
        html_url = record.get("html_url")
        if not isinstance(html_url, str) or not html_url.startswith("https://gist.github.com/"):
            errors.append(f"{where}: html_url must be a gist.github.com URL")
        for field, allowed in (("topics", topics), ("collections", collections)):
            value = record.get(field)
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                errors.append(f"{where}: {field} must be a list of strings")
            else:
                for entry in value:
                    if entry not in allowed:
                        errors.append(f"{where}: unknown {field[:-1]} '{entry}'")
        tags = record.get("tags")
        if not isinstance(tags, list) or not all(isinstance(x, str) for x in tags):
            errors.append(f"{where}: tags must be a list of strings")
        filenames = record.get("filenames")
        if not isinstance(filenames, list) or not filenames or not all(
            isinstance(x, str) and x for x in filenames
        ):
            errors.append(f"{where}: filenames must be a non-empty list of strings")
            filenames = []
        if type(record.get("files_count")) is not int or record["files_count"] != len(filenames):
            errors.append(f"{where}: files_count must equal len(filenames)")
        if not isinstance(record.get("featured"), bool):
            errors.append(f"{where}: featured must be a boolean")
        if record.get("public") is not True:
            errors.append(f"{where}: public must be true")
        revision_hash = record.get("revision_hash")
        if not isinstance(revision_hash, str) or not SHA256_RE.fullmatch(revision_hash):
            errors.append(f"{where}: revision_hash must be a lowercase SHA-256 hex digest")
        revision_path = record.get("revision_path")
        expected_revision = f"_history/{gid}/"
        if not isinstance(revision_path, str) or not revision_path.startswith(expected_revision) or not revision_path.endswith(".json"):
            errors.append(f"{where}: revision_path must be under {expected_revision}")
        records.append(record)
    return records


def validate_documents(
    root: Path,
    gists_dir: Path,
    records: list[dict],
    baseurl: str,
    errors: list[str],
) -> None:
    docs_by_id: dict[str, tuple[Path, dict]] = {}
    if gists_dir.exists():
        for path in sorted(gists_dir.glob("*.md")):
            try:
                metadata = read_frontmatter(path)
            except Exception as exc:
                errors.append(f"_gists/{path.name}: {exc}")
                continue
            gid = metadata.get("gist_id")
            if not isinstance(gid, str) or not HEX_ID_RE.fullmatch(gid):
                errors.append(f"_gists/{path.name}: missing or invalid gist_id")
                continue
            if gid in docs_by_id:
                errors.append(f"{gid}: multiple generated documents in _gists/")
                continue
            docs_by_id[gid] = (path, metadata)

    record_ids = {record["id"] for record in records}
    for gid in sorted(set(docs_by_id) - record_ids):
        path, _ = docs_by_id[gid]
        errors.append(f"{gid}: stale generated document _gists/{path.name} is absent from gists.json")

    for record in records:
        gid = record["id"]
        if gid not in docs_by_id:
            errors.append(f"{gid}: missing generated document in _gists/")
            continue
        path, metadata = docs_by_id[gid]
        where = f"_gists/{path.name}"
        if metadata.get("layout") != "gist":
            errors.append(f"{where}: layout must be 'gist'")
        if metadata.get("title") != record.get("title"):
            errors.append(f"{where}: title does not match gists.json")
        if metadata.get("revision_hash") != record.get("revision_hash"):
            errors.append(f"{where}: revision_hash does not match gists.json")
        if metadata.get("revision_path") != record.get("revision_path"):
            errors.append(f"{where}: revision_path does not match gists.json")
        if metadata.get("render_with_liquid") is not False:
            errors.append(f"{where}: render_with_liquid must be false")
        if metadata.get("files_count") != record.get("files_count"):
            errors.append(f"{where}: files_count does not match gists.json")
        if metadata.get("filenames") != record.get("filenames"):
            errors.append(f"{where}: filenames do not match gists.json")
        if metadata.get("topics") != record.get("topics"):
            errors.append(f"{where}: topics do not match gists.json")
        if metadata.get("tags") != record.get("tags"):
            errors.append(f"{where}: tags do not match gists.json")
        if metadata.get("collections") != record.get("collections"):
            errors.append(f"{where}: collections do not match gists.json")

        details = metadata.get("file_details")
        if not isinstance(details, list) or len(details) != record.get("files_count"):
            errors.append(f"{where}: file_details must contain one entry per file")
            continue
        anchors: set[str] = set()
        detail_names: list[str] = []
        for detail in details:
            if not isinstance(detail, dict):
                errors.append(f"{where}: file_details entry must be a mapping")
                continue
            filename = detail.get("filename")
            detail_names.append(filename if isinstance(filename, str) else "")
            anchor = detail.get("anchor")
            if not isinstance(anchor, str) or not anchor:
                errors.append(f"{where}: file detail for {filename!r} is missing anchor")
            elif anchor in anchors:
                errors.append(f"{where}: duplicate file anchor '{anchor}'")
            else:
                anchors.add(anchor)
            digest = detail.get("sha256")
            if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                errors.append(f"{where}: file {filename!r} has invalid sha256")
            if detail.get("is_image"):
                asset_url = detail.get("asset_url")
                prefix = (baseurl + "/") if baseurl else "/"
                expected_asset = f"{prefix}assets/gists/{gid}/"
                if not isinstance(asset_url, str) or not asset_url.startswith(expected_asset):
                    errors.append(f"{where}: image asset URL for {filename!r} must start with {expected_asset}")
                    continue
                asset_path = root / asset_url[len(prefix):]
                if not asset_path.is_file():
                    errors.append(f"{where}: missing local image asset {asset_url}")
                elif isinstance(digest, str) and hashlib.sha256(asset_path.read_bytes()).hexdigest() != digest:
                    errors.append(f"{where}: local image asset hash mismatch for {filename!r}")
        if detail_names != record.get("filenames"):
            errors.append(f"{where}: file_details filenames do not match gists.json filenames")


def validate_manifest(
    path: Path,
    records: list[dict],
    errors: list[str],
) -> None:
    manifest = load_json(path, "_data/sync-manifest.json", errors)
    if manifest is None:
        return
    if not isinstance(manifest, dict):
        errors.append("_data/sync-manifest.json must contain an object")
        return
    if manifest.get("schema_version") != 2:
        errors.append("_data/sync-manifest.json: schema_version must be 2")
    if not isinstance(manifest.get("username"), str) or not manifest["username"].strip():
        errors.append("_data/sync-manifest.json: username must be a non-empty string")
    entries = manifest.get("records")
    if not isinstance(entries, list):
        errors.append("_data/sync-manifest.json: records must be a list")
        entries = []
    if manifest.get("public_gists") != len(records):
        errors.append("_data/sync-manifest.json: public_gists does not match gists.json")
    if len(entries) != len(records):
        errors.append("_data/sync-manifest.json: records count does not match gists.json")
    synced_at = manifest.get("synced_at")
    if records and (not isinstance(synced_at, str) or not synced_at):
        errors.append("_data/sync-manifest.json: synced_at is required after a sync")

    by_id = {record["id"]: record for record in records}
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            errors.append("_data/sync-manifest.json: record entries must be objects")
            continue
        gid = entry.get("id")
        if not isinstance(gid, str) or gid not in by_id:
            errors.append(f"_data/sync-manifest.json: unknown record id {gid!r}")
            continue
        if gid in seen:
            errors.append(f"_data/sync-manifest.json: duplicate record id {gid}")
            continue
        seen.add(gid)
        record = by_id[gid]
        revision = entry.get("revision")
        if not isinstance(revision, dict):
            errors.append(f"{gid}: manifest is missing revision details")
            continue
        if revision.get("hash") != record.get("revision_hash"):
            errors.append(f"{gid}: manifest revision hash does not match gists.json")
        if revision.get("path") != record.get("revision_path"):
            errors.append(f"{gid}: manifest revision path does not match gists.json")
        file_hashes = entry.get("file_hashes")
        if not isinstance(file_hashes, dict):
            errors.append(f"{gid}: manifest file_hashes must be a mapping")
        else:
            record_filenames = record.get("filenames")
            expected_filenames = set(record_filenames) if isinstance(record_filenames, list) else set()
            if set(file_hashes) != expected_filenames:
                errors.append(f"{gid}: manifest file_hashes filenames do not match gists.json")
            for filename, digest in file_hashes.items():
                if not isinstance(digest, str) or not SHA256_RE.fullmatch(digest):
                    errors.append(f"{gid}: invalid SHA-256 for {filename!r} in manifest")


def validate_snapshots(root: Path, records: list[dict], errors: list[str]) -> None:
    for record in records:
        gid = record["id"]
        relative = record.get("revision_path")
        if not isinstance(relative, str) or not relative.startswith(f"_history/{gid}/"):
            continue
        snapshot_path = root / relative
        if not snapshot_path.is_file():
            errors.append(f"{gid}: missing revision snapshot {relative}")
            continue
        try:
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{gid}: could not parse revision snapshot: {exc}")
            continue
        if not isinstance(snapshot, dict):
            errors.append(f"{gid}: revision snapshot must be an object")
            continue
        if snapshot.get("gist_id") != gid:
            errors.append(f"{gid}: snapshot gist_id mismatch")
        digest = record.get("revision_hash")
        if snapshot.get("revision_hash") != digest:
            errors.append(f"{gid}: snapshot revision_hash mismatch")
        files = snapshot.get("files")
        record_filenames = record.get("filenames")
        expected_filenames = set(record_filenames) if isinstance(record_filenames, list) else set()
        if not isinstance(files, dict) or set(files) != expected_filenames:
            errors.append(f"{gid}: snapshot files do not match gists.json")
            continue
        for filename, file_info in files.items():
            if not isinstance(file_info, dict):
                errors.append(f"{gid}: snapshot entry for {filename!r} is invalid")
                continue
            file_digest = file_info.get("sha256")
            if not isinstance(file_digest, str) or not SHA256_RE.fullmatch(file_digest):
                errors.append(f"{gid}: snapshot has invalid SHA-256 for {filename!r}")


def validate(root: Path = ROOT) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    data_dir = root / "_data"

    config_path = root / "_config.yml"
    config = load_yaml(config_path, "_config.yml", errors)
    if not isinstance(config, dict):
        if config is not None:
            errors.append("_config.yml must contain a mapping")
        config = {}
    baseurl = str(config.get("baseurl") or "").strip()
    if baseurl and not baseurl.startswith("/"):
        baseurl = "/" + baseurl
    baseurl = baseurl.rstrip("/")

    topics = validate_taxonomy(data_dir / "topics.yml", "_data/topics.yml", errors)
    collections = validate_taxonomy(data_dir / "collections.yml", "_data/collections.yml", errors)
    overrides = validate_overrides(
        data_dir / "overrides.yml", topics, collections, errors, warnings
    )
    records = validate_index(
        data_dir / "gists.json", topics, collections, baseurl, errors
    )
    validate_documents(root, root / "_gists", records, baseurl, errors)
    validate_manifest(data_dir / "sync-manifest.json", records, errors)
    validate_snapshots(root, records, errors)

    indexed_ids = {record["id"] for record in records}
    for gid in overrides:
        if isinstance(gid, str) and HEX_ID_RE.fullmatch(gid) and gid not in indexed_ids:
            warnings.append(f"Override references Gist ID not currently indexed: {gid}")

    return errors, warnings


def main() -> int:
    errors, warnings = validate(ROOT)
    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        print(f"Archive validation failed with {len(errors)} error(s).", file=sys.stderr)
        return 1
    print("Archive metadata and generated indexes validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
