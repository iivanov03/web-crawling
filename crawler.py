#!/usr/bin/env python3
import argparse
import json
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = "wer-crawler/1.0"
DEFAULT_TIMEOUT = 10
DEFAULT_MAX_PAGES = 1


def is_valid_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def normalize_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return parsed._replace(fragment="").geturl()


def get_origin(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"


def is_same_origin(url: str, origin: str) -> bool:
    return urlparse(url).netloc == urlparse(origin).netloc


def build_robots_url(target_url: str) -> str:
    parsed = urlparse(target_url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    return urljoin(base, "/robots.txt")


def get_robots_policy(
    target_url: str, user_agent: str, verify_ssl: bool
) -> tuple[Optional[robotparser.RobotFileParser], str, bool]:
    robots_url = build_robots_url(target_url)
    headers = {"User-Agent": user_agent}

    try:
        response = requests.get(
            robots_url, headers=headers, timeout=DEFAULT_TIMEOUT, verify=verify_ssl
        )
    except requests.RequestException as exc:
        return None, f"Failed to fetch robots.txt: {exc}", False

    if response.status_code == 404:
        return None, "robots.txt not found; assuming allowed", True

    if response.status_code >= 400:
        return None, f"robots.txt returned {response.status_code}; refusing to crawl", False

    rp = robotparser.RobotFileParser()
    rp.parse(response.text.splitlines())
    return rp, "robots.txt loaded", True


def extract_page_data(url: str, user_agent: str, verify_ssl: bool) -> dict:
    headers = {"User-Agent": user_agent}
    response = requests.get(
        url, headers=headers, timeout=DEFAULT_TIMEOUT, verify=verify_ssl
    )
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    soup = BeautifulSoup(response.text, "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else ""

    meta_description = ""
    meta_tag = soup.find("meta", attrs={"name": "description"})
    if meta_tag and meta_tag.get("content"):
        meta_description = meta_tag["content"].strip()

    headings = []
    for tag in soup.find_all(["h1", "h2", "h3"]):
        text = " ".join(tag.get_text(strip=True).split())
        if text:
            headings.append({"tag": tag.name, "text": text})

    links = []
    for tag in soup.find_all("a", href=True):
        href = urljoin(url, tag.get("href"))
        text = " ".join(tag.get_text(strip=True).split())
        links.append({"text": text, "href": href})

    text = " ".join(soup.get_text(" ", strip=True).split())
    word_count = len(text.split()) if text else 0
    if len(text) > 2000:
        text = text[:2000] + "..."

    return {
        "url": url,
        "title": title,
        "meta_description": meta_description,
        "headings": headings,
        "links": links,
        "text_sample": text,
        "word_count": word_count,
        "status_code": response.status_code,
        "content_type": content_type,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def crawl_site(
    seed_url: str,
    user_agent: str,
    max_pages: int = DEFAULT_MAX_PAGES,
    verify_ssl: bool = True,
) -> dict:
    normalized_seed = normalize_url(seed_url)
    if not normalized_seed:
        raise ValueError("Seed URL must include http:// or https://")
    if max_pages < 1:
        raise ValueError("max_pages must be at least 1")

    origin = get_origin(normalized_seed)
    rp, robots_note, can_proceed = get_robots_policy(
        normalized_seed, user_agent, verify_ssl
    )

    result = {
        "seed_url": normalized_seed,
        "max_pages": max_pages,
        "robots_note": robots_note,
        "ssl_verify": verify_ssl,
        "status": "pending",
        "pages": [],
        "blocked_urls": [],
        "errors": [],
    }

    if not can_proceed:
        result["status"] = "robots_error"
        return result

    if rp and not rp.can_fetch(user_agent, normalized_seed):
        result["robots_note"] = "Seed URL blocked by robots.txt"
        result["blocked_urls"].append(normalized_seed)
        result["status"] = "ok"
        return result

    queue = deque([normalized_seed])
    visited = set()

    while queue and len(result["pages"]) < max_pages:
        current_url = queue.popleft()
        if current_url in visited:
            continue
        visited.add(current_url)

        if rp and not rp.can_fetch(user_agent, current_url):
            result["blocked_urls"].append(current_url)
            continue

        try:
            page = extract_page_data(current_url, user_agent, verify_ssl)
        except requests.RequestException as exc:
            result["errors"].append({"url": current_url, "error": str(exc)})
            continue

        result["pages"].append(page)

        for link in page["links"]:
            next_url = normalize_url(link["href"])
            if not next_url:
                continue
            if not is_same_origin(next_url, origin):
                continue
            if next_url not in visited:
                queue.append(next_url)

    result["status"] = "ok"
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Simple crawler with robots.txt checks and optional multi-page crawling"
    )
    parser.add_argument("url", help="Page URL to crawl (http/https)")
    parser.add_argument(
        "--output",
        default="data/output.json",
        help="Output JSON file path (default: data/output.json)",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=DEFAULT_MAX_PAGES,
        help="Maximum number of pages to crawl (default: 1)",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable SSL certificate verification (not recommended)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    verify_ssl = not args.insecure

    try:
        result = crawl_site(args.url, USER_AGENT, args.max_pages, verify_ssl)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    print(f"robots.txt check: {result['robots_note']}")

    if result["status"] != "ok":
        return 3

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=True)

    print(f"Saved data to {output_path}")
    print(f"Pages crawled: {len(result['pages'])}")
    print(f"Blocked URLs: {len(result['blocked_urls'])}")
    print(f"Errors: {len(result['errors'])}")
    if result["pages"]:
        print(f"Seed title: {result['pages'][0]['title']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
