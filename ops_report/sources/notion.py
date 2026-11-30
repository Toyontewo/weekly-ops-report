"""Notion adapter: reads the Content Pipeline data source into plain dicts.

Uses the data-sources query endpoint (Notion-Version 2026-03-11). The
integration must be connected to the database (... menu > Connections).
"""

import re

from ..http import request_json

API = "https://api.notion.com/v1"
VERSION = "2026-03-11"

# Property names in the Notion database. Change here if you rename columns.
PROPS = {
    "title": "Title",
    "stage": "Stage",
    "topic": "Topic",
    "publish_date": "Publish date",
    "video_id": "Video ID",
    "hours": "Hours spent",
}

_ID_IN_URL = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})")
_BARE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def extract_video_id(value):
    """Accept a bare ID or any common YouTube URL form."""
    value = (value or "").strip()
    if _BARE_ID.match(value):
        return value
    m = _ID_IN_URL.search(value)
    return m.group(1) if m else None


def _text(prop):
    if not prop:
        return ""
    parts = prop.get(prop.get("type")) or []
    return "".join(p.get("plain_text", "") for p in parts).strip()


def _select(prop):
    sel = (prop or {}).get("select")
    return sel["name"] if sel else None


def parse_page(page):
    p = page.get("properties", {})
    date = (p.get(PROPS["publish_date"]) or {}).get("date")
    return {
        "title": _text(p.get(PROPS["title"])) or "(untitled)",
        "stage": _select(p.get(PROPS["stage"])),
        "topic": _select(p.get(PROPS["topic"])),
        "publish_date": date["start"][:10] if date and date.get("start") else None,
        "video_id": extract_video_id(_text(p.get(PROPS["video_id"]))),
        "hours": (p.get(PROPS["hours"]) or {}).get("number"),
        "last_edited": page.get("last_edited_time"),
    }


def fetch(token, data_source_id):
    headers = {"Authorization": f"Bearer {token}", "Notion-Version": VERSION}
    rows, cursor = {}, None
    while True:
        body = {"page_size": 100, "result_type": "page"}
        if cursor:
            body["start_cursor"] = cursor
        res = request_json("POST", f"{API}/data_sources/{data_source_id}/query", headers=headers, body=body)
        for page in res.get("results", []):
            if page.get("object") != "page" or page.get("in_trash") or page.get("archived"):
                continue
            rows[page["id"]] = parse_page(page)
        if not res.get("has_more"):
            break
        cursor = res.get("next_cursor")
    return rows
