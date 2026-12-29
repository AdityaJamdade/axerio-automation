// Axerio Automation: region prices, vote-bar reveal, enquiry form, and visit tracking that loads only after consent.
(function () {
  var doc = document.documentElement;
  doc.classList.add("js");

  // Prices: India (₹, Razorpay) or everywhere else ($, Gumroad). Guess from the time zone; remember a click.
  var KEY = "axerio-region";
  var saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) {}
  var tz = "";
  try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) {}
  var region = saved || (/Calcutta|Kolkata/.test(tz) ? "in" : "intl");

  function setRegion(r, remember) {
    region = r;
    doc.setAttribute("data-region", r);
    document.querySelectorAll("button[data-region]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-region") === r));
    });
    document.querySelectorAll(".region-inline").forEach(function (el) {
      el.textContent = (r === "in" ? "Prices in rupees for India. " : "Prices in dollars. ");
      var btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = r === "in" ? "Show dollar prices" : "Show rupee prices";
      btn.addEventListener("click", function () { setRegion(r === "in" ? "intl" : "in", true); });
      el.appendChild(btn);
    });
    if (remember) { try { localStorage.setItem(KEY, r); } catch (e) {} }
  }
  document.querySelectorAll("button[data-region]").forEach(function (b) {
    b.addEventListener("click", function () { setRegion(b.getAttribute("data-region"), true); });
  });
  setRegion(region, false);

  // Vote bars fill once when they scroll into view.
  var tallies = document.querySelectorAll(".tally");
  var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if ("IntersectionObserver" in window && !still) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
      });
    }, { threshold: 0.5 });
    tallies.forEach(function (t) { io.observe(t); });
  } else {
    tallies.forEach(function (t) { t.classList.add("in"); });
  }

  // Reels: each segment of the video opens a part with what viewers voted; the card follows along.
  document.querySelectorAll("[data-reel]").forEach(function (box) {
    var v = box.querySelector("video");
    var card = box.querySelector(".reel__card");
    var bars = box.querySelectorAll(".phone__bars b");
    var tpls = box.querySelectorAll("template");
    var cues = JSON.parse(box.querySelector(".reel__cues").textContent);
    var cur = 0, raf = 0;
    function at(t) { for (var i = cues.length - 2; i > 0; i--) { if (t >= cues[i]) return i; } return 0; }
    function show(i) {
      if (i === cur) return;
      cur = i;
      card.classList.remove("is-in");
      card.innerHTML = tpls[i].innerHTML;
      void card.offsetWidth;
      card.classList.add("is-in");
      var t = card.querySelector(".tally");
      if (t) setTimeout(function () { t.classList.add("in"); }, 80);
    }
    function frame() {
      var t = v.currentTime, i = at(t);
      show(i);
      bars.forEach(function (b, j) {
        var f = j < i ? 1 : j > i ? 0 : (t - cues[j]) / (cues[j + 1] - cues[j]);
        b.style.transform = "scaleX(" + Math.max(0, Math.min(1, f)) + ")";
      });
      if (!v.paused) raf = requestAnimationFrame(frame);
    }
    v.addEventListener("play", function () { cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); });
    v.addEventListener("seeked", frame);
    var first = card.querySelector(".tally");
    if (first) first.classList.add("in");
  });

  // Autoplaying videos: still for people who ask for less motion, paused when off screen.
  document.querySelectorAll("video[autoplay]").forEach(function (v) {
    if (still) { v.removeAttribute("autoplay"); v.pause(); v.controls = true; return; }
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (es) {
        es.forEach(function (en) { if (en.isIntersecting) { v.play().catch(function () {}); } else { v.pause(); } });
      }, { threshold: 0.2 }).observe(v);
    }
  });

  // Copy buttons: copy the text of the element they point at.
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    var label = btn.textContent;
    btn.addEventListener("click", function () {
      var src = document.getElementById(btn.getAttribute("data-copy"));
      if (!src || !navigator.clipboard) return;
      navigator.clipboard.writeText(src.textContent).then(function () {
        btn.textContent = "Copied";
        setTimeout(function () { btn.textContent = label; }, 2000);
      });
    });
  });

  // Enquiry form: builds an email or WhatsApp message. Nothing is sent to this site.
  var form = document.getElementById("enq");
  if (form) {
    var select = form.querySelector("#want");
    var want = new URLSearchParams(location.search).get("want");
    if (want && Array.prototype.some.call(select.options, function (o) { return o.value === want; })) {
      select.value = want;
    }
    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var via = (ev.submitter && ev.submitter.getAttribute("data-via")) || "email";
      var fd = new FormData(form);
      var what = select.value ? select.options[select.selectedIndex].text : "A general enquiry";
      var lines = ["Hi Axerio Automation,", "", "I'm interested in: " + what];
      if (fd.get("link")) lines.push("My brand or account: " + fd.get("link"));
      if (fd.get("msg")) lines.push("", String(fd.get("msg")));
      lines.push("", String(fd.get("name") || ""));
      var body = lines.join("\n");
      var wa = form.getAttribute("data-wa");
      if (via === "whatsapp" && wa) {
        window.location.href = "https://wa.me/" + wa + "?text=" + encodeURIComponent(body);
      } else {
        window.location.href = "mailto:" + form.getAttribute("data-email") +
          "?subject=" + encodeURIComponent("Enquiry: " + what) + "&body=" + encodeURIComponent(body);
      }
    });
  }
})();

