// Axerio Automation: region prices, vote-bar reveal, enquiry form. No tracking, no storage beyond the price region.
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
