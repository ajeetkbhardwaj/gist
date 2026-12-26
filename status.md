---
layout: default
title: Archive status
permalink: /status/
---
<header class="page-heading">
  <p class="eyebrow">PROVENANCE</p>
  <h1>Archive status</h1>
  <p class="lead">How the published archive was last synchronised from public GitHub Gists.</p>
</header>

{% assign manifest = site.data["sync-manifest"] %}
{% if manifest %}
<ul>
  <li><strong>Last successful sync:</strong> {% if manifest.synced_at %}{{ manifest.synced_at | date: "%d %B %Y, %H:%M %Z" }}{% else %}Not yet synchronised{% endif %}</li>
  <li><strong>Public Gists in archive:</strong> {{ manifest.public_gists | default: 0 }}</li>
  <li><strong>Manifest schema:</strong> {{ manifest.schema_version | default: 2 }}</li>
</ul>
{% endif %}

<p>Every file is downloaded and hashed with SHA-256. When file contents change, an immutable JSON snapshot is stored under <code>_history/&lt;gist-id&gt;/</code>; snapshots are excluded from the published Jekyll site but remain in the repository. The manifest records file hashes and the current revision for each entry. A failed sync never replaces the published index or removes existing entries.</p>

<h2>Sources</h2>
<ul>
  <li><strong>Source account:</strong> <a href="https://github.com/{{ site.github_username }}">@{{ site.github_username }}</a></li>
  <li><strong>Website repository:</strong> <a href="https://github.com/{{ site.repository }}">{{ site.repository }}</a></li>
  <li><strong>Sync manifest:</strong> <a href="https://github.com/{{ site.repository }}/blob/main/_data/sync-manifest.json"><code>_data/sync-manifest.json</code></a></li>
</ul>

<h2>Privacy note</h2>
<p>Only public Gists are synchronised. Secret or private Gists are not included. Because this website repository is public, historical snapshots of previously public content would remain in its Git history even if a Gist later becomes private or is deleted.</p>
