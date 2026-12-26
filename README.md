# Gist Archive

A static, searchable publication and research archive for public GitHub Gists.


**Site:** https://ajeetkbhardwaj.github.io/gist/
**Source repository:** https://github.com/ajeetkbhardwaj/gist

## Design principles

1. **GitHub Gists are canonical.** The archive never edits the source Gist.
2. **Fail closed.** The sync verifies the listing, fetches every Gist individually, verifies public status and downloads every file in memory. If any Gist fails, nothing is written, the published index is preserved and stale entries are not pruned.
3. **Revision-aware.** Per-file SHA-256 hashes detect content changes. Immutable JSON snapshots are retained in `_history/<gist-id>/<revision-hash>.json` only when file contents change.
4. **Multi-file aware.** Every Gist file gets its own section, heading anchor and entry in the file navigator. Markdown is rendered as Markdown; code stays in safely fenced, syntax-highlighted blocks; images are stored locally and relative Markdown image references are rewritten.
5. **Curated, not manually generated.** `_data/overrides.yml` is the editorial layer; `_gists/`, indexes, assets and snapshots are machine-owned.
6. **Static and low-cost.** Python sync + Jekyll + GitHub Actions + GitHub Pages; no database or application server.

## Architecture: three layers

| Layer       | Owned by             | Files                                                                                               |
| ----------- | -------------------- | --------------------------------------------------------------------------------------------------- |
| Source      | GitHub               | Public Gists, files and raw revisions                                                               |
| Publication | Sync script + Jekyll | `_gists/`, `assets/gists/`, `_data/gists.json`, `_data/sync-manifest.json`, `search.json` |
| Editorial   | Human curation       | `_data/overrides.yml`, `_data/topics.yml`, `_data/collections.yml`                            |

This separation prevents automatic synchronisation from overwriting editorial decisions.

## Project layout

```text
.
├── _config.yml
├── _data/
│   ├── collections.yml      # editorial taxonomy
│   ├── gists.json           # generated search/archive index
│   ├── overrides.yml        # human-curated metadata by Gist ID
│   ├── sync-manifest.json   # generated sync provenance and file hashes
│   └── topics.yml           # editorial taxonomy
├── _gists/                  # generated Jekyll documents
├── _history/                # immutable revision snapshots (excluded from site)
├── _includes/
├── _layouts/
├── assets/
│   ├── css/
│   ├── js/
│   └── gists/<gist-id>/     # locally stored image assets
├── archive/
├── collections/
├── topics/
├── scripts/
│   ├── sync_gists.py
│   └── validate_archive.py
├── tests/
│   └── test_sync.py
├── status.md                # public provenance page
├── CURATION.md              # editorial guide and history policy
├── search.json
├── feed.xml
├── .github/workflows/pages.yml
├── Gemfile
└── requirements.txt
```

## Local setup

Requires Python 3.10+ and Ruby with Bundler for Jekyll preview.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
bundle install
```

## Synchronise and validate

```bash
python scripts/validate_archive.py
python -m pytest -q
python scripts/sync_gists.py --username ajeetkbhardwaj
python scripts/validate_archive.py
python scripts/sync_gists.py --username ajeetkbhardwaj --check
```

`GIST_TOKEN` is optional but recommended to avoid anonymous API rate limits. Use a personal access token (classic token with no scopes, or a fine-grained token with public read access); do **not** use GitHub Actions' built-in `GITHUB_TOKEN`, because the Gists API rejects installation tokens with `403 Resource not accessible by integration`:

```bash
GIST_TOKEN=YOUR_PERSONAL_ACCESS_TOKEN python scripts/sync_gists.py --username ajeetkbhardwaj
```

In GitHub Actions, add the same token as a repository secret named `GIST_TOKEN` (Settings → Secrets and variables → Actions). If the secret is absent, the workflow falls back to anonymous public API access. Never commit a token.

Useful commands:

```bash
python scripts/sync_gists.py --dry-run
python scripts/sync_gists.py --username ajeetkbhardwaj
python scripts/sync_gists.py --username ajeetkbhardwaj --check
python scripts/validate_archive.py
python -m pytest -q
bundle exec jekyll serve
```

Open `http://127.0.0.1:4000/gist/` when using the configured `baseurl: /gist`.

### What the synchroniser does

