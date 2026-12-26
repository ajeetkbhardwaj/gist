---
layout: default
title: Topics
permalink: /topics/
---
<header class="page-heading"><p class="eyebrow">SUBJECT INDEX</p><h1>Topics</h1><p class="lead">Explore the archive by subject.</p></header>
{% for topic in site.data.topics %}
  {% assign matching = site.gists | where_exp: "gist", "gist.topics contains topic.slug" | sort: "date" | reverse %}
  <section class="taxonomy-section" id="{{ topic.slug }}">
    <div class="section-heading"><div><h2>{{ topic.name }}</h2><p>{{ topic.description }}</p></div><span class="count">{{ matching.size }} entries</span></div>
    {% for gist in matching limit:8 %}{% include gist-card.html gist=gist %}{% endfor %}
    {% if matching.size == 0 %}<p class="muted">No entries assigned yet.</p>{% endif %}
  </section>
{% endfor %}
