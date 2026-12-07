#!/usr/bin/env python3
"""Build axerioautomation.com: content/data.json + src/ -> docs/ (served by GitHub Pages).

Usage:  python tools/build.py
Then preview:  python -m http.server 8000 -d docs   ->  http://localhost:8000
Standard library only. Re-run after every change to data.json or src/.
"""
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "src", ROOT / "docs"
DATA = json.loads((ROOT / "content" / "data.json").read_text(encoding="utf-8"))
S = DATA["site"]
ACCOUNTS = [a for a in DATA["accounts"] if a.get("status") == "live"]
ACC = {a["id"]: a for a in ACCOUNTS}
PIPES = DATA["pipelines"]
PIPE = {p["id"]: p for p in PIPES}
ITEMS = [i for i in DATA["items"] if i.get("status") != "hidden"]
ITEM = {i["id"]: i for i in ITEMS}
LAYOUT = (SRC / "layout.html").read_text(encoding="utf-8")
WARN = []


def e(s):
    return html.escape(str(s or ""), quote=True)


def fill(tpl, ctx, where):
    def sub(m):
        k = m.group(1)
        if k not in ctx:
            sys.exit(f"Unknown token {{{{{k}}}}} in {where}")
        return str(ctx[k])
    return re.sub(r"\{\{(\w+)\}\}", sub, tpl)


# ---------- shared bits ----------

def contact_lines():
    rows = [("Business name", e(S["legal_name"])),
            ("Email", f'<a href="mailto:{e(S["email"])}">{e(S["email"])}</a>')]
    if S.get("phone"):
        rows.append(("Phone", f'<a href="tel:{e(S["phone"])}">{e(S["phone"])}</a>'))
    if S.get("whatsapp"):
        rows.append(("WhatsApp", f'<a href="https://wa.me/{e(S["whatsapp"])}">+{e(S["whatsapp"])}</a>'))
    rows.append(("Address", e(S["address"]) if S.get("address") else e(S["city"])))
    rows.append(("Hours", e(S["hours"])))
    return '<dl class="facts">' + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def grievance():
    who = e(S["grievance_officer"]) + ", " if S.get("grievance_officer") else ""
    return f'{who}Grievance Officer, {e(S["legal_name"])}, <a href="mailto:{e(S["email"])}">{e(S["email"])}</a>'


def status_label(it):
    st = item_state(it)
    return {"free": "Free", "soon": "Opens soon", "apply": "Apply", "live": "Buy now"}[st]


def item_state(it):
    if it["status"] == "soon" and (it.get("razorpay") or it.get("gumroad")):
        return "live"
    return it["status"]


def price_html(it, cls="price"):
    if it.get("tiers"):
        lo = next((t["price"] for t in it["tiers"] if t["price"].startswith("$")), "")
        return f'<span class="{cls}">From {e(lo)}</span>' if lo else ""
    a, b = it.get("price_in", ""), it.get("price_intl", "")
    if cls != "price" and it["status"] == "free":
        return f'<span class="{cls}"></span>'
    if a == b:
        return f'<span class="{cls}">{e(a)}</span>'
    return (f'<span class="{cls}"><span data-r="in">{e(a)}</span>'
            f'<span data-r="intl">{e(b)}</span></span>')


def title_case(w):
    return w[:1].upper() + w[1:].lower()


def latest_vote(acct):
    for p in reversed(acct.get("story", {}).get("parts", [])):
        if p["type"] == "vote" and p.get("winner"):
            w = p["winner"]
            lose = [o for o in p["options"] if o != w][0]
            return f'{title_case(w)} {p["pct"][w]}%, {title_case(lose)} {p["pct"][lose]}%'
    return ""


def vote_result(p):
    if p["type"] == "finale":
        return '<p class="won">The end of Season 1</p>'
    if p.get("open"):
        return ('<p class="live"><span class="live__dot" aria-hidden="true"></span>'
                'Voting now</p>')
    if p["type"] == "open":
        note = f' <span class="muted">({e(p["result_note"])})</span>' if p.get("result_note") else ""
        return f'<p class="won">You chose <strong>{e(p["result"])}</strong>{note}</p>'
    a, b = p["options"]
    pa, pb = p["pct"][a], p["pct"][b]
    w = p["winner"]

    def lab(o, pc, side):
        win = ' class="is-win"' if o == w else ""
        return f'<span{win} data-side="{side}">{e(title_case(o))} {pc}%</span>'
    return (f'<div class="tally" role="img" aria-label="{e(a)} {pa} percent, {e(b)} {pb} percent">'
            f'<div class="tally__labels">{lab(a, pa, "a")}{lab(b, pb, "b")}</div>'
            f'<div class="tally__bar"><i class="tally__a" style="--w:{pa}%"></i>'
            f'<i class="tally__b" style="--w:{pb}%"></i></div></div>')


