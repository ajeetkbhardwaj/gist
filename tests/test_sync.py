from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str, relative_path: str):
    path = ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


sync = load_script("sync_gists", "scripts/sync_gists.py")
validate_archive = load_script("validate_archive", "scripts/validate_archive.py")

GID_A = "a" * 32
GID_B = "b" * 32


def raw_url(gid: str, filename: str) -> str:
    return f"https://gist.githubusercontent.com/ajeet/{gid}/raw/{filename}"


def file_info(gid: str, filename: str, language: str | None = "Markdown") -> dict:
    return {
        "filename": filename,
        "language": language,
        "raw_url": raw_url(gid, filename),
    }


def make_gist(
    gid: str,
    files: dict[str, dict],
    description: str = "Test note",
    created_at: str = "2026-12-18T10:00:00Z",
    updated_at: str = "2026-12-24T10:00:00Z",
    public: bool = True,
) -> dict:
    return {
        "id": gid,
        "public": public,
        "description": description,
        "html_url": f"https://gist.github.com/ajeet/{gid}",
        "created_at": created_at,
        "updated_at": updated_at,
        "files": files,
    }


def test_slugify_is_stable():
    assert sync.slugify("Hello, World!") == "hello-world"
    assert sync.slugify("   ") == "untitled"


def test_safe_name_prevents_path_traversal():
    assert sync.safe_name("../../secret.png") == "secret.png"
    assert sync.safe_name("..\\..\\secret.png") == "secret.png"
    assert sync.safe_name("my file?.png") == "my-file-.png"


def test_fence_is_longer_than_existing_backticks():
    assert sync.fence_for("```python\nprint('x')\n```") == "````"
    assert sync.fence_for("plain") == "```"


def test_hash_is_sha256():
    assert len(sync.sha256(b"gist")) == 64
    assert sync.sha256(b"gist") == sync.sha256(b"gist")


def test_topic_inference():
    assert "programming" in sync.infer_topics("A utility", ["script.py"])
    assert "artificial-intelligence" in sync.infer_topics("Local RAG with embeddings", ["notes.md"])
    # Short tokens such as "ai" must match whole words, not words like "email" or "detail".
    assert "artificial-intelligence" not in sync.infer_topics("Email detail", ["notes.md"])
    assert sync.infer_topics("Email detail", ["notes.md"], {"artificial-intelligence"}) == ["research"]


def test_raw_url_must_be_safe_https_github_host():
    with pytest.raises(RuntimeError):
        sync.get_file_bytes("pic.png", {"raw_url": "http://gist.githubusercontent.com/x/pic.png"})
    with pytest.raises(RuntimeError):
        sync.get_file_bytes("pic.png", {"raw_url": "https://evil.example/pic.png"})
    with pytest.raises(RuntimeError):
        sync.get_file_bytes("notes.md", {"content": None, "raw_url": None, "filename": "notes.md"})


