"""Add a keyword (used by the 'Add keyword' GitHub workflow)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scraper"))
from categorize import load_categories, resolve_category, save_categories  # noqa: E402

keyword = sys.argv[1].strip()
category = (sys.argv[2].strip() if len(sys.argv) > 2 else "") or None
kw_file = ROOT / "config" / "keywords.json"
keywords = json.loads(kw_file.read_text(encoding="utf-8"))

if any(k["keyword"].lower() == keyword.lower() for k in keywords):
    print(f"'{keyword}' already exists. No change.")
    sys.exit(0)

categories = load_categories()
slug, created = resolve_category(keyword, category, categories)
keywords.append({"keyword": keyword, "category": slug})
kw_file.write_text(json.dumps(keywords, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
save_categories(categories)
print(f"Added '{keyword}' to folder '{slug}'" + (" (new folder created)" if created else ""))