def watch_links(p):
    out = []
    if p.get("instagram"):
        out.append(f'<a href="{e(p["instagram"])}" rel="noopener">Instagram</a>')
    if p.get("youtube"):
        out.append(f'<a href="{e(p["youtube"])}" rel="noopener">YouTube</a>')
    return '<p class="part__links">' + "".join(out) + "</p>" if out else ""


def part_card(p):
    return (f'<li class="part">'
            f'<img class="part__img" src="{e(p["img"])}" alt="Cover of Part {p["n"]}, {e(p["title"])}" '
            f'width="540" height="960" loading="lazy">'
            f'<div class="part__body"><p class="part__n">Part {p["n"]}, posted {e(p["posted"])}</p>'
            f'<h3 class="part__t">{e(p["title"])}</h3><p class="part__q">{e(p["question"])}</p>'
            f'{vote_result(p)}{watch_links(p)}</div></li>')


def locked_card(n, prev_title):
    return (f'<li class="part part--locked"><div class="part__lock" aria-hidden="true">{n}</div>'
            f'<div class="part__body"><p class="part__n">Part {n}</p>'
            f'<h3 class="part__t">Not written yet</h3>'
            f'<p class="part__q">The votes on the part before it decide what happens.</p></div></li>')


def stats_html(a):
    if not a.get("stats"):
        return ""
    return ('<dl class="stats">' + "".join(
        f'<div><dt>{e(s["label"])}</dt><dd>{e(s["value"])}</dd></div>' for s in a["stats"]) + "</dl>")


def platforms_text(a):
    names = [p["name"] for p in a.get("platforms", [])]
    return " and ".join(names) if len(names) < 3 else ", ".join(names[:-1]) + " and " + names[-1]


def button(label, href, kind="a", extra=""):
    return f'<a class="btn btn--{kind}" href="{e(href)}"{extra}>{e(label)}</a>'


def reel_card(acct, shows):
    st = acct["story"]
    if shows == 0:
        return (f'<p class="reel__k">{e(st["title"])}</p><p class="reel__hook">{e(st["hook"])}</p>'
                f'<p class="reel__s">{st["parts_total"]} parts. You vote on every one.</p>')
    p = next(x for x in st["parts"] if x["n"] == shows)
    return f'<p class="reel__k">Part {p["n"]}: {e(p["title"])}</p>{vote_result(p)}'


def reel_html(acct):
    reel = acct.get("reel")
    base = f'/assets/video/{acct["id"]}/'
    if not reel or not (SRC / "assets" / "video" / acct["id"] / "reel.mp4").exists():
        return ""
    cues, t = [0.0], 0.0
    for sgm in reel["segments"]:
        t += sgm["end"] - sgm["start"]
        cues.append(round(t, 3))
    cards = [reel_card(acct, sgm["shows"]) for sgm in reel["segments"]]
    bars = "".join("<i><b></b></i>" for _ in cards)
    tpls = "".join(f"<template>{c}</template>" for c in cards)
    return (f'<div class="reel" data-reel><div class="phone"><div class="phone__bars" aria-hidden="true">{bars}</div>'
            f'<video src="{base}reel.mp4" poster="{base}reel.jpg" autoplay muted loop playsinline preload="auto" '
            f'aria-label="Clips from {e(acct["name"])}: each part opens with what viewers voted"></video></div>'
            f'<div class="reel__card is-in" aria-live="polite">{cards[0]}</div>{tpls}'
            f'<script type="application/json" class="reel__cues">{json.dumps(cues)}</script></div>')


