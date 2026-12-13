/* Filters and sorting for the incident table of docs/incidents.md (the table is written by scripts/build_docs.py).
   Each row carries its data in data-* attributes: date, severity level (0 = not rated, 1 Hazard to 5 Severe), vendor,
   evidence code, replication status (rep, none, not) and scenario keys. Without this script the page shows the plain table, newest first. The filters live in the
   query string (?title=…&vendor=…), so a filtered view can be shared; #m-YYYY-MM (the month calendar) selects a month.
   The title filter is "title" in the address, not "q": the theme opens its site search for ?q=. */
(function () {
  "use strict";
  var table = document.getElementById("inc-table");
  var host = document.getElementById("inc-filters");
  if (!table || !host || !table.tBodies.length) return;
  var tbody = table.tBodies[0];
  var EV = JSON.parse(host.getAttribute("data-ev-labels") || "{}");
  var ST = JSON.parse(host.getAttribute("data-st-labels") || "{}");
  var ST_ORDER = ["rep", "none", "not"];
  var FIELDS = ["q", "sev", "vendor", "ev", "st", "sc", "from", "to"];
  var SEV = {"5": "5 Severe", "4": "4 High or more", "3": "3 Medium or more", "2": "2 Low or more", "1": "1 Hazard only"};
  var PARAM = {q: "title"};          // field -> query-string key, where they differ

  var rows = Array.prototype.map.call(tbody.rows, function (tr, i) {
    var d = tr.getAttribute("data-date") || "";
    var title = tr.getAttribute("data-title") || tr.cells[2].textContent;
    return {
      tr: tr, i: i, date: d,
      start: d.length === 4 ? d + "-01-01" : d.length === 7 ? d + "-01" : d,
      end: d.length === 4 ? d + "-12-31" : d.length === 7 ? d + "-31" : d,
      title: title.toLowerCase(),
      vendorRaw: tr.getAttribute("data-vendor") || "",
      vendor: (tr.getAttribute("data-vendor") || "").toLowerCase(),
      ev: tr.getAttribute("data-ev") || "",
      evText: tr.cells[4].textContent.toLowerCase(),
      sev: +(tr.getAttribute("data-sev") || 0),
      st: tr.getAttribute("data-st") || "none",
      sc: ((tr.getAttribute("data-sc") || "") + " " + tr.cells[5].textContent).toLowerCase()
    };
  });

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function cap(s) { return s.charAt(0).toUpperCase() + s.slice(1); }
  function words(s) { return (s || "").toLowerCase().split(/\s+/).filter(Boolean); }
  function hasAll(text, ws) { return ws.every(function (w) { return text.indexOf(w) !== -1; }); }
  function iso(dt) {
    return dt.getFullYear() + "-" + String(dt.getMonth() + 1).padStart(2, "0") + "-" + String(dt.getDate()).padStart(2, "0");
  }
  function monthRange(ym) {
    var y = +ym.slice(0, 4), m = +ym.slice(5, 7);
    return [ym + "-01", ym + "-" + String(new Date(y, m, 0).getDate()).padStart(2, "0")];
  }

  // ------------------------------------------------------------------ controls
  var input = {}, counts = {ev: {}, st: {}, sev: {}};
  function field(label, control, cls) {
    return el("label", {"class": "inc-f" + (cls ? " " + cls : "")}, [el("span", {"class": "inc-f-label", text: label}), control]);
  }
  input.q = el("input", {type: "search", placeholder: "Words in the title", autocomplete: "off", "aria-label": "Incident title contains"});
  input.vendor = el("input", {type: "search", list: "inc-vendors", placeholder: "Any vendor", autocomplete: "off", "aria-label": "Vendor contains"});
  var byVendor = {};
  rows.forEach(function (r) { if (r.vendorRaw) byVendor[r.vendorRaw] = (byVendor[r.vendorRaw] || 0) + 1; });
  var vendorList = el("datalist", {id: "inc-vendors"}, Object.keys(byVendor).sort(function (a, b) {
    return byVendor[b] - byVendor[a] || a.localeCompare(b);
  }).map(function (v) { return el("option", {value: v}); }));

  var evCount = {};
  rows.forEach(function (r) { evCount[r.ev] = (evCount[r.ev] || 0) + 1; });
  input.ev = el("select", {"aria-label": "Evidence level"}, [el("option", {value: "", text: "Any evidence"})].concat(
    Object.keys(evCount).filter(Boolean).sort(function (a, b) { return evCount[b] - evCount[a] || a.localeCompare(b); })
      .map(function (k) { return counts.ev[k] = el("option", {value: k, text: EV[k] || k}); })));
  input.st = el("select", {"aria-label": "Replication status"}, [el("option", {value: "", text: "Any status"})].concat(
    ST_ORDER.map(function (k) { return counts.st[k] = el("option", {value: k, text: cap(ST[k] || k)}); })));
  input.sc = el("input", {type: "search", placeholder: "Suite or scenario key", autocomplete: "off", "aria-label": "Scenario contains"});
  input.sev = el("select", {"aria-label": "Severity level"}, [el("option", {value: "", text: "Any severity"})].concat(
    ["5", "4", "3", "2", "1"].map(function (k) { return counts.sev[k] = el("option", {value: k, text: SEV[k]}); })));
  function sevOk(r, v) { return !v || (v === "1" ? r.sev === 1 : r.sev >= +v); }
  input.from = el("input", {type: "date", "aria-label": "From date"});
  input.to = el("input", {type: "date", "aria-label": "To date"});

  var dates = rows.map(function (r) { return r.start; }).filter(Boolean).sort();
  if (dates.length) {
    input.from.min = input.to.min = dates[0];
    input.from.max = input.to.max = rows.map(function (r) { return r.end; }).filter(Boolean).sort().pop();
  }

  var today = new Date();
  var quick = [["Last 30 days", function () { var d = new Date(today); d.setDate(d.getDate() - 30); return [iso(d), ""]; }],
               ["Last 90 days", function () { var d = new Date(today); d.setDate(d.getDate() - 90); return [iso(d), ""]; }]];
  Array.from(new Set(dates.map(function (d) { return d.slice(0, 4); }))).sort().reverse().forEach(function (y) {
    quick.push([y, function () { return [y + "-01-01", y + "-12-31"]; }]);
  });
  var chips = quick.map(function (q) {
    var b = el("button", {type: "button", "class": "inc-chip", "aria-pressed": "false", text: q[0]});
    b.addEventListener("click", function () {
      var r = q[1]();
      if (input.from.value === r[0] && input.to.value === r[1]) r = ["", ""];   // a second click clears it
      input.from.value = r[0]; input.to.value = r[1];
      update(true);
    });
    return {b: b, range: q[1]};
  });

  var count = el("output", {"class": "inc-f-count", "aria-live": "polite"});
  // the rows on screen (filters and order as shown) as a CSV file, for a spreadsheet or a script
  var csvBtn = el("button", {type: "button", "class": "inc-chip inc-f-csv", title: "Download the incidents shown here as a CSV file",
                             text: "Download CSV"});
  csvBtn.addEventListener("click", function () {
    var q = function (v) {
      v = String(v == null ? "" : v);
      if (/^[=+@]/.test(v)) v = "'" + v;           // keep a spreadsheet from reading a title as a formula
      return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    };
    var lines = [["date", "severity", "title", "source", "vendor", "evidence", "replication", "scenarios"].join(",")];
    Array.prototype.forEach.call(tbody.rows, function (tr) {
      if (tr.hidden || tr === emptyRow) return;
      var r = rows.filter(function (x) { return x.tr === tr; })[0];
      var a = tr.cells[2].querySelector("a");
      lines.push([r.date, tr.cells[1].textContent.trim(), tr.getAttribute("data-title") || tr.cells[2].textContent.trim(), a ? a.href : "",
                  r.vendorRaw, tr.cells[4].textContent.trim(), ST[r.st] || r.st,
                  r.st === "rep" ? (tr.getAttribute("data-sc") || "") : tr.cells[5].textContent.trim()].map(q).join(","));
    });
    var blob = new Blob(["\ufeff" + lines.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"});
    var link = el("a", {href: URL.createObjectURL(blob), download: "rogue-ai-incidents.csv"});
    document.body.appendChild(link);
    link.click();
    setTimeout(function () { URL.revokeObjectURL(link.href); link.remove(); }, 0);
  });
  var reset = el("button", {type: "button", "class": "inc-f-reset", text: "Clear filters"});
  reset.addEventListener("click", function () { clearAll(); update(true); input.q.focus(); });

  var dateBox = el("div", {"class": "inc-f inc-f-date", role: "group", "aria-label": "Date"}, [
    el("span", {"class": "inc-f-label", text: "Date"}),
    el("div", {"class": "inc-f-range"}, [input.from, el("span", {"class": "inc-f-dash", text: "to"}), input.to])]);
  // on a phone the fields fold behind one button, so the table is not a screen away
  var toggle = el("button", {type: "button", "class": "inc-f-toggle", "aria-expanded": "false", "aria-controls": "inc-f-grid"});
  toggle.addEventListener("click", function () {
    var open = !host.classList.contains("is-open");
    host.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", String(open));
  });
  host.appendChild(toggle);
  host.appendChild(el("div", {"class": "inc-f-grid", id: "inc-f-grid"}, [
    field("Incident", input.q, "inc-f-wide"), field("Severity", input.sev), field("Vendor", input.vendor), field("Evidence", input.ev),
    field("Replication", input.st), field("Scenario", input.sc), dateBox]));
  host.appendChild(vendorList);
  host.appendChild(el("div", {"class": "inc-f-bar"}, [el("span", {"class": "inc-f-label", text: "Quick dates"})]
    .concat(chips.map(function (c) { return c.b; })).concat([count, csvBtn, reset])));

  var emptyRow = el("tr", {"class": "inc-empty", hidden: ""}, [el("td", {colspan: "6"}, [
    "No incident matches these filters. ", (function () {
      var b = el("button", {type: "button", "class": "inc-f-reset", text: "Clear filters"});
      b.addEventListener("click", function () { clearAll(); update(true); });
      return b;
    })()])]);
  tbody.appendChild(emptyRow);

  // ------------------------------------------------------------------ sorting
  var sort = {col: "date", dir: -1};
  var heads = Array.prototype.slice.call(table.tHead.rows[0].cells);
  heads.forEach(function (th) {
    var col = th.getAttribute("data-col");
    var b = el("button", {type: "button", "class": "inc-sort"}, [th.textContent, el("span", {"class": "inc-sort-mark", "aria-hidden": "true"})]);
    b.title = "Sort by " + th.textContent.toLowerCase();
    th.textContent = "";
    th.appendChild(b);
    b.addEventListener("click", function () {
      if (sort.col === col) sort.dir = -sort.dir;
      else { sort.col = col; sort.dir = col === "date" || col === "sev" ? -1 : 1; }
      update(true);
    });
  });
  function key(r) {
    switch (sort.col) {
      case "date": return r.start || (sort.dir < 0 ? "" : "~");
      case "sev": return String(r.sev);
      case "title": return r.title;
      case "vendor": return r.vendor || (sort.dir < 0 ? "" : "~");
      case "ev": return r.evText;
      case "sc": return ST_ORDER.indexOf(r.st) + " " + r.sc.trim();
    }
    return "";
  }
  function applySort() {
    var sorted = rows.slice().sort(function (a, b) {
      var ka = key(a), kb = key(b);
      var c = ka < kb ? -1 : ka > kb ? 1 : 0;
      return c * sort.dir || a.i - b.i;
    });
    var frag = document.createDocumentFragment();
    sorted.forEach(function (r) { frag.appendChild(r.tr); });
    frag.appendChild(emptyRow);
    tbody.appendChild(frag);
    heads.forEach(function (th) {
      var on = th.getAttribute("data-col") === sort.col;
      th.setAttribute("aria-sort", on ? (sort.dir < 0 ? "descending" : "ascending") : "none");
    });
  }

  // ------------------------------------------------------------------ filtering
  function state() {
    var s = {};
    FIELDS.forEach(function (k) { s[k] = input[k].value.trim(); });
    return s;
  }
  function clearAll() { FIELDS.forEach(function (k) { input[k].value = ""; }); }
  function test(r, s, skip) {
    if (skip !== "q" && s.q && !hasAll(r.title, words(s.q))) return false;
    if (skip !== "sev" && !sevOk(r, s.sev)) return false;
    if (skip !== "vendor" && s.vendor && !hasAll(r.vendor, words(s.vendor))) return false;
    if (skip !== "ev" && s.ev && r.ev !== s.ev) return false;
    if (skip !== "st" && s.st && r.st !== s.st) return false;
    if (skip !== "sc" && s.sc && !hasAll(r.sc, words(s.sc))) return false;
    if (skip !== "date" && (s.from || s.to)) {
      if (!r.start) return false;
      if (s.from && r.end < s.from) return false;
      if (s.to && r.start > s.to) return false;
    }
    return true;
  }
  function filter() {
    var s = state(), shown = 0, rep = 0;
    rows.forEach(function (r) {
      var ok = test(r, s);
      r.tr.hidden = !ok;
      if (ok) { shown++; if (r.st === "rep") rep++; }
    });
    emptyRow.hidden = shown > 0;
    // counts in the two menus follow the other filters, so they say what a choice would show
    Object.keys(counts.ev).forEach(function (k) {
      var n = rows.filter(function (r) { return r.ev === k && test(r, s, "ev"); }).length;
      counts.ev[k].textContent = (EV[k] || k) + " (" + n + ")";
    });
    Object.keys(counts.sev).forEach(function (k) {
      var n = rows.filter(function (r) { return sevOk(r, k) && test(r, s, "sev"); }).length;
      counts.sev[k].textContent = SEV[k] + " (" + n + ")";
    });
    Object.keys(counts.st).forEach(function (k) {
      var n = rows.filter(function (r) { return r.st === k && test(r, s, "st"); }).length;
      counts.st[k].textContent = cap(ST[k] || k) + " (" + n + ")";
    });
    var any = FIELDS.some(function (k) { return s[k]; });
    var active = ["q", "sev", "vendor", "ev", "st", "sc"].filter(function (k) { return s[k]; }).length + (s.from || s.to ? 1 : 0);
    toggle.textContent = "Filters" + (active ? " (" + active + " on)" : "");
    count.textContent = (any ? shown + " of " + rows.length : rows.length) + " incidents, " + rep + " replicated";
    reset.hidden = !any;
    host.classList.toggle("is-filtered", any);
    chips.forEach(function (c) {
      var r = c.range();
      c.b.setAttribute("aria-pressed", String(s.from === r[0] && s.to === r[1] && !!(s.from || s.to)));
    });
    var month = s.from && s.to && s.from.slice(0, 7) === s.to.slice(0, 7) && monthRange(s.from.slice(0, 7));
    month = month && month[0] === s.from && month[1] === s.to ? s.from.slice(0, 7) : "";
    Array.prototype.forEach.call(document.querySelectorAll(".inc-cal-grid td a"), function (a) {
      a.parentNode.classList.toggle("sel", !!month && a.getAttribute("href") === "#m-" + month);
    });
  }

  // ------------------------------------------------------------------ address bar
  function writeUrl() {
    var s = state(), p = new URLSearchParams();
    FIELDS.forEach(function (k) { if (s[k]) p.set(PARAM[k] || k, s[k]); });
    if (sort.col !== "date" || sort.dir !== -1) p.set("sort", (sort.dir < 0 ? "-" : "") + sort.col);
    var hash = /^#m-\d{4}-\d{2}$/.test(location.hash) ? "" : location.hash;
    var qs = p.toString();
    history.replaceState(null, "", location.pathname + (qs ? "?" + qs : "") + hash);
  }
  function readUrl() {
    var p = new URLSearchParams(location.search);
    FIELDS.forEach(function (k) { if (p.get(PARAM[k] || k)) input[k].value = p.get(PARAM[k] || k); });
    if (input.ev.value !== (p.get("ev") || "")) input.ev.value = "";
    if (input.st.value !== (p.get("st") || "")) input.st.value = "";
    if (input.sev.value !== (p.get("sev") || "")) input.sev.value = "";
    var so = p.get("sort");
    if (so) {
      var col = so.replace(/^-/, "");
      if (heads.some(function (th) { return th.getAttribute("data-col") === col; })) sort = {col: col, dir: so[0] === "-" ? -1 : 1};
    }
    var m = /^#m-(\d{4}-\d{2})$/.exec(location.hash);
    if (m && !p.get("from") && !p.get("to")) {
      var r = monthRange(m[1]);
      input.from.value = r[0]; input.to.value = r[1];
      return true;
    }
    return false;
  }

  function update(url) {
    applySort();
    filter();
    if (url) writeUrl();
  }
  var timer = 0;
  ["q", "vendor", "sc"].forEach(function (k) {
    input[k].addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(function () { update(true); }, 120); });
  });
  ["sev", "ev", "st", "from", "to"].forEach(function (k) { input[k].addEventListener("change", function () { update(true); }); });

  // month calendar above the table: a month narrows the table to that month instead of jumping to it
  Array.prototype.forEach.call(document.querySelectorAll('.inc-cal-grid td a[href^="#m-"]'), function (a) {
    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      var ym = a.getAttribute("href").slice(3), r = monthRange(ym);
      var same = input.from.value === r[0] && input.to.value === r[1];
      input.from.value = same ? "" : r[0];
      input.to.value = same ? "" : r[1];
      update(true);
      if (!same) host.scrollIntoView({block: "start"});
    });
  });

  var jumped = readUrl();
  update(false);
  if (location.search || jumped) writeUrl();
  if (jumped) {
    var go = function () { host.scrollIntoView({block: "start"}); };
    if (document.readyState === "complete") go(); else window.addEventListener("load", go);
    requestAnimationFrame(go);
  }
  // a link to one incident (#<incident id>): the filters above the table were added after the browser scrolled, so scroll again
  var row = location.hash.length > 1 && !/^#m-/.test(location.hash) ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
  if (row && row.parentNode && row.parentNode.parentNode === table) {
    var show = function () { row.scrollIntoView({block: "center"}); };
    if (document.readyState === "complete") show(); else window.addEventListener("load", show);
  }
})();
