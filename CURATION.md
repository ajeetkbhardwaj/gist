# Editorial curation workflow

GitHub Gists remain the source of truth for file contents. `_data/overrides.yml` is the editorial source of truth for how entries are presented. Never edit generated files in `_gists/`, `_data/gists.json`, `_data/sync-manifest.json`, `assets/gists/` or `_history/` by hand; they are machine-owned and may be replaced or pruned on the next sync.

## 1. Find the Gist ID

Open the original Gist. Its URL has the form `https://gist.github.com/USERNAME/GIST_ID`. Use that lowercase hexadecimal ID as the YAML key. Quote the key if it contains only digits.

## 2. Add or update an override

```yaml
<gist-id>:
  title: "A useful title that explains the subject"
  summary: "Two sentences: the context, and what a reader will learn or reuse."
  topics:
    - artificial-intelligence
    - scientific-computing
  tags:
    - Python
    - numerical-methods
  collections:
    - local-ai-systems
  featured: false
```

Supported fields: `title`, `summary`, `topics`, `tags`, `collections`, `featured`.

- `topics` must use slugs declared in `_data/topics.yml`.
- `collections` must use slugs declared in `_data/collections.yml`.
- Use tags for precise technologies, methods, libraries and concepts.
- Prefer a concise, explanatory title over copying a filename.
- Keep summaries factual; do not imply a Gist contains material it does not contain.
- Omit a field to use the automatically inferred value. Without an override, titles and summaries come from the Gist description or filenames, and topics are inferred from description keywords and file extensions.

Unknown fields, malformed types, unknown topics or unknown collections are validation errors. Overrides that reference Gist IDs not currently public produce warnings rather than errors (for example, after a Gist is made private or deleted).

## 3. Validate before publishing

```bash
python scripts/validate_archive.py
python -m pytest -q
python scripts/sync_gists.py --username ajeetkbhardwaj
python scripts/validate_archive.py
python scripts/sync_gists.py --username ajeetkbhardwaj --check
```

`GIST_TOKEN` is optional locally but recommended to avoid low anonymous API rate limits. Use a personal access token (not the GitHub Actions built-in `GITHUB_TOKEN`, which the Gists API rejects):

```bash
GIST_TOKEN=YOUR_PERSONAL_ACCESS_TOKEN python scripts/sync_gists.py --username ajeetkbhardwaj
```

In GitHub Actions, store that personal access token as a repository secret named `GIST_TOKEN`. Without it, the workflow uses anonymous public API access. Never commit a token. The GitHub Actions workflow runs validation, tests, synchronisation, generated-archive validation and a consistency check before building and deploying the site.

## Revision and deletion policy

Every successful sync downloads and verifies every file, computes per-file SHA-256 hashes, and builds the complete publication in memory before writing anything. If any Gist fails verification or download, the run exits non-zero and does not update the index, generated documents, assets or snapshots, and does not prune existing entries.

A new immutable JSON snapshot is written to `_history/<gist-id>/<revision-hash>.json` only when file content changes. Snapshots are excluded from the published Jekyll site but remain in the public repository's Git history. Current documents always represent the latest verified public revision.

The live archive removes a Gist when it is no longer public only after a complete successful sync. Historical snapshots are intentionally retained for auditability; review this policy before publishing sensitive historical material, because a snapshot of previously public content remains in the repository even after the Gist becomes private or is deleted.