def ticker_html(acct):
    parts = acct.get("story", {}).get("parts", [])
    if not parts:
        return ""
    items = []
    for p in parts:
        if p.get("open"):
            items.append(f'<li><span class="tk__n">Part {p["n"]}</span><b class="tk__w">{e(p["title"])}</b>'
                         f'<span class="tk__live">voting now</span></li>')
        elif p["type"] == "finale":
            items.append(f'<li><span class="tk__n">Part {p["n"]}</span><b class="tk__w">{e(p["title"])}</b>'
                         f'<span class="tk__up">season ends</span></li>')
        elif p["type"] == "open":
            items.append(f'<li><span class="tk__n">Part {p["n"]}</span><b class="tk__w">{e(p["result"])}</b>'
                         f'<span class="tk__up">top comment</span></li>')
        else:
            items.append(f'<li><span class="tk__n">Part {p["n"]}</span><b class="tk__w">{e(title_case(p["winner"]))}</b>'
                         f'<span class="tk__up">▲ {p["pct"][p["winner"]]}%</span></li>')
    ul = "".join(items)
    return (f'<section class="ticker" aria-label="{e(acct["name"])} vote results">'
            f'<a class="ticker__tab" href="/{acct["id"]}/">{e(acct["name"])} votes</a>'
            f'<div class="ticker__view"><div class="ticker__track"><ul>{ul}</ul>'
            f'<ul aria-hidden="true">{ul}</ul></div></div></section>')


# ---------- page bodies ----------

def home_body():
    lead = ACCOUNTS[0] if ACCOUNTS else None
    lv = latest_vote(lead) if lead else ""
    reel = reel_html(lead) if lead else ""
    ticker = ticker_html(lead) if lead else ""
    note = (f'<p class="vote__note">Every {e(lead["name"])} part ended with a choice like this one. '
            f'The last result: <strong>{lv}</strong>.</p>') if lv else ""

    cards = []
    for a in ACCOUNTS:
        parts = a.get("story", {}).get("parts", [])[:6]
        strip = "".join(f'<img src="{e(p["img"])}" alt="" width="540" height="960" loading="lazy">' for p in parts)
        strip = (f'<a class="acct__strip" href="/{a["id"]}/" tabindex="-1" aria-hidden="true">{strip}</a>'
                 if strip else "")
        pipe = PIPE.get(a.get("pipeline"))
        runs = (f'Runs on the <a href="#pipe-{e(pipe["id"])}">{e(pipe["name"].lower())}</a> pipeline. '
                if pipe and pipe["id"] != "custom" else "")
        when = f'Numbers as of {e(a["stats_date"])}.' if a.get("stats_date") else ""
        logo = f'<img src="{e(a["logo"])}" alt="" width="64" height="64">' if a.get("logo") else ""
        cards.append(
            f'<article class="acct">{strip}<div class="acct__body">'
            f'<div class="acct__id">{logo}<div><h3>{e(a["name"])}</h3>'
            f'<p>{e(a["handle"])} on {e(platforms_text(a))}</p></div></div>'
            f'<p class="acct__sum">{e(a["summary"])}</p>{stats_html(a)}'
            f'<p class="acct__meta">{runs}{when}</p>'
            f'{button("See " + a["name"], "/" + a["id"] + "/")}</div></article>')
    cards.append('<article class="acct acct--next"><div class="acct__body">'
                 '<h3>Your account could be next</h3>'
                 '<p>Every pipeline here started as one of our own accounts. '
                 'We can run the same one for your brand.</p>'
                 + button("See the pipelines", "#pipelines", "ghost") + '</div></article>')

    pipes = []
    for p in PIPES:
        proof = ACC.get(p.get("proof"))
        proof_html = (f'<p class="pipe__proof">See it running: <a href="/{proof["id"]}/">{e(proof["name"])}</a></p>'
                      if proof else "")
        inc = ("<h4>What you get</h4><ul>" + "".join(f"<li>{e(x)}</li>" for x in p["includes"]) + "</ul>"
               if p["includes"] else "")
        pipes.append(
            f'<article class="pipe" id="pipe-{e(p["id"])}"><div class="pipe__main">'
            f'<h3>{e(p["name"])}</h3><p class="pipe__for">{e(p["for"])}</p><p>{e(p["makes"])}</p>{proof_html}</div>'
            f'<div class="pipe__side">{inc}<h4>What we need from you</h4><p>{e(p["you_give"])}</p>'
            f'<p class="pipe__price">{e(p["price"])}</p>'
            f'{button("Choose this pipeline", "/contact/?want=" + p["id"], "b")}</div></article>')

    rows = []
    for it in ITEMS:
        acct = ACC.get(it.get("account"))
        rows.append(
            f'<li><a class="row" href="/shop/#{e(it["id"])}"><span class="row__name">{e(it["name"])}</span>'
            f'<span class="row__acct">{e(acct["name"]) if acct else ""}</span>'
            f'{price_html(it, "row__price")}<span class="row__status s-{item_state(it)}">{status_label(it)}</span></a></li>')

    return f"""
<section class="hero">
  <div class="wrap">
    <div class="hero__top">
      <div class="hero__copy">
        <h1 class="hero__h">We run accounts. You can buy the engine behind any of them.</h1>
        <p class="hero__p">Axerio Automation builds content accounts on AI pipelines: story, art, voice, captions, posting and the numbers. See what we run, then pick a pipeline or one thing you want.</p>
      </div>
      {reel}
    </div>
    <div class="vote" role="group" aria-label="Where do you want to go?">
      <a class="vote__opt vote__opt--a" href="#work"><span class="vote__key" aria-hidden="true">A</span><span class="vote__label">Show me the accounts</span><span class="vote__sub">What we run, with real numbers</span></a>
      <span class="vote__or" aria-hidden="true"><b>or</b></span>
      <a class="vote__opt vote__opt--b" href="#pipelines"><span class="vote__key" aria-hidden="true">B</span><span class="vote__label">I want one for my brand</span><span class="vote__sub">Pipelines and prices</span></a>
    </div>
    {note}
  </div>
</section>
{ticker}
<section class="sec" id="work">
  <div class="wrap">
    <h2 class="sec__h">Accounts we run</h2>
    <p class="sec__lede">Live accounts with real numbers. Each one runs on a pipeline you can buy.</p>
    <div class="accts">{''.join(cards)}</div>
  </div>
</section>
<section class="sec sec--deep" id="pipelines">
  <div class="wrap">
    <h2 class="sec__h">Pipelines you can buy</h2>
    <p class="sec__lede">A pipeline is the whole process behind one of our accounts. We run it for your brand or your account, from the first idea to the daily post.</p>
    <div class="pipes">{''.join(pipes)}</div>
  </div>
</section>
<section class="sec" id="one-thing">
  <div class="wrap">
    <h2 class="sec__h">Or buy one thing</h2>
    <p class="sec__lede">Smaller items from our accounts. <span class="region-inline"></span></p>
    <ul class="rows">{''.join(rows)}</ul>
    <p class="more">{button("Open the shop", "/shop/", "ghost")}</p>
  </div>
</section>
<section class="sec sec--deep">
  <div class="wrap">
    <h2 class="sec__h">How buying works</h2>
    <ol class="steps">
      <li><h3>Pick</h3><p>Choose a pipeline, or one item from the shop.</p></li>
      <li><h3>Talk</h3><p>For pipelines we talk on email or WhatsApp, then send a written quote with dates. Shop items skip this step.</p></li>
      <li><h3>Pay</h3><p>Through a Razorpay link in India (UPI, cards, netbanking) or Gumroad everywhere else.</p></li>
      <li><h3>Get it</h3><p>We deliver on the dates in the quote. <a href="/refunds/">Refund terms</a> are clear before you pay.</p></li>
    </ol>
  </div>
</section>"""


