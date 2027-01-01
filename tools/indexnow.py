#!/usr/bin/env python3
"""Tell Bing (and other IndexNow search engines) which pages to read again.

Run after a change is live:  python3 tools/indexnow.py
Preview without sending:     python3 tools/indexnow.py --dry-run

Sends every address in sitemap.xml. The key is public by design: search engines
compare it with the key file in the site's top folder to confirm we own the site.
"""
import json, os, sys, urllib.error, urllib.request
import xml.etree.ElementTree as ET

HOST = "bloxfruitcombofinder.com"
KEY = "caf7a1db66d24bdbb75a43d82261ec70"
ENDPOINT = "https://api.indexnow.org/indexnow"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
urls = [e.text.strip() for e in ET.parse(os.path.join(ROOT, "sitemap.xml")).findall(".//s:loc", ns)]
bad = [u for u in urls if not u.startswith(f"https://{HOST}/")]
if not urls or bad:
    sys.exit(f"sitemap.xml looks wrong: {len(urls)} addresses, unexpected: {bad[:3]}")

key_url = f"https://{HOST}/{KEY}.txt"
print(f"{len(urls)} addresses, key file {key_url}")
if "--dry-run" in sys.argv:
    sys.exit()

try:
    live_key = urllib.request.urlopen(key_url, timeout=30).read().decode().strip()
except urllib.error.URLError as e:
    sys.exit(f"The key file is not live yet ({e}). Publish it first.")
if live_key != KEY:
    sys.exit("The live key file does not match KEY.")

req = urllib.request.Request(
    ENDPOINT,
    data=json.dumps({"host": HOST, "key": KEY, "keyLocation": key_url, "urlList": urls}).encode(),
    headers={"Content-Type": "application/json; charset=utf-8"},
)
try:
    status = urllib.request.urlopen(req, timeout=30).status
except urllib.error.HTTPError as e:
    sys.exit(f"IndexNow refused the request: {e.code} {e.read().decode(errors='replace')[:300]}")
print({200: "Accepted", 202: "Received, key check pending"}.get(status, f"Status {status}"))
