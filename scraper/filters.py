"""Filtering: Singapore only, minimum basic salary, postgraduate exclusion, keywords."""
import re

NON_SG_PLACES = ["malaysia", "kuala lumpur", "johor", "indonesia", "jakarta", "philippines",
                 "manila", "thailand", "bangkok", "vietnam", "hong kong", "australia", "india"]

POSTGRAD = re.compile(
    r"\b(ph\.?\s?d|doctorate|doctoral|master'?s|masters|master\s+(?:degree|of)|"
    r"postgraduate|post-graduate|m\.?sc|m\.?a\.|mba)\b", re.I)
SOFTENERS = re.compile(r"\b(prefer|preferred|preferably|advantage|advantageous|a plus|bonus|"
                       r"desirable|good to have|nice to have|or equivalent experience|optional)\b", re.I)


def is_singapore(job: dict) -> bool:
    loc = (job.get("location") or "").lower()
    return not any(p in loc for p in NON_SG_PLACES)


def parse_salary_text(text: str) -> tuple[float | None, float | None]:
    """Parse '$5,000 – $7,000 per month', '$5k-$6k', '$72,000 per year' into monthly min/max."""
    if not text:
        return None, None
    t = text.lower().replace(",", "")
    nums = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(k)?", t):
        val = float(m.group(1)) * (1000 if m.group(2) else 1)
        if val >= 100:
            nums.append(val)
    if not nums:
        return None, None
    if "hour" in t or "per hr" in t:
        return None, None
    if "year" in t or "annum" in t or "annual" in t or min(nums) > 30000:
        nums = [n / 12 for n in nums]
    return min(nums), max(nums)


def meets_salary(job: dict, settings: dict) -> bool:
    lo, hi = job.get("salary_min"), job.get("salary_max")
    if lo is None and hi is None:
        return settings.get("include_unknown_salary", True)
    target = settings.get("min_basic_salary", 0)
    mode = settings.get("salary_match", "max")
    value = (lo if lo is not None else hi) if mode == "min" else (hi if hi is not None else lo)
    return value >= target


def requires_postgrad(text: str) -> bool:
    """True if a sentence mentions PhD/Master's WITHOUT softening words like 'preferred'."""
    if not text:
        return False
    for sentence in re.split(r"(?<=[.;\n•])\s+|\n", text):
        if POSTGRAD.search(sentence) and not SOFTENERS.search(sentence):
            return True
    return False


def keyword_ok(job: dict, settings: dict) -> bool:
    blob = " ".join([job.get("title", ""), job.get("company", ""), job.get("description", ""),
                     job.get("employment_type", "")]).lower()
    if any(k.lower() in blob for k in settings.get("exclude_keywords", [])):
        return False
    req = settings.get("require_keywords", [])
    return all(k.lower() in blob for k in req) if req else True


def passes(job: dict, settings: dict) -> tuple[bool, str]:
    if not is_singapore(job):
        return False, "not Singapore"
    if not meets_salary(job, settings):
        return False, "salary below minimum"
    if settings.get("exclude_postgrad_required") and requires_postgrad(
            job.get("title", "") + ". " + job.get("description", "")):
        return False, "requires PhD/Master's"
    if not keyword_ok(job, settings):
        return False, "keyword filter"
    return True, ""