def account_body(a):
    plats = "".join(button(p["name"], p["url"], "a" if i == 0 else "ghost", ' rel="noopener"')
                    for i, p in enumerate(a.get("platforms", [])))
    latest = a.get("story", {}).get("parts", [])[-3:]
    if latest:
        head_img = ('<div class="stack" aria-hidden="true">' + "".join(
            f'<img src="{e(p["img"])}" alt="" width="540" height="960">' for p in latest) + '</div>')
    else:
        head_img = f'<img class="ahero__img" src="{e(a["hero"])}" alt="" width="720" height="720">' if a.get("hero") else ""
    title = (f'<h1 class="ahero__h"><img src="{e(a["wordmark"])}" alt="{e(a["name"])}" width="900" height="352"></h1>'
             if a.get("wordmark") else f'<h1 class="ahero__h">{e(a["name"])}</h1>')
    out = [f"""
<section class="ahero">
  <div class="wrap ahero__grid">
    <div>
      {title}
      <p class="ahero__tag">{e(a["tagline"])}</p>
      <p class="ahero__p">{e(a["summary"])}</p>
      <div class="btns">{plats}</div>
      <p class="muted small">{e(a["handle"])}. Started {e(a.get("started", ""))}. An Axerio Automation production.</p>
    </div>
    {head_img}
  </div>
</section>"""]
    st = a.get("story")
    if st:
        parts = st["parts"]
        cards = "".join(part_card(p) for p in parts)
        live = [p for p in parts if p.get("open")]
        now = ""
        if live:
            p = live[-1]
            links = "".join(button(lbl, p[k], "a" if i == 0 else "ghost", ' rel="noopener"') for i, (lbl, k) in
                            enumerate([(lbl, k) for lbl, k in (("Watch on Instagram", "instagram"),
                                                                ("Watch on YouTube", "youtube")) if p.get(k)]))
            if not p.get("instagram") and a.get("platforms"):
                links += button("Open @" + a["handle"].lstrip("@"), a["platforms"][0]["url"], "ghost", ' rel="noopener"')
            clip = a.get("reel", {}).get("clip")
            vbase = f'/assets/video/{a["id"]}/'
            media = (f'<video src="{vbase}clip.mp4" poster="{vbase}clip.jpg" autoplay muted loop playsinline '
                     f'preload="metadata" aria-label="Opening of Part {p["n"]}"></video>'
                     if clip and clip.get("part") == p["n"] and (SRC / "assets" / "video" / a["id"] / "clip.mp4").exists()
                     else f'<img src="{e(p["img"])}" alt="" width="540" height="960">')
            now = (f'<div class="now">{media}'
                   f'<div><p class="live"><span class="live__dot" aria-hidden="true"></span>Voting now</p>'
                   f'<h3>Part {p["n"]}: {e(p["title"])}</h3><p>{e(p["question"])}</p>'
                   f'<div class="btns">{links}</div><p class="muted small">New here? Start with Part 1 below.</p></div></div>')
        cards += "".join(locked_card(n, "") for n in range(len(parts) + 1, st["parts_total"] + 1))
        done = len(parts) >= st["parts_total"]
        kicker = (f'{e(st["title"])}: all {st["parts_total"]} parts, finished' if done
                  else f'Now playing: {e(st["title"])}, {len(parts)} of {st["parts_total"]} parts out')
        how = ('<ol class="how"><li><span>One part went up <strong>every morning</strong>.</span></li>'
               '<li><span>Viewers <strong>commented</strong> their pick within about 23 hours.</span></li>'
               '<li><span><strong>The majority</strong> wrote the next part.</span></li></ol>' if done else
               '<ol class="how"><li><span><strong>Watch</strong> today\'s part.</span></li>'
               '<li><span><strong>Comment</strong> your pick before the vote closes, about 23 hours later.</span></li>'
               '<li><span><strong>The majority</strong> writes the next part.</span></li></ol>')
        out.append(f"""
<section class="sec" id="story">
  <div class="wrap">
    <p class="kicker">{kicker}</p>
    <h2 class="story__hook">{e(st["hook"])}</h2>
    <p class="sec__lede">{e(st["premise"])}</p>
    {how}
    {now}<ol class="parts">{cards}</ol>
  </div>
</section>""")
    if a.get("cast"):
        cast = "".join(f'<li><img src="{e(c["img"])}" alt="{e(c["name"])}" width="480" height="720" loading="lazy">'
                       f'<h3>{e(c["name"])}</h3><p>{e(c["line"])}</p></li>' for c in a["cast"])
        out.append(f'<section class="sec sec--deep"><div class="wrap"><h2 class="sec__h">The cast</h2>'
                   f'<ul class="cast">{cast}</ul></div></section>')
    offers = [ITEM[i] for i in a.get("offers", []) if i in ITEM]
    if offers:
        rows = "".join(
            f'<li><a class="row" href="/shop/#{e(it["id"])}"><span class="row__name">{e(it["name"])}</span>'
            f'<span class="row__acct"></span>{price_html(it, "row__price")}'
            f'<span class="row__status s-{item_state(it)}">{status_label(it)}</span></a></li>' for it in offers)
        pipe = PIPE.get(a.get("pipeline"))
        pipe_line = (f'<p class="more">Want a series like this for your brand? '
                     f'{button("See the " + pipe["name"].lower() + " pipeline", "/#pipe-" + pipe["id"], "b")}</p>'
                     if pipe and pipe["id"] != "custom" else "")
        out.append(f'<section class="sec"><div class="wrap"><h2 class="sec__h">Work with {e(a["name"])}</h2>'
                   f'<ul class="rows">{rows}</ul>{pipe_line}</div></section>')
    return "".join(out)


