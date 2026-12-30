#!/usr/bin/env python3
"""Pull live numbers for every YouTube channel in content/data.json.

Writes:
  content/stats.json    the latest numbers per channel (the site is built from this)
  content/history.json  one snapshot per channel per day, for the growth charts

Needs the environment variable YOUTUBE_API_KEY (a YouTube Data API v3 key).
Run by .github/workflows/stats.yml (scheduled hourly); you can also run it locally:
    YOUTUBE_API_KEY=... python tools/fetch_stats.py
Standard library only. Uses about 3 quota units per channel per run, about 150 a day (the free quota is 10,000 a day).
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "content" / "data.json").read_text(encoding="utf-8"))
STATS_F = ROOT / "content" / "stats.json"
HIST_F = ROOT / "content" / "history.json"
API = "https://www.googleapis.com/youtube/v3/"
KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()


def get(endpoint, **params):
    params["key"] = KEY
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body)["error"]["message"]
        except Exception:
            msg = body[:300]
        raise RuntimeError(f"YouTube API {endpoint}: HTTP {err.code}: {msg}") from None


def seconds(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def best_thumb(th):
    for k in ("maxres", "standard", "high", "medium", "default"):
        if th.get(k):
            return th[k]["url"]
    return ""


def channel(acct):
    yt = acct["youtube"]
    part = "snippet,statistics,contentDetails,brandingSettings"
    if yt.get("channel_id"):
        res = get("channels", part=part, id=yt["channel_id"])
    else:
        res = get("channels", part=part, forHandle=yt["handle"].lstrip("@"))
    if not res.get("items"):
        raise RuntimeError(f'No channel found for {yt.get("channel_id") or yt["handle"]}')
    ch = res["items"][0]
    sn, st = ch["snippet"], ch["statistics"]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]

    ids = []
    try:
        # every upload, not just the newest 50: "best video" must stay all-time as the channel grows
        token = None
        for _ in range(40):                       # up to 2,000 uploads
            kw = {"pageToken": token} if token else {}
            pl = get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=50, **kw)
            ids += [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
            token = pl.get("nextPageToken")
            if not token:
                break
    except RuntimeError as err:  # a channel with no public uploads has no playlist
        print("  ! " + str(err))
    vids = []
    if ids:
        items = []
        for k in range(0, len(ids), 50):
            items += get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[k:k + 50])).get("items", [])
        for v in items:
            vs, vst = v["snippet"], v.get("statistics", {})
            secs = seconds(v["contentDetails"].get("duration"))
            vids.append({
                "id": v["id"],
                "title": vs["title"],
                "published": vs["publishedAt"],
                "thumb": best_thumb(vs.get("thumbnails", {})),
                "seconds": secs,
                "short": 0 < secs <= 180,
                "views": int(vst.get("viewCount", 0)),
                "likes": int(vst.get("likeCount", 0)) if "likeCount" in vst else None,
                "comments": int(vst.get("commentCount", 0)) if "commentCount" in vst else None,
            })
    vids.sort(key=lambda x: x["published"], reverse=True)

    now = datetime.now(timezone.utc)
    recent = [v for v in vids if datetime.fromisoformat(v["published"].replace("Z", "+00:00")) > now - timedelta(days=30)]
    hidden = bool(st.get("hiddenSubscriberCount"))
    return {
        "channel_id": ch["id"],
        "title": sn["title"],
        "handle": sn.get("customUrl", yt.get("handle", "")),
        "description": sn.get("description", ""),
        "country": sn.get("country", ""),
        "started": sn["publishedAt"],
        "avatar": best_thumb(sn.get("thumbnails", {})),
        "banner": ch.get("brandingSettings", {}).get("image", {}).get("bannerExternalUrl", ""),
        "subs": None if hidden else int(st.get("subscriberCount", 0)),
        "subs_hidden": hidden,
        "views": int(st.get("viewCount", 0)),
        "videos": int(st.get("videoCount", 0)),
        "sampled": len(vids),
        "avg_views": round(sum(v["views"] for v in vids) / len(vids)) if vids else 0,
        "uploads_30d": len(recent),
        "views_30d_uploads": sum(v["views"] for v in recent),
        "shorts": sum(1 for v in vids if v["short"]),
        "longs": sum(1 for v in vids if not v["short"]),
        "latest": vids[:8],
        "top": sorted(vids, key=lambda x: x["views"], reverse=True)[:3],
        "best_views": max((v["views"] for v in vids), default=0),
    }


def main():
    if not KEY:
        print("YOUTUBE_API_KEY is not set, so the numbers stay as they are. Add it as a repository secret "
              "(Settings -> Secrets and variables -> Actions) to switch on live updates.")
        return
    accts = [a for a in DATA["accounts"] if a.get("status") == "live" and a.get("youtube")]
    old = json.loads(STATS_F.read_text(encoding="utf-8")) if STATS_F.exists() else {"channels": {}}
    hist = json.loads(HIST_F.read_text(encoding="utf-8")) if HIST_F.exists() else {}
    now = datetime.now(timezone.utc).replace(microsecond=0)
    out = {"updated": now.isoformat().replace("+00:00", "Z"), "source": "api", "channels": {}}
    failed = 0
    for a in accts:
        print(f'{a["name"]}:', end=" ")
        try:
            c = channel(a)
        except Exception as err:  # keep the last good numbers if one channel fails
            failed += 1
            print("FAILED, keeping last numbers. " + str(err))
            if a["id"] in old.get("channels", {}):
                out["channels"][a["id"]] = old["channels"][a["id"]]
            continue
        out["channels"][a["id"]] = c
        print(f'{c["subs"] if c["subs"] is not None else "hidden"} subs, {c["views"]} views, {c["videos"]} videos')
        day = now.date().isoformat()
        rows = [r for r in hist.get(a["id"], []) if r["d"] != day]
        rows.append({"d": day, "subs": c["subs"], "views": c["views"], "videos": c["videos"]})
        hist[a["id"]] = sorted(rows, key=lambda r: r["d"])
    STATS_F.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    HIST_F.write_text(json.dumps(hist, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if failed == len(accts) and accts:
        sys.exit("Every channel failed. Check the API key and the channel ids in content/data.json.")


if __name__ == "__main__":
    main()
