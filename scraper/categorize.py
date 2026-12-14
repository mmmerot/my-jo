"""Folder / category handling.

Rules:
1. If a keyword entry has a "category", use it. If that category is new,
   it is created automatically (new folder).
2. If no category is given, match the keyword against each category's "terms".
   The longest matching term wins.
3. If nothing matches, a new category is created from the keyword itself.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATEGORIES_FILE = ROOT / "config" / "categories.json"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "uncategorised"


def load_categories() -> dict:
    with open(CATEGORIES_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_categories(categories: dict) -> None:
    with open(CATEGORIES_FILE, "w", encoding="utf-8") as f:
        json.dump(categories, f, indent=2, ensure_ascii=False)
        f.write("\n")


def resolve_category(keyword: str, category: str | None, categories: dict) -> tuple[str, bool]:
    """Return (category_slug, created_new). Mutates `categories` if a new one is created."""
    if category:
        slug = slugify(category)
        if slug not in categories:
            categories[slug] = {"name": category.replace("-", " ").title(), "terms": [keyword.lower()]}
            return slug, True
        return slug, False

    kw = keyword.lower()
    best_slug, best_len = None, 0
    for slug, info in categories.items():
        for term in info.get("terms", []):
            if re.search(r"\b" + re.escape(term.lower()), kw) and len(term) > best_len:
                best_slug, best_len = slug, len(term)
    if best_slug:
        return best_slug, False

    slug = slugify(keyword)
    categories[slug] = {"name": keyword.title(), "terms": [kw]}
    return slug, True