def shop_body():
    arts = []
    for it in ITEMS:
        acct = ACC.get(it.get("account"))
        st = item_state(it)
        tiers = ""
        if it.get("tiers"):
            tiers = '<table class="tiers"><tbody>' + "".join(
                f'<tr><th scope="row">{e(t["name"])}</th><td>{e(t["price"])}</td></tr>' for t in it["tiers"]
            ) + "</tbody></table>"
        dm = acct.get("dm") if acct else ""
        if st == "free":
            act = button(it.get("action_label", "Get it"), it.get("action_url", "#"), "a")
        elif st == "apply":
            act = button("Apply", "/contact/?want=" + it["id"], "b")
        elif st == "live":
            rz, gr = it.get("razorpay"), it.get("gumroad")
            act = (button("Pay with UPI or card", rz, "a", ' data-r="in" rel="noopener"') if rz
                   else '<span class="btn btn--off" data-r="in" aria-disabled="true">Opens soon in India</span>')
            act += (button("Buy now", gr, "a", ' data-r="intl" rel="noopener"') if gr
                    else '<span class="btn btn--off" data-r="intl" aria-disabled="true">Opens soon outside India</span>')
        else:
            act = '<span class="btn btn--off" aria-disabled="true">Opens soon</span>'
            if dm:
                act += button("Tell me when it opens", dm, "ghost", ' rel="noopener"')
        frm = f'<p class="item__from">From <a href="/{acct["id"]}/">{e(acct["name"])}</a></p>' if acct else ""
        legal = ('<p class="fine">By paying you agree to the <a href="/terms/">terms</a>. '
                 'See <a href="/refunds/">cancellation and refunds</a> and <a href="/delivery/">delivery</a>.</p>'
                 if st in ("live", "soon") else "")
        arts.append(
            f'<article class="item" id="{e(it["id"])}"><div class="item__head"><div><h2>{e(it["name"])}</h2>{frm}</div>'
            f'{price_html(it)}</div><p>{e(it["desc"])}</p>{tiers}<div class="btns">{act}</div>{legal}</article>')
    return f"""
<section class="page-head">
  <div class="wrap">
    <h1>Shop and prices</h1>
    <p>Everything we sell, with prices. For a full pipeline, see <a href="/#pipelines">pipelines</a>.</p>
    <div class="region" role="group" aria-label="Show prices for">
      <button type="button" data-region="in" aria-pressed="true">India, in ₹</button>
      <button type="button" data-region="intl" aria-pressed="false">Everywhere else, in $</button>
    </div>
  </div>
</section>
<section class="sec sec--tight">
  <div class="wrap shop">{''.join(arts)}
    <aside class="paynote">
      <h2>How payment works</h2>
      <p>In India you pay through Razorpay: UPI, cards or netbanking. Everywhere else you pay through Gumroad, which acts as the seller and handles sales tax. We never see your card or UPI details.</p>
      <p>Cameos and pipelines are paid by invoice after we accept your application or send a quote.</p>
    </aside>
  </div>
</section>"""


