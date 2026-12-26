---
layout: default
title: Collections
permalink: /collections/
---
<header class="page-heading"><p class="eyebrow">CURATED PATHS</p><h1>Collections</h1><p class="lead">Related notes brought together into useful reading paths.</p></header>
{% for collection in site.data.collections %}
  {% assign matching = site.gists | where_exp: "gist", "gist.collections contains collection.slug" | sort: "date" | reverse %}
  <section class="taxonomy-section" id="{{ collection.slug }}">
    <div class="section-heading"><div><h2>{{ collection.name }}</h2><p>{{ collection.description }}</p></div><span class="count">{{ matching.size }} entries</span></div>
    {% for gist in matching %}{% include gist-card.html gist=gist %}{% endfor %}
    {% if matching.size == 0 %}<p class="muted">Add Gist IDs to this collection in <code>_data/overrides.yml</code>.</p>{% endif %}
  </section>
{% endfor %}
