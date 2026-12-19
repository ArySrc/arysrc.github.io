# AryCodes Demos

Live index for public projects in the [ArySrc](https://github.com/ArySrc) organization, served at [demo.arycodes.com](https://demo.arycodes.com/).

## How auto-updates work

`generate.py` scans public `ArySrc` repositories that have:
- Topic `arycodes-demo`
- GitHub Pages enabled

Optional category topics:
- `arycodes-tool` lists the project under **Tools**
- `arycodes-template` lists the project under **Templates**
- Everything else appears under **Apps**

It builds four static, SEO-ready files directly in this repository:
- `index.html` with pre-rendered project markup, canonical/OG/Twitter tags, and JSON-LD `ItemList` schema
- `sitemap.xml` with every live demo URL and last-modified date
- `robots.txt` pointing to the sitemap
- `projects.json` machine-readable feed

The GitHub Actions workflow `.github/workflows/update-index.yml` runs automatically every 6 hours, whenever `generate.py`/`style.css` changes, manually via **Run workflow**, or immediately on a `repository_dispatch` event named `project-updated`.

## Instant update on push (optional)

Add a secret `INDEX_DISPATCH_TOKEN` (fine-grained token with `Contents: write` or `repo` scope on `ArySrc/arysrc.github.io`) to any project repo, plus `.github/workflows/notify-index.yml`:

```yaml
name: Notify Demo Index
on:
  push:
    branches: [main]
jobs:
  notify:
    runs-on: ubuntu-latest
    steps:
      - run: |
          curl -fsSL -X POST \
            -H "Accept: application/vnd.github+json" \
            -H "Authorization: Bearer ${{ secrets.INDEX_DISPATCH_TOKEN }}" \
            https://api.github.com/repos/ArySrc/arysrc.github.io/dispatches \
            -d '{"event_type":"project-updated"}'
```

## Run locally

```bash
python generate.py
```