def contact_body():
    opts = ['<option value="">Choose one</option>', '<optgroup label="Pipelines">']
    opts += [f'<option value="{e(p["id"])}">{e(p["name"])}</option>' for p in PIPES]
    opts += ['</optgroup><optgroup label="Shop">']
    opts += [f'<option value="{e(i["id"])}">{e(i["name"])}</option>' for i in ITEMS]
    opts += ['</optgroup><option value="question">A question</option>']
    wa = (f'<button class="btn btn--b" type="submit" data-via="whatsapp">Send on WhatsApp</button>'
          if S.get("whatsapp") else "")
    accts = "".join(f'<li><a href="{e(a["platforms"][0]["url"])}" rel="noopener">{e(a["handle"])}</a> '
                    f'({e(a["name"])})</li>' for a in ACCOUNTS if a.get("platforms"))
    return f"""
<section class="page-head">
  <div class="wrap">
    <h1>Contact us</h1>
    <p>Tell us what you want. We reply within one working day.</p>
  </div>
</section>
<section class="sec sec--tight">
  <div class="wrap contact">
    <form class="enq" id="enq" action="mailto:{e(S["email"])}" method="post" enctype="text/plain"
          data-email="{e(S["email"])}" data-wa="{e(S.get("whatsapp", ""))}">
      <label>What do you want?<select name="want" id="want">{''.join(opts)}</select></label>
      <label>Your name<input name="name" autocomplete="name" required></label>
      <label><span>Your brand or account <span class="muted">(a link is best)</span></span><input name="link" inputmode="url"></label>
      <label>Message<textarea name="msg" rows="5" placeholder="What you want to make, where it will be posted, and when you need it."></textarea></label>
      <div class="btns"><button class="btn btn--a" type="submit" data-via="email">Send by email</button>{wa}</div>
      <p class="fine">This opens your email app{" or WhatsApp" if S.get("whatsapp") else ""} with the message filled in. Nothing is stored on this site.</p>
    </form>
    <div class="contact__side">
      <h2>Details</h2>
      {contact_lines()}
      <h2>Our accounts</h2>
      <ul class="plain">{accts}</ul>
    </div>
  </div>
</section>"""


