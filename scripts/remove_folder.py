"""Delete a folder and all its keywords (used by the 'Remove folder' workflow).

python scripts/remove_folder.py "research"
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DOCS = ROOT / "docs"

# The teaching folder is shown on the website as two folders.
SPLIT_FOLDERS = {
    "teaching-education": ("teaching-no-qualification-needed", "teaching-qualification-required"),
}


def load(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    slug = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    if not slug:
        print("No folder given. Nothing changed.")
        return
    for parent, children in SPLIT_FOLDERS.items():
        if slug in children:
            slug = parent

    categories = load(CONFIG / "categories.json", {})
    keywords = load(CONFIG / "keywords.json", list())
    if slug not in categories:
        print(f"Folder '{slug}' not found. Nothing changed.")
        return

    name = categories.pop(slug).get("name", slug)
    remaining = list(k for k in keywords if k.get("category") != slug)
    save(CONFIG / "categories.json", categories)
    save(CONFIG / "keywords.json", remaining)

    website_folders = (slug,) + SPLIT_FOLDERS.get(slug, ())
    for folder in website_folders:
        shutil.rmtree(DOCS / "jobs" / folder, ignore_errors=True)

    index_file = DOCS / "data" / "index.json"
    index = load(index_file, None)
    if index:
        kept = list(c for c in index.get("categories", list()) if c.get("slug") not in website_folders)
        index.update({"categories": kept})
        save(index_file, index)

    print(f"Deleted folder '{name}' and {len(keywords) - len(remaining)} keyword(s).")


if __name__ == "__main__":
    main()
