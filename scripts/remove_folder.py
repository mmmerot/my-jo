"""Delete a folder (used by the 'Remove folder' workflow).

python scripts/remove_folder.py "research"

- Normal folder: the folder, its listings and all its keywords are deleted.
- One teaching folder: only that folder is deleted. The teaching keywords are kept,
  because the other teaching folder still uses them.
- Last remaining teaching folder: the folder and all teaching keywords are deleted.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"
DOCS = ROOT / "docs"

TEACHING = "teaching-education"
TEACHING_SUBFOLDERS = ("teaching-no-qualification-needed", "teaching-qualification-required")


def load(path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def remove_from_website(folders):
    for folder in folders:
        shutil.rmtree(DOCS / "jobs" / folder, ignore_errors=True)
    index_file = DOCS / "data" / "index.json"
    index = load(index_file, None)
    if index:
        kept = list(c for c in index.get("categories", list()) if c.get("slug") not in folders)
        index.update({"categories": kept})
        save(index_file, index)


def main():
    slug = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    if not slug:
        print("No folder given. Nothing changed.")
        return

    categories = load(CONFIG / "categories.json", {})
    keywords = load(CONFIG / "keywords.json", list())

    if slug in TEACHING_SUBFOLDERS:
        info = categories.get(TEACHING)
        if info is None:
            print(f"Folder '{slug}' not found. Nothing changed.")
            return
        hidden = set(info.get("hidden_folders", list()))
        hidden.add(slug)
        if hidden.issuperset(TEACHING_SUBFOLDERS):
            categories.pop(TEACHING)
            remaining = list(k for k in keywords if k.get("category") != TEACHING)
            save(CONFIG / "keywords.json", remaining)
            print(f"Deleted the last teaching folder and {len(keywords) - len(remaining)} teaching keyword(s).")
        else:
            info.update({"hidden_folders": sorted(hidden)})
            print(f"Deleted folder '{slug}'. Teaching keywords kept for the other teaching folder.")
        save(CONFIG / "categories.json", categories)
        remove_from_website((slug,))
        return

    if slug not in categories:
        print(f"Folder '{slug}' not found. Nothing changed.")
        return
    name = categories.pop(slug).get("name", slug)
    remaining = list(k for k in keywords if k.get("category") != slug)
    save(CONFIG / "categories.json", categories)
    save(CONFIG / "keywords.json", remaining)
    folders = TEACHING_SUBFOLDERS if slug == TEACHING else (slug,)
    remove_from_website(folders)
    print(f"Deleted folder '{name}' and {len(keywords) - len(remaining)} keyword(s).")


if __name__ == "__main__":
    main()