def prose(name):
    raw = (SRC / "pages" / f"{name}.html").read_text(encoding="utf-8")
    ctx = dict(S)
    ctx.update(contact_lines=contact_lines(), grievance=grievance(),
               master_prompt=e((ROOT / "content" / "master_prompt.txt").read_text(encoding="utf-8").strip()))
    return fill(raw, {k: (v if k in ("contact_lines", "grievance") else v) for k, v in ctx.items()}, name)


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
               footer_phone=phone)
    for k in ("work", "pipelines", "shop", "contact"):
        ctx["nav_" + k] = ' aria-current="page"' if nav == k else ""
    out = OUT / "404.html" if slug == "404" else (OUT / slug / "index.html" if slug else OUT / "index.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(fill(LAYOUT, ctx, "layout"), encoding="utf-8")
    return slug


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
    slugs = [write("", "Axerio Automation: content accounts and the AI pipelines behind them",
                   "We run content accounts on AI pipelines. See the accounts, then buy the pipeline or one item.",
                   home_body(), body_class="home")]
    for a in ACCOUNTS:
        slugs.append(write(a["id"], f'{a["name"]}: {a["tagline"]}', a["summary"], account_body(a),
                           nav="work", body_class="acctpage"))
    slugs.append(write("shop", "Shop and prices | Axerio Automation",
                       "Prices for everything Axerio Automation sells, in rupees and dollars.", shop_body(), nav="shop"))
    slugs.append(write("contact", "Contact us | Axerio Automation",
                       "Email or WhatsApp Axerio Automation about a pipeline, a cameo or a question.", contact_body(),
                       nav="contact"))
    pages = {
        "prompt": ("The MOB PLOT master prompt, free | Axerio Automation",
                   "The prompt behind MOB PLOT. Write your own vote-driven story series in Claude or ChatGPT.", ""),
        "about": ("About us | Axerio Automation", "Who we are and how we make our accounts.", "paper"),
        "terms": ("Terms and conditions | Axerio Automation", "Terms for buying from Axerio Automation.", "paper"),
        "privacy": ("Privacy policy | Axerio Automation", "What data we collect and how we use it.", "paper"),
        "refunds": ("Cancellation and refund policy | Axerio Automation",
                    "How cancellations and refunds work, with timelines.", "paper"),
        "delivery": ("Shipping and delivery policy | Axerio Automation",
                     "How and when you receive what you buy. Everything we sell is digital.", "paper"),
    }
    for slug, (t, d, cls) in pages.items():
        slugs.append(write(slug, t, d, prose(slug), body_class=cls))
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

    for k, why in [("address", "Razorpay needs a full business address on the Contact page."),
                   ("phone", "Razorpay needs a phone number on the Contact page."),
                   ("grievance_officer", "India's DPDP rules expect a named contact for privacy complaints.")]:
        if not S.get(k):
            WARN.append(f"site.{k} is empty. {why}")
    for it in ITEMS:
        if it["status"] == "soon" and not (it.get("razorpay") or it.get("gumroad")):
            WARN.append(f'Item "{it["id"]}" has no payment link yet, so it shows "Opens soon".')
    print(f"Built {len(slugs)} pages + 404 into {OUT.relative_to(ROOT)}/ (assets v{VER})")
    for w in WARN:
        print("  ! " + w)


if __name__ == "__main__":
    main()
