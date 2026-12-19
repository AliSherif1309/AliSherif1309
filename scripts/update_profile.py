"""Refresh marked profile sections using live public GitHub metadata."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen

OWNER = "AliSherif1309"
README = Path(__file__).resolve().parents[1] / "README.md"

METRICS_START = "<!-- SAHL-METRICS:START -->"
METRICS_END = "<!-- SAHL-METRICS:END -->"
RECENT_START = "<!-- RECENT-PROJECTS:START -->"
RECENT_END = "<!-- RECENT-PROJECTS:END -->"


def fetch_repositories():
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "aly-profile-refresh",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    repositories = []
    for page in range(1, 101):
        request = Request(
            f"https://api.github.com/users/{OWNER}/repos?type=owner&sort=pushed&per_page=100&page={page}",
            headers=headers,
        )
        with urlopen(request, timeout=30) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError("Unexpected repository response")
        repositories.extend(batch)
        if len(batch) < 100:
            return repositories
    raise ValueError("Pagination exceeded expected limit")


def escape(value):
    value = " ".join(str(value).split())
    return value.replace("|", "\\|")


def truncate(value, limit=115):
    clean = escape(value)
    if len(clean) <= limit:
        return clean
    return clean[:limit].rsplit(" ", 1)[0].rstrip(".,;—-") + "…"


def get_eligible(repositories):
    eligible = [
        r for r in repositories
        if not any(r.get(key) for key in ("private", "fork", "archived", "disabled"))
        and r["name"].lower() != OWNER.lower()
        and r.get("pushed_at")
    ]
    eligible.sort(key=lambda r: (r["pushed_at"], r["name"]), reverse=True)
    return eligible


def render_metrics(eligible):
    sahl_repos = [
        r for r in eligible
        if "sahl-apps" in (r.get("topics") or []) or r["name"].startswith("Sahl")
    ]
    total_stars = sum(int(r.get("stargazers_count") or 0) for r in eligible)
    latest = eligible[0]
    latest_name = latest["name"]
    latest_date = latest["pushed_at"][:10]
    synced_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    lines = [
        "| Sahl Apps Suite | Public Projects | Total Stars | Latest Active Repo | Auto-Synced (UTC) |",
        "| :---: | :---: | :---: | :---: | :---: |",
        f"| **{len(sahl_repos)} apps** | **{len(eligible)} repos** | **{total_stars}** | [**{escape(latest_name)}**](https://github.com/{OWNER}/{latest_name}) (`{latest_date}`) | `{synced_utc}` |",
    ]
    return "\n".join(lines)


def render_recent(eligible):
    lines = [
        "| Project | Language | Latest Push (UTC) |",
        "| :--- | :---: | :---: |",
    ]
    for repo in eligible[:6]:
        name = repo["name"]
        lang = repo.get("language") or "—"
        description = repo.get("description")
        summary = f" — {truncate(description)}" if description else ""
        lines.append(
            f"| [**{escape(name)}**](https://github.com/{OWNER}/{name}){summary} | `{escape(lang)}` | `{repo['pushed_at'][:10]}` |"
        )
    return "\n".join(lines)


def replace_section(content, start_marker, end_marker, body):
    if content.count(start_marker) != 1 or content.count(end_marker) != 1:
        return content
    before, remainder = content.split(start_marker)
    _, after = remainder.split(end_marker)
    return before + start_marker + "\n" + body + "\n" + end_marker + after


def update_readme(path, repositories):
    eligible = get_eligible(repositories)
    if not eligible:
        raise ValueError("No eligible public projects; preserving existing profile")

    original = path.read_text(encoding="utf-8-sig")
    updated = replace_section(original, METRICS_START, METRICS_END, render_metrics(eligible))
    updated = replace_section(updated, RECENT_START, RECENT_END, render_recent(eligible))

    if updated == original:
        return False
    temporary = path.with_suffix(".md.tmp")
    temporary.write_text(updated, encoding="utf-8", newline="\n")
    temporary.replace(path)
    return True


if __name__ == "__main__":
    print(
        "Profile updated."
        if update_readme(README, fetch_repositories())
        else "Profile is already current."
    )
