#!/usr/bin/env python3
"""Build axerioautomation.com: content/*.json + src/ -> docs/ (served by GitHub Pages).

Usage:  python tools/build.py
Then preview:  python -m http.server 8000 -d docs   ->  http://localhost:8000

content/data.json     the channels, their blueprints and the business details (you edit this)
content/stats.json    live numbers from YouTube (written by tools/fetch_stats.py, don't edit)
content/history.json  one snapshot a day per channel, for the growth charts (written by fetch_stats.py)

Standard library only. Re-run after every change to data.json or src/.
"""
import hashlib
import html
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT, CONTENT = ROOT / "src", ROOT / "docs", ROOT / "content"


def load(name, default):
    p = CONTENT / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


DATA = load("data.json", None)
STATS = load("stats.json", {"channels": {}})
HIST = load("history.json", {})
S = DATA["site"]
ACCOUNTS = [a for a in DATA["accounts"] if a.get("status") == "live"]
ACC = {a["id"]: a for a in ACCOUNTS}
PIPES = DATA.get("pipelines", [])
LAYOUT = (SRC / "layout.html").read_text(encoding="utf-8")
IST = timezone(timedelta(hours=5, minutes=30))
WARN = []
LAUNCH = DATA.get("launch") or {}
LAUNCH_ON = bool(LAUNCH.get("ends")) and datetime.now(IST).date().isoformat() <= LAUNCH["ends"]
if LAUNCH.get("ends") and not LAUNCH_ON:          # launch over: the full price is now the price
    for _a in DATA.get("accounts", []):
        _bp = _a.get("blueprint") or {}
        if _bp.get("price_full"):
            _bp["price_in"] = _bp["price_intl"] = _bp["price_full"]
    for _b in DATA.get("bundles", []):
        if _b.get("price_full"):
            _b["price"] = _b["price_full"]


def blueprint_item(a):
    bp = a["blueprint"]
    return {"id": a["id"] + "-blueprint", "account": a["id"], "name": bp["name"], "desc": bp["pitch"],
            "status": bp.get("status", "soon"), "price_in": bp.get("price_in", ""),
            "price_intl": bp.get("price_intl", ""), "razorpay": bp.get("razorpay", ""),
            "gumroad": bp.get("gumroad", ""), "price_full": bp.get("price_full", ""), "launch_code": bp.get("launch_code", ""), "includes": bp.get("includes", []), "blueprint": True}


ITEMS = [blueprint_item(a) for a in ACCOUNTS if a.get("blueprint")]
ITEMS += [i for i in DATA.get("items", []) if i.get("status") != "hidden"
          and (not i.get("account") or i["account"] in ACC)]
ITEM = {i["id"]: i for i in ITEMS}


def money(p):
    try:
        return float(re.sub(r"[^0-9.]", "", p))
    except ValueError:
        return None


def fmt_money(sym, v):
    return sym + (f"{v:,.0f}" if v == int(v) else f"{v:,.2f}")


def bundle_item(b):
    parts = [ITEM[a + "-blueprint"] for a in b.get("accounts", []) if a + "-blueprint" in ITEM]
    if len(parts) < 2:
        return None
    sym = re.match(r"\D*", b.get("price", "")).group(0) or "$"
    singles = [money(p.get("price_intl", "")) for p in parts]
    price = money(b.get("price", ""))
    full = sum(singles) if None not in singles else None
    save = full - price if full is not None and price is not None and full > price else None
    if b.get("price") and save is None:
        WARN.append(f"Bundle {b['id']}: price is not below the single prices added up")
    return {"id": b["id"], "name": b["name"], "desc": b.get("pitch", ""), "status": b.get("status", "soon"),
            "price_in": b.get("price", ""), "price_intl": b.get("price", ""), "razorpay": b.get("razorpay", ""),
            "gumroad": b.get("gumroad", ""), "price_full": b.get("price_full", ""), "launch_code": b.get("launch_code", ""), "parts": parts, "accounts": [p["account"] for p in parts],
            "full": fmt_money(sym, full) if full is not None else "",
            "save": fmt_money(sym, save) if save is not None else "",
            "pct": round(save / full * 100) if save is not None else 0}


BUNDLES = [x for x in (bundle_item(b) for b in DATA.get("bundles", []) if b.get("status") != "hidden") if x]