// Live channel numbers: the page is built with the latest numbers; this re-reads /data/stats.json
// (refreshed every 3 hours by .github/workflows/stats.yml) so a cached page still shows fresh numbers.
(function () {
  function compact(n) {
    if (n === null || n === undefined) return "Hidden";
    if (n % 1 !== 0 && n < 1000) return n.toFixed(1);
    if (n < 10000) return Number(n).toLocaleString("en-US");
    var units = [[1e9, "B"], [1e6, "M"], [1e3, "K"]];
    for (var i = 0; i < units.length; i++) {
      if (n >= units[i][0]) {
        var v = n / units[i][0];
        return (v < 100 ? v.toFixed(1) : v.toFixed(0)).replace(/\.0$/, "") + units[i][1];
      }
    }
    return String(n);
  }
  function ago(iso) {
    var mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (!(mins >= 0)) return "";
    if (mins < 2) return "Updated just now";
    if (mins < 60) return "Updated " + mins + " minutes ago";
    var h = Math.round(mins / 60);
    if (h < 48) return "Updated " + h + (h === 1 ? " hour ago" : " hours ago");
    return "Updated " + Math.round(h / 24) + " days ago";
  }
  function paintAgo() {
    document.querySelectorAll("[data-updated]").forEach(function (el) {
      var t = ago(el.getAttribute("data-updated"));
      if (t) el.textContent = t;
    });
  }
  paintAgo();
  setInterval(paintAgo, 60000);

  var nodes = document.querySelectorAll("[data-ch][data-k]");
  if (!nodes.length || !window.fetch) return;
  fetch("/data/stats.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : null; }).then(function (s) {
    if (!s || !s.channels) return;
    var chans = Object.keys(s.channels).map(function (k) { return s.channels[k]; });
    function val(c, k) {
      if (k in c) return c[k];
      if (k === "best_views" && c.top && c.top[0]) return c.top[0].views;
      return undefined;
    }
    nodes.forEach(function (el) {
      var k = el.getAttribute("data-k"), id = el.getAttribute("data-ch"), v;
      if (id === "*") {
        var vals = chans.map(function (c) { return val(c, k); });
        if (!vals.length || vals.some(function (x) { return x === undefined || x === null; })) return;
        v = k === "best_views" ? Math.max.apply(null, vals) : vals.reduce(function (a, b) { return a + b; }, 0);
      } else {
        v = s.channels[id] ? val(s.channels[id], k) : undefined;
        if (v === undefined || (v === null && k !== "subs")) return;
      }
      el.textContent = compact(v);
      el.title = v === null ? "hidden by the channel" : Number(v).toLocaleString("en-US");
    });
    document.querySelectorAll("[data-updated]").forEach(function (el) { el.setAttribute("data-updated", s.updated); });
    paintAgo();
  }).catch(function () {});
})();