def test_forbidden_gists_api_error_is_actionable(monkeypatch):
    class FakeResponse:
        status_code = 403
        reason = "Forbidden"
        url = "https://api.github.com/users/ajeetkbhardwaj/gists"
        headers = {}
        text = ""

        def json(self):
            return {"message": "Resource not accessible by integration"}

    class FakeSession:
        def get(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(sync, "SESSION", FakeSession())
    with pytest.raises(RuntimeError) as excinfo:
        sync.request("https://api.github.com/users/ajeetkbhardwaj/gists")
    message = str(excinfo.value)
    assert "Resource not accessible by integration" in message
    assert "GIST_TOKEN" in message
    assert "GITHUB_TOKEN" in message


def test_fetch_full_gist_verifies_public_status_and_inventory(monkeypatch):
    gist = make_gist(GID_A, {"notes.md": file_info(GID_A, "notes.md")})
    monkeypatch.setattr(sync, "request", lambda url, **kwargs: gist)
    assert sync.fetch_full_gist(GID_A)["id"] == GID_A

    monkeypatch.setattr(sync, "request", lambda url, **kwargs: {**gist, "public": False})
    with pytest.raises(RuntimeError):
        sync.fetch_full_gist(GID_A)

    monkeypatch.setattr(sync, "request", lambda url, **kwargs: {**gist, "files": {}})
    with pytest.raises(RuntimeError):
        sync.fetch_full_gist(GID_A)

    with pytest.raises(RuntimeError):
        sync.fetch_full_gist("../../etc/passwd")


def test_rewrite_markdown_images_only_outside_code_fences():
    asset_map = {"figure.png": "/gist/assets/gists/a/figure.png", "./figure.png": "/gist/assets/gists/a/figure.png"}
    raw = raw_url(GID_A, "figure.png")
    raw_map = {raw: "/gist/assets/gists/a/figure.png"}
    text = (
        "![Diagram](./figure.png \"Figure\")\n"
        "![Again](figure.png)\n"
        f"![Raw]({raw})\n"
        "<img src=\"figure.png\" alt=\"html\">\n"
        "![Encoded](figure%2Epng)\n"
        "![Remote](https://example.com/x.png)\n"
        "\n"
        "```markdown\n"
        "![Code](figure.png)\n"
        "```\n"
        "[ref]: ./figure.png\n"
    )
    rewritten = sync.rewrite_markdown_images(text, asset_map, raw_map)
    assert "![Diagram](/gist/assets/gists/a/figure.png \"Figure\")" in rewritten
    assert "![Again](/gist/assets/gists/a/figure.png)" in rewritten
    assert f"![Raw](/gist/assets/gists/a/figure.png)" in rewritten
    assert '<img src="/gist/assets/gists/a/figure.png" alt="html">' in rewritten
    assert "![Encoded](/gist/assets/gists/a/figure.png)" in rewritten
    assert "![Remote](https://example.com/x.png)" in rewritten
    assert "```markdown\n![Code](figure.png)\n```" in rewritten
    assert "[ref]: /gist/assets/gists/a/figure.png" in rewritten


def test_render_files_multi_file_assets_and_safe_code_fence(monkeypatch):
    gid = GID_A
    files = {
        "notes.md": file_info(gid, "notes.md", "Markdown"),
        "figure.png": file_info(gid, "figure.png", None),
        "app.py": file_info(gid, "app.py", "Python"),
    }
    markdown = (
        "# Notes\n\n"
        "![Diagram](./figure.png \"Figure\")\n\n"
        "```markdown\n"
        "![Not rewritten](figure.png)\n"
        "```\n"
    )
    python = 'print("```")\n'
    image = b"\x89PNG\r\n\x1a\nfake-image"
    payloads = {"notes.md": markdown.encode(), "figure.png": image, "app.py": python.encode()}
    monkeypatch.setattr(sync, "get_file_bytes", lambda filename, info: payloads[filename])

    result = sync.render_files(gid, files, "/gist")
    body = result["body"]
    assert body.count('<section class="gist-file"') == 3
    assert body.count('markdown="1"') == 3
    assert 'id="file-1-app-py"' in body
    assert 'id="file-2-figure-png"' in body
    assert 'id="file-3-notes-md"' in body
    assert "````python\nprint(\"```\")\n````" in body
    assert f'<img class="gist-image" src="/gist/assets/gists/{gid}/figure.png"' in body
    assert f"![Diagram](/gist/assets/gists/{gid}/figure.png \"Figure\")" in body
    assert "![Not rewritten](figure.png)" in body
    assert result["assets"][f"assets/gists/{gid}/figure.png"] == image
    assert result["hashes"]["figure.png"] == sync.sha256(image)
    assert [detail["filename"] for detail in result["file_details"]] == ["app.py", "figure.png", "notes.md"]
    assert [detail["anchor"] for detail in result["file_details"]] == [
        "file-1-app-py", "file-2-figure-png", "file-3-notes-md"
    ]
    assert result["contents"]["figure.png"] is None
    assert result["contents"]["notes.md"] == markdown


def test_sync_one_uses_overrides_and_builds_snapshot(monkeypatch):
    gid = GID_A
    files = {
        "README.md": file_info(gid, "README.md"),
        "plot.png": file_info(gid, "plot.png", None),
    }
    gist = make_gist(gid, files)
    payloads = {"README.md": b"# Hello\n\n![Plot](plot.png)\n", "plot.png": b"PNGDATA"}
    monkeypatch.setattr(sync, "fetch_full_gist", lambda value: gist)
    monkeypatch.setattr(sync, "get_file_bytes", lambda filename, info: payloads[filename])

    result = sync.sync_one(
        {"id": gid, "public": True},
        {
            gid: {
                "title": "Custom Title",
                "summary": "Custom summary.",
                "topics": ["research"],
                "tags": ["A", "A", "B"],
                "collections": [],
                "featured": True,
            }
        },
        baseurl="/gist",
        topic_slugs={"research"},
        collection_slugs=set(),
    )
    assert result["record"]["title"] == "Custom Title"
    assert result["record"]["summary"] == "Custom summary."
    assert result["record"]["tags"] == ["A", "B"]
    assert result["record"]["featured"] is True
    assert result["record"]["url"] == f"/gist/custom-title-{gid[:8]}/"
    assert result["doc_rel"] == f"_gists/custom-title-{gid[:8]}.md"
    metadata = yaml.safe_load(result["doc_bytes"].decode("utf-8").split("---", 2)[1])
    assert metadata["gist_id"] == gid
    assert metadata["render_with_liquid"] is False
    assert metadata["files_count"] == 2
    assert len(metadata["file_details"]) == 2
    plot_detail = next(d for d in metadata["file_details"] if d["filename"] == "plot.png")
    assert plot_detail["asset_url"] == f"/gist/assets/gists/{gid}/plot.png"
    assert result["assets"][f"assets/gists/{gid}/plot.png"] == b"PNGDATA"
    assert metadata["revision_hash"] == result["record"]["revision_hash"]
    assert metadata["revision_path"] == f"_history/{gid}/{metadata['revision_hash']}.json"
    snapshot = json.loads(result["snapshot_bytes"])
    assert snapshot["gist_id"] == gid
    assert snapshot["revision_hash"] == metadata["revision_hash"]
    assert snapshot["files"]["plot.png"]["content"] is None
    assert snapshot["files"]["README.md"]["content"] == payloads["README.md"].decode()
    assert result["manifest"]["revision"]["path"] == metadata["revision_path"]


def test_validate_overrides_rejects_bad_metadata_and_warns_unknown_ids(tmp_path):
    errors, warnings = sync.validate_overrides(
        {
            GID_A: {"topics": ["not-a-topic"], "featured": "yes", "typo": 1},
            GID_B: {"tags": "not-a-list"},
        },
        {GID_A},
        {"research"},
        set(),
    )
    assert any("unknown topic" in error for error in errors)
    assert any("featured must be" in error for error in errors)
    assert any("unknown override field" in error for error in errors)
    assert any("tags must be" in error for error in errors)
    assert any("not currently public" in warning and GID_B in warning for warning in warnings)

    overrides_file = tmp_path / "overrides.yml"
    overrides_file.write_text(
        yaml.safe_dump({GID_A: {"topics": ["missing"]}}),
        encoding="utf-8",
    )
    validation_errors: list[str] = []
    validation_warnings: list[str] = []
    validate_archive.validate_overrides(
        overrides_file, {"research"}, set(), validation_errors, validation_warnings
    )
    assert any("unknown topic 'missing'" in error for error in validation_errors)


def configure_temp_archive(monkeypatch, tmp_path: Path) -> dict[str, Path]:
    data_dir = tmp_path / "_data"
    data_dir.mkdir()
    config = tmp_path / "_config.yml"
    config.write_text("baseurl: /gist\ntitle: Test Archive\n", encoding="utf-8")
    (data_dir / "topics.yml").write_text(
        yaml.safe_dump([
            {"slug": "research", "name": "Research", "description": "Research notes."},
            {"slug": "programming", "name": "Programming", "description": "Code."},
        ]),
        encoding="utf-8",
    )
    (data_dir / "collections.yml").write_text("[]\n", encoding="utf-8")
    (data_dir / "overrides.yml").write_text("{}\n", encoding="utf-8")
    (data_dir / "gists.json").write_text("[]\n", encoding="utf-8")
    (data_dir / "sync-manifest.json").write_text(
        json.dumps({
            "schema_version": 2,
            "username": "ajeet",
            "synced_at": None,
            "public_gists": 0,
            "records": [],
        }) + "\n",
        encoding="utf-8",
    )
    paths = {
        "root": tmp_path,
        "gists": tmp_path / "_gists",
        "data": data_dir,
        "assets": tmp_path / "assets" / "gists",
        "history": tmp_path / "_history",
        "config": config,
        "index": data_dir / "gists.json",
        "manifest": data_dir / "sync-manifest.json",
        "overrides": data_dir / "overrides.yml",
        "topics": data_dir / "topics.yml",
        "collections": data_dir / "collections.yml",
    }
    constants = {
        "ROOT": tmp_path,
        "GISTS_DIR": paths["gists"],
        "DATA_DIR": data_dir,
        "ASSETS_DIR": paths["assets"],
        "HISTORY_DIR": paths["history"],
        "CONFIG_PATH": config,
        "INDEX_PATH": paths["index"],
        "MANIFEST_PATH": paths["manifest"],
        "OVERRIDES_PATH": paths["overrides"],
        "TOPICS_PATH": paths["topics"],
        "COLLECTIONS_PATH": paths["collections"],
    }
    for name, value in constants.items():
        monkeypatch.setattr(sync, name, value)
    return paths


def test_main_publishes_atomically_validates_and_prunes(monkeypatch, tmp_path):
    paths = configure_temp_archive(monkeypatch, tmp_path)
    files_a = {
        "gist-a.md": file_info(GID_A, "gist-a.md"),
        "gist-a.png": file_info(GID_A, "gist-a.png", None),
    }
    files_b = {
        "gist-b.py": file_info(GID_B, "gist-b.py", "Python"),
        "gist-b.png": file_info(GID_B, "gist-b.png", None),
    }
    gists = {
        GID_A: make_gist(GID_A, files_a, description="Note A", updated_at="2026-12-20T10:00:00Z"),
        GID_B: make_gist(GID_B, files_b, description="Note B", updated_at="2026-12-21T10:00:00Z"),
    }
    listing = [{"id": GID_A, "public": True}, {"id": GID_B, "public": True}]

    def fake_fetch_gist(gist_id: str) -> dict:
        return gists[gist_id]

    payloads: dict[str, bytes] = {
        "gist-a.md": b"# A\n\n![A image](gist-a.png)\n",
        "gist-a.png": b"IMAGE-A",
        "gist-b.py": b"print('b')\n",
        "gist-b.png": b"IMAGE-B",
    }
    monkeypatch.setattr(sync, "fetch_all_gists", lambda username: listing)
    monkeypatch.setattr(sync, "fetch_full_gist", fake_fetch_gist)
    monkeypatch.setattr(sync, "get_file_bytes", lambda filename, info: payloads[filename])
    monkeypatch.setattr(sys, "argv", ["sync_gists.py", "--username", "ajeet"])

    assert sync.main() == 0
    index = json.loads(paths["index"].read_text(encoding="utf-8"))
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    assert [record["id"] for record in index] == [GID_B, GID_A]
    assert manifest["public_gists"] == 2
    assert len(manifest["records"]) == 2
    assert (paths["assets"] / GID_A / "gist-a.png").read_bytes() == b"IMAGE-A"
    assert (paths["assets"] / GID_B / "gist-b.png").read_bytes() == b"IMAGE-B"
    assert len(list(paths["history"].rglob("*.json"))) == 2

    # The sync output must satisfy the independent archive validator and consistency check.
    errors, warnings = validate_archive.validate(tmp_path)
    assert errors == []
    monkeypatch.setattr(sys, "argv", ["sync_gists.py", "--username", "ajeet", "--check"])
    assert sync.main() == 0
    monkeypatch.setattr(sys, "argv", ["sync_gists.py", "--username", "ajeet"])

    first_index_text = paths["index"].read_text(encoding="utf-8")
    first_doc = next(paths["gists"].glob("note-a-*.md")).read_text(encoding="utf-8")

    # A failed run for one Gist must fail closed: previous index and documents stay untouched.
    monkeypatch.setattr(
        sync,
        "fetch_full_gist",
        lambda gist_id: (_ for _ in ()).throw(RuntimeError("boom")) if gist_id == GID_B else gists[gist_id],
    )
    assert sync.main() == 1
    assert paths["index"].read_text(encoding="utf-8") == first_index_text
    assert next(paths["gists"].glob("note-a-*.md")).read_text(encoding="utf-8") == first_doc
    assert (paths["assets"] / GID_A / "gist-a.png").exists()

    # Restore a healthy fetch, remove Gist B, and change Gist A; snapshots and assets follow.
    listing[:] = [{"id": GID_A, "public": True}]
    payloads["gist-a.md"] = b"# A updated\n\n![A image](gist-a.png)\n"
    monkeypatch.setattr(sync, "fetch_full_gist", fake_fetch_gist)
    assert sync.main() == 0
    index = json.loads(paths["index"].read_text(encoding="utf-8"))
    assert [record["id"] for record in index] == [GID_A]
    assert not (paths["assets"] / GID_B).exists()
    assert not list(paths["gists"].glob("*note-b-*.md"))
    history_a = sorted((paths["history"] / GID_A).glob("*.json"))
    assert len(history_a) == 2
    assert len(list((paths["history"] / GID_B).glob("*.json"))) == 1

    errors, warnings = validate_archive.validate(tmp_path)
    assert errors == []


def test_check_mode_detects_missing_index(monkeypatch, tmp_path):
    paths = configure_temp_archive(monkeypatch, tmp_path)
    paths["index"].unlink()
    listing = [{"id": GID_A, "public": True}]
    monkeypatch.setattr(sync, "fetch_all_gists", lambda username: listing)
    monkeypatch.setattr(sys, "argv", ["sync_gists.py", "--username", "ajeet", "--check"])
    assert sync.main() == 1