def e(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def fill(tpl, ctx, where):
    def sub(m):
        k = m.group(1)
        if k not in ctx:
            sys.exit(f"Unknown token {{{{{k}}}}} in {where}")
        return str(ctx[k])
    return re.sub(r"\{\{(\w+)\}\}", sub, tpl)


# ---------- numbers ----------

def stat(a):
    return STATS.get("channels", {}).get(a["id"])


def compact(n):
    if n is None:
        return "Hidden"
    if isinstance(n, float) and not n.is_integer():
        return f"{n:.1f}" if n < 1000 else compact(int(n))
    n = int(n)
    if n < 10_000:
        return f"{n:,}"
    for div, suf in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= div:
            v = n / div
            s = f"{v:.1f}" if v < 100 else f"{v:.0f}"
            return s.rstrip("0").rstrip(".") + suf
    return str(n)


def full(n):
    if n is None:
        return "hidden by the channel"
    return f"{n:,.1f}" if isinstance(n, float) and not n.is_integer() else f"{int(n):,}"


def num(value, key, ch=""):
    """A number the browser refreshes from /data/stats.json (see site.js)."""
    attrs = f' data-k="{key}"' + (f' data-ch="{e(ch)}"' if ch else "")
    if value is None and key != "subs":
        return f'<span{attrs}>–</span>'
    return f'<span{attrs} title="{e(full(value))}">{e(compact(value))}</span>'


# Which numbers to show, in this order. Set "show_metrics" in content/data.json -> site to change them.
LABELS = {"subs": "Subscribers", "views": "Total views", "videos": "Videos",
          "best_views": "Views on our best video", "views_30d_uploads": "Views on last month's videos",
          "views_28d": "Views, last 28 days", "watch_hours_28d": "Watch hours, last 28 days",
          "avg_views": "Average views per video", "uploads_30d": "Uploads, last 30 days"}
SHOW = S.get("show_metrics") or ["views", "best_views", "views_30d_uploads"]


def metric(s, k):
    if k == "best_views":
        return s.get("best_views", (s.get("top") or [{}])[0].get("views"))
    return s.get(k)


def metrics(s, limit=None):
    out = [(k, LABELS.get(k, k)) for k in SHOW if s and metric(s, k) is not None]
    return out[:limit] if limit else out


def totals():
    chans = [stat(a) for a in ACCOUNTS if stat(a)]
    keys = metrics(chans[0], 3) if chans else []
    out = []
    for k, lab in keys:
        vals = [metric(c, k) or 0 for c in chans]
        if k == "best_views":
            out.append((k, "Views on our best single video", max(vals)))
        else:
            out.append((k, lab + " across our channels" if k == "views" else lab, sum(vals)))
    return out


def when(iso, fmt="%d %b %Y"):
    if not iso:
        return ""
    d = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(IST)
    return d.strftime(fmt).lstrip("0")


def updated_line(cls="upd"):
    u = STATS.get("updated")
    if not u:
        return (f'<p class="{cls}"><span class="live__dot live__dot--off" aria-hidden="true"></span>'
                f'<span>Numbers appear after the first update from YouTube.</span></p>')
    if STATS.get("source") == "studio":
        return (f'<p class="{cls}"><span class="live__dot live__dot--off" aria-hidden="true"></span>'
                f'<span>From YouTube Studio, {e(when(u, "%d %b %Y"))}.</span></p>')
    return (f'<p class="{cls}"><span class="live__dot" aria-hidden="true"></span><span>Live from YouTube. '
            f'<span data-updated="{e(u)}">Updated {e(when(u, "%d %b %Y, %I:%M %p IST"))}</span>.'
            f'</span></p>')


def duration(sec):
    h, rem = divmod(int(sec or 0), 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------- shared bits ----------

def contact_lines():
    rows = [("Business name", e(S["legal_name"]))]
    if S.get("owner_name"):
        rows.append(("Run by", e(S["owner_name"]) + ", an individual"))
    rows += [
            ("Email", f'<a href="mailto:{e(S["email"])}">{e(S["email"])}</a>')]
    if S.get("phone"):
        rows.append(("Phone", f'<a href="tel:{e(S["phone"])}">{e(S["phone"])}</a>'))
    if S.get("whatsapp"):
        rows.append(("WhatsApp", f'<a href="https://wa.me/{e(S["whatsapp"])}">+{e(S["whatsapp"])}</a>'))
    rows.append(("Address", e(S["address"]) if S.get("address") else e(S["city"])))
    rows.append(("Hours", e(S["hours"])))
    return '<dl class="facts">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def grievance():
    name = S.get("grievance_officer") or S.get("owner_name")
    who = e(name) + ", " if name else ""
    return f'{who}Grievance Officer, {e(S["legal_name"])}, <a href="mailto:{e(S["email"])}">{e(S["email"])}</a>'


def item_state(it):
    if it["status"] == "soon" and it.get("gumroad"):
        return "live"
    return it["status"]


def status_label(it):
    return {"free": "Free", "soon": "Opens soon", "apply": "Apply", "live": "Buy now"}[item_state(it)]


def price_html(it, cls="price"):
    if it.get("tiers"):
        lo = next((t["price"] for t in it["tiers"] if t["price"].startswith("$")), "")
        return f'<span class="{cls}">From {e(lo)}</span>' if lo else ""
    a, b = it.get("price_in", ""), it.get("price_intl", "")
    if not a and not b:
        return f'<span class="{cls} {cls}--tba">Price at launch</span>'
    if a == b and LAUNCH_ON and it.get("price_full"):
        return (f'<span class="pricebox"><span class="{cls} {cls}--launch"><s class="was">{e(it["price_full"])}</s> {e(a)}</span>'
                f'<span class="launch">{e(LAUNCH.get("label", "Launch price"))}</span></span>')
    if a == b:
        return f'<span class="{cls}">{e(a)}</span>'
    return (f'<span class="{cls}"><span data-r="in">{e(a)}</span>'
            f'<span data-r="intl">{e(b)}</span></span>')


def button(label, href, kind="a", extra=""):
    return f'<a class="btn btn--{kind}" href="{e(href)}"{extra}>{e(label)}</a>'


def accent(a):
    return f'--c1:{e(a.get("accent", "#FF5FD2"))};--c2:{e(a.get("accent_2", "#7B5CFF"))}'


def avatar(a, size=64, cls="av"):
    s = stat(a)
    src = (s or {}).get("avatar") or a.get("avatar")
    if src:
        return (f'<img class="{cls}" src="{e(src)}" alt="" width="{size}" height="{size}" '
                f'referrerpolicy="no-referrer">')
    return f'<span class="{cls} {cls}--letter" aria-hidden="true">{e(a["name"][:1])}</span>'


def handle(a):
    """The channel's handle as YouTube reports it, falling back to the one in data.json."""
    h = (stat(a) or {}).get("handle") or a.get("handle") or ""
    return h if not h or h.startswith("@") else "@" + h


def chips(a):
    return ('<p class="chips">' + "".join(f'<span>{e(x)}</span>' for x in (a.get("language"), a.get("niche")) if x)
            + "</p>")


def yt_url(a):
    return a["platforms"][0]["url"] if a.get("platforms") else "#"


def vid_card(v, a, counts=True):
    href = f'https://www.youtube.com/watch?v={e(v["id"])}' if v.get("id") else e(yt_url(a)) + "/shorts"
    badge = "Short" if v.get("short") else duration(v.get("seconds"))
    if v.get("thumb"):
        img = (f'<img src="{e(v["thumb"])}" alt="" width="480" height="270" loading="lazy" '
               f'referrerpolicy="no-referrer">')
    else:
        img = f'<span class="vid__ph" aria-hidden="true">{e(a["name"])}</span>'
    meta = [f'{num(v["views"], "views")} views'] if counts else []
    if counts and v.get("likes") is not None:
        meta.append(f'{e(compact(v["likes"]))} likes')
    if v.get("published"):
        meta.append(e(when(v["published"], "%d %b %Y")))
    elif v.get("age"):
        meta.append(f'in the {e(v["age"])}')
    return (f'<li><a class="vid" href="{href}" rel="noopener">'
            f'<span class="vid__img">{img}<span class="vid__badge">{e(badge)}</span></span>'
            f'<span class="vid__t">{e(v["title"])}</span>' +
            (f'<span class="vid__m">{" · ".join(meta)}</span>' if meta else "") + '</a></li>')


def chart(a):
    rows = HIST.get(a["id"], [])[-120:]
    W, H, P = 640, 200, 8
    out = []
    for key, cls, label in (("views", "chart__views", "Total views"), ("subs", "chart__subs", "Subscribers")):
        vals = [r.get(key) for r in rows]
        if len(vals) < 2 or any(v is None for v in vals):
            continue
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1
        pts = [(P + i * (W - 2 * P) / (len(vals) - 1), H - P - (v - lo) * (H - 2 * P) / span) for i, v in enumerate(vals)]
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        area = f"{P},{H - P} {line} {W - P},{H - P}"
        gain = vals[-1] - vals[0]
        out.append(
            f'<figure class="chart {cls}"><figcaption><span>{label}</span>'
            f'<b>{"+" if gain >= 0 else "-"}{e(compact(abs(gain)))}</b>'
            f'<small>since {e(when(rows[0]["d"] + "T00:00:00Z", "%d %b"))}</small></figcaption>'
            f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" '
            f'aria-label="{label}: {full(vals[0])} on {rows[0]["d"]}, {full(vals[-1])} on {rows[-1]["d"]}">'
            f'<polygon points="{area}"/><polyline points="{line}"/></svg></figure>')
    return '<div class="charts">' + "".join(out) + "</div>" if out else ""


# ---------- page bodies ----------

def channel_card(a):
    s = stat(a) or {}
    nums = "".join(f'<div><dt>{e(lab)}</dt><dd>{num(metric(s, k), k, a["id"])}</dd></div>' for k, lab in metrics(s, 3))
    nums = f'<dl class="nums">{nums}</dl>' if nums else '<p class="muted">Numbers coming soon.</p>'
    return f"""
<article class="ch" style="{accent(a)}">
  <div class="ch__hd">{avatar(a, 72)}<div><h3><a href="/{a["id"]}/">{e(a["name"])}</a></h3><p>{e(handle(a))}</p></div></div>
  <div class="ch__body">
    {chips(a)}
    <p class="ch__sum">{e(a["summary"])}</p>
    {nums}
    <div class="btns">{button("See the numbers", "/" + a["id"] + "/")}{button("Get the blueprint", "/" + a["id"] + "/#blueprint", "ghost")}</div>
  </div>
</article>"""


def home_body():
    tots = "".join(f'<div><b>{num(v, k, "*")}</b><span>{e(lab)}</span></div>' for k, lab, v in totals())
    cards = "".join(channel_card(a) for a in ACCOUNTS)
    runs = "".join(f'<a class="hero__chip" style="{accent(a)}" href="/{e(a["id"])}/">{e(a["name"])}</a>' for a in ACCOUNTS)
    return f"""
<section class="hero">
  <div class="hero__fx" aria-hidden="true"><div class="hero__blob"></div><div class="hero__dots"></div><div class="hero__streaks"></div></div>
  <div class="wrap hero__in">
    {updated_line("hero__upd")}
    <h1 class="hero__h">Automation systems, <em>built in public.</em></h1>
    <p class="hero__p">We build AI pipelines that make content, run them on real channels, and show you the real numbers. Like what one is doing? Get its blueprint and run the same system yourself.</p>
    <div class="btns">{button("See the channels", "#channels")}{button("How blueprints work", "#how", "ghost")}</div>
    <div class="tots hero__tots">{tots}</div>
    <p class="hero__run"><span>Running on</span>{runs}</p>
  </div>
</section>
<section class="sec" id="channels">
  <div class="wrap">
    <h2 class="sec__h">Our <em>channels</em></h2>
    <p class="sec__lede">Pick a channel to see its numbers, its latest videos and what its blueprint includes.</p>
    <div class="chs">{cards}</div>
  </div>
</section>
<section class="sec sec--deep" id="how">
  <div class="wrap">
    <h2 class="sec__h">How blueprints <em>work</em></h2>
    <p class="sec__lede">A blueprint is the complete system behind one of our channels: the format, the writing rules, the tools and settings, and the publishing routine. You run it on your own channel.</p>
    <ol class="steps">
      <li><h3>Check the numbers</h3><p>Every channel page shows its YouTube numbers, so you know what you're buying into.</p></li>
      <li><h3>Pick a channel</h3><p>Each blueprint covers one channel's niche, language and format.</p></li>
      <li><h3>Pay</h3><p>One checkout through Gumroad, in your own currency, wherever you are.</p></li>
      <li><h3>Get the blueprint</h3><p>Delivered digitally to your email. <a href="/refunds/">Refund terms</a> are clear before you pay.</p></li>
    </ol>
  </div>
</section>"""


def channel_body(a):
    s = stat(a)
    bp = a.get("blueprint")
    plats = "".join(button("Watch on " + p["name"] if i == 0 else p["name"], p["url"], "a" if i == 0 else "ghost",
                           ' rel="noopener"') for i, p in enumerate(a.get("platforms", [])))
    if bp:
        plats += button("See the blueprint", "#blueprint", "b")
    started = f' Started {e(when(s["started"], "%B %Y"))}.' if s and s.get("started") else ""
    if s:
        cells = "".join(f'<div><dt>{e(lab)}</dt><dd>{num(metric(s, k), k, a["id"])}</dd></div>' for k, lab in metrics(s, 6))
        board = f'<div class="board"><dl class="board__grid">{cells}</dl>{updated_line("board__upd")}</div>'
    else:
        board = ('<div class="board board--empty"><p class="board__upd"><span class="live__dot live__dot--off" aria-hidden="true">'
                 '</span><span>Numbers appear after the next update from YouTube.</span></p></div>')
    out = [f"""
<section class="ahero" style="{accent(a)}">
  <div class="wrap ahero__grid">
    <div>
      <div class="ch__id">{avatar(a, 96)}<div><h1 class="ahero__h">{e(a["name"])}</h1><p>{e(handle(a))}</p></div></div>
      <p class="ahero__tag">{e(a["tagline"])}</p>
      {chips(a)}
      <p class="ahero__p">{e(a["summary"])}</p>
      <div class="btns">{plats}</div>
      <p class="muted small">An Axerio Automation channel.{started}</p>
    </div>
    {board}
  </div>
</section>"""]
    if s:
        ch = chart(a)
        if ch:
            out.append(f'<section class="sec sec--tight" style="{accent(a)}"><div class="wrap"><h2 class="sec__h">Growth</h2>'
                       f'<p class="sec__lede">One point a day, recorded from YouTube.</p>{ch}</div></section>')
        if s.get("top"):
            out.append(f'<section class="sec" style="{accent(a)}"><div class="wrap"><h2 class="sec__h">Most watched</h2>'
                       f'<ol class="vids vids--top">{"".join(vid_card(v, a) for v in s["top"])}</ol></div></section>')
        if s.get("latest"):
            out.append(f"""
<section class="sec sec--deep" style="{accent(a)}">
  <div class="wrap">
    <h2 class="sec__h">Latest uploads</h2>
    <ul class="vids">{"".join(vid_card(v, a, counts=False) for v in s["latest"])}</ul>
    <p class="more">{button("See every video on YouTube", yt_url(a) + "/videos", "ghost", ' rel="noopener"')}</p>
  </div>
</section>""")
    if bp:
        it = ITEM[a["id"] + "-blueprint"]
        inc = "".join(f"<li>{e(x)}</li>" for x in bp.get("includes", []))
        out.append(f"""
<section class="sec bp" id="blueprint" style="{accent(a)}">
  <div class="wrap bp__grid">
    <div class="bp__main">
      <p class="bp__k">The blueprint</p>
      <h2 class="sec__h">{e(bp["name"])}</h2>
      <p class="bp__pitch">{e(bp["pitch"])}</p>
      <p class="bp__for"><strong>For:</strong> {e(bp.get("for", ""))}</p>
    </div>
    <div class="bp__side">
      <h3>What you get</h3>
      <ul class="ticks">{inc}</ul>
      <div class="bp__buy">{price_html(it)}</div>
      <div class="btns">{buy_buttons(it)}</div>
      {bundle_line(a["id"])}
    </div>
  </div>
</section>""")
    return "".join(out)


def buy_attrs(it):
    """Labels a Buy button so the site can count which product was clicked, and at what price."""
    v = money(it.get("price_intl") or it.get("price", ""))
    return f' data-buy="{e(it["id"])}"' + (f' data-price="{v:g}"' if v else "")


def buy_buttons(it):
    st = item_state(it)
    if st == "free":
        return button(it.get("action_label", "Get it"), it.get("action_url", "#"), "a")
    if st == "apply":
        return button("Apply", "/contact/?want=" + it["id"], "b")
    if st == "live":
        href = it["gumroad"] + ("/" + it["launch_code"] if LAUNCH_ON and it.get("launch_code") else "")
        return button("Buy now", href, "a", ' rel="noopener"' + buy_attrs(it))
    return ('<span class="btn btn--off" aria-disabled="true">Opens soon</span>'
            + button("Tell me when it opens", "/contact/?want=" + it["id"], "ghost"))


def bundle_html(b):
    names = "".join(f'<li><a href="/{e(p["account"])}/">{e(p["name"])}</a> <span>{e(p["price_intl"])}</span></li>'
                    for p in b["parts"])
    was = (f'<span class="bundle__was"><s>{e(b["full"])}</s> You save {e(b["save"])} ({b["pct"]}%)</span>'
           if b["save"] and not (LAUNCH_ON and b.get("price_full")) else "")
    return (f'<article class="item bundle" id="{e(b["id"])}"><div class="item__head"><div><h2>{e(b["name"])}</h2>'
            f'<p class="item__from">{e(b["desc"])}</p></div><div class="bundle__price">{price_html(b)}{was}</div></div>'
            f'<ul class="bundle__list">{names}</ul><div class="btns">{buy_buttons(b)}</div>'
            '<p class="fine">By paying you agree to the <a href="/terms/">terms</a>. '
            'See <a href="/refunds/">cancellation and refunds</a> and <a href="/delivery/">delivery</a>.</p></article>')


def bundle_line(account_id):
    for b in BUNDLES:
        if account_id in b["accounts"]:
            extra = f', and save {e(b["save"])}' if b["save"] else ""
            return (f'<p class="bp__bundle">Or get <a href="/shop/#{e(b["id"])}">all {len(b["parts"])} blueprints '
                    f'for {e(b["price_intl"])}</a>{extra}.</p>')
    return ""


def shop_body():
    arts = []
    for it in ITEMS:
        acct = ACC.get(it.get("account"))
        tiers = ""
        if it.get("tiers"):
            tiers = '<table class="tiers"><tbody>' + "".join(
                f'<tr><th scope="row">{e(t["name"])}</th><td>{e(t["price"])}</td></tr>' for t in it["tiers"]
            ) + "</tbody></table>"
        inc = ('<ul class="ticks">' + "".join(f"<li>{e(x)}</li>" for x in it["includes"]) + "</ul>"
               if it.get("includes") else "")
        frm = (f'<p class="item__from">For the <a href="/{acct["id"]}/">{e(acct["name"])}</a> channel, '
               f'{e(acct.get("language", ""))}</p>' if acct else "")
        st = item_state(it)
        legal = ('<p class="fine">By paying you agree to the <a href="/terms/">terms</a>. '
                 'See <a href="/refunds/">cancellation and refunds</a> and <a href="/delivery/">delivery</a>.</p>'
                 if st in ("live", "soon") else "")
        style = f' style="{accent(acct)}"' if acct else ""
        arts.append(
            f'<article class="item" id="{e(it["id"])}"{style}><div class="item__head"><div><h2>{e(it["name"])}</h2>{frm}</div>'
            f'{price_html(it)}</div><p>{e(it["desc"])}</p>{inc}{tiers}<div class="btns">{buy_buttons(it)}</div>{legal}</article>')
    arts = [bundle_html(b) for b in BUNDLES] + arts
    if not arts:
        arts.append('<p class="muted">Nothing is on sale yet.</p>')
    split = any(i.get("price_in") != i.get("price_intl") for i in ITEMS + BUNDLES)
    region_toggle = """<div class="region" role="group" aria-label="Show prices for">
      <button type="button" data-region="in" aria-pressed="true">India, in ₹</button>
      <button type="button" data-region="intl" aria-pressed="false">Everywhere else, in $</button>
    </div>"""
    return f"""
<section class="page-head">
  <div class="wrap">
    <h1>Blueprints and prices</h1>
    <p>Everything we sell, with prices. Each blueprint is the system behind one of <a href="/#channels">our channels</a>.</p>
    {region_toggle if split else ""}
  </div>
</section>
<section class="sec sec--tight">
  <div class="wrap shop">{''.join(arts)}
    <aside class="paynote">
      <h2>How payment works</h2>
      <p>You pay through Gumroad, which sells to you on our behalf, shows the price in your own currency, adds any tax due where you live, and emails your download straight away. We never see your payment details.</p>
      <p>Custom work is paid by invoice after we send a written quote.</p>
    </aside>
  </div>
</section>"""


def contact_body():
    opts = ['<option value="">Choose one</option>']
    bps = [i for i in ITEMS if i.get("blueprint")]
    if bps:
        opts += ['<optgroup label="Blueprints">'] + [f'<option value="{e(i["id"])}">{e(i["name"])}</option>' for i in bps]
        opts += ['</optgroup>']
    others = [i for i in ITEMS if not i.get("blueprint")]
    if others:
        opts += ['<optgroup label="Shop">'] + [f'<option value="{e(i["id"])}">{e(i["name"])}</option>' for i in others]
        opts += ['</optgroup>']
    opts += [f'<option value="{e(p["id"])}">{e(p["name"])}</option>' for p in PIPES]
    opts += ['<option value="question">A question</option>']
    wa = (f'<button class="btn btn--b" type="submit" data-via="whatsapp">Send on WhatsApp</button>'
          if S.get("whatsapp") else "")
    accts = "".join(f'<li><a href="{e(a["platforms"][0]["url"])}" rel="noopener">{e(handle(a) or a["name"])}</a> '
                    f'({e(a["name"])})</li>' for a in ACCOUNTS if a.get("platforms"))
    return f"""
<section class="page-head">
  <div class="wrap">
    <h1>Contact us</h1>
    <p>Ask about a blueprint, or get told when one opens. We reply within one working day.</p>
  </div>
</section>
<section class="sec sec--tight">
  <div class="wrap contact">
    <form class="enq" id="enq" action="mailto:{e(S["email"])}" method="post" enctype="text/plain"
          data-email="{e(S["email"])}" data-wa="{e(S.get("whatsapp", ""))}">
      <label>What do you want?<select name="want" id="want">{''.join(opts)}</select></label>
      <label>Your name<input name="name" autocomplete="name" required></label>
      <label><span>Your channel <span class="muted">(a link, if you have one)</span></span><input name="link" inputmode="url"></label>
      <label>Message<textarea name="msg" rows="5" placeholder="What you want to make, in which language, and when you want to start."></textarea></label>
      <div class="btns"><button class="btn btn--a" type="submit" data-via="email">Send by email</button>{wa}</div>
      <p class="fine">This opens your email app{" or WhatsApp" if S.get("whatsapp") else ""} with the message filled in. Nothing is stored on this site.</p>
    </form>
    <div class="contact__side">
      <h2>Details</h2>
      {contact_lines()}
      <h2>Our channels</h2>
      <ul class="plain">{accts}</ul>
    </div>
  </div>
</section>"""


def prose(name):
    raw = (SRC / "pages" / f"{name}.html").read_text(encoding="utf-8")
    ctx = dict(S)
    ctx.update(contact_lines=contact_lines(), grievance=grievance(), tracking_policy=tracking_policy())
    return fill(raw, ctx, name)


# ---------- tracking ----------

T = DATA.get("tracking", {})


def tracking_on():
    return bool(T.get("ga4_id") or T.get("clarity_id"))


def tracking_html():
    """Config for site.js plus the cookie notice. Empty when no tracking ID is set, so the site stays tracker-free."""
    if not tracking_on():
        return ""
    cfg = {"ga4": T.get("ga4_id", ""), "clarity": T.get("clarity_id", ""), "consent": T.get("consent", "ask")}
    note = ""
    if cfg["consent"] != "off":
        note = ('<div class="consent" id="consent" role="region" aria-label="Cookie notice" hidden>'
                '<p>This site uses cookies to understand how it\'s used. <a href="/privacy/#tracking">Learn more</a></p>'
                '<div class="consent__btns"><button type="button" class="btn btn--a" data-consent="yes">Accept</button>'
                '<button type="button" class="btn btn--ghost" data-consent="no">Decline</button></div></div>')
    return f'<script type="application/json" id="track-cfg">{json.dumps(cfg)}</script>{note}'


def tracking_policy():
    if not tracking_on():
        return ("<p>Nothing on its own. This site has no cookies, no analytics, no ad trackers and no forms that store data. "
                "Our fonts and images are served from this site. Our host, GitHub Pages, may keep standard server logs "
                "(such as IP addresses) for security; see GitHub's privacy statement.</p>")
    tools = []
    if T.get("ga4_id"):
        tools.append("<strong>Google Analytics</strong> counts visits: which pages you open, how you arrived (for example an ad), "
                     "roughly where you are, your device and browser, and which buttons you click.")
    if T.get("clarity_id"):
        tools.append("<strong>Microsoft Clarity</strong> records how pages are used: clicks, taps, scrolling and mouse movement, "
                     "which we watch as replays and heatmaps. It hides anything typed into forms.")
    items = "".join(f"<li>{t}</li>" for t in tools)
    ask = (" They load only if you tap Accept on the cookie notice, and set cookies only then. "
           "To change your mind, clear this site's cookies and storage in your browser and the notice comes back."
           if T.get("consent", "ask") != "off" else "")
    return (f'<p id="tracking">We use these tools to see how visitors use the site, so we can improve it and our ads:</p>'
            f"<ul>{items}</ul><p>{ask.strip()} We don't see your name or email through them, and we don't sell this data. "
            "Google and Microsoft handle it under their own privacy policies and may store it outside India. "
            "Our host, GitHub Pages, may keep standard server logs (such as IP addresses) for security.</p>")


# ---------- writer ----------

def version():
    h = hashlib.sha1()
    for p in sorted((SRC / "assets").rglob("*.*")):
        if p.suffix in (".css", ".js"):
            h.update(p.read_bytes())
    return h.hexdigest()[:8]


VER = None


def write(slug, title, desc, body, nav=None, body_class=""):
    footer_accounts = "".join(f'<a href="/{a["id"]}/">{e(a["name"])}</a>' for a in ACCOUNTS)
    phone = f'<br><a href="tel:{e(S["phone"])}">{e(S["phone"])}</a>' if S.get("phone") else ""
    canonical = S["url"] + ("/" + slug + "/" if slug and slug != "404" else "/")
    ctx = dict(title=e(title), desc=e(desc), canonical=canonical, og_image=S["url"] + "/assets/img/og.jpg",
               version=VER, body_class=body_class, body=body, email=e(S["email"]), city=e(S["city"]),
               year=e(S["year"]), legal_name=e(S["legal_name"]), footer_accounts=footer_accounts,
               footer_phone=phone, tracking=tracking_html())
    for k in ("channels", "shop", "about", "contact"):
        ctx["nav_" + k] = ' aria-current="page"' if nav == k else ""
    out = OUT / "404.html" if slug == "404" else (OUT / slug / "index.html" if slug else OUT / "index.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(new_tab(fill(LAYOUT, ctx, "layout")), encoding="utf-8")
    return slug


def new_tab(page):
    """Links to other sites (YouTube, Instagram, payment pages) open in a new tab; links within this site stay put."""
    def fix(m):
        tag = m.group(0)
        if "target=" in tag:
            return tag
        tag = tag.replace(' rel="noopener"', "")
        return tag[:-1] + ' target="_blank" rel="noopener noreferrer">'
    return re.sub(r'<a\b[^>]*\bhref="https?://(?!(?:www\.)?' + re.escape(S["domain"]) + r')[^"]*"[^>]*>', fix, page)


def redirect(old, new):
    p = OUT / old
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f'<!doctype html><meta charset="utf-8"><title>Moved</title>'
                 f'<meta http-equiv="refresh" content="0; url={new}"><link rel="canonical" href="{S["url"]}{new}">'
                 f'<p>This page moved to <a href="{new}">{S["url"]}{new}</a>.</p>', encoding="utf-8")


def main():
    global VER
    VER = version()
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC / "assets", OUT / "assets")
    (OUT / "data").mkdir()
    (OUT / "data" / "stats.json").write_text(json.dumps(STATS, ensure_ascii=False), encoding="utf-8")
    slugs = [write("", "Axerio Automation: YouTube channels with live numbers, and the blueprints behind them",
                   "See our YouTube channels' live numbers, then buy the blueprint that runs any of them.",
                   home_body(), body_class="home")]
    for a in ACCOUNTS:
        slugs.append(write(a["id"], f'{a["name"]}: live numbers and blueprint | Axerio Automation',
                           a["summary"], channel_body(a), nav="channels", body_class="acctpage"))
    slugs.append(write("shop", "Blueprints and prices | Axerio Automation",
                       "Prices for every Axerio Automation blueprint, in rupees and dollars.", shop_body(), nav="shop"))
    slugs.append(write("contact", "Contact us | Axerio Automation",
                       "Email Axerio Automation about a blueprint or a question.", contact_body(), nav="contact"))
    pages = {
        "about": ("About us | Axerio Automation", "Who we are and how we run our channels.", "paper", "about"),
        "terms": ("Terms and conditions | Axerio Automation", "Terms for buying from Axerio Automation.", "paper", None),
        "privacy": ("Privacy policy | Axerio Automation", "What data we collect and how we use it.", "paper", None),
        "refunds": ("Cancellation and refund policy | Axerio Automation",
                    "How cancellations and refunds work, with timelines.", "paper", None),
        "delivery": ("Shipping and delivery policy | Axerio Automation",
                     "How and when you receive what you buy. Everything we sell is digital.", "paper", None),
    }
    for slug, (t, d, cls, nav) in pages.items():
        slugs.append(write(slug, t, d, prose(slug), nav=nav, body_class=cls))
    write("404", "Page not found | Axerio Automation", "This page doesn't exist.", prose("404"))
    for old, new in DATA.get("redirects", {}).items():
        if not old.startswith("_"):
            redirect(old, new)
    (OUT / "CNAME").write_text(S["domain"] + "\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {S['url']}/sitemap.xml\n", encoding="utf-8")
    urls = "".join(f"<url><loc>{S['url']}/{s + '/' if s else ''}</loc></url>" for s in slugs)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
        encoding="utf-8")

    for a in ACCOUNTS:
        if a.get("youtube") and not stat(a):
            WARN.append(f'No live numbers for "{a["id"]}" yet. Run tools/fetch_stats.py (needs YOUTUBE_API_KEY).')
    for it in ITEMS:
        if it["status"] == "soon" and not it.get("gumroad"):
            WARN.append(f'"{it["id"]}" has no payment link yet, so it shows "Opens soon".')
    print(f"Built {len(slugs)} pages + 404 into {OUT.relative_to(ROOT)}/ (assets v{VER})")
    for w in WARN:
        print("  ! " + w)


if __name__ == "__main__":
    main()
