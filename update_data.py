#!/usr/bin/env python3
"""Refresh the country data files used by index.html.

Run once a day (see .github/workflows/update-data.yml). Needs the AdvisoryAtlas
API key in the environment variable AA_API_KEY. The key is only used here,
never in the public page.

Writes:
  data/countries.json          list of all countries (for the dropdown and summary)
  data/countries/{CODE}.json   full report for each country

Options (environment variables):
  AA_API_KEY      required, the API key
  MAX_PER_RUN     how many country reports to refresh per run (default: all).
                  Countries refreshed longest ago go first, so a small number
                  still cycles through every country over a few days.
  DELAY_SECONDS   pause between requests (default 3) to stay within rate limits.
  DATA_DIR        folder to write into (default: the "data" folder next to this
                  script). Use this when the script lives outside the website folder.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://advisoryatlas.com"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_DIR") or os.path.join(HERE, "data")
DETAIL_DIR = os.path.join(DATA, "countries")

KEY = os.environ.get("AA_API_KEY", "").strip()
MAX_PER_RUN = int(os.environ.get("MAX_PER_RUN") or 10000)
DELAY = float(os.environ.get("DELAY_SECONDS") or 3)


class RateLimited(Exception):
    pass


def get(path, auth=False, tries=3):
    headers = {"Accept": "application/json", "User-Agent": "utd-country-risk-page/1.0"}
    if auth:
        headers["Authorization"] = "Bearer " + KEY
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(BASE + path, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code == 429:
                wait = int(e.headers.get("Retry-After") or 0)
                if wait and wait <= 120:
                    print(f"  {path}: rate limited, waiting {wait}s", flush=True)
                    time.sleep(wait)
                    continue
                raise RateLimited(path)
            if e.code == 401:
                sys.exit("The API key was not accepted. Check that you pasted the whole key.")
            if e.code >= 500:
                time.sleep(20 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError as e:
            last = str(e.reason)
            if "CERTIFICATE_VERIFY_FAILED" in last:
                sys.exit("SSL certificate error. On a Mac, run 'Install Certificates.command' in your "
                         "Python folder (Applications > Python 3.x), or run this script from Terminal "
                         "with the python3 you normally use.")
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"giving up on {path} ({last})")


def parse_maybe_json(v):
    if isinstance(v, str):
        try:
            return json.loads(v, strict=False)
        except ValueError:
            return {"comprehensive_summary": v}
    return v or {}


def build_detail(raw):
    """Turn one API response into the compact structure index.html reads."""
    d = raw.get("data", raw)
    cd = d.get("country_details", {})
    comp = d.get("comprehensive_ai", {})
    summ = raw.get("summary") or d.get("summary") or {}
    ai = parse_maybe_json(summ.get("ai_summary"))
    return {
        "code": cd.get("iso_alpha_2") or summ.get("country_code"),
        "official_name": cd.get("name"),
        "risk_level_min": comp.get("risk_level_min", summ.get("risk_level_min")),
        "risk_level_max": comp.get("risk_level_max", summ.get("risk_level_max")),
        "safety_index": summ.get("safety_index", comp.get("advisory_index")),
        "last_risk_changed_at": summ.get("last_risk_changed_at"),
        "last_analyzed_at": summ.get("last_analyzed_at") or summ.get("updated_at"),
        "short_summary": ai.get("short_summary") or comp.get("summary_overview"),
        "comprehensive_summary": ai.get("comprehensive_summary"),
        "security_analysis": ai.get("security_analysis") or [],
        "health_risks": ai.get("health_risks") or {},
        "visa_types_matrix": ai.get("visa_types_matrix") or [],
        "entry_legal_compliance": ai.get("entry_legal_compliance") or {},
        "emergency_contacts": ai.get("emergency_contacts") or [],
        "traveler_insights": ai.get("traveler_insights") or {},
    }


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--from-file":
        # Local test: convert one saved API response, e.g. jordan.json
        with open(sys.argv[2], encoding="utf-8", errors="replace") as f:
            raw = json.loads(f.read(), strict=False)
        det = build_detail(raw)
        os.makedirs(DETAIL_DIR, exist_ok=True)
        write_json(os.path.join(DETAIL_DIR, det["code"] + ".json"), det)
        print("wrote", det["code"])
        return

    if not KEY:
        sys.exit("AA_API_KEY is not set")
    os.makedirs(DETAIL_DIR, exist_ok=True)

    print("Fetching country list…", flush=True)
    list_path = os.path.join(DATA, "countries.json")
    try:
        lst = get("/api/countries")
        countries = lst.get("data", lst) if isinstance(lst, dict) else lst
        write_json(list_path, countries)
    except (RateLimited, RuntimeError) as e:
        if not os.path.exists(list_path):
            raise
        print(f"  could not refresh the list ({e}); using the saved one", flush=True)
        with open(list_path, encoding="utf-8") as f:
            countries = json.load(f)
    print(f"  {len(countries)} countries", flush=True)

    def age(c):
        p = os.path.join(DETAIL_DIR, c["code"] + ".json")
        return os.path.getmtime(p) if os.path.exists(p) else 0

    todo = sorted(countries, key=age)[:MAX_PER_RUN]
    ok = fail = 0
    for i, c in enumerate(todo, 1):
        code = c["code"]
        try:
            det = build_detail(get(f"/api/v1/countries/{code}", auth=True))
            det["code"] = code
            write_json(os.path.join(DETAIL_DIR, code + ".json"), det)
            ok += 1
            print(f"[{i}/{len(todo)}] {code} ok", flush=True)
        except RateLimited:
            print(f"Request limit reached after {ok} countries. Run again later "
                  "(it continues with the countries that are missing or oldest).", flush=True)
            break
        except Exception as e:  # keep the previous file for this country
            fail += 1
            print(f"[{i}/{len(todo)}] {code} FAILED: {e}", flush=True)
        time.sleep(DELAY)
    print(f"Done: {ok} updated, {fail} failed", flush=True)
    if ok == 0 and todo:
        sys.exit(1)


if __name__ == "__main__":
    main()
