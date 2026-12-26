(async function () {
  const input = document.getElementById("gist-search");
  const output = document.getElementById("search-results");
  if (!input || !output) return;

  let entries = [];
  try {
    const response = await fetch((window.GIST_ARCHIVE_BASEURL || "") + "/search.json");
    if (!response.ok) throw new Error("Search index unavailable");
    entries = await response.json();
  } catch (error) {
    output.textContent = "Search index is not available yet. Run the Gist synchronisation first.";
    return;
  }

  const escapeHTML = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));

  input.addEventListener("input", () => {
    const query = input.value.trim().toLowerCase();
    output.innerHTML = "";
    if (query.length < 2) return;

    const words = query.split(/\s+/).filter(Boolean);
    const matches = entries.map((entry) => {
      const title = String(entry.title || "").toLowerCase();
      const summary = String(entry.summary || "").toLowerCase();
      const topics = (entry.topics || []).join(" ").toLowerCase();
      const tags = (entry.tags || []).join(" ").toLowerCase();
      const collections = (entry.collections || []).join(" ").toLowerCase();
      const filenames = (entry.filenames || []).join(" ").toLowerCase();
      const haystack = [title, summary, topics, tags, collections, filenames].join(" ");
      const matchedWords = words.filter((word) => haystack.includes(word)).length;
      if (matchedWords !== words.length) return null;
      const score =
        words.reduce((sum, word) => sum + (title.includes(word) ? 4 : 0) +
          (tags.includes(word) ? 2 : 0) + (topics.includes(word) ? 2 : 0), 0) +
        (title.includes(query) ? 6 : 0);
      return { entry, score };
    }).filter(Boolean)
      .sort((a, b) => b.score - a.score || String(b.entry.date).localeCompare(String(a.entry.date)))
      .slice(0, 12);

    if (!matches.length) {
      output.textContent = "No matching entries.";
      return;
    }

    output.innerHTML = matches.map(({ entry }) => `
      <div class="search-result">
        <a href="${escapeHTML(entry.url)}">${escapeHTML(entry.title)}</a>
        <p>${escapeHTML(entry.date)} · ${escapeHTML(entry.summary || "")}</p>
      </div>`).join("");
  });
})();
