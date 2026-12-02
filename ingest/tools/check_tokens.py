"""Weekly health check: token expiry + Supabase keep-alive.

Exits non-zero (so GitHub emails you) when:
  - the Instagram token expires, or loses data access, within WARN_DAYS
  - the Instagram token is already invalid
  - Supabase does not answer

Env: IG_ACCESS_TOKEN, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY,
     SPOTIFY_CLIENT_ID, SPOTIFY_CLIENT_SECRET (all optional; missing ones are reported).
"""
import os
import sys
import time

import requests

WARN_DAYS = 14
problems: list[str] = []


def days_left(ts: int) -> float:
    return (ts - time.time()) / 86400


def check_instagram() -> None:
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        print("Instagram: IG_ACCESS_TOKEN not set")
        return
    r = requests.get(
        "https://graph.facebook.com/debug_token",
        params={"input_token": token, "access_token": token},
        timeout=30,
    )
    data = r.json().get("data") or {}
    if not data.get("is_valid"):
        problems.append(f"Instagram token INVALID: {r.text[:200]}")
        return
    for field, label in (("expires_at", "expires"), ("data_access_expires_at", "data access expires")):
        ts = data.get(field) or 0
        if ts == 0:
            print(f"Instagram token {label}: never")
            continue
        d = days_left(ts)
        print(f"Instagram token {label} in {d:.0f} days ({time.strftime('%Y-%m-%d', time.gmtime(ts))})")
        if d < WARN_DAYS:
            problems.append(f"Instagram token {label} in {d:.0f} days - renew it")


def check_supabase() -> None:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    if not (url and key):
        print("Supabase: secrets not set")
        return
    r = requests.get(
        f"{url.rstrip('/')}/rest/v1/cities",
        params={"select": "slug", "limit": 1},
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        timeout=30,
    )
    if r.ok:
        print("Supabase: OK (keep-alive ping sent)")
    else:
        problems.append(f"Supabase ping failed: HTTP {r.status_code} {r.text[:200]}")


def check_spotify() -> None:
    cid, secret = os.environ.get("SPOTIFY_CLIENT_ID"), os.environ.get("SPOTIFY_CLIENT_SECRET")
    if not (cid and secret):
        print("Spotify: secrets not set")
        return
    r = requests.post(
        "https://accounts.spotify.com/api/token",
        data={"grant_type": "client_credentials"},
        auth=(cid, secret),
        timeout=30,
    )
    if r.ok:
        print("Spotify: OK")
    else:
        problems.append(f"Spotify credentials rejected: HTTP {r.status_code}")


if __name__ == "__main__":
    for check in (check_instagram, check_supabase, check_spotify):
        try:
            check()
        except requests.RequestException as e:
            problems.append(f"{check.__name__}: {e}")
    if problems:
        print("\nPROBLEMS:\n- " + "\n- ".join(problems))
        sys.exit(1)
    print("\nAll good.")
