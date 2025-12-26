// Articles module (extracted from app.js)
// Relies on globals defined in app.js (apiFetch, safeGet/safeSet, articlesState, etc).

function formatArticleDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function safeHttpUrl(value) {
  if (!value || typeof value !== "string") return "";
  try {
    const url = new URL(value, window.location.href);
    if (url.protocol === "http:" || url.protocol === "https:") return url.toString();
  } catch (e) {
    // ignore
  }
  return "";
}

function buildArticleCard(item) {
  const card = document.createElement("article");
  card.className = "article-card enter";

  const safeImage = safeHttpUrl(item.image);
  if (safeImage) {
    const thumb = document.createElement("div");
    thumb.className = "article-thumb";
    const img = document.createElement("img");
    img.src = safeImage;
    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    thumb.appendChild(img);
    card.appendChild(thumb);
  }

  const safeLink = safeHttpUrl(item.link);
  const titleLink = safeLink ? document.createElement("a") : document.createElement("span");
  titleLink.className = "article-title";
  if (safeLink) {
    titleLink.href = safeLink;
    titleLink.target = "_blank";
    titleLink.rel = "noopener noreferrer";
  } else {
    titleLink.classList.add("disabled");
  }
  titleLink.textContent = item.title || "Untitled article";

  const summary = document.createElement("p");
  summary.className = "article-summary";
  summary.textContent = item.summary || "No summary available yet.";

  const footer = document.createElement("div");
  footer.className = "article-footer";
  const bits = [];
  if (item.source) bits.push(item.source);
  if (item.author) bits.push(item.author);
  const dateText = formatArticleDate(item.published_at);
  if (dateText) bits.push(dateText);
  footer.textContent = bits.join(" • ") || "Source not available";

  card.appendChild(titleLink);
  card.appendChild(summary);
  card.appendChild(footer);
  setTimeout(() => card.classList.remove("enter"), 280);
  return card;
}

function buildArticleSkeletonCard() {
  const card = document.createElement("article");
  card.className = "article-card article-card--skeleton";

  const thumb = document.createElement("div");
  thumb.className = "article-thumb skel";
  card.appendChild(thumb);

  const t1 = document.createElement("div");
  t1.className = "skel-line skel-line--title";
  card.appendChild(t1);

  const s1 = document.createElement("div");
  s1.className = "skel-line";
  card.appendChild(s1);

  const s2 = document.createElement("div");
  s2.className = "skel-line";
  card.appendChild(s2);

  const s3 = document.createElement("div");
  s3.className = "skel-line skel-line--short";
  card.appendChild(s3);

  const footer = document.createElement("div");
  footer.className = "article-footer";
  const f1 = document.createElement("div");
  f1.className = "skel-line skel-line--meta";
  footer.appendChild(f1);
  card.appendChild(footer);

  return card;
}

function showArticlesLoadingState(topic = "") {
  if (!articlesEl) return;
  const topicLabel = topic ? String(topic).replace(/-/g, " ") : "all topics";
  clearEl(articlesEl);

  const wrap = document.createElement("div");
  wrap.className = "articles-loading";
  wrap.setAttribute("aria-live", "polite");
  wrap.setAttribute("aria-busy", "true");

  const label = document.createElement("div");
  label.className = "articles-loading-label";
  label.textContent = `Fetching ${topicLabel}…`;
  wrap.appendChild(label);

  const grid = document.createElement("div");
  grid.className = "article-grid";
  for (let i = 0; i < 6; i++) grid.appendChild(buildArticleSkeletonCard());
  wrap.appendChild(grid);

  articlesEl.appendChild(wrap);
  ensureArticleSentinel();
}

function ensureArticleSentinel() {
  if (!articlesEl) return null;
  if (!articleSentinel) {
    articleSentinel = document.createElement("div");
    articleSentinel.id = "articlesSentinel";
    articleSentinel.className = "article-sentinel";
  }
  if (!articlesEl.contains(articleSentinel)) {
    articlesEl.appendChild(articleSentinel);
  }
  return articleSentinel;
}

function setArticleLoading(isLoading, message = "Loading more…") {
  const sentinel = ensureArticleSentinel();
  if (!sentinel) return;
  sentinel.dataset.message = isLoading ? message : "";
  sentinel.setAttribute("aria-busy", isLoading ? "true" : "false");
  sentinel.classList.toggle("loading", !!isLoading);
}

