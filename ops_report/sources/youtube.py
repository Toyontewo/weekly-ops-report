"""YouTube Data API v3 adapter: channel totals plus per-video stats.

Needs only a free API key (public data). Quota cost per run is roughly
1 + ceil(videos/50) * 2 units out of the 10,000/day free allowance.
"""

import urllib.parse

from ..http import request_json

BASE = "https://www.googleapis.com/youtube/v3"


def _get(path, params, api_key):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    return request_json("GET", url, headers={"X-Goog-Api-Key": api_key})


def _int(stats, key):
    return int(stats[key]) if key in stats else None


def fetch(api_key, channel_id, max_videos=500):
    res = _get("channels", {"part": "snippet,statistics,contentDetails", "id": channel_id}, api_key)
    items = res.get("items") or []
    if not items:
        raise RuntimeError(f"YouTube channel not found: {channel_id}")
    c = items[0]
    stats = c.get("statistics", {})
    channel = {
        "id": channel_id,
        "title": c["snippet"]["title"],
        "subscribers": None if stats.get("hiddenSubscriberCount") else _int(stats, "subscriberCount"),
        "views": _int(stats, "viewCount"),
        "video_count": _int(stats, "videoCount"),
    }

    uploads = c["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while len(ids) < max_videos:
        params = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if token:
            params["pageToken"] = token
        page = _get("playlistItems", params, api_key)
        ids += [it["contentDetails"]["videoId"] for it in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            break

    videos = {}
    for i in range(0, len(ids), 50):
        batch = _get("videos", {"part": "snippet,statistics", "id": ",".join(ids[i:i + 50])}, api_key)
        for v in batch.get("items", []):
            s = v.get("statistics", {})
            videos[v["id"]] = {
                "title": v["snippet"]["title"],
                "published_at": v["snippet"]["publishedAt"],
                "views": _int(s, "viewCount") or 0,
                "likes": _int(s, "likeCount"),
                "comments": _int(s, "commentCount"),
            }
    return channel, videos