- Retrieves every page of public Gists for the account.
- Fetches each Gist individually and verifies it is public and has a non-empty, valid file inventory.
- Downloads every file. Image files and truncated file payloads use the validated HTTPS raw GitHub URL; image files are always fetched as raw bytes.
- Refuses unexpected raw-file hosts and unsafe filenames (path traversal is flattened and sanitised).
- Renders each Markdown file independently, rewrites relative image references to local assets, and keeps fenced code examples untouched.
- Preserves non-Markdown code files with safe dynamic code fences using the detected or extension-derived language.
- Computes SHA-256 hashes for every file and a deterministic revision hash for the Gist.
- Builds everything in memory before writing; any failure aborts without changing the published archive.
- Writes generated documents, assets, snapshots, `_data/gists.json` and `_data/sync-manifest.json` atomically where possible.
- Prunes stale generated documents and removed Gist asset folders only after a complete successful sync. Historical snapshots are retained.
- Uses `render_with_liquid: false` on generated documents so Gist content is not evaluated as Liquid templates.

## Editorial workflow

Read [CURATION.md](CURATION.md). Add metadata by Gist ID to `_data/overrides.yml`; never edit generated `_gists/*.md` files.

Supported override fields: `title`, `summary`, `topics`, `tags`, `collections`, `featured`.

`scripts/validate_archive.py` validates:

- taxonomy files and slug uniqueness;
- override keys, field names, types, topics and collections;
- generated index records, IDs, dates, URLs, counts, revision metadata and taxonomy references;
- generated documents' front matter, file details, anchors and local image assets (including hashes);
- sync manifest consistency with the index;
- revision snapshot existence and structure.

## Search and discovery

`search.json` is generated by Jekyll from the `gists` collection. The client-side search in `assets/js/search.js` indexes titles, summaries, topics, tags, collections and filenames. The site also provides a chronological archive, topic pages, collection pages, related entries on each Gist page and a multi-file navigator.

## Revision model

`_data/sync-manifest.json` records the last successful sync, timestamps, each file's hash and revision path. When a Gist's file contents change, a snapshot is written to `_history/<gist-id>/<revision-hash>.json`. Snapshots contain the file contents (text) or asset references (images) and are excluded from Jekyll output. Git commits also provide repository-level history.

Snapshots are deterministic and never overwritten: the same content revision reuses its existing snapshot.

## Images and files

Images are downloaded to `assets/gists/<gist-id>/` and relative Markdown image references (`./figure.png`, `figure.png`, URL-encoded names, reference definitions, HTML `<img>` tags and same-revision raw URLs) are rewritten to local paths. This makes the published archive resilient to upstream raw-image URL changes. Non-Markdown text files become syntax-highlighted code blocks; Markdown files are rendered independently under their own file headings. Generated file wrappers use the per-element `markdown="1"` attribute so Markdown inside them renders correctly without enabling global `parse_block_html`, which would otherwise turn indented HTML in the homepage/archive/topics/collections templates into code blocks.

## Publishing

1. Push the project to the `main` branch of `ajeetkbhardwaj/gist`.
2. In GitHub repository Settings → Pages, choose **GitHub Actions** as the build/deployment source.
3. Ensure Actions are allowed to write repository contents and deploy Pages. The workflow uses the repository `GITHUB_TOKEN` for git operations, but the Gists API requires a separate `GIST_TOKEN` repository secret (optional, recommended for rate limits; anonymous public access is used if it is absent).
4. Run **Actions → Sync and deploy Gist Archive → Run workflow** for the first full sync.
5. Inspect the Actions run and the deployed URL.

The scheduled workflow runs daily. The `sync` job runs metadata validation, tests, the sync, generated-archive validation and a live consistency check before committing generated files. The `deploy` job builds and deploys only after the sync job succeeds.

## Important limitations and safeguards

- Only **public Gists** are part of this archive. Secret/private Gists are filtered and rejected during verification.
- Every file is downloaded and hashed. Very large Gists can make the repository grow quickly; consider a size threshold or Git LFS only if this becomes material.
- A revision snapshot is a historical copy of public content. Since the repository is public, historical copies remain public even if a Gist later becomes private. Review this policy before first deployment.
- GitHub API limits apply. A read-only token with public access is sufficient; never commit credentials.
- The sync verifies current public visibility and content; hashes provide change detection and integrity checks within this repository, not cryptographic provenance from GitHub.
- Search is a client-side metadata index (titles, summaries, topics, tags, collections, filenames), not a server-side full-text search engine.
