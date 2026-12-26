#!/usr/bin/env python3
"""Reliable, revision-aware synchronisation of public GitHub Gists into Jekyll."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote, unquote, urlparse

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
GISTS_DIR = ROOT / "_gists"
DATA_DIR = ROOT / "_data"
ASSETS_DIR = ROOT / "assets" / "gists"
HISTORY_DIR = ROOT / "_history"
CONFIG_PATH = ROOT / "_config.yml"
INDEX_PATH = DATA_DIR / "gists.json"
MANIFEST_PATH = DATA_DIR / "sync-manifest.json"
OVERRIDES_PATH = DATA_DIR / "overrides.yml"
TOPICS_PATH = DATA_DIR / "topics.yml"
COLLECTIONS_PATH = DATA_DIR / "collections.yml"
API = "https://api.github.com"
DEFAULT_USERNAME = "ajeetkbhardwaj"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}
MARKDOWN_EXTENSIONS = {".md", ".markdown", ".mdown", ".mkd"}
CODE_EXTENSIONS = {
    ".py", ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".js", ".jsx", ".ts",
    ".tsx", ".rs", ".go", ".java", ".rb", ".sh", ".bash", ".zsh", ".sql",
    ".html", ".css", ".scss", ".json", ".yaml", ".yml", ".toml",
}
ALLOWED_OVERRIDE_FIELDS = {"title", "summary", "topics", "tags", "collections", "featured"}
HEX_ID_RE = re.compile(r"[0-9a-f]+\Z")
MD_IMAGE_RE = re.compile(
    r"(!\[[^\]]*\]\(\s*)(<[^>]+>|[^\s)]+)(\s+(?:\"[^\"]*\"|'[^']*'|\([^)]*\)))?(\s*\))"
)
HTML_IMAGE_RE = re.compile(r"(<img\b[^>]*?\bsrc\s*=\s*)([\"'])(.*?)(\2)", re.IGNORECASE | re.DOTALL)
MD_REF_DEF_RE = re.compile(r"^([ \t]{0,3}\[[^\]]+\]:[ \t]*)(<[^>]+>|\S+)(.*)$", re.MULTILINE)
FENCE_OPEN_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")

SESSION = requests.Session()
SESSION.headers.update({
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "gist-archive-sync/2.0",
})
# The Gists API rejects GitHub Actions' built-in GITHUB_TOKEN installation token
# ("Resource not accessible by integration"). Use an optional personal access
# token via GIST_TOKEN for authenticated rate limits, otherwise run anonymously.
GIST_TOKEN = (os.getenv("GIST_TOKEN") or "").strip()
if GIST_TOKEN:
    SESSION.headers["Authorization"] = f"Bearer {GIST_TOKEN}"


def response_error(response: Any) -> str:
    message = ""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            message = str(payload.get("message") or "").strip()
    except Exception:
        message = str(getattr(response, "text", "") or "").strip()[:300]
    reason = getattr(response, "reason", "") or ""
    url = getattr(response, "url", "") or ""
    detail = f"GitHub API request failed ({response.status_code} {reason}) for {url}".strip()
    if message:
        detail += f": {message}"
    if response.status_code == 403 and "Resource not accessible by integration" in message:
        detail += (
            ". GitHub Actions' GITHUB_TOKEN cannot access the Gists API; "
            "configure a personal access token in the GIST_TOKEN secret or rely on anonymous access."
        )
    elif response.status_code in (401, 403) and "Bad credentials" in message:
        detail += ". Check that the GIST_TOKEN secret contains a valid token."
    return detail


def request(url: str, *, params: dict | None = None, binary: bool = False) -> Any:
    """GET with bounded retries, rate-limit handling and explicit timeouts."""
    last_error: Exception | None = None
    for attempt in range(6):
        try:
            response = SESSION.get(url, params=params, timeout=(15, 90))
        except requests.RequestException as exc:
            last_error = exc
            if attempt == 5:
                raise RuntimeError(f"GET failed after retries: {url}: {exc}") from exc
            time.sleep(min(2 ** attempt, 30))
            continue

        if response.status_code in (403, 429) and (
            response.headers.get("X-RateLimit-Remaining") == "0"
            or response.status_code == 429
        ):
            if attempt == 5:
                raise RuntimeError(response_error(response))
            reset = int(response.headers.get("X-RateLimit-Reset", time.time() + 60))
            time.sleep(max(1, min(reset - int(time.time()) + 2, 180)))
            continue
        if response.status_code in (500, 502, 503, 504):
            if attempt == 5:
                raise RuntimeError(response_error(response))
            time.sleep(min(2 ** attempt, 30))
            continue
        if response.status_code >= 400:
            raise RuntimeError(response_error(response))
        if binary:
            return response.content
        content_type = response.headers.get("content-type", "")
        if "json" in content_type:
            return response.json()
        return response.text
    raise RuntimeError(f"GET failed after retries: {url}: {last_error}")


def fetch_all_gists(username: str) -> list[dict]:
    records: list[dict] = []
    page = 1
    safe_username = quote(username, safe="")
    while True:
        batch = request(
            f"{API}/users/{safe_username}/gists",
            params={"per_page": 100, "page": page},
        )
        if not isinstance(batch, list):
            raise RuntimeError("GitHub Gists listing returned an unexpected response.")
        records.extend(item for item in batch if isinstance(item, dict) and item.get("public") is True)
        print(f"Fetched listing page {page}: {len(batch)} records")
        if len(batch) < 100:
            break
        page += 1
    return records


def fetch_full_gist(gist_id: str) -> dict:
    if not isinstance(gist_id, str) or not HEX_ID_RE.fullmatch(gist_id):
        raise RuntimeError(f"Refusing to fetch malformed Gist ID: {gist_id!r}")
    gist = request(f"{API}/gists/{gist_id}")
    if not isinstance(gist, dict) or gist.get("id") != gist_id or gist.get("public") is not True:
        raise RuntimeError(f"Gist {gist_id} could not be verified as public.")
    files = gist.get("files")
    if not isinstance(files, dict) or not files:
        raise RuntimeError(f"Gist {gist_id} has no readable file inventory.")
    for name, info in files.items():
        if not isinstance(name, str) or not name or not isinstance(info, dict):
            raise RuntimeError(f"Gist {gist_id} returned an invalid file inventory.")
    return gist


def load_yaml_file(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return default if data is None else data


def load_overrides() -> dict:
    raw = load_yaml_file(OVERRIDES_PATH, {})
    if not isinstance(raw, dict):
        raise ValueError("_data/overrides.yml must be a mapping keyed by Gist ID.")
    return raw


def load_taxonomy_slugs(path: Path) -> set[str]:
    raw = load_yaml_file(path, [])
    if not isinstance(raw, list):
        raise ValueError(f"{path.name} must contain a list of taxonomy entries.")
    slugs: set[str] = set()
    for item in raw:
        if isinstance(item, dict) and isinstance(item.get("slug"), str) and item["slug"]:
            slugs.add(item["slug"])
    return slugs


def load_baseurl() -> str:
    try:
        config = load_yaml_file(CONFIG_PATH, {})
    except Exception:
        config = {}
    if not isinstance(config, dict):
        config = {}
    baseurl = str(config.get("baseurl") or "").strip()
    if baseurl and not baseurl.startswith("/"):
        baseurl = "/" + baseurl
    return baseurl.rstrip("/")


def slugify(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", str(value).lower().strip()).strip("-")
    return value or "untitled"


def parse_date(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(filename: str) -> str:
    """Turn an untrusted Gist filename into a safe flat asset filename."""
    name = PurePosixPath(str(filename).replace("\\", "/")).name
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip(".-")
    return name or "download"


def is_safe_http_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def validate_raw_url(raw_url: Any, filename: str = "file") -> str:
    if not isinstance(raw_url, str) or urlparse(raw_url).scheme != "https":
        raise RuntimeError(f"Missing safe HTTPS raw URL for {filename}")
    host = urlparse(raw_url).hostname or ""
    if not (host == "gist.githubusercontent.com" or host.endswith(".githubusercontent.com")):
        raise RuntimeError(f"Unexpected raw file host for {filename}: {host}")
    return raw_url


def get_file_bytes(filename: str, info: dict) -> bytes:
    """Return exact file bytes. Images always come from the raw endpoint."""
    ext = PurePosixPath(filename).suffix.lower()
    content = info.get("content")
    raw_url = info.get("raw_url")

    if ext in IMAGE_EXTENSIONS:
        validated = validate_raw_url(raw_url, filename)
        return request(validated, binary=True)

    if content is not None and not info.get("truncated", False):
        return str(content).encode("utf-8")

    validated = validate_raw_url(raw_url, filename)
    return request(validated, binary=True)


def infer_topics(
    description: str,
    filenames: list[str],
    available_topics: set[str] | None = None,
) -> list[str]:
    text = (description + " " + " ".join(filenames)).lower()
    rules = {
        "artificial-intelligence": (
            r"\bai\b", r"\bllms?\b", r"language models?", r"\brags?\b",
            r"embeddings?", r"\bagents?\b", r"\bneural\b", r"machine learning",
        ),
        "mathematics": (
            r"\bmath(s|ematics)?\b", r"theorems?", r"equations?", r"calculus",
            r"geometry", r"statistics", r"linear algebra",
        ),
        "scientific-computing": (
            r"numerical", r"simulations?", r"scientific computing", r"\bpdes?\b", r"solvers?",
        ),
        "data-engineering": (
            r"databases?", r"redis", r"\betl\b", r"pipelines?", r"data engineering",
        ),
        "systems": (
            r"operating systems?", r"distributed", r"\bkernel\b", r"networks?",
            r"docker", r"\bsystems?\b",
        ),
    }
    found = {
        topic
        for topic, patterns in rules.items()
        if any(re.search(pattern, text) for pattern in patterns)
    }
    if any(PurePosixPath(name).suffix.lower() in CODE_EXTENSIONS for name in filenames):
        found.add("programming")
    if available_topics is not None:
        found &= available_topics
    topics = sorted(found)
    if not topics:
        topics = ["research"]
    return topics


def yaml_frontmatter(metadata: dict) -> str:
    dumped = yaml.safe_dump(
        metadata,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=1000,
    )
    return "---\n" + dumped + "---\n\n"


def fence_for(content: str) -> str:
    runs = re.findall(r"`+", content)
    return "`" * max(3, max((len(run) for run in runs), default=0) + 1)


def write_atomic(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    if isinstance(data, str):
        temporary.write_text(data, encoding="utf-8")
    else:
        temporary.write_bytes(data)
    temporary.replace(path)


def resolve_local_image(
    target: str,
    asset_map: dict[str, str],
    raw_map: dict[str, str] | None = None,
) -> str | None:
    value = target.strip()
    if value.startswith("<") and value.endswith(">"):
        value = value[1:-1].strip()
    if not value:
        return None
    if raw_map and value in raw_map:
        return raw_map[value]
    parsed = urlparse(value)
    if parsed.scheme or value.startswith("//") or value.startswith("#"):
        return None
    path = unquote(parsed.path).replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    candidates = [path]
    basename = PurePosixPath(path).name
    if basename and basename != path:
        candidates.append(basename)
    for candidate in candidates:
        if candidate in asset_map:
            return asset_map[candidate]
    return None


def _rewrite_markdown_segment(
    segment: str,
    asset_map: dict[str, str],
    raw_map: dict[str, str] | None,
) -> str:
    def replace_markdown(match: re.Match) -> str:
        new_url = resolve_local_image(match.group(2), asset_map, raw_map)
        if not new_url:
            return match.group(0)
        return match.group(1) + new_url + (match.group(3) or "") + match.group(4)

    def replace_html(match: re.Match) -> str:
        new_url = resolve_local_image(match.group(3), asset_map, raw_map)
        if not new_url:
            return match.group(0)
        return match.group(1) + match.group(2) + new_url + match.group(4)

    def replace_reference(match: re.Match) -> str:
        new_url = resolve_local_image(match.group(2), asset_map, raw_map)
        if not new_url:
            return match.group(0)
        return match.group(1) + new_url + match.group(3)

    segment = MD_IMAGE_RE.sub(replace_markdown, segment)
    segment = HTML_IMAGE_RE.sub(replace_html, segment)
    return MD_REF_DEF_RE.sub(replace_reference, segment)


def rewrite_markdown_images(
    text: str,
    asset_map: dict[str, str],
    raw_map: dict[str, str] | None = None,
) -> str:
    """Rewrite relative image references that point at files in the same Gist."""
    if not asset_map and not raw_map:
        return text
    lines = text.splitlines(keepends=True)
    output: list[str] = []
    buffer: list[str] = []
    fence_char: str | None = None
    fence_len = 0

    def flush() -> None:
        if buffer:
            output.append(_rewrite_markdown_segment("".join(buffer), asset_map, raw_map))
            buffer.clear()

    for line in lines:
        stripped = line.rstrip("\r\n")
        if fence_char is None:
            opener = FENCE_OPEN_RE.match(stripped)
            if opener:
                flush()
                marker = opener.group(1)
                fence_char = marker[0]
                fence_len = len(marker)
                output.append(line)
            else:
                buffer.append(line)
        else:
            output.append(line)
            if re.match(
                r"^[ \t]{0,3}" + re.escape(fence_char) + "{" + str(fence_len) + r",}[ \t]*$",
                stripped,
            ):
                fence_char = None
    flush()
    return "".join(output)


def _unique_asset_name(filename: str, used: dict[str, str]) -> str:
    candidate = safe_name(filename)
    existing = used.get(candidate)
    if existing is not None and existing != filename:
        suffix = PurePosixPath(candidate).suffix
        stem = candidate[: -len(suffix)] if suffix else candidate
        candidate = f"{stem}-{sha256(filename.encode('utf-8'))[:8]}{suffix}"
    used[candidate] = filename
    return candidate


def _clean_language(info: dict, filename: str) -> tuple[str, str]:
    raw_language = info.get("language")
    if isinstance(raw_language, str) and raw_language.strip():
        display = raw_language.strip()
    else:
        display = PurePosixPath(filename).suffix.lstrip(".") or "text"
    fence_language = re.sub(r"[^a-zA-Z0-9_+-]", "", display).lower() or "text"
    return display, fence_language


def render_files(gist_id: str, files: dict[str, dict], baseurl: str = "") -> dict:
    """Render every file independently and collect local image assets in memory."""
    ordered = sorted(files.items(), key=lambda item: str(item[0]).casefold())
    used_names: dict[str, str] = {}
    details: list[dict] = []
    contents: dict[str, str | None] = {}
    assets: dict[str, bytes] = {}
    asset_map: dict[str, str] = {}
    raw_map: dict[str, str] = {}
    hashes: dict[str, str] = {}

    for index, (filename, info) in enumerate(ordered, start=1):
        payload = get_file_bytes(filename, info)
        ext = PurePosixPath(filename).suffix.lower()
        is_image = ext in IMAGE_EXTENSIONS
        is_markdown = ext in MARKDOWN_EXTENSIONS
        display_language, fence_language = _clean_language(info, filename)
        raw_url = info.get("raw_url") if is_safe_http_url(info.get("raw_url")) else None
        digest = sha256(payload)
        hashes[filename] = digest
        contents[filename] = None if is_image else payload.decode("utf-8", errors="replace")

        asset_url = None
        asset_rel = None
        if is_image:
            local_name = _unique_asset_name(filename, used_names)
            asset_rel = f"assets/gists/{gist_id}/{local_name}"
            asset_url = f"{baseurl}/{asset_rel}"
            assets[asset_rel] = payload
            asset_map[filename] = asset_url
            asset_map[f"./{filename}"] = asset_url
            basename = PurePosixPath(filename).name
            asset_map[basename] = asset_url
            if raw_url:
                raw_map[raw_url] = asset_url

        details.append({
            "filename": filename,
            "anchor": f"file-{index}-{slugify(filename)}",
            "language": display_language,
            "fence_language": fence_language,
            "size": len(payload),
            "sha256": digest,
            "is_image": is_image,
            "is_markdown": is_markdown,
            "raw_url": raw_url,
            "asset_url": asset_url,
            "asset_rel": asset_rel,
        })

    sections: list[str] = []
    for detail in details:
        filename = detail["filename"]
        section = [
            f'<section class="gist-file" id="{detail["anchor"]}" markdown="1">',
            "",
            f'<h2 class="gist-file-title">{html.escape(filename)}</h2>',
            "",
        ]
        if detail["is_image"]:
            alt = html.escape(filename, quote=True)
            section.extend([
                f'<p><a class="text-link" href="{detail["asset_url"]}">Open image ↗</a></p>',
                "",
                f'<img class="gist-image" src="{detail["asset_url"]}" alt="{alt}" loading="lazy">',
                "",
            ])
        else:
            text = contents.get(filename) or ""
            if detail["is_markdown"]:
                rewritten = rewrite_markdown_images(text, asset_map, raw_map)
                section.extend([rewritten.rstrip(), ""])
            else:
                language = detail["fence_language"]
                fence = fence_for(text)
                section.extend([f"{fence}{language}", text.rstrip(), fence, ""])
        if detail["raw_url"]:
            raw_url = html.escape(detail["raw_url"], quote=True)
            section.extend([
                f'<p class="file-source"><a href="{raw_url}" target="_blank" rel="noopener">View raw file ↗</a></p>',
                "",
            ])
        section.append("</section>")
        sections.append("\n".join(section))

    public_details = [
        {
            key: detail[key]
            for key in (
                "filename", "anchor", "language", "size", "sha256", "is_image",
                "is_markdown", "raw_url", "asset_url",
            )
        }
        for detail in details
    ]
    return {
        "body": "\n\n".join(sections) + "\n",
        "hashes": hashes,
        "file_details": public_details,
        "contents": contents,
        "assets": assets,
    }


def build_snapshot(gist: dict, file_details: list[dict], contents: dict[str, str | None]) -> dict:
    file_hashes = {detail["filename"]: detail["sha256"] for detail in file_details}
    digest = sha256(json.dumps(file_hashes, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    snapshot_files: dict[str, dict] = {}
    for detail in file_details:
        filename = detail["filename"]
        snapshot_files[filename] = {
            "filename": filename,
            "sha256": detail["sha256"],
            "size": detail["size"],
            "language": detail["language"],
            "is_image": detail["is_image"],
            "asset_path": detail["asset_url"] if detail["is_image"] else None,
            "content": contents.get(filename),
        }
    snapshot = {
        "schema_version": 2,
        "gist_id": gist["id"],
        "revision_hash": digest,
        "created_at": gist.get("created_at"),
        "updated_at": gist.get("updated_at"),
        "description": gist.get("description") or "",
        "html_url": gist.get("html_url"),
        "files": snapshot_files,
    }
    relative_path = PurePosixPath("_history") / gist["id"] / f"{digest}.json"
    snapshot_bytes = (json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return {
        "hash": digest,
        "path": relative_path.as_posix(),
        "updated_at": gist.get("updated_at"),
        "snapshot_bytes": snapshot_bytes,
    }


def validate_override_entry(
    gist_id: Any,
    item: Any,
    topic_slugs: set[str],
    collection_slugs: set[str],
) -> list[str]:
    errors: list[str] = []
    if not isinstance(gist_id, str) or not HEX_ID_RE.fullmatch(gist_id):
        return [f"{gist_id!r}: override key must be a lowercase hexadecimal Gist ID"]
    if not isinstance(item, dict):
        return [f"{gist_id}: override must be a mapping"]
    for field in sorted(set(item) - ALLOWED_OVERRIDE_FIELDS):
        errors.append(f"{gist_id}: unknown override field '{field}'")
    for field in ("title", "summary"):
        if field in item and (not isinstance(item[field], str) or not item[field].strip()):
            errors.append(f"{gist_id}: {field} must be a non-empty string")
    for field in ("topics", "tags", "collections"):
        value = item.get(field, [])
        if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
            errors.append(f"{gist_id}: {field} must be a list of strings")
    if isinstance(item.get("topics", []), list):
        for topic in item.get("topics", []):
            if isinstance(topic, str) and topic not in topic_slugs:
                errors.append(f"{gist_id}: unknown topic '{topic}'")
    if isinstance(item.get("collections", []), list):
        for collection in item.get("collections", []):
            if isinstance(collection, str) and collection not in collection_slugs:
                errors.append(f"{gist_id}: unknown collection '{collection}'")
    if "featured" in item and not isinstance(item["featured"], bool):
        errors.append(f"{gist_id}: featured must be true or false")
    return errors


def validate_overrides(
    overrides: dict,
    known_ids: set[str],
    topic_slugs: set[str],
    collection_slugs: set[str],
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    for gist_id, item in overrides.items():
        errors.extend(validate_override_entry(gist_id, item, topic_slugs, collection_slugs))
    unknown = sorted({str(gist_id) for gist_id in overrides if gist_id not in known_ids})
    warnings = []
    if unknown:
        warnings.append("Overrides reference Gist IDs not currently public: " + ", ".join(unknown))
    return errors, warnings


def _dedupe(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def sync_one(
    listing_item: dict,
    overrides: dict,
    *,
    baseurl: str = "",
    topic_slugs: set[str] | None = None,
    collection_slugs: set[str] | None = None,
) -> dict:
    if not isinstance(listing_item, dict) or not isinstance(listing_item.get("id"), str):
        raise ValueError("Listing item is missing a Gist ID.")
    known_topics = topic_slugs or load_taxonomy_slugs(TOPICS_PATH)
    known_collections = collection_slugs or load_taxonomy_slugs(COLLECTIONS_PATH)
    gist_id = listing_item["id"]
    gist = fetch_full_gist(gist_id)
    files = gist["files"]
    filenames = sorted(files.keys(), key=str.casefold)

    override = overrides[gist_id] if gist_id in overrides else {}
    override_errors = validate_override_entry(gist_id, override, known_topics, known_collections)
    if override_errors:
        raise ValueError("; ".join(override_errors))

    description = (gist.get("description") or "").strip()
    first_stem = PurePosixPath(filenames[0]).stem.replace("-", " ").replace("_", " ").strip()
    title = str(
        override.get("title")
        or description
        or first_stem.title()
        or f"Gist {gist_id[:8]}"
    ).strip()
    summary = str(
        override.get("summary")
        or description
        or f"{len(filenames)} file(s): {', '.join(filenames[:4])}"
    ).strip()
    topics = (
        _dedupe(list(override["topics"]))
        if isinstance(override.get("topics"), list) and override.get("topics")
        else infer_topics(description, filenames, known_topics)
    )
    tags = _dedupe(list(override.get("tags") or []))
    collections = _dedupe(list(override.get("collections") or []))
    featured = bool(override.get("featured", False))

    rendered = render_files(gist_id, files, baseurl)
    revision = build_snapshot(gist, rendered["file_details"], rendered["contents"])
    slug = f"{slugify(title)[:55].strip('-') or 'gist'}-{gist_id[:8]}"
    page_url = f"{baseurl}/{slug}/"
    created = parse_date(gist["created_at"])
    updated = parse_date(gist["updated_at"])

    metadata = {
        "layout": "gist",
        "title": title,
        "summary": summary,
        "date": created.strftime("%Y-%m-%d %H:%M:%S %z"),
        "updated": updated.strftime("%Y-%m-%d"),
        "gist_id": gist_id,
        "html_url": gist["html_url"],
        "topics": topics,
        "tags": tags,
        "collections": collections,
        "featured": featured,
        "files_count": len(filenames),
        "filenames": filenames,
        "file_details": rendered["file_details"],
        "revision_hash": revision["hash"],
        "revision_path": revision["path"],
        "revision_updated_at": revision["updated_at"],
        "render_with_liquid": False,
    }
    document = (yaml_frontmatter(metadata) + rendered["body"]).encode("utf-8")
    doc_rel = (PurePosixPath("_gists") / f"{slug}.md").as_posix()

    record = {
        "id": gist_id,
        "title": title,
        "summary": summary,
        "date": created.date().isoformat(),
        "updated": updated.date().isoformat(),
        "url": page_url,
        "html_url": gist["html_url"],
        "topics": topics,
        "tags": tags,
        "collections": collections,
        "filenames": filenames,
        "featured": featured,
        "files_count": len(filenames),
        "revision_hash": revision["hash"],
        "revision_path": revision["path"],
        "public": True,
    }
    manifest = {
        "id": gist_id,
        "slug": slug,
        "url": page_url,
        "updated_at": gist["updated_at"],
        "revision": {
            "hash": revision["hash"],
            "path": revision["path"],
            "updated_at": revision["updated_at"],
        },
        "file_hashes": rendered["hashes"],
        "files": rendered["file_details"],
    }
    return {
        "record": record,
        "manifest": manifest,
        "doc_rel": doc_rel,
        "doc_bytes": document,
        "assets": rendered["assets"],
        "snapshot_rel": revision["path"],
        "snapshot_bytes": revision["snapshot_bytes"],
    }


def read_frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    metadata = yaml.safe_load(parts[1])
    return metadata if isinstance(metadata, dict) else {}


def check_archive(listing: list[dict], baseurl: str) -> int:
    errors: list[str] = []
    if not INDEX_PATH.exists():
        print(f"Missing generated index: {INDEX_PATH}", file=sys.stderr)
        return 1
    try:
        records = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"Could not parse {INDEX_PATH}: {exc}", file=sys.stderr)
        return 1
    if not isinstance(records, list):
        print("_data/gists.json must contain a list.", file=sys.stderr)
        return 1

    expected_ids = {str(item.get("id")) for item in listing}
    indexed_ids = {str(record.get("id")) for record in records if isinstance(record, dict)}
    missing = sorted(expected_ids - indexed_ids)
    stale = sorted(indexed_ids - expected_ids)
    if missing:
        errors.append(f"Index is missing {len(missing)} public Gist(s): {', '.join(missing)}")
    if stale:
        errors.append(f"Index contains {len(stale)} stale/non-public Gist(s): {', '.join(stale)}")

    doc_ids: dict[str, list[Path]] = {}
    doc_metadata: dict[str, dict] = {}
    if GISTS_DIR.exists():
        for path in sorted(GISTS_DIR.glob("*.md")):
            try:
                metadata = read_frontmatter(path)
            except Exception as exc:
                errors.append(f"Could not read front matter from {path.name}: {exc}")
                continue
            gist_id = metadata.get("gist_id")
            if not isinstance(gist_id, str) or not gist_id:
                errors.append(f"{path.name}: generated document is missing gist_id")
                continue
            doc_ids.setdefault(gist_id, []).append(path)
            doc_metadata[gist_id] = metadata

    records_by_id = {
        str(record.get("id")): record for record in records if isinstance(record, dict)
    }
    for gist_id in sorted(indexed_ids):
        paths = doc_ids.get(gist_id, [])
        if not paths:
            errors.append(f"{gist_id}: no generated document in _gists/")
        elif len(paths) > 1:
            errors.append(f"{gist_id}: multiple generated documents: {', '.join(p.name for p in paths)}")
        else:
            metadata = doc_metadata.get(gist_id, {})
            record = records_by_id.get(gist_id, {})
            if metadata.get("revision_hash") != record.get("revision_hash"):
                errors.append(f"{gist_id}: document revision_hash does not match gists.json")
            if baseurl and not str(record.get("url", "")).startswith(baseurl + "/"):
                errors.append(f"{gist_id}: URL does not start with baseurl {baseurl}/")
    for gist_id in sorted(set(doc_ids) - indexed_ids):
        errors.append(f"{gist_id}: stale generated document(s) in _gists/")

    if MANIFEST_PATH.exists():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Could not parse {MANIFEST_PATH.name}: {exc}")
        else:
            if not isinstance(manifest, dict):
                errors.append("_data/sync-manifest.json must contain an object")
            else:
                manifest_records = manifest.get("records", [])
                if not isinstance(manifest_records, list):
                    errors.append("_data/sync-manifest.json: records must be a list")
                    manifest_records = []
                manifest_ids = {
                    str(item.get("id"))
                    for item in manifest_records
                    if isinstance(item, dict)
                }
                if manifest.get("public_gists") != len(records):
                    errors.append("Manifest public_gists count does not match gists.json")
                if manifest_ids != indexed_ids:
                    errors.append("Manifest record IDs do not match gists.json")
    else:
        errors.append("Missing _data/sync-manifest.json")

    if errors:
        for error in errors:
            print(f"CHECK ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Archive consistency check passed for {len(records)} Gist(s).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default=DEFAULT_USERNAME)
    parser.add_argument("--baseurl", default=None, help="Override the baseurl from _config.yml.")
    parser.add_argument("--dry-run", action="store_true", help="List public Gists without downloading content.")
    parser.add_argument("--check", action="store_true", help="Verify generated index and documents without writing.")
    args = parser.parse_args()

    baseurl = load_baseurl() if args.baseurl is None else args.baseurl.rstrip("/")
    listing = fetch_all_gists(args.username)
    print(f"Discovered {len(listing)} public Gists for {args.username}.")
    if args.dry_run:
        for item in listing:
            print(f"{item['id']}  {item.get('description') or ', '.join(item.get('files', {}))}")
        return 0

    try:
        overrides = load_overrides()
        topic_slugs = load_taxonomy_slugs(TOPICS_PATH)
        collection_slugs = load_taxonomy_slugs(COLLECTIONS_PATH)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    known_ids = {str(item.get("id")) for item in listing if item.get("id")}
    override_errors, override_warnings = validate_overrides(
        overrides, known_ids, topic_slugs, collection_slugs
    )
    for warning in override_warnings:
        print("WARNING:", warning, file=sys.stderr)
    if override_errors:
        for error in override_errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if args.check:
        return check_archive(listing, baseurl)

    results: list[dict] = []
    errors: list[str] = []
    for number, item in enumerate(listing, start=1):
        try:
            result = sync_one(
                item,
                overrides,
                baseurl=baseurl,
                topic_slugs=topic_slugs,
                collection_slugs=collection_slugs,
            )
            results.append(result)
            print(f"[{number}/{len(listing)}] Verified {item['id']} — {result['record']['title']}")
        except Exception as exc:
            message = f"{item.get('id')}: {exc}"
            errors.append(message)
            print(f"ERROR {message}", file=sys.stderr)

    # Fail closed: nothing has been written yet. Preserve the previous publication on any error.
    if errors:
        print(
            f"Sync aborted: {len(errors)} Gist(s) failed verification/download. "
            "No index update, generated document or pruning was applied.",
            file=sys.stderr,
        )
        return 1

    results.sort(key=lambda item: (item["record"]["date"], item["record"]["id"]), reverse=True)
    records = [item["record"] for item in results]
    manifest_entries = [item["manifest"] for item in results]
    manifest = {
        "schema_version": 2,
        "username": args.username,
        "synced_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "public_gists": len(records),
        "records": manifest_entries,
    }

    GISTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)

    planned_docs = {item["doc_rel"] for item in results}
    planned_assets: set[str] = set()
    for item in results:
        for asset_rel, payload in item["assets"].items():
            write_atomic(ROOT / asset_rel, payload)
            planned_assets.add(asset_rel)
        write_atomic(ROOT / item["doc_rel"], item["doc_bytes"])
        snapshot_path = ROOT / item["snapshot_rel"]
        if not snapshot_path.exists():
            write_atomic(snapshot_path, item["snapshot_bytes"])

    write_atomic(INDEX_PATH, (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    write_atomic(MANIFEST_PATH, (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    # Prune stale generated documents only after the full publication succeeded.
    for path in sorted(GISTS_DIR.glob("*.md")):
        relative = path.relative_to(ROOT).as_posix()
        if relative in planned_docs:
            continue
        try:
            metadata = read_frontmatter(path)
        except Exception as exc:
            print(f"WARNING: Could not inspect {path.name}: {exc}", file=sys.stderr)
            continue
        if metadata.get("gist_id"):
            path.unlink()
            print(f"Pruned stale Gist document: {path.name}")

    # Prune removed Gist asset folders and obsolete files inside retained folders.
    if ASSETS_DIR.exists():
        for entry in sorted(ASSETS_DIR.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name not in known_ids:
                shutil.rmtree(entry)
                print(f"Pruned asset folder for non-public Gist: {entry.name}")
                continue
            for file_path in sorted(entry.rglob("*")):
                if file_path.is_file():
                    relative = file_path.relative_to(ROOT).as_posix()
                    if relative not in planned_assets:
                        file_path.unlink()

    snapshot_count = sum(1 for _ in HISTORY_DIR.glob("*/*.json"))
    print(
        f"Published index for {len(records)} Gist(s). "
        f"Local image assets: {len(planned_assets)}. Immutable snapshots: {snapshot_count}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
