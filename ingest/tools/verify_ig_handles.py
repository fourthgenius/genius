"""Verify Instagram seed handles via the official Business Discovery API.

Reads ingest/seeds/ig_seeds.csv, checks each unique handle, writes
ig_handles_verified.csv with a status per handle:
  ok          - public Business/Creator account, readable
  unreadable  - not found, personal, or age-gated (Meta returns the same error)
  error       - any other API error (message kept)

Env: IG_USER_ID, IG_ACCESS_TOKEN (GitHub secrets).
Usage: python ingest/tools/verify_ig_handles.py [seeds.csv] [out.csv]
"""
import csv
import os
import sys
import time

import requests

GRAPH = "https://graph.facebook.com"
FIELDS = "username,name,followers_count,media_count,website,biography"
RATE_LIMIT_CODES = {4, 17, 32, 613}
PAUSE_S = 2.0


def check(session, ig_user_id, token, handle):
    params = {
        "fields": f"business_discovery.username({handle}){{{FIELDS}}}",
        "access_token": token,
    }
    for attempt in range(3):
        r = session.get(f"{GRAPH}/{ig_user_id}", params=params, timeout=30)
        data = r.json()
        if "business_discovery" in data:
            bd = data["business_discovery"]
            return {
                "status": "ok",
                "ig_name": bd.get("name", ""),
                "followers": bd.get("followers_count", ""),
                "media_count": bd.get("media_count", ""),
                "website": bd.get("website", ""),
                "error": "",
            }
        err = data.get("error", {})
        code = err.get("code")
        if code in RATE_LIMIT_CODES and attempt < 2:
            print(f"  rate limited (code {code}), sleeping 15 min", flush=True)
            time.sleep(900)
            continue
        if code == 110 or err.get("error_subcode") == 2207013:
            status = "unreadable"
        else:
            status = "error"
        return {"status": status, "ig_name": "", "followers": "", "media_count": "",
                "website": "", "error": err.get("message", r.text)[:200]}
    return {"status": "error", "ig_name": "", "followers": "", "media_count": "",
            "website": "", "error": "rate limited 3 times"}


def main():
    seeds = sys.argv[1] if len(sys.argv) > 1 else "ingest/seeds/ig_seeds.csv"
    out = sys.argv[2] if len(sys.argv) > 2 else "ig_handles_verified.csv"
    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["IG_ACCESS_TOKEN"]

    with open(seeds, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    seen, unique = set(), []
    for row in rows:
        h = row["instagram_handle"].strip().lstrip("@").lower()
        if h and h not in seen:
            seen.add(h)
            unique.append((h, row))

    session = requests.Session()
    results, counts = [], {}
    for i, (handle, row) in enumerate(unique, 1):
        res = check(session, ig_user_id, token, handle)
        counts[res["status"]] = counts.get(res["status"], 0) + 1
        print(f"[{i}/{len(unique)}] @{handle}: {res['status']} {res['error']}", flush=True)
        results.append({
            "instagram_handle": handle,
            "entity_name": row.get("entity_name", ""),
            "city": row.get("city", ""),
            "category": row.get("category", ""),
            **res,
        })
        time.sleep(PAUSE_S)

    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)
    print(f"\nDone: {counts} -> {out}")


if __name__ == "__main__":
    main()