function updateArticles(items, { append = false, cache = true } = {}) {
  if (!articlesEl) return;
  if (!append) {
    clearEl(articlesEl);
  }
  if (!items || !items.length) {
    if (!append) {
      const empty = document.createElement("div");
      empty.className = "text-dim articles-empty";
      empty.textContent = "No articles yet.";
      articlesEl.appendChild(empty);
    }
    if (cache) cacheArticles(append ? articlesState.items : []);
    ensureArticleSentinel();
    return;
  }
  let grid = articlesEl.querySelector(".article-grid");
  if (!grid || !append) {
    grid = document.createElement("div");
    grid.className = "article-grid";
    if (!append) {
      clearEl(articlesEl);
    }
    articlesEl.appendChild(grid);
  }
  if (!append) {
    clearEl(grid);
  }
  items.forEach((item) => grid.appendChild(buildArticleCard(item)));
  ensureArticleSentinel();
  if (cache) cacheArticles(append ? articlesState.items : items);
}

function replaceArticles(items = []) {
  articlesState.items = items || [];
  articlesState.offset = articlesState.items.length;
  articlesState.hasMore = true;
  articlesState.topic = topicSelect?.value || articlesState.topic || "";
  updateArticles(articlesState.items, { append: false, cache: true });
}

function appendArticles(items = []) {
  if (!items || !items.length) return;
  const existing = new Set(articlesState.items.map((a) => a.link || a.title));
  const fresh = items.filter((item) => {
    if (!item) return false;
    const key = item.link || item.title;
    if (key && existing.has(key)) return false;
    if (key) existing.add(key);
    return true;
  });
  if (!fresh.length) return;
  articlesState.items = [...articlesState.items, ...fresh];
  articlesState.offset = articlesState.items.length;
  updateArticles(fresh, { append: true, cache: false });
  cacheArticles(articlesState.items);
}

async function fetchArticles(topic = "", { reset = false } = {}) {
  if (articlesState.loading) return;
  const selectedTopic = topic || topicSelect?.value || "";

  if (reset) {
    articlesState.offset = 0;
    articlesState.hasMore = true;
    articlesState.items = [];
    articlesState.topic = selectedTopic;
    showArticlesLoadingState(selectedTopic);
  } else if (!articlesState.hasMore) {
    return;
  }

  const params = new URLSearchParams({
    limit: String(ARTICLES_PAGE_SIZE),
    offset: String(articlesState.offset),
  });
  if (selectedTopic) params.set("topic", selectedTopic);

  articlesState.loading = true;
  if (topicSelect) topicSelect.disabled = true;
  if (refreshArticlesBtn) refreshArticlesBtn.disabled = true;
  setArticleLoading(true, reset ? `Fetching ${(selectedTopic || "all topics").replace(/-/g, " ")}…` : "Loading more…");
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 4500);

  try {
    const res = await apiFetch(`/content?${params.toString()}`, { signal: controller.signal });
    if (!res.ok) throw new Error("content failed");
    const data = await res.json();
    const items = data.items || [];
    if (reset) {
      replaceArticles(items);
    } else {
      appendArticles(items);
    }
    articlesState.offset = articlesState.items.length;
    if (items.length < ARTICLES_PAGE_SIZE) {
      articlesState.hasMore = false;
    }
  } catch (e) {
    console.error(e);
    const sentinel = ensureArticleSentinel();
    if (sentinel) {
      sentinel.textContent = "Timed out. Tap Refresh to try again.";
      sentinel.classList.remove("loading");
    }
    if (!articlesState.items.length) {
      const cached = safeGet(CACHE_KEYS.articles, []);
      if (cached.length) {
        replaceArticles(cached);
        const notice = document.createElement("div");
        notice.className = "text-dim";
        notice.textContent = "Showing saved articles while offline.";
        articlesEl.appendChild(notice);
      } else {
        articlesEl.textContent = "Unable to load articles right now.";
      }
    }
    articlesState.hasMore = false;
  } finally {
    clearTimeout(timeout);
    articlesState.loading = false;
    if (topicSelect) topicSelect.disabled = false;
    if (refreshArticlesBtn) refreshArticlesBtn.disabled = false;
    setArticleLoading(false);
  }
}

function setupArticleInfiniteScroll() {
  if (!articlesEl || articleObserver) return;
  ensureArticleSentinel();
  articleObserver = new IntersectionObserver(
    (entries) => {
      const visible = entries.some((e) => e.isIntersecting);
      if (visible && articlesState.hasMore && !articlesState.loading) {
        fetchArticles(articlesState.topic || topicSelect?.value || "", { reset: false });
      }
    },
    { rootMargin: "200px 0px", threshold: 0.01 }
  );
  articleObserver.observe(articleSentinel);
}


