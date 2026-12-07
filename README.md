# axerioautomation.com

The Axerio Automation site: a portfolio of the accounts we run, the pipelines behind them, and a shop.

```
content/data.json   ← everything on the site: business details, accounts, pipelines, shop items
src/layout.html     ← header and footer shared by every page
src/pages/*.html    ← prose pages (about, policies, prompt, 404)
src/assets/         ← css, js, fonts (self-hosted), images
tools/build.py      ← turns content + src into docs/ (Python 3, no installs)
docs/               ← the built site. GitHub Pages serves this folder. Don't edit by hand.
```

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

### Add an account
Copy the `example-next-account` block in `accounts`, give it a new `id` (this becomes the URL, e.g. `/clinicdesk/`), fill it in, set `"status": "live"`. Put its images in `src/assets/img/<id>/`. Story accounts can add a `story` block like MOB PLOT's; the page then shows the parts, the votes and a "Voting now" callout.

### Add a pipeline
Add an entry to `pipelines`. Set `proof` to the account id that shows it running. The "Choose this pipeline" button opens the contact form with it pre-selected.

### Open a shop item for payment (the checkout)
Create a Razorpay Payment Page or Payment Link (India) and/or a Gumroad product (everywhere else), then paste the links into the item's `razorpay` / `gumroad` fields. Rebuild. The "Opens soon" button becomes a buy button by itself. Visitors in India see rupee prices; everyone else sees dollars, and they can switch.

### Daily MOB PLOT update
In `accounts → mobplot → story → parts`: set the finished part's `pct` and `winner` (or `result` for open votes), remove its `"open": true`, and add the new part with `"open": true`. Update `stats` and `stats_date` when the numbers change.

To put the new part in the homepage reel: add a segment to `reel.segments` (the first few seconds of the new part's video, where it shows what people voted; `shows` = the part whose result appears), point `reel.clip` at the open part, then run `python tools/make_reel.py mobplot` (needs ffmpeg) before the build.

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
