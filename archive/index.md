---
layout: default
title: Archive
permalink: /archive/
---
<header class="page-heading">
  <p class="eyebrow">CHRONOLOGICAL INDEX</p>
  <h1>Archive</h1>
  <p class="lead">Browse every entry by publication date.</p>
</header>
{% assign entries = site.gists | sort: "date" | reverse %}
{% assign current_year = "" %}
{% for gist in entries %}
  {% assign year = gist.date | date: "%Y" %}
  {% if year != current_year %}
    {% unless forloop.first %}</div>{% endunless %}
    <h2 class="archive-year">{{ year }}</h2>
    <div class="archive-list">
    {% assign current_year = year %}
  {% endif %}
  {% include gist-card.html gist=gist %}
{% endfor %}
{% if entries.size > 0 %}</div>{% else %}
<p class="empty-state">No Gists have been synchronised yet.</p>
{% endif %}
