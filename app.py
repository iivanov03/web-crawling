#!/usr/bin/env python3
import json
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, render_template, request

from crawler import DEFAULT_MAX_PAGES, USER_AGENT, crawl_site

app = Flask(__name__)

DEFAULT_URL = "https://example.com"
MAX_ALLOWED_PAGES = 10


def save_result(result: dict) -> Path:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    output_path = Path("data") / f"ui_crawl_{timestamp}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(result, file, indent=2, ensure_ascii=True)

    return output_path


@app.get("/")
def index() -> str:
    form_values = {
        "url": DEFAULT_URL,
        "max_pages": min(3, MAX_ALLOWED_PAGES),
        "insecure": False,
    }
    return render_template(
        "index.html",
        result=None,
        error=None,
        form_values=form_values,
        max_allowed_pages=MAX_ALLOWED_PAGES,
    )


@app.post("/crawl")
def run_crawl() -> str:
    url = request.form.get("url", "").strip()
    max_pages_raw = request.form.get("max_pages", str(DEFAULT_MAX_PAGES)).strip()
    insecure = request.form.get("insecure") == "1"

    form_values = {
        "url": url or DEFAULT_URL,
        "max_pages": max_pages_raw or DEFAULT_MAX_PAGES,
        "insecure": insecure,
    }

    if not url:
        return render_template(
            "index.html",
            result=None,
            error="Please enter a URL to crawl.",
            form_values=form_values,
            max_allowed_pages=MAX_ALLOWED_PAGES,
        )

    try:
        max_pages = int(max_pages_raw)
    except ValueError:
        return render_template(
            "index.html",
            result=None,
            error="Max pages must be a number.",
            form_values=form_values,
            max_allowed_pages=MAX_ALLOWED_PAGES,
        )

    if max_pages < 1 or max_pages > MAX_ALLOWED_PAGES:
        return render_template(
            "index.html",
            result=None,
            error=f"Max pages must be between 1 and {MAX_ALLOWED_PAGES}.",
            form_values=form_values,
            max_allowed_pages=MAX_ALLOWED_PAGES,
        )

    try:
        result = crawl_site(url, USER_AGENT, max_pages, verify_ssl=not insecure)
    except ValueError as exc:
        return render_template(
            "index.html",
            result=None,
            error=str(exc),
            form_values=form_values,
            max_allowed_pages=MAX_ALLOWED_PAGES,
        )

    if result["status"] != "ok":
        return render_template(
            "index.html",
            result=None,
            error=result["robots_note"],
            form_values=form_values,
            max_allowed_pages=MAX_ALLOWED_PAGES,
        )

    output_path = save_result(result)
    result["output_path"] = str(output_path)

    return render_template(
        "index.html",
        result=result,
        error=None,
        form_values=form_values,
        max_allowed_pages=MAX_ALLOWED_PAGES,
    )


if __name__ == "__main__":
    app.run(debug=True)
