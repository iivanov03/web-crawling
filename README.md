# Simple Web Crawler

This project is a minimal web crawler that fetches a seed page and optionally a few same domain links, extracts useful data, and stores the result locally as JSON. It respects `robots.txt` rules and refuses to crawl pages that disallow the crawler.

## Technologies

- Python 3.9+
- `requests`
- `beautifulsoup4`
- `Flask`

## Functionality

- Crawl a seed URL with an optional page limit
- Check `robots.txt` before crawling
- Extract title, meta description, headings, links, word count, and a text sample
- Save data locally to JSON
- UI form to run crawls and preview results

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run (CLI)

```bash
python3 crawler.py https://example.com
```

## Run (UI)

```bash
python3 app.py
```

Open `http://127.0.0.1:5000` in your browser.
