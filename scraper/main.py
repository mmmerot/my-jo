"""Daily run: search every keyword on every enabled source, filter, sort into
folders by category, and write the website data into docs/."""
import csv
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from categorize import load_categories, resolve_category, save_categories  # noqa: E402
from filters import passes  # noqa: E402
from sources import SOURCES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SEEN_FILE = DOCS / "data" / "seen.json"
SGT = timezone(timedelta(hours=8))
CSV_FIELDS = ["status_new", "title", "company", "source", "salary_text", "salary_min", "salary_max",
              "employment_type", "posted_date", "closing_date", "first_seen", "matched_keywords", "url"]


def load_json(path: Path, default):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def dedupe_key(job: dict) -> str:
    norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
    return norm(job["title"]) + "|" + norm(job["company"])


def collect(settings: dict, keywords: list, categories: dict) -> tuple[dict, list]:
    log, by_cat = [], {}
    for entry in keywords:
        kw = entry["keyword"]
        slug, created = resolve_category(kw, entry.get("category"), categories)
        if created:
            log.append(f"New folder created: {slug} (from keyword '{kw}')")
        bucket = by_cat.setdefault(slug, {})
        for name, cfg in settings["sources"].items():
            if not cfg.get("enabled") or name not in SOURCES:
                continue
            print(f"  [{slug}] {name}: '{kw}'")
            try:
                found = SOURCESkw, settings, cfg
            except Exception as e:
                msg = f"{name} failed for '{kw}': {type(e).__name__}: {str(e)[:150]}"
                print("    " + msg)
                log.append(msg)
                continue
            kept = 0
            for job in found:
                ok, _ = passes(job, settings)
                if not ok:
                    continue
                key = dedupe_key(job)
                if key in bucket:
                    existing = bucket[key]
                    if job["source"] not in existing["source"]:
                        existing["source"] += f", {job['source']}"
                        existing.setdefault("other_urls", []).append(job["url"])
                    if kw not in existing["matched_keywords"]:
                        existing["matched_keywords"].append(kw)
                    continue
                job["matched_keywords"] = [kw]
                bucket[key] = job
                kept += 1
            log.append(f"{name} '{kw}': {len(found)} found, {kept} kept")
            time.sleep(settings.get("request_delay_seconds", 2))
    return by_cat, log


def write_outputs(by_cat: dict, categories: dict, log: list) -> None:
    now = datetime.now(SGT)
    today = now.strftime("%Y-%m-%d")
    seen = load_json(SEEN_FILE, {})
    keep_days = load_json(ROOT / "config" / "settings.json", {}).get("keep_days", 45)
    cutoff = (now - timedelta(days=keep_days)).strftime("%Y-%m-%d")

    index = {"generated_at": now.strftime("%Y-%m-%d %H:%M SGT"), "categories": [], "log": log}
    for slug, jobs in sorted(by_cat.items()):
        rows = []
        for job in jobs.values():
            first = seen.setdefault(job["id"], today)
            if job.get("closing_date") and job["closing_date"] < today:
                continue
            job["first_seen"] = first
            job["is_new"] = first == today
            job["category"] = slug
            rows.append(job)
        rows.sort(key=lambda j: (j["is_new"], j.get("posted_date") or j["first_seen"]), reverse=True)

        folder = DOCS / "jobs" / slug
        write_json(folder / "jobs.json", rows)
        with open(folder / "jobs.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
            w.writeheader()
            for j in rows:
                w.writerow({**j, "status_new": "NEW" if j["is_new"] else "",
                            "matched_keywords": "; ".join(j["matched_keywords"])})
        index["categories"].append({"slug": slug, "name": categories.get(slug, {}).get("name", slug),
                                    "count": len(rows), "new": sum(j["is_new"] for j in rows)})

    seen = {k: v for k, v in seen.items() if v >= cutoff}
    write_json(SEEN_FILE, seen)
    write_json(DOCS / "data" / "index.json", index)


def main():
    settings = load_json(ROOT / "config" / "settings.json", {})
    keywords = load_json(ROOT / "config" / "keywords.json", [])
    categories = load_categories()
    print(f"Running {len(keywords)} keywords...")
    by_cat, log = collect(settings, keywords, categories)
    save_categories(categories)
    write_outputs(by_cat, categories, log)
    print("\n".join(log))
    print("Done.")


if __name__ == "__main__":
    main()
