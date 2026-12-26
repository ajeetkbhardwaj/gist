---
layout: default
title: Home
---
<section class="intro">
  <p class="eyebrow">NOTES · CODE · RESEARCH · EXPERIMENTS</p>
  <h1>A library of things<br>worth keeping.</h1>
  <p class="lead">A searchable, organised archive of technical notes, code snippets, mathematical explorations, research and experiments — collected from GitHub Gists.</p>
  <div class="intro-links">
    <a class="button-link" href="{{ '/archive/' | relative_url }}">Explore the archive</a>
    <a class="text-link" href="https://gist.github.com/{{ site.github_username }}">Browse original Gists ↗</a>
  </div>
</section>

<section class="search-section" aria-labelledby="search-title">
  <h2 id="search-title">Search the archive</h2>
  <label class="sr-only" for="gist-search">Search titles, summaries, topics and tags</label>
  <input id="gist-search" class="search-input" type="search" placeholder="Search notes, code, topics…" autocomplete="off">
  <div id="search-results" class="search-results" aria-live="polite"></div>
</section>

<section class="section-block">
  <div class="section-heading">
    <div><p class="eyebrow">THE LATEST</p><h2>What's new</h2></div>
    <a href="{{ '/archive/' | relative_url }}">Full archive →</a>
  </div>
  {% assign recent = site.gists | sort: "date" | reverse %}
  {% for gist in recent limit:12 %}
    {% include gist-card.html gist=gist %}
  {% endfor %}
  {% if site.gists.size == 0 %}
    <p class="empty-state">The archive is ready. Run <code>python scripts/sync_gists.py --username ajeetkbhardwaj</code> to import your public Gists.</p>
  {% endif %}
</section>

<section class="section-block">
  <div class="section-heading"><div><p class="eyebrow">EXPLORE</p><h2>Browse by topic</h2></div><a href="{{ '/topics/' | relative_url }}">All topics →</a></div>
  <div class="topic-grid">
    {% for topic in site.data.topics %}
      <a class="topic-card" href="{{ '/topics/' | relative_url }}#{{ topic.slug }}">
        <strong>{{ topic.name }}</strong><span>{{ topic.description }}</span>
      </a>
    {% endfor %}
  </div>
</section>

<section class="section-block">
  <div class="section-heading"><div><p class="eyebrow">CURATED READING</p><h2>Collections</h2></div><a href="{{ '/collections/' | relative_url }}">All collections →</a></div>
  <div class="collection-grid">
    {% for collection in site.data.collections %}
      <a class="collection-card" href="{{ '/collections/' | relative_url }}#{{ collection.slug }}">
        <strong>{{ collection.name }}</strong><span>{{ collection.description }}</span>
      </a>
    {% endfor %}
  </div>
</section>