// Background stars and shapes. For people who ask for less motion they stay put: the stars only twinkle slowly,
// the shapes stand still, and there are no shooting stars.
(function(){var calm=!!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);
(function(){var c=document.getElementById('fx-stars'),x=c.getContext('2d'),W,H,s=[],m=[],d=Math.min(devicePixelRatio||1,2);
function size(){W=innerWidth;H=innerHeight;c.width=W*d;c.height=H*d;x.setTransform(d,0,0,d,0,0);s=[];for(var i=0;i<Math.round(W*H/9000);i++)s.push({x:Math.random()*W,y:Math.random()*H,r:Math.random()*1.4+.3,t:Math.random()*6.3,v:Math.random()*.15+.03,c:Math.random()<.2?'#FF5FD2':(Math.random()<.2?'#FFE66D':'#F7E9FF')})}
size();addEventListener('resize',size);var last=0;
function f(ts){x.clearRect(0,0,W,H);s.forEach(function(p){p.t+=calm?.012:.03;if(!calm)p.y+=p.v;if(p.y>H)p.y=0;x.globalAlpha=.35+.65*Math.abs(Math.sin(p.t));x.fillStyle=p.c;x.beginPath();x.arc(p.x,p.y,p.r,0,7);x.fill()});
if(!calm&&ts-last>2600){last=ts;m.push({x:Math.random()*W*.8+W*.2,y:Math.random()*H*.4,l:0})}
m=m.filter(function(q){q.l+=1;var px=q.x-q.l*9,py=q.y+q.l*4.5,g=x.createLinearGradient(px,py,px+120,py-60);g.addColorStop(0,'rgba(255,230,109,.95)');g.addColorStop(1,'rgba(255,95,210,0)');x.globalAlpha=Math.max(0,1-q.l/45);x.strokeStyle=g;x.lineWidth=2;x.beginPath();x.moveTo(px,py);x.lineTo(px+120,py-60);x.stroke();return q.l<45});
x.globalAlpha=1;requestAnimationFrame(f)}requestAnimationFrame(f)})();(function(){var f=document.getElementById('fx-shapes'),P=['<polygon points="50,6 94,90 6,90"/>','<circle cx="50" cy="50" r="42"/>','<rect x="10" y="10" width="80" height="80"/>','<path d="M50 8v84M8 50h84"/>'],C=['#FF5FD2','#7B5CFF','#FFE66D','#39FF9F'],h='';
for(var i=0;i<9;i++){var d=(Math.random()*18+16).toFixed(1);h+='<div class="sh" style="'+(calm?'bottom:auto;top:'+(Math.random()*90+4)+'%;':'')+'left:'+(Math.random()*96)+'%;--s:'+(Math.random()*44+22|0)+'px;--d:'+d+'s;--o:-'+(Math.random()*d).toFixed(1)+'s;color:'+C[i%4]+'"><svg viewBox="0 0 100 100" fill="none" stroke="currentColor" stroke-width="5">'+P[i%4]+'</svg></div>'}f.innerHTML=h})();})();
// Funny letters: now and then one random letter in a visible heading does a random trick inside its own box, then settles.
// Only one letter moves at a time; the next waits until it has finished.
// Only transform/opacity change, so nothing on the page moves or reflows. Paused while the tab is hidden,
// while the pointer is over that heading, or while text is selected. Off for people who ask for less motion.
(function () {
  if (!window.matchMedia || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  var TRICKS = ["coin", "flip", "spin", "upside", "pop", "squash", "thin", "nod", "ghost", "bob"];
  var heads = document.querySelectorAll(".hero__h, .sec__h, .ch__hd h3 a, .page-head h1, .ahero__h");
  heads.forEach(function (el) {
    var text = el.textContent, out = "";
    text.split(/(\s+)/).forEach(function (w) {
      if (!w || /^\s+$/.test(w)) { out += w; return; }
      out += '<span style="display:inline-block;white-space:nowrap">';
      for (var i = 0; i < w.length; i++) out += '<span class="sp">' + w[i] + "</span>";
      out += "</span>";
    });
    el.innerHTML = out;
    el.setAttribute("aria-label", text);
  });
  var hovered = null;
  heads.forEach(function (el) {
    el.addEventListener("pointerenter", function () { hovered = el; });
    el.addEventListener("pointerleave", function () { hovered = null; });
  });
  var lastTrick = "", recent = [];
  function onScreen(el) { var r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight && r.width > 0; }
  function pick(list) { return list[Math.random() * list.length | 0]; }
  function busy() { var s = window.getSelection && String(getSelection()); return document.hidden || (s && s.length); }
  function play() {
    if (busy()) return false;
    var letters = [].filter.call(document.querySelectorAll(".sp"), function (s) {
      var h = s.closest(".hero__h, .sec__h, .ch__hd h3 a, .page-head h1, .ahero__h");
      return /\S/.test(s.textContent) && h !== hovered && recent.indexOf(s) < 0 && !s.classList.contains("go") && onScreen(s);
    });
    if (!letters.length) return false;
    var s = pick(letters), trick;
    do { trick = pick(TRICKS); } while (trick === lastTrick);
    lastTrick = trick;
    recent.push(s); if (recent.length > 6) recent.shift();
    var cls = "t-" + trick;
    s.classList.add("go", cls);
    s.addEventListener("animationend", function done() {
      s.classList.remove("go", cls); s.removeEventListener("animationend", done); loop();
    });
    return true;
  }
  function loop() { setTimeout(function () { if (!play()) loop(); }, 1400 + Math.random() * 1800); }
  loop();
})();


// Visit tracking. Off unless content/data.json has a tracking ID; then nothing loads until the visitor taps Accept.
(function () {
  var el = document.getElementById("track-cfg");
  var cfg = {};
  try { cfg = el ? JSON.parse(el.textContent) : {}; } catch (e) {}

  // Ad tags (utm_*) from the landing page ride along to Gumroad, so its sales report shows which ad sold.
  var UTM = "axerio-utm", tags = "";
  try {
    var q = new URLSearchParams(location.search), keep = new URLSearchParams();
    q.forEach(function (v, k) { if (/^utm_/.test(k)) keep.set(k, v); });
    tags = keep.toString();
    if (tags) sessionStorage.setItem(UTM, tags); else tags = sessionStorage.getItem(UTM) || "";
  } catch (e) {}
  if (tags) {
    document.querySelectorAll('a[href*="gumroad.com"]').forEach(function (a) {
      try { var u = new URL(a.href); new URLSearchParams(tags).forEach(function (v, k) { u.searchParams.set(k, v); }); a.href = u.toString(); } catch (e) {}
    });
  }

  if (!cfg.ga4 && !cfg.clarity) return;
  var on = false;

  function load() {
    if (on) return;
    on = true;
    if (cfg.ga4) {
      window.dataLayer = window.dataLayer || [];
      window.gtag = function () { dataLayer.push(arguments); };
      gtag("js", new Date());
      gtag("config", cfg.ga4, { linker: { domains: ["axerioautomation.com", "axerioautomation.gumroad.com", "gumroad.com"] } });
      var g = document.createElement("script");
      g.async = true; g.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(cfg.ga4);
      document.head.appendChild(g);
    }
    if (cfg.clarity) {
      (function (c, l, a, r, i, t, y) {
        c[a] = c[a] || function () { (c[a].q = c[a].q || []).push(arguments); };
        t = l.createElement(r); t.async = 1; t.src = "https://www.clarity.ms/tag/" + i;
        y = l.getElementsByTagName(r)[0]; y.parentNode.insertBefore(t, y);
      })(window, document, "clarity", "script", cfg.clarity);
      window.clarity("consent");
    }
  }

  // One name per action, sent to both tools.
  function track(name, params) {
    if (!on) return;
    params = params || {};
    params.page = location.pathname;
    if (window.gtag) gtag("event", name, params);
    if (window.clarity) { clarity("event", name); if (params.product) clarity("set", "product", params.product); }
  }

  document.addEventListener("click", function (ev) {
    var a = ev.target.closest && ev.target.closest("a, button");
    if (!a) return;
    var href = a.getAttribute("href") || "";
    if (a.hasAttribute("data-buy")) {
      var v = parseFloat(a.getAttribute("data-price") || "0");
      track("buy_click", { product: a.getAttribute("data-buy"), value: v, currency: "USD" });
    } else if (/youtube\.com|youtu\.be/.test(href)) track("visit_youtube", { link: href });
    else if (/instagram\.com/.test(href)) track("visit_instagram", { link: href });
    else if (/^mailto:/.test(href)) track("email_click");
    else if (/\/contact\/\?want=/.test(href)) track("notify_click", { product: href.split("want=")[1] });
  }, true);
  document.addEventListener("submit", function () { track("contact_submit"); }, true);

  // Consent. The answer is kept so the notice doesn't come back on every page.
  var KEY = "axerio-consent", said = null;
  try { said = localStorage.getItem(KEY); } catch (e) {}
  if (cfg.consent === "off" || said === "yes") { load(); return; }
  var box = document.getElementById("consent");
  if (!box || said === "no") return;
  box.hidden = false;
  box.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-consent]");
    if (!b) return;
    var yes = b.getAttribute("data-consent") === "yes";
    try { localStorage.setItem(KEY, yes ? "yes" : "no"); } catch (e) {}
    box.hidden = true;
    if (yes) load();
  });
})();
