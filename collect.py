#!/usr/bin/env python3
"""Collect metadata of AI novel-writing repositories via GitHub Search API.

Metadata only: name/url/stars/forks/language/license/timestamps/description/topics.
No repository contents are downloaded. Respects Search API rate limits
(10 req/min unauthenticated, 30 req/min with GITHUB_TOKEN in Actions).
"""
import csv
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUERIES = [
    "ai novel",
    "ai novel writing",
    "novel generator ai",
    "webnovel ai",
    "fiction writing ai",
    "story writing agent llm",
    "小说生成",
    "AI小说",
    "网文 AI 写作",
    "长篇小说 生成",
    "novel writing agent",
    "book writing ai agent",
]
SORTS = ["updated", "stars", "created"]  # by update time / stars / creation time
PER_PAGE = 20
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
# Search API: 30 req/min authenticated, 10 req/min unauthenticated.
SLEEP = 2.2 if TOKEN else 6.5

FIELDS = [
    "id", "full_name", "html_url", "description", "stars", "forks",
    "language", "license", "created_at", "updated_at", "pushed_at",
    "topics", "owner", "archived", "is_fork", "matched_queries",
    "matched_sorts", "is_new", "first_seen",
]


def search(query, sort):
    params = urllib.parse.urlencode(
        {"q": query, "sort": sort, "order": "desc", "per_page": PER_PAGE}
    )
    url = f"https://api.github.com/search/repositories?{params}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "novel-repo-radar",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                remaining = resp.headers.get("X-RateLimit-Remaining")
                reset = resp.headers.get("X-RateLimit-Reset")
                data = json.load(resp)
            if remaining is not None and int(remaining) <= 1 and reset:
                wait = max(0, int(reset) - int(time.time())) + 2
                if wait <= 120:
                    print(f"rate limit low, sleeping {wait}s")
                    time.sleep(wait)
            return data.get("items", []), data.get("total_count", 0)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt < 2:
                reset = e.headers.get("X-RateLimit-Reset") if e.headers else None
                wait = 65
                if reset:
                    wait = min(180, max(5, int(reset) - int(time.time()) + 2))
                print(f"HTTP {e.code} for {query!r}/{sort}, sleeping {wait}s")
                time.sleep(wait)
                continue
            raise
    return [], 0


def main():
    tz = timezone(timedelta(hours=8))
    today = datetime.now(tz).strftime("%Y-%m-%d")
    seen_path = ROOT / "data" / "seen.json"
    seen = {}
    if seen_path.exists():
        seen = json.loads(seen_path.read_text(encoding="utf-8"))

    repos = {}
    errors = {}
    requests_made = 0
    for query in QUERIES:
        for sort in SORTS:
            try:
                items, _total = search(query, sort)
                requests_made += 1
            except Exception as e:  # keep collecting other queries
                errors[f"{query}|{sort}"] = f"{type(e).__name__}: {e}"
                requests_made += 1
                time.sleep(SLEEP)
                continue
            for it in items:
                rid = str(it["id"])
                if rid not in repos:
                    lic = it.get("license") or {}
                    repos[rid] = {
                        "id": it["id"],
                        "full_name": it.get("full_name", ""),
                        "html_url": it.get("html_url", ""),
                        "description": (it.get("description") or "").replace("\n", " "),
                        "stars": it.get("stargazers_count", 0),
                        "forks": it.get("forks_count", 0),
                        "language": it.get("language") or "",
                        "license": lic.get("spdx_id") or "",
                        "created_at": it.get("created_at", ""),
                        "updated_at": it.get("updated_at", ""),
                        "pushed_at": it.get("pushed_at", ""),
                        "topics": ";".join(it.get("topics") or []),
                        "owner": (it.get("owner") or {}).get("login", ""),
                        "archived": bool(it.get("archived")),
                        "is_fork": bool(it.get("fork")),
                        "_queries": set(),
                        "_sorts": set(),
                    }
                repos[rid]["_queries"].add(query)
                repos[rid]["_sorts"].add(sort)
            print(f"{query!r} sort={sort}: {len(items)} items, dedup total {len(repos)}")
            time.sleep(SLEEP)

    rows = []
    new_count = 0
    for rid, r in repos.items():
        is_new = rid not in seen
        if is_new:
            seen[rid] = today
            new_count += 1
        r["matched_queries"] = ";".join(sorted(r.pop("_queries")))
        r["matched_sorts"] = ";".join(sorted(r.pop("_sorts")))
        r["is_new"] = is_new
        r["first_seen"] = seen[rid]
        rows.append(r)
    rows.sort(key=lambda x: (-x["stars"], x["full_name"].lower()))

    out_dir = ROOT / "data" / today
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "repos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with open(out_dir / "repos.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    # latest copy for easy browsing
    with open(ROOT / "data" / "latest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    seen_path.write_text(
        json.dumps(seen, ensure_ascii=False, indent=0, sort_keys=True),
        encoding="utf-8",
    )
    summary = {
        "date": today,
        "total_dedup": len(rows),
        "new_repos": new_count,
        "known_total": len(seen),
        "queries": QUERIES,
        "sorts": SORTS,
        "per_page": PER_PAGE,
        "requests": requests_made,
        "authenticated": bool(TOKEN),
        "errors": errors,
        "top10_by_stars": [
            {"full_name": r["full_name"], "stars": r["stars"]} for r in rows[:10]
        ],
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
