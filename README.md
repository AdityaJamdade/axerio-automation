# axerioautomation.com

The Axerio Automation site: our YouTube channels with live numbers, and the blueprint behind each one.

```
content/data.json     <- the channels, their blueprints and business details (edit this)
content/stats.json    <- live YouTube numbers, written by tools/fetch_stats.py (don't edit)
content/history.json  <- one snapshot a day per channel, for the growth charts (don't edit)
src/layout.html       <- header and footer shared by every page
src/pages/*.html      <- prose pages (about, policies, 404)
src/assets/           <- css, js, fonts (self-hosted), images
tools/build.py        <- turns content + src into docs/ (Python 3, no installs)
tools/fetch_stats.py  <- pulls the numbers from the YouTube Data API (needs YOUTUBE_API_KEY)
docs/                 <- the built site. GitHub Pages serves this folder. Don't edit by hand.
```

## Live numbers

`.github/workflows/stats.yml` is scheduled every hour (GitHub often starts scheduled runs late, so expect gaps of a few hours): it fetches every live channel's numbers, rebuilds the site and commits `content/stats.json`, `content/history.json` and `docs/`. The pages also re-read `/data/stats.json` in the browser, so a cached page still shows the latest numbers.

One-time setup:
1. Get a YouTube Data API v3 key (Google Cloud console -> APIs & Services -> enable "YouTube Data API v3" -> Credentials -> Create API key; restrict it to that API).
2. Repo Settings -> Secrets and variables -> Actions -> New repository secret: `YOUTUBE_API_KEY`.
3. Repo Settings -> General -> Default branch: `site-v3` (scheduled workflows only run from the default branch).
4. Actions tab -> "Update channel numbers" -> Run workflow, to fill the numbers right away.

### Add a channel
Copy the `example-next-channel` block in `accounts`, give it a new `id` (this becomes the URL, e.g. `/my-channel/`), set its `youtube.handle` (or `channel_id`), language, niche, colours (`accent`, `accent_2`) and blueprint, then set `"status": "live"`. Its numbers appear on the next update.

### Open a blueprint for payment
Paste a Razorpay Payment Link and/or Gumroad link into the channel's `blueprint.razorpay` / `blueprint.gumroad`, and set `price_in` / `price_intl`. Rebuild. "Opens soon" becomes a buy button by itself.

## Edit on github.com (from your phone too)

Once Settings -> Pages -> Source is set to "GitHub Actions", every change pushed to the `site-v3` branch rebuilds and publishes the site in about a minute (`.github/workflows/pages.yml`).

Edit the content directly: https://github.com/AdityaJamdade/axerio-automation/edit/site-v3/content/data.json
Press "Commit changes". Check progress under the repo's Actions tab. If the JSON has a mistake (a missing comma or quote), the run fails and the live site stays on the last good version; the red run shows the line.

If you edit on github.com and then work on this folder, run `git pull` first.

## Change something

1. Edit `content/data.json` (or a file in `src/`).
2. `python tools/build.py`. It lists anything missing, such as the address Razorpay needs.
3. Preview: `python -m http.server 8000 -d docs`, then open http://localhost:8000
4. Commit and push. The site updates in about a minute.

## Go live (one time, about 10 minutes)

The domain already points at GitHub Pages through the `AdityaJamdade/axerio-automation` repo (the old site, in `business 1.0/axerio-deploy`). Safest switch, with an instant rollback:

```
git remote add origin https://github.com/AdityaJamdade/axerio-automation.git
git push origin main:site-v3
```
Then on GitHub: repo → Settings → Pages → Branch: `site-v3`, folder: `/docs` → Save. Tick "Enforce HTTPS".
To roll back, switch the branch back to the old one.

## Before you apply to Razorpay

Razorpay checks the website for these pages, all linked in the footer: About us, Contact us, Pricing (Shop), Terms, Privacy, Cancellation and refunds, Shipping and delivery. Before submitting:

- [ ] Fill `site.address` (full address), `site.phone` and `site.grievance_officer` in `data.json`.
- [ ] Set `site.legal_name` to the name on your PAN/GST registration if "Axerio Automation" isn't registered.
- [ ] Make sure `hello@axerioautomation.com` receives mail (the old site used `phase-one@`). Change `site.email` if needed.
- [ ] Optional: add `site.whatsapp` (country code + number, digits only, e.g. `919800000000`) to get a WhatsApp button on the contact form.
- [ ] Have a CA or lawyer read the policy pages once. They were written for this business but not by a lawyer.
