---
layout: default
title: About
permalink: /about/
---
<header class="page-heading"><p class="eyebrow">ABOUT THIS PROJECT</p><h1>A public notebook, organised.</h1></header>

<p class="lead">Gist Archive is a reading and discovery interface for public GitHub Gists.</p>

<p>GitHub Gists are convenient for capturing code and notes, but a growing collection benefits from stronger navigation. This project adds a chronological archive, topic index, curated collections, full-text search and readable document pages.</p>

<h2>How it works</h2>
<ul>
  <li>GitHub Gists remain the canonical source.</li>
  <li>A synchronisation script verifies and imports public Gists, preserves every file, stores images locally and records file hashes.</li>
  <li>If verification fails, the previous archive is kept unchanged rather than publishing a partial inventory.</li>
  <li>Jekyll builds the archive as a static website.</li>
  <li>Curated metadata adds topics, tags and collections without editing the original Gists.</li>
</ul>

<p>Content and code belong to their original Gists. Use the source link on each page to inspect the original, and see the <a href="{{ '/status/' | relative_url }}">archive status</a> page for provenance and synchronisation details.</p>
