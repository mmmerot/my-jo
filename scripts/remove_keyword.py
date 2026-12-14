"""Delete one keyword (used by the 'Remove keyword' workflow).

python scripts/remove_keyword.py "data analyst"

Only the keyword is deleted. Folders and saved listings are not changed.
"""
import json
import sys
from pathlib import Path

KEYWORDS_FILE = Path(__file__).resolve().parent.parent / "config" / "keywords.json"


def main():
    keyword = sys.argv[1].strip() if len(sys.argv) > 1 else ""
    if not keyword:
        print("No keyword given. Nothing changed.")
        return
    keywords = json.loads(KEYWORDS_FILE.read_text(encoding="utf-8"))
    remaining = list(k for k in keywords if (k.get("keyword") or "").lower() != keyword.lower())
    if len(remaining) == len(keywords):
        print(f"Keyword '{keyword}' not found. Nothing changed.")
        return
    KEYWORDS_FILE.write_text(json.dumps(remaining, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Deleted keyword '{keyword}'.")


if __name__ == "__main__":
    main()
