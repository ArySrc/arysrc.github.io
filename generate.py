"""Generate static SEO index.html, sitemap.xml, robots.txt, and projects.json
for https://demo.arycodes.com/ from public GitHub repos in ArySrc tagged with 'arycodes-demo'.
Uses only the Python standard library so GitHub Actions needs zero installs.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ORG = os.environ.get("GITHUB_ORG", "ArySrc")
BASE_URL = "https://demo.arycodes.com"
MAIN_SITE = "https://www.arycodes.com/"
REQUIRED_TOPIC = "arycodes-demo"
EXCLUDED_REPOS = {"arysrc.github.io", "arycodes-automation"}
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
ROOT = Path(__file__).resolve().parent


def http_get(url: str, accept: str = "application/vnd.github+json", timeout: int = 20) -> tuple[int, str]:
    headers = {
        "User-Agent": "arycodes-demo-index-generator/1.0",
        "Accept": accept,
    }
    if GITHUB_TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, ""
    except urllib.error.URLError:
        return 0, ""


def url_exists(url: str, timeout: int = 10) -> bool:
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "arycodes-demo-index-generator/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400
    except urllib.error.HTTPError as err:
        if err.code == 405:
            status, _ = http_get(url, accept="*/*", timeout=timeout)
            return 200 <= status < 400
        return False
    except urllib.error.URLError:
        return False


def fetch_org_repos() -> list[dict]:
    repos: list[dict] = []
    page = 1
    while True:
        url = f"https://api.github.com/orgs/{ORG}/repos?per_page=100&type=public&sort=pushed&page={page}"
        status, body = http_get(url)
        if status != 200:
            raise RuntimeError(f"GitHub API returned HTTP {status} for {url}")
        batch = json.loads(body)
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos


def humanize_slug(slug: str) -> str:
    special = {
        "qr": "QR",
        "ui": "UI",
        "ux": "UX",
        "api": "API",
        "todo": "Todo",
    }
    words = [special.get(part.lower(), part.capitalize()) for part in slug.split("-") if part]
    return " ".join(words)


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    value = value.replace("\u2014", ", ")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def extract_html_meta(repo_name: str, branch: str) -> tuple[str, str]:
    raw_url = f"https://raw.githubusercontent.com/{ORG}/{repo_name}/{branch}/index.html"
    status, doc = http_get(raw_url, accept="text/html", timeout=15)
    if status != 200 or not doc:
        return "", ""

    title = ""
    description = ""

    m_title = re.search(r"<title[^>]*>(.*?)</title>", doc, re.S | re.I)
    if m_title:
        raw_title = clean_text(m_title.group(1))
        # Trim trailing brand suffixes such as "| AryCodes Projects"
        raw_title = re.sub(r"\s*\|\s*AryCodes.*$", "", raw_title, flags=re.I).strip()
        title = raw_title

    # Support either name=... content=... or content=... name=...
    for pattern in (
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']',
        r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']description["\']',
    ):
        m_desc = re.search(pattern, doc, re.S | re.I)
        if m_desc:
            description = clean_text(m_desc.group(1))
            break

    return title, description


def detect_category(topics: list[str]) -> str:
    topic_set = {t.lower() for t in topics}
    if "arycodes-tool" in topic_set:
        return "Tools"
    if "arycodes-template" in topic_set:
        return "Templates"
    return "Apps"


def resolve_display_title(repo_name: str, html_title: str) -> str:
    # Prefer consistent, SEO-friendly names derived from the repository slug
    # so template repos (e.g. portfolio-template) do not display sample persona names.
    return humanize_slug(repo_name)


def resolve_thumbnail(repo_name: str, branch: str) -> str:
    candidates = [
        (f"{BASE_URL}/{repo_name}/thumbnail.png", f"https://raw.githubusercontent.com/{ORG}/{repo_name}/{branch}/thumbnail.png"),
        (f"{BASE_URL}/{repo_name}/thumbnail-card.png", f"https://raw.githubusercontent.com/{ORG}/{repo_name}/{branch}/thumbnail-card.png"),
    ]
    for public_url, raw_url in candidates:
        if url_exists(raw_url):
            return public_url
    return ""


def collect_projects() -> list[dict]:
    raw_repos = fetch_org_repos()
    projects: list[dict] = []

    for repo in raw_repos:
        name = repo.get("name", "")
        if not name or name.lower() in EXCLUDED_REPOS:
            continue
        if any(repo.get(flag) for flag in ("private", "archived", "fork", "disabled")):
            continue
        if not repo.get("has_pages"):
            continue
        topics = repo.get("topics") or []
        if REQUIRED_TOPIC not in topics:
            continue

        branch = repo.get("default_branch") or "main"
        html_title, html_desc = extract_html_meta(name, branch)
        title = resolve_display_title(name, html_title)
        repo_desc = clean_text(repo.get("description") or "")
        description = repo_desc or html_desc or f"Interactive {title} web project built with HTML, CSS, and JavaScript."
        if len(description) > 155:
            description = description[:152].rsplit(" ", 1)[0].rstrip(",;:") + "..."

        category = detect_category(topics)
        live_url = f"{BASE_URL}/{name}/"
        source_url = repo.get("html_url") or f"https://github.com/{ORG}/{name}"
        thumbnail = resolve_thumbnail(name, branch)
        pushed_at = (repo.get("pushed_at") or repo.get("updated_at") or "")[:10]

        projects.append(
            {
                "slug": name,
                "title": title,
                "description": description,
                "category": category,
                "url": live_url,
                "sourceUrl": source_url,
                "thumbnail": thumbnail,
                "topics": sorted(set(topics) - {REQUIRED_TOPIC, "arycodes-project"}),
                "updatedAt": pushed_at,
            }
        )

    projects.sort(key=lambda item: item["title"].lower())
    return projects


def render_json_ld(projects: list[dict], og_image: str) -> str:
    list_items = []
    for index, proj in enumerate(projects, start=1):
        entry = {
            "@type": "ListItem",
            "position": index,
            "item": {
                "@type": "SoftwareApplication",
                "name": proj["title"],
                "description": proj["description"],
                "url": proj["url"],
                "applicationCategory": "WebApplication",
                "operatingSystem": "Any",
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                "author": {"@type": "Organization", "name": "AryCodes", "url": MAIN_SITE},
            },
        }
        if proj["thumbnail"]:
            entry["item"]["image"] = proj["thumbnail"]
        list_items.append(entry)

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "name": "AryCodes",
                "url": MAIN_SITE,
                "sameAs": [f"https://github.com/{ORG}"],
            },
            {
                "@type": "WebSite",
                "name": "AryCodes Demos",
                "url": f"{BASE_URL}/",
                "description": "Free web apps, developer tools, and starter templates built with HTML, CSS, and JavaScript.",
                "publisher": {"@type": "Organization", "name": "AryCodes", "url": MAIN_SITE},
            },
            {
                "@type": "CollectionPage",
                "name": "AryCodes Web Projects and Live Demos",
                "url": f"{BASE_URL}/",
                "description": f"Browse {len(projects)} live web applications, browser tools, and HTML/CSS/JS templates with source code.",
                "primaryImageOfPage": og_image or None,
                "mainEntity": {
                    "@type": "ItemList",
                    "numberOfItems": len(projects),
                    "itemListElement": list_items,
                },
            },
        ],
    }
    if not og_image:
        del schema["@graph"][2]["primaryImageOfPage"]

    raw = json.dumps(schema, indent=2, ensure_ascii=False)
    # Prevent closing script tags inside JSON-LD
    return raw.replace("</", "<\\/")


def render_project_cards(projects: list[dict]) -> str:
    blocks = []
    for idx, proj in enumerate(projects):
        title_esc = html.escape(proj["title"])
        desc_esc = html.escape(proj["description"])
        cat_esc = html.escape(proj["category"])
        url_esc = html.escape(proj["url"])
        src_esc = html.escape(proj["sourceUrl"])
        slug_esc = html.escape(proj["slug"])
        keywords_esc = html.escape(" ".join([proj["title"], proj["description"], proj["category"], proj["slug"], " ".join(proj["topics"])]).lower())

        if proj["thumbnail"]:
            img_esc = html.escape(proj["thumbnail"])
            if idx < 3:
                media = (
                    f'<img src="{img_esc}" alt="{title_esc} preview" width="1600" height="1200" '
                    f'decoding="async" fetchpriority="high">'
                )
            else:
                media = (
                    f'<img src="{img_esc}" alt="{title_esc} preview" width="1600" height="1200" '
                    f'loading="lazy" decoding="async">'
                )
        else:
            media = f'<div class="thumb-fallback" aria-hidden="true">{title_esc[:1]}</div>'

        singular_labels = {"Apps": "App", "Tools": "Tool", "Templates": "Template"}
        cat_label_esc = html.escape(singular_labels.get(proj["category"], proj["category"]))
        blocks.append(
            f"""        <article class="project-item" data-category="{cat_esc.lower()}" data-search="{keywords_esc}" data-slug="{slug_esc}">
          <a href="{url_esc}" class="project-thumb" aria-label="Open {title_esc} live demo">
            {media}
          </a>
          <div class="project-info">
            <h2 class="project-title">
              <a href="{url_esc}">{title_esc}</a>
            </h2>
            <p class="project-desc">{desc_esc}</p>
            <div class="project-meta">
              <span class="project-category">{cat_label_esc}</span>
              <span class="meta-dot" aria-hidden="true">·</span>
              <a href="{src_esc}" class="project-source" target="_blank" rel="noopener noreferrer">Source</a>
            </div>
          </div>
        </article>"""
        )
    return "\n".join(blocks)


def render_category_tabs(projects: list[dict]) -> str:
    present = {p["category"] for p in projects}
    ordered = ["All"] + [c for c in ("Apps", "Tools", "Templates") if c in present]
    tabs = []
    for cat in ordered:
        key = cat.lower()
        count = len(projects) if key == "all" else sum(1 for p in projects if p["category"].lower() == key)
        active = " is-active" if key == "all" else ""
        pressed = "true" if key == "all" else "false"
        tabs.append(
            f'<button type="button" class="filter-tab{active}" data-filter="{key}" aria-pressed="{pressed}">'
            f'{html.escape(cat)} <span class="tab-count">{count}</span></button>'
        )
    return "\n        ".join(tabs)


def render_index_html(projects: list[dict]) -> str:
    count = len(projects)
    meta_desc = (
        f"Explore {count} free live web projects, browser tools, and starter templates "
        "built with HTML, CSS, and JavaScript. Open any demo or view the source code."
    )
    og_image = next((p["thumbnail"] for p in projects if p["thumbnail"]), "")
    og_image_tag = (
        f'\n  <meta property="og:image" content="{html.escape(og_image)}">'
        f'\n  <meta name="twitter:image" content="{html.escape(og_image)}">'
        if og_image
        else ""
    )
    json_ld = render_json_ld(projects, og_image)
    cards_html = render_project_cards(projects)
    tabs_html = render_category_tabs(projects)
    updated_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AryCodes Demos | Web Projects, Tools &amp; Templates</title>
  <meta name="description" content="{html.escape(meta_desc)}">
  <meta name="robots" content="index, follow">
  <link rel="canonical" href="{BASE_URL}/">
  <link rel="icon" href="data:,">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="AryCodes Demos">
  <meta property="og:title" content="AryCodes Demos | Web Projects, Tools &amp; Templates">
  <meta property="og:description" content="{html.escape(meta_desc)}">
  <meta property="og:url" content="{BASE_URL}/">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="AryCodes Demos | Web Projects, Tools &amp; Templates">
  <meta name="twitter:description" content="{html.escape(meta_desc)}">{og_image_tag}
  <link rel="stylesheet" href="style.css">
  <script type="application/ld+json">
{json_ld}
  </script>
</head>
<body>
  <a class="skip-link" href="#projects">Skip to projects</a>

  <header class="site-header">
    <div class="container header-inner">
      <h1 class="hero-title">Web Projects &amp; Live Demos</h1>
      <p class="hero-subtitle">
        {count} standalone web apps, utilities, and templates built with HTML, CSS, and JavaScript.
        Run any project in your browser or read the source on
        <a href="https://github.com/{ORG}" target="_blank" rel="noopener noreferrer">GitHub</a>.
      </p>
    </div>
  </header>

  <main class="container main-content" id="projects">
    <div class="toolbar">
      <nav class="filter-tabs" aria-label="Filter projects by category">
        {tabs_html}
      </nav>

      <div class="search-wrap">
        <label class="sr-only" for="searchInput">Search projects</label>
        <input
          type="search"
          id="searchInput"
          class="search-input"
          placeholder="Search projects..."
          autocomplete="off"
        >
      </div>
    </div>

    <section aria-label="Live projects directory">
      <div class="project-grid" id="projectGrid">
{cards_html}
      </div>

      <p class="empty-state" id="emptyState" hidden>No matching projects found. Clear your search to view all {count} projects.</p>
    </section>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <a href="{MAIN_SITE}" class="footer-brand" rel="noopener noreferrer">AryCodes</a>
      <div class="footer-links">
        <a href="https://github.com/{ORG}" target="_blank" rel="noopener noreferrer">GitHub</a>
        <a href="sitemap.xml">Sitemap</a>
        <span class="updated-date">Updated {updated_date}</span>
      </div>
    </div>
  </footer>

  <script>
    (function () {{
      var tabs = Array.prototype.slice.call(document.querySelectorAll(".filter-tab"));
      var items = Array.prototype.slice.call(document.querySelectorAll(".project-item"));
      var searchInput = document.getElementById("searchInput");
      var emptyState = document.getElementById("emptyState");
      var activeFilter = "all";

      function applyFilters() {{
        var query = (searchInput.value || "").trim().toLowerCase();
        var visible = 0;

        items.forEach(function (item) {{
          var category = item.getAttribute("data-category") || "";
          var haystack = item.getAttribute("data-search") || "";
          var matchCategory = activeFilter === "all" || category === activeFilter;
          var matchQuery = !query || haystack.indexOf(query) !== -1;
          var show = matchCategory && matchQuery;
          item.hidden = !show;
          if (show) visible += 1;
        }});

        emptyState.hidden = visible > 0;
      }}

      tabs.forEach(function (tab) {{
        tab.addEventListener("click", function () {{
          activeFilter = tab.getAttribute("data-filter") || "all";
          tabs.forEach(function (t) {{
            var isCurrent = t === tab;
            t.classList.toggle("is-active", isCurrent);
            t.setAttribute("aria-pressed", String(isCurrent));
          }});
          applyFilters();
        }});
      }});

      searchInput.addEventListener("input", applyFilters);
    }})();
  </script>
</body>
</html>
"""


def render_sitemap_xml(projects: list[dict]) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [
        f"""  <url>
    <loc>{BASE_URL}/</loc>
    <lastmod>{today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
  </url>"""
    ]
    for proj in projects:
        lastmod = proj["updatedAt"] or today
        urls.append(
            f"""  <url>
    <loc>{html.escape(proj["url"])}</loc>
    <lastmod>{html.escape(lastmod)}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.8</priority>
  </url>"""
        )
    joined = "\n".join(urls)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{joined}
</urlset>
"""


def render_robots_txt() -> str:
    return f"User-agent: *\nAllow: /\n\nSitemap: {BASE_URL}/sitemap.xml\n"


def main() -> int:
    projects = collect_projects()
    if not projects:
        print("No eligible projects found; refusing to overwrite existing index.html.", file=sys.stderr)
        return 1

    (ROOT / "index.html").write_text(render_index_html(projects), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(render_sitemap_xml(projects), encoding="utf-8")
    (ROOT / "robots.txt").write_text(render_robots_txt(), encoding="utf-8")
    (ROOT / "projects.json").write_text(
        json.dumps(
            {
                "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "count": len(projects),
                "projects": projects,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Generated index.html, sitemap.xml, robots.txt, and projects.json for {len(projects)} projects.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
