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
from filters import passes, SOFTENERS  # noqa: E402
from sources import SOURCES  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SEEN_FILE = DOCS / "data" / "seen.json"
SGT = timezone(timedelta(hours=8))
CSV_FIELDS = ["status_new", "title", "company", "source", "salary_text", "salary_min", "salary_max",
              "employment_type", "posted_date", "closing_date", "first_seen", "matched_keywords", "url"]

# Teaching jobs are split into two folders based on whether they need a teaching qualification.
TEACHING_FOLDER = "teaching-education"
NO_QUAL_FOLDER = "teaching-no-qualification-needed"
QUAL_FOLDER = "teaching-qualification-required"
EXTRA_FOLDER_NAMES = {
    NO_QUAL_FOLDER: "Teaching - No Qualification Needed",
    QUAL_FOLDER: "Teaching - Qualification Required",
}
TEACHING_QUAL = re.compile(
    r"\b(pgde|pgce|ipgce|nie|post-?graduate (diploma|certificate) in education|diploma in education|"
    r"dip\.? ?ed|bachelor of education|b\.? ?ed|qts|qualified teacher status|"
    r"(international|recogni[sz]ed|recognised|accredited|valid|formal|relevant) teaching (qualification|certificate|certification|licen[cs]e|credential)s?|"
    r"teaching (qualification|certificate|certification|licen[cs]e|credential|diploma)s?|"
    r"(moe|ecda)(?:-| )(registered|certified|trained|qualified)|"
    r"(registered|qualified|trained|certified|licensed) teacher|"
    r"ib (certificate|certified|trained)|celta|delta|tesol|tefl|aclp|acta|"
    r"wsq (trainer|adult educator)|certified (trainer|adult educator))\b", re.I)
TUTOR_TITLE = re.compile(r"\b(tutor|tutors|tuition)\b", re.I)


def load_json(path, default):
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def dedupe_key(job):
    return norm(job.get("title")) + "|" + norm(job.get("company"))


def hidden_folders(categories):
    """Teaching folders the user has deleted from the website."""
    return set(categories.get(TEACHING_FOLDER, {}).get("hidden_folders", list()))


def needs_teaching_qualification(job):
    """True if a sentence mentions a teaching qualification WITHOUT words like 'preferred'."""
    if TUTOR_TITLE.search(job.get("title") or ""):
        return False  # tutors always go to "No Qualification Needed"
    text = (job.get("title") or "") + ". " + (job.get("description") or "")
    for sentence in re.split(r"(?<=[.;\n])\s+|\n", text):
        if TEACHING_QUAL.search(sentence) and not SOFTENERS.search(sentence):
            return True
    return False


def folders_for(slug, hidden):
    """Website folders that a keyword category appears as."""
    if slug == TEACHING_FOLDER:
        return tuple(f for f in (NO_QUAL_FOLDER, QUAL_FOLDER) if f not in hidden)
    return (slug,)


def target_folder(slug, job):
    if slug != TEACHING_FOLDER:
        return slug
    if needs_teaching_qualification(job):
        return QUAL_FOLDER
    return NO_QUAL_FOLDER


def collect(settings, keywords, categories):
    log = []
    by_cat = {}
    hidden = hidden_folders(categories)
    for entry in keywords:
        kw = entry.get("keyword")
        slug, created = resolve_category(kw, entry.get("category"), categories)
        if created:
            log.append(f"New folder created: {slug} (from keyword '{kw}')")
        for folder in folders_for(slug, hidden):
            by_cat.setdefault(folder, {})  # show the folder even when it has no listings
        for name, cfg in settings.get("sources", {}).items():
            if not cfg.get("enabled") or name not in SOURCES:
                continue
            print(f"  {slug} / {name}: '{kw}'")
            source_function = SOURCES.get(name)
            try:
                found = source_function(kw, settings, cfg)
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
                folder = target_folder(slug, job)
                if folder in hidden:
                    continue  # this teaching folder was deleted
                bucket = by_cat.setdefault(folder, {})
                key = dedupe_key(job)
                if key in bucket:
                    existing = bucket.get(key)
                    if job.get("source") not in existing.get("source"):
                        existing.update({"source": existing.get("source") + ", " + job.get("source")})
                        existing.setdefault("other_urls", list()).append(job.get("url"))
                    if kw not in existing.get("matched_keywords"):
                        existing.get("matched_keywords").append(kw)
                    continue
                job.update({"matched_keywords": list((kw,))})
                bucket.update({key: job})
                kept += 1
            log.append(f"{name} '{kw}': {len(found)} found, {kept} kept")
            time.sleep(settings.get("request_delay_seconds", 2))
    return by_cat, log


def folder_name(slug, categories):
    if slug in EXTRA_FOLDER_NAMES:
        return EXTRA_FOLDER_NAMES.get(slug)
    return categories.get(slug, {}).get("name", slug)


def write_outputs(by_cat, categories, log):
    now = datetime.now(SGT)
    today = now.strftime("%Y-%m-%d")
    seen = load_json(SEEN_FILE, {})
    keep_days = load_json(ROOT / "config" / "settings.json", {}).get("keep_days", 45)
    cutoff = (now - timedelta(days=keep_days)).strftime("%Y-%m-%d")

    index = {"generated_at": now.strftime("%Y-%m-%d %H:%M SGT"), "categories": list(), "log": log}
    for slug, jobs in sorted(by_cat.items()):
        rows = list()
        for job in jobs.values():
            first = seen.setdefault(job.get("id"), today)
            closing = job.get("closing_date") or ""
            if closing and closing < today:
                continue
            job.update({"first_seen": first, "is_new": first == today, "category": slug})
            rows.append(job)
        rows.sort(key=lambda j: (j.get("is_new"), j.get("posted_date") or j.get("first_seen")), reverse=True)

        folder = DOCS / "jobs" / slug
        write_json(folder / "jobs.json", rows)
        with open(folder / "jobs.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
            w.writeheader()
            for j in rows:
                row = dict(j)
                row.update({"status_new": "NEW" if j.get("is_new") else "",
                            "matched_keywords": "; ".join(j.get("matched_keywords", list()))})
                w.writerow(row)
        index.get("categories").append({
            "slug": slug,
            "name": folder_name(slug, categories),
            "count": len(rows),
            "new": sum(1 for j in rows if j.get("is_new")),
        })

    # Put "No Qualification Needed" first so it opens by default.
    index.get("categories").sort(key=lambda c: c.get("slug") != NO_QUAL_FOLDER)

    seen = {k: v for k, v in seen.items() if v >= cutoff}
    write_json(SEEN_FILE, seen)
    write_json(DOCS / "data" / "index.json", index)


def main():
    settings = load_json(ROOT / "config" / "settings.json", {})
    keywords = load_json(ROOT / "config" / "keywords.json", list())
    categories = load_categories()
    print(f"Running {len(keywords)} keywords...")
    by_cat, log = collect(settings, keywords, categories)
    save_categories(categories)
    write_outputs(by_cat, categories, log)
    print("\n".join(log))
    print("Done.")


if __name__ == "__main__":
    main()
