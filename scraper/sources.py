"""Job sources. Each function returns a list of job dicts with the same fields.
Each source fails safely: if a site blocks the request, the error is logged and
the other sources still run."""
import html
import json
import re
import time

import requests
from bs4 import BeautifulSoup

from filters import parse_salary_text

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-SG,en;q=0.9",
}
TIMEOUT = 30


def _clean(text):
    if not text:
        return ""
    text = BeautifulSoup(html.unescape(str(text)), "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- MyCareersFuture
def mycareersfuture(keyword, settings, cfg):
    jobs = []
    for page in range(settings.get("max_pages_per_keyword", 3)):
        url = f"https://api.mycareersfuture.gov.sg/v2/search?limit=50&page={page}"
        body = {"search": keyword, "sortBy": ["new_posting_date"]}
        r = requests.post(url, json=body, headers=HEADERS, timeout=TIMEOUT)
        if r.status_code >= 400:
            r = requests.get("https://api.mycareersfuture.gov.sg/v2/jobs",
                             params={"search": keyword, "limit": 50, "page": page},
                             headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        results = r.json().get("results", [])
        for j in results:
            sal = j.get("salary") or {}
            sal_type = ((sal.get("type") or {}).get("salaryType") or "Monthly").lower()
            lo = sal.get("minimum")
            hi = sal.get("maximum")
            if lo is not None and "annual" in sal_type:
                lo = lo / 12
                hi = (hi or lo * 12) / 12
            meta = j.get("metadata") or {}
            addr = j.get("address") or {}
            types = j.get("employmentTypes") or []
            jobs.append({
                "id": "mcf-" + str(j.get("uuid")),
                "source": "MyCareersFuture",
                "title": j.get("title", ""),
                "company": (j.get("postedCompany") or {}).get("name", ""),
                "location": "Singapore " + " ".join(str(v) for v in addr.values() if isinstance(v, str)),
                "salary_min": lo,
                "salary_max": hi,
                "salary_text": f"${lo:,.0f} - ${hi:,.0f} / month" if lo and hi else "",
                "employment_type": ", ".join(t.get("employmentType", "") for t in types),
                "posted_date": (meta.get("newPostingDate") or "")[:10],
                "closing_date": (meta.get("expiryDate") or "")[:10],
                "url": meta.get("jobDetailsUrl") or "https://www.mycareersfuture.gov.sg/job/" + str(j.get("uuid")),
                "description": _clean(j.get("description")),
            })
        if len(results) < 50:
            break
        time.sleep(settings.get("request_delay_seconds", 2))
    return jobs


# ---------------------------------------------------------------- Jobstreet
def jobstreet(keyword, settings, cfg):
    jobs = []
    for page in range(1, settings.get("max_pages_per_keyword", 3) + 1):
        r = requests.get("https://sg.jobstreet.com/api/jobsearch/v5/search",
                         params={"siteKey": "SG-Main", "keywords": keyword, "where": "Singapore",
                                 "page": page, "pageSize": 30, "locale": "en-SG"},
                         headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json().get("data", [])
        for j in data:
            sal_text = j.get("salaryLabel") or (j.get("salary") or "")
            lo, hi = parse_salary_text(sal_text)
            locs = j.get("locations") or []
            location = locs.pop(0).get("label", "Singapore") if locs else "Singapore"
            bullets = list(j.get("bulletPoints") or [])
            desc = " ".join([j.get("teaser", "")] + bullets)
            jobs.append({
                "id": "js-" + str(j.get("id")),
                "source": "Jobstreet",
                "title": j.get("title", ""),
                "company": j.get("companyName") or (j.get("advertiser") or {}).get("description", ""),
                "location": location,
                "salary_min": lo,
                "salary_max": hi,
                "salary_text": sal_text,
                "employment_type": ", ".join(j.get("workTypes") or []),
                "posted_date": (j.get("listingDate") or "")[:10],
                "closing_date": "",
                "url": "https://sg.jobstreet.com/job/" + str(j.get("id")),
                "description": _clean(desc),
            })
        if len(data) < 30:
            break
        time.sleep(settings.get("request_delay_seconds", 2))
    return jobs


# ---------------------------------------------------------------- Careers@Gov
def careers_gov(keyword, settings, cfg):
    """Set "endpoint" in config/settings.json to the JSON search URL the site uses.
    Use {keyword} as the placeholder."""
    endpoint = cfg.get("endpoint", "").strip()
    if not endpoint:
        print("    Careers@Gov skipped: no endpoint set in config/settings.json.")
        return []
    r = requests.get(endpoint.replace("{keyword}", requests.utils.quote(keyword)),
                     headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    payload = r.json()
    if isinstance(payload, list):
        items = payload
    else:
        items = (payload.get("results") or payload.get("data") or payload.get("hits")
                 or payload.get("jobs") or [])
    jobs = []
    for j in items:
        def get(*keys):
            for k in keys:
                if j.get(k):
                    return j.get(k)
            return ""
        sal_text = str(get("salary", "salaryRange", "salary_text"))
        lo, hi = parse_salary_text(sal_text)
        jobs.append({
            "id": "cg-" + str(get("id", "jobId", "uuid", "objectID")),
            "source": "Careers@Gov",
            "title": get("title", "jobTitle", "name"),
            "company": get("agency", "agencyName", "organisation", "company"),
            "location": "Singapore",
            "salary_min": lo,
            "salary_max": hi,
            "salary_text": sal_text,
            "employment_type": str(get("employmentType", "jobType")),
            "posted_date": str(get("postedDate", "publishedDate", "createdAt"))[:10],
            "closing_date": str(get("closingDate", "closeDate", "expiryDate"))[:10],
            "url": get("url", "jobUrl", "link") or "https://www.careers.gov.sg/",
            "description": _clean(get("description", "jobDescription", "summary")),
        })
    return jobs


# ---------------------------------------------------------------- Indeed
def indeed(keyword, settings, cfg):
    """Best effort. Indeed often blocks requests from GitHub servers (HTTP 403)."""
    jobs = []
    pattern = r'window\.mosaic\.providerData\.?\W*mosaic-provider-jobcards\W*=\s*(\{.*?\});'
    for page in range(settings.get("max_pages_per_keyword", 3)):
        r = requests.get("https://sg.indeed.com/jobs",
                         params={"q": keyword, "l": "Singapore", "start": page * 10},
                         headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        m = re.search(pattern, r.text, re.S)
        if not m:
            raise RuntimeError("job data not found on page (likely blocked or layout changed)")
        model = json.loads(m.group(1)).get("metaData", {}).get("mosaicProviderJobCardsModel", {})
        results = model.get("results", [])
        for j in results:
            sal_text = (j.get("salarySnippet") or {}).get("text", "")
            lo, hi = parse_salary_text(sal_text)
            jobs.append({
                "id": "in-" + str(j.get("jobkey")),
                "source": "Indeed",
                "title": j.get("displayTitle") or j.get("title", ""),
                "company": j.get("company", ""),
                "location": j.get("formattedLocation", "Singapore"),
                "salary_min": lo,
                "salary_max": hi,
                "salary_text": sal_text,
                "employment_type": ", ".join(j.get("jobTypes") or []),
                "posted_date": "",
                "closing_date": "",
                "url": "https://sg.indeed.com/viewjob?jk=" + str(j.get("jobkey")),
                "description": _clean(j.get("snippet")),
            })
        if len(results) < 10:
            break
        time.sleep(settings.get("request_delay_seconds", 2))
    return jobs


SOURCES = {
    "mycareersfuture": mycareersfuture,
    "jobstreet": jobstreet,
    "careers_gov": careers_gov,
    "indeed": indeed,
}
