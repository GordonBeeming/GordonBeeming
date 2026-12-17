#!/usr/bin/env python3
"""Rewrite the README's featured-projects and latest-posts blocks from gordonbeeming.com.

Posts come from the site's RSS feed. Projects come from the blog repo's content/projects/*.json,
the same files the site's /projects page renders, filtered to featured ones.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

FEED_URL = "https://gordonbeeming.com/feed.xml"
PROJECTS_API = "https://api.github.com/repos/gordonbeeming/xylem/contents/content/projects?ref=main"
PROJECT_PAGE = "https://gordonbeeming.com/projects/{slug}"
POST_COUNT = 3
README = Path(__file__).resolve().parent.parent / "README.md"
USER_AGENT = "readme-sync"


def fetch(url: str, accept: str | None = None) -> bytes:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def latest_posts() -> list[str]:
    root = ET.fromstring(fetch(FEED_URL))
    lines: list[str] = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        lines.append(f"- [{escape_md(title)}]({link})")
        if len(lines) == POST_COUNT:
            break
    if not lines:
        raise RuntimeError(f"No posts found in {FEED_URL}")
    return lines


def first_sentence(text: str) -> str:
    # The site shows the full description; the README keeps only the opening sentence.
    match = re.match(r"(.+?[.!?])(\s|$)", text.strip(), re.DOTALL)
    return (match.group(1) if match else text).strip()


def featured_projects() -> list[str]:
    listing = json.loads(fetch(PROJECTS_API, "application/vnd.github+json"))
    if not isinstance(listing, list):
        raise RuntimeError(f"Unexpected response listing projects: {listing!r}")
    projects: list[dict] = []
    for entry in listing:
        name = entry.get("name", "")
        if entry.get("type") != "file" or not name.endswith(".json"):
            continue
        download_url = entry.get("download_url")
        if not download_url:
            raise RuntimeError(f"No download_url for {name}")
        data = json.loads(fetch(download_url))
        if data.get("featured") is True:
            data["slug"] = name.removesuffix(".json")
            projects.append(data)
    if not projects:
        raise RuntimeError("No featured projects found")
    projects.sort(key=lambda p: str(p.get("title", "")).lower())
    lines = []
    for project in projects:
        title = str(project.get("title") or project["slug"])
        url = PROJECT_PAGE.format(slug=project["slug"])
        summary = first_sentence(str(project.get("description") or ""))
        lines.append(f"- [{escape_md(title)}]({url})" + (f" — {summary}" if summary else ""))
    return lines


def escape_md(text: str) -> str:
    return text.replace("[", r"\[").replace("]", r"\]")


def replace_block(content: str, marker: str, lines: list[str]) -> str:
    pattern = re.compile(
        rf"(<!-- {marker}:START -->\n).*?(<!-- {marker}:END -->)", re.DOTALL
    )
    if not pattern.search(content):
        raise RuntimeError(f"Markers for {marker} not found in README")
    body = "\n".join(lines) + "\n"
    return pattern.sub(lambda m: m.group(1) + body + m.group(2), content, count=1)


def main() -> int:
    original = README.read_text(encoding="utf-8")
    updated = replace_block(original, "FEATURED-PROJECTS", featured_projects())
    updated = replace_block(updated, "BLOG-POSTS", latest_posts())
    if updated == original:
        print("README already up to date")
        return 0
    README.write_text(updated, encoding="utf-8")
    print("README updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
