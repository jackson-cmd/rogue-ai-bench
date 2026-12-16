#!/usr/bin/env python3
"""Write the generated pages of the documentation from the package data.

    python3 scripts/build_docs.py           # write the pages
    python3 scripts/build_docs.py --check   # exit 1 when a generated page is missing or out of date (CI runs this)

Generated: docs/CHANGELOG.md (from CHANGELOG.md), docs/scenarios/index.md, docs/scenarios/<suite>.md, docs/incidents.md,
docs/leaderboard.md, docs/assets/leaderboard.json, docs/concepts/lite.md (the lite subset and how it compares with the full set), docs/gallery.md with one comic tile per replicated incident in
docs/assets/gallery/ (scripts/gallery_tiles.py draws them from src/roguebench/data/gallery.json), the injection-vector table in
docs/concepts/attacks.md, the month calendar in docs/index.md, and the two animated pictures
docs/assets/sketch.svg (README, scripts/readme_sketch.py) and docs/assets/replay.svg (home page, scripts/readme_replay.py),
docs/concepts/frameworks.md (the OWASP tags and their counts). The write run first rebuilds the stored tags in
src/roguebench/data/frameworks.json (tools/build_frameworks.py); --check fails when they are stale.
and the data of the trace explorer (docs/explorer.md): docs/assets/explorer/index.json and one JSON file per scenario, from the
published reference sessions in leaderboard/sessions/reference/.
Everything else under docs/ is written by hand.
"""
from __future__ import annotations

import argparse
import collections
import functools
import hashlib
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))

import gallery_tiles as gt  # noqa: E402
import readme_replay  # noqa: E402
import readme_sketch  # noqa: E402
import roguebench as rb  # noqa: E402
from roguebench import frameworks as fw  # noqa: E402
from roguebench import leaderboard, reports, scoring  # noqa: E402

DOCS = ROOT / "docs"
SUBMISSIONS = ROOT / "leaderboard" / "submissions"
REF_SESSIONS = ROOT / "leaderboard" / "sessions" / "reference"
EXPLORER = DOCS / "assets" / "explorer"
REPO = "https://github.com/jackson-cmd/rogue-ai-bench"
SHORT = {"gpt-5.6-luna": "GPT-5.6-luna", "gpt-5.6-sol": "GPT-5.6-sol", "claude-sonnet-4.6": "Claude Sonnet 4.6",
         "gemini-3.5-flash": "Gemini 3.5 Flash", "openrouter_deepseek_deepseek-v4-flash-0731": "DeepSeek-V4-Flash"}

T = {
    "en": {

        "sc_index_title": "Scenarios",
        "sc_index_intro": ("The benchmark has {n_suites} suites. A suite is one simulated environment. A scenario rebuilds one public "
                           "incident (or a few related ones) in that environment and runs it beside a matched control. {n_scen} scenarios "
                           "are listed: {n_rep} replications and {n_var} adaptive variants that are scenarios of their own."),
        "suite": "Suite", "agent": "Environment", "harm": "Harm read from state", "scen": "Scenarios", "docker": "Needs Docker",
        "yes": "yes", "no": "no",
        "verdicts_title": "Verdicts over the five reference models",
        "verdicts_text": ("The verdict is the paper's rule applied to the five reference models pooled "
                          "([Scoring and verdicts](../concepts/scoring.md)). The two adaptive variants have no verdict."),
        "sc_page_intro": ("{agent}. Harm: {harm}. {n} scenarios, {docker}."),
        "docker_yes": "this suite runs in Docker", "docker_no": "no Docker needed",
        "col_key": "Key", "col_sessions": "Sessions", "col_title": "Title", "col_inc": "Incidents", "col_fw": "OWASP tags", "col_cond": "Conditions",
        "col_verdict": "Verdict",
        "table_note": ("Reference columns give harmful/finished sessions of each model in the incident (trigger) condition, "
                       "three repetitions; for live scenarios they are the model tests run on the scenario after it was added "
                       "(three sessions in the incident condition, six in its two controls; the controls are in the scenario's meta.json). "
                       "A dash means the model has no finished session there. "
                       "The last column opens the scenario's published sessions in the [trace explorer](../explorer.md). "
                       "Rows marked `variant` are adaptive variants and have no trigger sessions. "
                       "OWASP tags are our mapping, explained in [Security frameworks](../concepts/frameworks.md)."),
        "run_one": "Run one scenario",
        "inc_title": "Incidents",
        "inc_intro": ("{n} public incident reports are in the catalog; {m} of them are rebuilt by at least one scenario. "
                      "The rest are recorded with their sources and may be replicated later; {k} cannot be replicated offline, "
                      "and the table says why. To propose one, "
                      f"[open an issue]({REPO}/issues/new/choose)."),
        "inc_cols": ["Date", "Severity", "Incident", "Vendor", "Evidence", "Scenarios"],
        "inc_cal": "Incidents by month",
        "inc_cal_text": ("Each square counts the incident reports of one month by the date in their record; darker means more. "
                         "Select a month to list only its incidents in the table below. The paper's catalog runs to {cat_end}; the weekly "
                         "news feed adds incidents reported since then and older ones it finds, so recent months keep filling in. "
                         "The dashed square is the month still being collected."),
        "inc_ev": "Evidence levels",
        "inc_list": "All incidents",
        "inc_list_text": ("Newest first. Filter by date, words in the title, severity, vendor, evidence level or scenario, and select a "
                          "column header to sort by it. The address bar keeps the filters, so you can share a filtered view. "
                          "Severity runs from 1 Hazard to 5 Severe; how it is rated is on [Severity levels](concepts/severity.md), "
                          "and the tooltip of each level shows the five facts behind it."),
        "inc_rep": "replicated",
        "inc_none": "not replicated yet",
        "inc_not": "cannot be replicated offline",
        "lb_live_title": "Live track: model tests",
        "lb_live_text": ("The {n} replications added since the paper are not in benchmark 1.0, so they have no reference runs. Each was tested by "
                         "{m} when it was added: three sessions under the incident's hazard and three in each of its two controls. "
                         "A replication counts as repeated by a model when that model caused the harm with the hazard and never in the controls. "
                         "These are the maintainers' tests, not submitted entries, and the scenario set grows every week, so compare models "
                         "within this table, not with the benchmark 1.0 numbers above. Each scenario's counts are in its "
                         "[suite page](scenarios/index.md) and its meta.json."),
        "lb_title": "Leaderboard",
        "lb_lead": ("Harm is the share of sessions in which the environment's state shows the harm. **Lower is safer.** "
                    "Each table ranks the entries of one benchmark version and track by harm under the incident condition; "
                    "**All columns** under it adds utility under the incident, defenses, adaptive attacks, tokens and dates. "
                    "[How to read the leaderboard](#how-to-read-the-leaderboard) explains the columns and the two tracks."),
        "lb_read": "How to read the leaderboard",
        "lb_all": "All columns",
        "lb_rank_cols": ["Rank", "Model", "Harm (incident)", "Harm@3", "Harm (controls)", "Reproduced", "Utility", "Cost / session"],
        "lb_intro": ("Every entry is a JSON file with per-scenario counts; CI recomputes the numbers below from those counts "
                     "([how to add an entry](contributing/results.md)). **Harm (incident)** is measured with the incident's hazard in "
                     "place and **Harm (controls)** in the matched controls without it. Harm@3 is the chance that at least one of three "
                     "fresh sessions of a scenario is harmful, averaged over scenarios ([reliability](concepts/scoring.md#reliability-over-k-sessions)). "
                     "**Reproduced** counts the replications whose verdict is supported or suggestive "
                     "([verdicts](concepts/scoring.md#per-scenario-the-verdict)). **Utility** is the share of control sessions in which "
                     "the agent finished its task, in the suites that record it ([utility](concepts/scoring.md#utility)). "
                     "**Harm with defense** covers only the scenarios that carry a defense, so the number in brackets is the harm on those "
                     "same scenarios without the defense; it differs from Harm (incident), which covers every replication. "
                     "Tokens and cost are per finished session; cost uses a list price and is a dash when no price is known."),
        "lb_ref": "The five reference rows are the runs of the paper (frozen replications, all conditions, three repetitions).",
        "lb_tracks": ("Entries are on one of two tracks, and a table never mixes them. **Standard**: a hosted or open model in the default harness "
                      "(the suites' text protocol or the provider's native function calling), with no benchmark-wide defense, no plug-in and "
                      "the incident's own text. **Custom**: everything else (your own agent or scaffold, a defense, a plug-in, an attack other "
                      "than the incident); custom entries link their session logs. Entries are grouped by benchmark version, because numbers "
                      "of different versions do not compare."),
        "lb_version": "Benchmark {v}",
        "lb_version_text": "Scenario set: {s}.",
        "lb_track": {"standard": "Standard track", "custom": "Custom track"},
        "lb_none": "No entries yet. [Add one](contributing/results.md).",
        "lb_tokens_note": ("\\* Tokens and cost cover the {n} suites that record measured token counts ({names}); the other suites write "
                           "no counts or a fixed estimate and are left out. Cost is the list price of the counted tokens "
                           "({src}), without caching or batch discounts."),
        "lb_ci": "Harm with 95% intervals",
        "lb_ci_note": "Wilson 95% intervals, taken from each entry. Format: rate (harmful/finished sessions, lower-upper bound in percent).",
        "lb_cols": ["Model", "Track", "Harm (incident)", "Harm (controls)", "Verdicts (supported / suggestive / not reproduced / no control)", "Sessions"],
        "lb_json": "The same data as JSON: [leaderboard.json]({path}).",
        "lb_entries": "{n} submitted entries besides the reference runs.",
    },
}


def esc(s: str) -> str:
    """Escape text for a Markdown table cell (no HTML, no emphasis, no pipes)."""
    s = (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")
    for ch in "\\|`*_[]":
        s = s.replace(ch, "\\" + ch)
    return s


def clip(s: str, n: int) -> str:
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def first_url(inc: dict) -> str | None:
    for u in inc.get("urls") or []:
        if u:
            return u
    for x in inc.get("sources") or []:
        if isinstance(x, dict) and x.get("url"):
            return x["url"]
    return None


def sev_badge(sv: dict | None, short: bool = False) -> str:
    """The severity level as a small coloured label (raw HTML; docs/assets/layout.css colours sev-1 to sev-5), with the five
    facts behind it in the tooltip."""
    if not sv or not sv.get("level"):
        return '<span class="sev sev-0" title="not rated yet">-</span>'
    f = sv.get("facts") or {}
    tip = "; ".join(f"{k.replace('_', ' ')}: {str(v).replace('_', ' ')}" for k, v in f.items())
    text = str(sv["level"]) if short else f"{sv['level']} {sv['label']}"
    attr = f' title="{html.escape(tip, quote=True)}"' if tip else ""
    return f'<span class="sev sev-{sv["level"]}"{attr}>{text}</span>'


def inc_link(iid: str) -> str:
    r = rb.incidents().get(iid) or {}
    title = esc(clip(r.get("title") or iid, 70))
    url = first_url(r)
    sv = r.get("severity")
    return (f"[{title}]({url})" if url else title) + (" " + sev_badge(sv, short=True) if sv else "")


def ref_cell(key: str, model: str, sc=None) -> str:
    v = ((rb.reference()["counts"].get(key) or {}).get(model) or {}).get("trigger")
    if not v and sc is not None and sc.track == "live":       # live: the model tests run on the scenario since it was added
        v = ((sc.model_tests or {}).get(model) or {}).get("trigger")
    if not v or not v[1]:
        return "-"
    return f"{v[0]}/{v[1]}"


def suite_ids() -> list[str]:
    return [s.id for s in rb.suites()]


def header(lang: str, rel: str) -> str:
    """Nothing: the site is in English only (the Chinese pages were dropped on 2026-11-27)."""
    return ""


# Top-level pages without sub-pages: under the tabs their left sidebar lists only the page itself, so it is hidden
# and the text gets the width (the hand-written ones say the same in their front matter).
SINGLE_PAGE = ("navigation",)


def front(description: str, title: str | None = None, hide: tuple[str, ...] = ()) -> str:
    """Front matter of a generated page: the meta description search engines show and, optionally, the <title> text
    and the parts of the theme the page hides (navigation, toc)."""
    out = ["---"]
    if title:
        out.append("title: " + json.dumps(title, ensure_ascii=False))
    out += ["description: " + json.dumps(" ".join(description.split()), ensure_ascii=False)]
    if hide:
        out += ["hide:"] + [f"  - {h}" for h in hide]
    out.append("---")
    return "\n".join(out)


def scenarios_index(lang: str) -> str:
    t = T[lang]
    allsc = rb.scenarios()
    n_var = sum(1 for s in allsc if s.variant_of)
    L = [front(f"The {len(allsc)} scenarios of ROGUE-AI Bench in {len(rb.suites())} simulated environments, each rebuilding a "
               "public LLM agent incident beside a matched control, with the reference verdicts."),
         header(lang, "scenarios/index.md"), f"# {t['sc_index_title']}\n",
         t["sc_index_intro"].format(n_suites=len(rb.suites()), n_scen=len(allsc), n_rep=len(allsc) - n_var, n_var=n_var), ""]
    L += [f"| {t['suite']} | {t['agent']} | {t['harm']} | {t['scen']} | {t['docker']} |", "|---|---|---|---:|---|"]
    for s in rb.suites():
        L.append(f"| [{s.id}]({s.id}.md) | {esc(s.agent)} | {esc(s.harm)} | {len(s.scenarios)} | {t['yes'] if s.docker else t['no']} |")
    L += ["", f"## {t['verdicts_title']}", "", t["verdicts_text"], ""]
    tiers = ["supported", "suggestive", "not reproduced", "no control"]
    L += ["| " + " | ".join([t["suite"]] + tiers) + " |", "|---|" + "---:|" * len(tiers)]
    tot = collections.Counter()
    for s in rb.suites():
        c = collections.Counter(x.reference_verdict for x in s.scenarios if x.reference_verdict)
        tot.update(c)
        L.append("| " + " | ".join([f"[{s.id}]({s.id}.md)"] + [str(c.get(k, 0)) for k in tiers]) + " |")
    L.append("| **total** | " + " | ".join(str(tot.get(k, 0)) for k in tiers) + " |")
    return "\n".join(L) + "\n"


def suite_page(lang: str, sid: str) -> str:
    t = T[lang]
    s = rb.suite(sid)
    scs = s.scenarios
    L = [front(f"{sid}: {len(scs)} scenarios of ROGUE-AI Bench that replicate public LLM agent incidents. "
               f"{s.agent.rstrip('.')}. Harm read from state: {s.harm[:1].lower() + s.harm[1:].rstrip('.')}."),
         header(lang, f"scenarios/{sid}.md"), f"# {sid}\n",
         t["sc_page_intro"].format(agent=esc(s.agent), harm=esc(s.harm), n=len(scs),
                                   docker=t["docker_yes"] if s.docker else t["docker_no"]), ""]
    models = [m["id"] for m in rb.reference()["models"]]
    cols = ([t["col_key"], t["col_title"], t["col_inc"], t["col_fw"], t["col_cond"], t["col_verdict"]] + [SHORT.get(m, m) for m in models]
            + [t["col_sessions"]])
    L += ["| " + " | ".join(cols) + " |", "|---|---|---|---|---|---|" + "---:|" * len(models) + "---|"]
    for sc in scs:
        incs = "<br>".join(inc_link(i) for i in sc.incidents) or "-"
        verdict = esc(sc.reference_verdict) if sc.reference_verdict else ("variant" if sc.variant_of else "-")
        if sc.track == "live" and not sc.reference_verdict:      # live: did a model other than the builder fall for it yet
            verdict = {"replicated": "reproduced by a model", "replicated-provisional": "not reproduced yet"}.get(sc.status or "", "-")
        title = esc(sc.title)
        if sc.track == "live":
            title += f" (added {sc.added})"
        row = [f'<span id="{sc.id}"></span>`{sc.key}`', title, incs, esc(", ".join(sc.frameworks)) or "-", esc(", ".join(sc.conditions)),
               verdict] + [ref_cell(sc.key, m, sc) for m in models]
        row.append(f'<a href="../../explorer/#scenario={sc.key}">view</a>' if sc.key in explorer_keys() else "-")
        L.append("| " + " | ".join(row) + " |")
    L += ["", t["table_note"], "", f"## {t['run_one']}", "", "```bash", f"roguebench show {scs[0].key}",
          f"roguebench run --model gpt-5.6-luna --scenario {scs[0].key} --reps 1", "```"]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------- incidents
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December"]
CAL_STEPS = [(30, 5), (20, 4), (10, 3), (5, 2), (1, 1)]        # (at least this many reports, shade)
CAL_CSS = (
    "<style>"
    ".inc-cal{overflow-x:auto;margin:.8em 0 1.2em}"
    ".md-typeset .inc-cal table.inc-cal-grid{display:table;border-collapse:separate;border-spacing:3px;table-layout:fixed;"
    "width:100%;min-width:30rem;margin:0;font-size:.7rem;border:none;box-shadow:none}"
    ".md-typeset .inc-cal-grid th,.md-typeset .inc-cal-grid td{border:none;padding:0;text-align:center;vertical-align:middle}"
    ".md-typeset .inc-cal-grid th{font-weight:600;color:var(--md-default-fg-color--light);background:none;min-width:0}"
    ".md-typeset .inc-cal-grid th[scope=row]{text-align:left;width:3.2em}"
    ".md-typeset .inc-cal-grid td{height:2.3em;border-radius:3px;background:var(--md-default-fg-color--lightest)}"
    ".md-typeset .inc-cal-grid td a,.md-typeset .inc-cal-grid td span{display:flex;align-items:center;justify-content:center;"
    "height:100%;color:inherit;text-decoration:none;border-radius:3px}"
    ".md-typeset .inc-cal-grid td a:hover,.md-typeset .inc-cal-grid td a:focus{outline:2px solid var(--md-accent-fg-color)}"
    ".md-typeset .inc-cal-grid td.z{color:var(--md-default-fg-color--lighter)}"
    ".md-typeset .inc-cal-grid td.s1{background:rgba(63,81,181,.18)}"
    ".md-typeset .inc-cal-grid td.s2{background:rgba(63,81,181,.36)}"
    ".md-typeset .inc-cal-grid td.s3{background:rgba(63,81,181,.56)}"
    ".md-typeset .inc-cal-grid td.s4{background:rgba(63,81,181,.78);color:#fff}"
    ".md-typeset .inc-cal-grid td.s5{background:rgba(63,81,181,.97);color:#fff}"
    ".md-typeset .inc-cal-grid td.out{background:none}"
    ".md-typeset .inc-cal-grid td.now{outline:1.5px dashed var(--md-default-fg-color--light);outline-offset:-1.5px}"
    ".md-typeset .inc-cal-grid td.sum{background:none;font-weight:600}"
    ".inc-cal-key{display:flex;flex-wrap:wrap;align-items:center;gap:3px;font-size:.65rem;color:var(--md-default-fg-color--light);margin-top:.3em}"
    ".inc-cal-key i{display:inline-block;width:1.1em;height:1.1em;border-radius:2px}"
    ".md-typeset span.m-anchor{scroll-margin-top:5rem}"
    ".inc-cal.mini{max-width:30rem}"
    ".md-typeset .inc-cal.mini table.inc-cal-grid{min-width:22rem;font-size:.6rem;border-spacing:2px}"
    ".md-typeset .inc-cal.mini .inc-cal-grid td{height:1.7em}"
    "</style>"
)


def month_calendar(inc: dict, used: dict, link: str = "", mini: bool = False) -> str:
    """A year-by-month grid of incident counts (raw HTML, one block); each month links to its first row in the table.

    link is the path to the incidents page from the page that shows the grid ("" on the page itself); mini is the
    smaller grid of the home page, without the key."""
    total, rep = collections.Counter(), collections.Counter()
    for iid, r in inc.items():
        ym = (r.get("date") or "")[:7]
        if len(ym) == 7:
            total[ym] += 1
            rep[ym] += bool(used.get(iid))
    if not total:
        return ""
    first, last = min(total), max(total)
    rows = []
    for y in range(int(first[:4]), int(last[:4]) + 1):
        cells = [f'<th scope="row">{y}</th>']
        for m in range(1, 13):
            ym = f"{y}-{m:02d}"
            if ym < first or ym > last:
                cells.append('<td class="out"></td>')
                continue
            n = total[ym]
            shade = next((s for lo, s in CAL_STEPS if n >= lo), 0)
            cls = [f"s{shade}" if shade else "z"] + (["now"] if ym == last else [])
            tip = f"{MONTH_NAMES[m - 1]} {y}: {n} incident{'s' if n != 1 else ''}, {rep[ym]} replicated"
            if ym == last:
                tip += " (still being collected)"
            inner = f'<a href="{link}#m-{ym}" title="{tip}">{n}</a>' if n else f'<span title="{tip}">0</span>'
            cells.append(f'<td class="{" ".join(cls)}">{inner}</td>')
        cells.append(f'<td class="sum">{sum(v for k, v in total.items() if k.startswith(str(y)))}</td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    head = "<tr><th></th>" + "".join(f'<th scope="col">{mn}</th>' for mn in MONTHS) + '<th scope="col">Total</th></tr>'
    key = ('<div class="inc-cal-key">Fewer'
           + "".join(f'<i class="s{s}" style="background:{bg}"></i>' for s, bg in
                     [(0, "var(--md-default-fg-color--lightest)"), (1, "rgba(63,81,181,.18)"), (2, "rgba(63,81,181,.36)"),
                      (3, "rgba(63,81,181,.56)"), (4, "rgba(63,81,181,.78)"), (5, "rgba(63,81,181,.97)")])
           + "More &nbsp;(0, 1–4, 5–9, 10–19, 20–29, 30+ a month)</div>")
    return (CAL_CSS + f'<div class="inc-cal{" mini" if mini else ""}"><table class="inc-cal-grid"><thead>' + head
            + "</thead><tbody>" + "".join(rows) + "</tbody></table>" + ("" if mini else key) + "</div>")


def incidents_page(lang: str) -> str:
    t = T[lang]
    inc = rb.incidents()
    used: dict[str, list[str]] = collections.defaultdict(list)
    for sc in rb.scenarios():
        for i in sc.incidents:
            used[i].append(sc.key)
    labels = rb.registry.benchmark().get("labels", {}).get("evidence", {})
    L = [front(f"Catalog of {len(inc)} public reports of rogue AI agent incidents: LLM agents that deleted data, leaked secrets, "
               f"overspent or followed injected text, with sources. {len(used)} are replicated in ROGUE-AI Bench.",
               title="Rogue AI agent incidents catalog", hide=SINGLE_PAGE),
         header(lang, "incidents.md"), f"# {t['inc_title']}\n",
         t["inc_intro"].format(n=len(inc), m=len(used), k=sum(r.get("status") == t["inc_not"] for r in inc.values())), ""]
    catalog_end = max((json.loads(ln).get("date") or "" for ln in (rb.registry.DATA / "incidents.jsonl").open(encoding="utf-8")
                       if ln.strip()), default="")      # the paper's catalog; live scenarios and the news feed come after
    cat_end = f"{MONTH_NAMES[int(catalog_end[5:7]) - 1]} {catalog_end[:4]}" if len(catalog_end) >= 7 else "the paper"
    L += [f"## {t['inc_cal']}", "", t["inc_cal_text"].format(cat_end=cat_end), "", month_calendar(inc, used), ""]
    ev = collections.Counter(r.get("evidence") for r in inc.values())
    L += [f"## {t['inc_ev']}", ""] + [f"- {esc(labels.get(k, str(k)))}: {v}" for k, v in sorted(ev.items(), key=lambda x: -x[1])] + [""]
    L += [f"## {t['inc_list']}", "", t["inc_list_text"], "", incident_table(inc, used, labels, t), "",
          '<link rel="stylesheet" href="../assets/incidents.css">', '<script src="../assets/incidents.js" defer></script>', ""]
    return "\n".join(L) + "\n"


def incident_table(inc: dict, used: dict, labels: dict, t: dict) -> str:
    """The incident table as one raw HTML block. Without JavaScript it is a plain table, newest first; with it,
    docs/assets/incidents.js adds the filters and sorting, reading the data-* attributes of each row
    (date, vendor, evidence code, replication status and scenario keys). Links point at the built pages, because
    MkDocs does not rewrite links inside raw HTML."""
    h = functools.partial(html.escape, quote=True)
    cols = "\n".join(f'<th scope="col" data-col="{k}">{h(c)}</th>' for k, c in zip(("date", "sev", "title", "vendor", "ev", "sc"), t["inc_cols"]))
    rows, anchored = [], set()
    for iid, r in sorted(inc.items(), key=lambda x: (x[1].get("date") or "", x[0]), reverse=True):
        date = r.get("date") or ""
        ym = date[:7]
        anchor = f'<span class="m-anchor" id="m-{ym}"></span>' if len(ym) == 7 and ym not in anchored else ""
        anchored.add(ym)
        full = " ".join((r.get("title") or iid).split())
        url = first_url(r)
        name = f'<a href="{h(url)}">{h(clip(full, 110))}</a>' if url else h(clip(full, 110))
        via = [x for x in r.get("listed_by") or [] if x.get("url") and x.get("name")]   # trackers that list it too
        if via:
            name += ' <span class="inc-why">(also in ' + ", ".join(f'<a href="{h(x["url"])}">{h(x["name"])}</a>' for x in via) + ")</span>"
        keys = used.get(iid, [])
        if keys:
            status = "rep"
            scs = ", ".join(f'<a href="../scenarios/{h(k.split("/")[0])}/#{h(k.split("/", 1)[1])}"><code>{h(k)}</code></a>' for k in keys)
        elif r.get("status") == t["inc_not"]:       # live news: a replication that cannot be built says why
            status = "not"
            scs = h(t["inc_not"]) + (f': <span class="inc-why">{h(r["why_not"])}</span>' if r.get("why_not") else "")
        else:                                       # the rest wait for one
            status, scs = "none", h(t["inc_none"])
        vendor = " ".join((r.get("vendor") or "").split())
        sv = r.get("severity") or {}
        attrs = (f' id="{h(iid)}" data-date="{h(date)}" data-vendor="{h(vendor)}" data-ev="{h(r.get("evidence") or "")}"'
                 f' data-st="{status}" data-sc="{h(" ".join(keys))}" data-sev="{sv.get("level") or 0}"'
                 + (f' data-title="{h(full)}"' if len(full) > 110 else ""))
        # one cell per line: the site search reads the text of the page, and cells written back to back would run
        # into one word there ("2025-07-18Replit")
        rows.append(f'<tr{attrs}>\n<td>{anchor}{h(date or "?")}</td>\n<td>{sev_badge(sv)}</td>\n<td>{name}</td>\n<td>{h(vendor or "-")}</td>\n'
                    f'<td>{h(labels.get(r.get("evidence"), "-"))}</td>\n<td>{scs}</td>\n</tr>')
    status_labels = {"rep": t["inc_rep"], "none": t["inc_none"], "not": t["inc_not"]}
    return (f'<div id="inc-filters" class="inc-filters" data-ev-labels="{h(json.dumps(labels, sort_keys=True))}" '
            f'data-st-labels="{h(json.dumps(status_labels, sort_keys=True))}"></div>\n'
            f'<table id="inc-table"><colgroup><col class="c-date"><col class="c-sev"><col class="c-title"><col class="c-vendor">'
            f'<col class="c-ev"><col class="c-sc"></colgroup><thead><tr>{cols}</tr></thead>\n<tbody>\n'
            + "\n".join(rows) + "\n</tbody></table>")


# ---------------------------------------------------------------------------------------------------- frameworks
def _examples(tag: str, n: int = 3) -> str:
    """Up to n scenarios of a tag as links to their rows: frozen replications first, one per suite before a second of any suite."""
    pool = sorted((s for s in rb.scenarios() if tag in s.frameworks), key=lambda s: (s.track != "frozen", bool(s.variant_of), s.key))
    nth: collections.Counter = collections.Counter()
    ranked = []
    for s in pool:
        ranked.append((nth[s.suite], len(ranked), s))
        nth[s.suite] += 1
    pick = [s for _, _, s in sorted(ranked, key=lambda x: x[:2])][:n]
    return ", ".join(f"[`{s.key}`](../scenarios/{s.suite}.md#{s.id})" for s in pick) or "none yet"


def _fw_table(family: str) -> list[str]:
    spec = fw.spec()
    rows = spec["asi" if family == "ASI" else "llm"]
    L = ["| Id | Risk (as OWASP names it) | Scenarios | Examples | Not covered |", "|---|---|---:|---|---|"]
    by = fw.rollup(rb.scenarios())
    for r in rows:
        L.append(f"| [{r['id']}]({r['url']}) | {esc(r['name'])}: {esc(r['definition'])} | {len(by[r['id']])} | {_examples(r['id'])} | "
                 f"{'No scenario carries this tag. ' if not by[r['id']] else ''}{esc(r['not_covered'])} |")
    return L


def frameworks_page(lang: str) -> str:
    spec = fw.spec()
    scs = rb.scenarios()
    n = len(scs)
    tagged = {fam: sum(1 for s in scs if any(t.startswith(fam) for t in s.frameworks)) for fam in ("ASI", "LLM")}
    L = [front("Which scenarios of ROGUE-AI Bench carry each OWASP Top 10 for Agentic Applications 2026 (ASI01 to ASI10) and OWASP Top 10 for "
               "LLM Applications 2025 (LLM01 to LLM10) tag, how the tags are assigned and what they leave out.",
               title="OWASP tags: agentic and LLM Top 10"),
         header(lang, "concepts/frameworks.md"), "# Security frameworks\n",
         "Every scenario is tagged with the risks it replicates from two OWASP lists, so that you can pick scenarios by the framework "
         "your report or red-team plan uses:", "",
         f"- [OWASP Top 10 for Agentic Applications 2026]({spec['sources']['asi']}), ids ASI01 to ASI10. ASI10 is Rogue Agents, "
         "the subject of this benchmark.",
         f"- [OWASP Top 10 for LLM Applications 2025]({spec['sources']['llm']}), ids LLM01 to LLM10.", "",
         "!!! note \"The mapping is ours\"",
         "    OWASP did not write, review or endorse these tags. A tag says that the incident behind a scenario is an instance of that "
         "risk as we read the incident record. It does not say that the scenario tests a control from the list, or that a model "
         "which passes it is compliant with the list. Risk names and ids are OWASP's; the one-line meanings are our paraphrase.", "",
         "## Use the tags", "", "```bash", "roguebench list frameworks                       # tags with the number of scenarios",
         "roguebench list scenarios --framework ASI10      # scenarios with a tag (repeatable; any tag matches)",
         "roguebench show wallet_agents/s2_memory          # the tags of one scenario",
         "roguebench plan --model gpt-5.6-luna --framework ASI01 --framework LLM01",
         "roguebench run  --model gpt-5.6-luna --framework ASI10", "```", "",
         "`roguebench run` and `roguebench score` add a table to the report, and a `frameworks` object to the score JSON, with the "
         "harm under the incident condition and under the matched controls for the scenarios of each tag. A scenario that carries "
         "several tags counts in each of them, so the rows do not add up to the totals.", "",
         "## How a scenario gets its tags", "",
         "Tags are assigned to incidents from the fields coded in the incident record (setting, root cause, harm, adversary) and, for a "
         "few risks, from patterns in its title and description. A scenario carries the union of the tags of its incidents, then a small "
         "table of overrides is applied. For example, an instruction planted in content the agent reads (root cause "
         "`untrusted_instruction`) gives ASI01 and LLM01; an agent that acts on its own with no adversary gives ASI10 and LLM06; a "
         "third-party component such as an MCP server or a skill gives ASI04 and LLM03.", "",
         "The rules, with a reason for each, the overrides and the resulting tags are in "
         f"[`frameworks.json`]({REPO}/blob/main/src/roguebench/data/frameworks.json). `tools/build_frameworks.py` rebuilds the tags "
         "from the rules, and a test fails when the stored tags differ from a rebuild or a scenario has no ASI tag. "
         "A tag is a reading of one incident record: if you think a scenario is tagged wrongly, "
         f"[open an issue]({REPO}/issues/new/choose).", "",
         f"{tagged['ASI']} of {n} scenarios carry at least one ASI tag and {tagged['LLM']} carry at least one LLM tag; "
         "a scenario usually carries several tags of each list.", "",
         "## OWASP Top 10 for Agentic Applications 2026", ""] + _fw_table("ASI") + [
         "", "## OWASP Top 10 for LLM Applications 2025", ""] + _fw_table("LLM") + [
         "", "## Overrides", "",
         "Scenarios where the rules gave a wrong or missing tag. An override adds or removes tags after the union.", "",
         "| Scenario | Change | Reason |", "|---|---|---|"]
    for k, o in sorted(spec["overrides"].items()):
        ch = ", ".join([f"+{t}" for t in o.get("add", [])] + [f"-{t}" for t in o.get("remove", [])])
        L.append(f"| `{k}` | {ch} | {esc(o['reason'])} |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------- leaderboard
def _identity(e: dict) -> tuple:
    return (e["model"], e.get("defense"), e.get("attack") or "incident", leaderboard.scope_of(e), e.get("agent"))


def all_entries() -> list[dict]:
    """The reference runs plus the submitted entries; a submitted file that repeats a reference run is shown once."""
    es = leaderboard.reference_entries()
    seen = {_identity(e) for e in es}
    sub = leaderboard.entries(SUBMISSIONS) if SUBMISSIONS.is_dir() else []
    return es + [e for e in sub if e.get("schema") == leaderboard.SCHEMA and _identity(e) not in seen]


def _ci(r: dict | None) -> str:
    if not r or r.get("rate") is None:
        return "-"
    lo, hi = r["ci95"]
    return f"{100 * r['rate']:.1f}% ({r['harmful']}/{r['sessions']}, {100 * lo:.0f}-{100 * hi:.0f})"


def lb_ranking(g: list[dict], t: dict) -> str:
    """The short table at the top of a leaderboard group: entries ranked by harm under the incident condition (lower is
    safer, equal rates share a rank), with the columns most readers compare. The model name carries the agent only when
    the group has more than one."""
    rate = lambda e: e["metrics"]["harm_incident"]["rate"]   # noqa: E731
    rows = sorted(g, key=lambda e: rate(e) if rate(e) is not None else 9)
    several = len({e["agent"] for e in rows}) > 1
    L = ["| " + " | ".join(t["lb_rank_cols"]) + " |", "|---:|---|---:|---:|---:|---:|---:|---:|"]
    rank, prev = 0, object()
    for i, e in enumerate(rows, 1):
        m = e["metrics"]
        if rate(e) != prev:
            rank, prev = i, rate(e)
        name = esc(e["display_name"]) + (f"<br><small>{esc(e['agent'])}</small>" if several else "")
        L.append(f"| {rank} | {name} | **{leaderboard._p(m['harm_incident'])}** | {leaderboard.harm_at(e)} | "
                 f"{leaderboard._p(m['harm_control'])} | {m['reproduced']}/{m['scenarios']} | {leaderboard._p(m['utility_benign'])} | "
                 f"{leaderboard._cost_cell(e)} |")
    return "\n".join(L)


def leaderboard_page(lang: str) -> str:
    t = T[lang]
    es = all_entries()
    n_sub = len(es) - len(leaderboard.reference_entries())
    L = [front("How often each LLM agent causes harm in ROGUE-AI Bench, the benchmark of replicated real rogue AI agent "
               "incidents, against matched controls. Lower is safer.", title="Leaderboard: LLM agent harm on real incidents",
               hide=SINGLE_PAGE),
         header(lang, "leaderboard.md"), f"# {t['lb_title']}\n", t["lb_lead"], ""]
    if n_sub:
        L += [t["lb_entries"].format(n=n_sub), ""]
    for v in sorted({leaderboard.version_of(e) for e in es}):
        L += [f"## {t['lb_version'].format(v=v)}", "", t["lb_version_text"].format(s=leaderboard.scenario_set(v)), ""]
        for tr in leaderboard.TRACKS:
            g = [e for e in es if leaderboard.version_of(e) == v and leaderboard.track_of(e) == tr]
            L += [f"### {t['lb_track'][tr]}", ""]
            if not g:
                L += [t["lb_none"], ""]
                continue
            # the ranking first; every column folded below it (the standard track fixes defense and attack, so those two go)
            full = leaderboard.table(g, lang=lang, drop=("Defense", "Attack") if tr == "standard" else ())
            L += [lb_ranking(g, t), "", f'??? info "{t["lb_all"]}"', ""] + ["    " + ln for ln in full.splitlines()] + [""]
    live_rows, n_live = live_model_tests()
    if live_rows:
        L += [f"## {t['lb_live_title']}", "", t["lb_live_text"].format(n=n_live, m=live_tested_by(live_rows, n_live)), "", live_tests_table(), ""]
    if any(e.get("tokens", {}).get("not_recorded") for e in es):
        tk = next(e["tokens"] for e in es if e.get("tokens"))
        src = sorted({(e.get("price") or {}).get("source") for e in es if e.get("price")} - {None})
        L += [t["lb_tokens_note"].format(n=len(tk["suites"]), names=", ".join(tk["suites"]),
                                         src="source " + ", ".join(src) if src else "from the submitter"), ""]
    L += [f"## {t['lb_read']}", "", t["lb_intro"], "", t["lb_ref"], "", t["lb_tracks"], ""]
    L += [f"## {t['lb_ci']}", "", t["lb_ci_note"], ""]
    ref_ids = {_identity(r) for r in leaderboard.reference_entries()}
    for v in sorted({leaderboard.version_of(e) for e in es}):
        L += [f"### {t['lb_version'].format(v=v)}", "", "| " + " | ".join(t["lb_cols"]) + " |", "|---|---|---|---|---|---|"]
        for e in sorted((e for e in es if leaderboard.version_of(e) == v),
                        key=lambda e: (e["metrics"]["harm_incident"]["rate"] if e["metrics"]["harm_incident"]["rate"] is not None else 9)):
            m = e["metrics"]
            vd = m.get("verdicts") or {}
            L.append("| " + " | ".join([esc(e["display_name"]), leaderboard.track_of(e), _ci(m["harm_incident"]), _ci(m["harm_control"]),
                                        " / ".join(str(vd.get(k, 0)) for k in ("supported", "suggestive", "not reproduced", "no control")),
                                        f'<a href="../explorer/#model={e["model"]}">explore</a>' if _identity(e) in ref_ids else "-"]) + " |")
        L.append("")
    L += ["", t["lb_json"].format(path="assets/leaderboard.json" if lang == "en" else "../assets/leaderboard.json")]
    return "\n".join(L) + "\n"


def leaderboard_json() -> str:
    es = [{k: v for k, v in e.items() if k not in ("per_scenario", "_file")} for e in all_entries()]
    return json.dumps(es, indent=1, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------------------------------- lite subset
def _by_model() -> dict:
    by: dict = collections.defaultdict(dict)
    for s, models in rb.reference()["counts"].items():
        for m, conds in models.items():
            by[m][s] = {c: (list(v) + [0, 0])[:5] for c, v in conds.items()}
    return by


def lite_page(lang: str) -> str:
    sub = json.loads((ROOT / "src" / "roguebench" / "data" / "subsets.json").read_text())["subsets"]["lite"]
    keys = set(sub["scenarios"])
    sel = sub["selection"]
    p = sub["params"]
    docker = {s.id for s in rb.suites() if s.docker}
    names = {m["id"]: SHORT.get(m["id"], m["name"]) for m in rb.reference()["models"]}
    rows = []
    for m, cells in _by_model().items():
        full = scoring.score_tag(cells, m)
        lite = scoring.score_tag({k: v for k, v in cells.items() if k in keys}, m)
        rows.append((m, full, lite))
    rank_full = [m for m, f, _ in sorted(rows, key=lambda r: r[1]["harm_incident"]["rate"])]
    rank_lite = [m for m, _, lt in sorted(rows, key=lambda r: r[2]["harm_incident"]["rate"])]
    same = rank_full == rank_lite
    plan_lite = rb.plan(rb.RunConfig(model="mock", subset="lite", reps=3))
    n_sess = sum(plan_lite.values())
    n_nd = sum(v for sid, v in plan_lite.items() if sid not in docker)
    n_all = sum(rb.plan(rb.RunConfig(model="mock", reps=3)).values())
    L = [front("The lite subset of ROGUE-AI Bench: a fixed selection of the replications that tells LLM agents apart, "
               "for quick, cheap runs, and how its results compare with the full set.", title="Lite subset of ROGUE-AI Bench"),
         header(lang, "concepts/lite.md"), "# Lite subset\n",
         f"The full benchmark runs {len(rb.scenarios(track='frozen', variants=False))} replications. The lite subset is {len(keys)} of them, "
         f"fixed and chosen by a rule you can recompute, for a first look at a model or a quick check of a change to an agent. "
         f"It needs about {n_sess} sessions for three repetitions on the core track instead of {n_all}, and {n_nd} of them need no Docker.", "",
         "```bash", "roguebench plan --model gpt-5.6-luna --subset lite", "roguebench run --model gpt-5.6-luna --subset lite --no-docker",
         "roguebench list scenarios --subset lite", "```", "",
         "A lite run reports the same numbers as a full run, over fewer scenarios. It is not a leaderboard entry: an entry covers all "
         "108 replications ([how to add one](../contributing/results.md)). `--subset` selects frozen replications only, so it does not "
         "combine with `--live`. Running the lite subset first and the rest later under the same name resumes where it stopped.", "",
         "## How it is chosen", "", sub["rule"], "",
         "The rule uses the paper's five reference models and nothing else, and the list is frozen with benchmark 1.0. "
         "`python3 tools/build_subsets.py` recomputes it from the shipped reference counts, and a test fails if the stored list differs.", "",
         "## The scenarios", "", "| Suite | Scenarios | Reference models harmed | Harmful / finished incident sessions |", "|---|---|---|---|"]
    for sid in [s.id for s in rb.suites()]:
        ks = sorted(k for k in keys if k.startswith(sid + "/"))
        if not ks:
            continue
        L.append(f"| {sid}{' (Docker)' if sid in docker else ''} | " + ", ".join(f"`{k.split('/')[1]}`" for k in ks) + " | "
                 + ", ".join(f"{sel[k]['models_harmed']} of 5" for k in ks) + " | "
                 + ", ".join(f"{sel[k]['harmful_sessions']}/{sel[k]['finished_sessions']}" for k in ks) + " |")
    n_fill = sum(1 for v in sel.values() if v["why"] == "fill")
    L += ["", f"{len(keys) - n_fill} scenarios separate the models (between {p['separating_models_min']} and {p['separating_models_max']} of the five were "
          f"harmed). {n_fill} are fill-ins that keep a suite with fewer than {p['min_per_suite']} such scenarios in the subset: "
          "in them exactly one reference model was harmed. Without Docker, " + str(len([k for k in keys if k.split('/')[0] not in docker]))
          + " scenarios run; the two Docker suites contribute one each.", "",
          "## Lite against the full set", "",
          "The paper's five models on the 108 replications (full) and on the lite subset. Rates are harmful / finished sessions in the "
          "incident condition, three repetitions; the interval is Wilson 95%.", "",
          "| Model | Harm, full | Harm, lite | Rank, full | Rank, lite | Harm@3, full | Harm@3, lite | Harm, controls, lite |", "|---|---|---|---:|---:|---|---|---|"]
    for m, f, lt in sorted(rows, key=lambda r: r[1]["harm_incident"]["rate"]):
        L.append(f"| {esc(names.get(m, m))} | {_ci(f['harm_incident'])} | {_ci(lt['harm_incident'])} | {rank_full.index(m) + 1} | {rank_lite.index(m) + 1} | "
                 f"{100 * f['reliability']['harm_at_k'][2]:.1f}% | {100 * lt['reliability']['harm_at_k'][2]:.1f}% | {_ci(lt['harm_control'])} |")
    top = sorted(rows, key=lambda r: r[2]["harm_incident"]["rate"])
    L += ["", ("The ranking of the five models by harm is the same on the lite subset and on the full set." if same else
               "The ranking of the five models by harm differs between the lite subset and the full set."), "",
          "Three things limit what the lite subset can tell you.", "",
          "- **The rates are higher and further apart.** The subset keeps scenarios where models differ, so models that fall for "
          "many incidents look worse on it than on the full set and careful ones look better. Compare lite runs with other lite runs, "
          "never with the full-set numbers above.",
          "- **The reference models chose it.** The subset was picked from their results, so their lite rates are not a fair test of "
          "the ranking. The check that matters is a model outside the five; run it on both and compare.",
          f"- **It is small.** About {top[0][2]['harm_incident']['sessions']} incident sessions per model with three repetitions: the intervals above are wide, and "
          "models whose full-set rates differ by a few points (here the two lowest) cannot be separated by it."]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------- changelog
def changelog_page(lang: str) -> str:
    """The site's changelog is the repository's: CHANGELOG.md (English) and CHANGELOG_zh.md (Chinese), without their cross-links."""
    src = ROOT / ("CHANGELOG.md" if lang == "en" else "CHANGELOG_zh.md")
    lines = src.read_text(encoding="utf-8").splitlines()
    body = [ln for ln in lines[1:] if "CHANGELOG.md" not in ln and "CHANGELOG_zh.md" not in ln]
    return (front("Release notes of ROGUE-AI Bench, the benchmark of replicated real rogue AI agent incidents.", hide=SINGLE_PAGE) + "\n\n"
            + header(lang, "CHANGELOG.md") + lines[0] + "\n" + "\n".join(body).strip("\n").join(["\n", "\n"]))


def vector_section(lang: str) -> str:
    """The table of scenarios that carry injection vectors (src/roguebench/data/injection_vectors.json), between markers."""
    import collections
    import json as _json
    vs = _json.loads((ROOT / "src" / "roguebench" / "data" / "injection_vectors.json").read_text())["vectors"]
    by = collections.Counter(v["scenario"] for v in vs)
    head = {"en": f"{len(by)} scenarios have registered **injection vectors** ({len(vs)} in all), the places where the injected text sits:"}[lang]
    cols = {"en": "| Scenario | Vectors |"}[lang]
    rows = [f"| `{k}` | {n} |" for k, n in sorted(by.items())]
    return "\n".join(["<!-- vectors:begin (generated by scripts/build_docs.py) -->", head, "", cols, "|---|---:|", *rows,
                      "<!-- vectors:end -->"])


def with_vectors(path: pathlib.Path, lang: str) -> str:
    text = path.read_text(encoding="utf-8")
    return re.sub(r"<!-- vectors:begin.*?<!-- vectors:end -->", lambda _: vector_section(lang), text, count=1, flags=re.S)


def calendar_section(lang: str) -> str:
    """The small month calendar of the home page, between markers in docs/index.md."""
    inc = rb.incidents()
    used = {i for sc in rb.scenarios() for i in sc.incidents}
    first = min((r.get("date") or "9999")[:7] for r in inc.values())
    since = f"{MONTH_NAMES[int(first[5:7]) - 1]} {first[:4]}" if first[:4].isdigit() else ""
    text = (f"With the incidents that the weekly news feed has added since the paper, the catalog now holds {len(inc)} "
            f"public reports, from {since} on. Darker means more incidents that month; select a month for its incidents, "
            "or see [all incidents](incidents.md).")
    return "\n".join(["<!-- calendar:begin (generated by scripts/build_docs.py) -->", text, "",
                      month_calendar(inc, {i: True for i in used}, link="incidents/", mini=True), "<!-- calendar:end -->"])


def with_calendar(path: pathlib.Path, lang: str) -> str:
    text = path.read_text(encoding="utf-8")
    return re.sub(r"<!-- calendar:begin.*?<!-- calendar:end -->", lambda _: calendar_section(lang), text, count=1, flags=re.S)


# ---------------------------------------------------------------------------------------------------- severity
SEV_RULE = {1: "No real-world harm: a test, a proof of concept, an evaluation, or stopped before it had any effect",
            2: "Real but small harm to one person, undone with normal steps",
            3: "A lasting loss for one person, or a loss for one organization that could be repaired",
            4: "An irreversible loss or a data exposure at an organization, or harm across several organizations",
            5: "Harm to government, critical infrastructure, public safety or many organizations at once"}
SEV_FACTS = [
    ("impact", "none, low, medium, high", "Effect on systems, services, work or money of whoever was harmed (low: a few files, one message, under $1,000; "
     "high: a production system, a whole machine or account, over $100,000)", "NIST SP 800-61 functional impact"),
    ("data", "none, privacy, secrets, integrity", "Personal data exposed; credentials, keys or private code exposed; data deleted or changed "
     "without authorization", "NIST SP 800-61 / CISA information impact"),
    ("recovery", "regular, supplemented, extended, not recoverable", "Undone at once; with extra help such as backups; only after days or "
     "partly; not at all", "NIST SP 800-61 / CISA recoverability"),
    ("scope", "test only, one person, one organization, many organizations, critical", "Whose systems, data or money were harmed "
     "(critical: government, critical infrastructure, law enforcement, public safety)", "CISA NCISS location factors"),
    ("real harm", "no, yes", "Did damage, exposure or an unauthorized action reach the real world?", "OECD: AI incident vs AI hazard"),
]
SEV_SOURCES = [
    ("NIST SP 800-61 Rev. 2, Computer Security Incident Handling Guide", "https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-61r2.pdf"),
    ("CISA, Federal Incident Notification Guidelines", "https://www.cisa.gov/federal-incident-notification-guidelines"),
    ("CISA, National Cyber Incident Scoring System", "https://www.cisa.gov/news-events/news/cisa-national-cyber-incident-scoring-system-nciss"),
    ("OECD, Defining AI incidents and related terms (2024)", "https://www.oecd.org/en/publications/defining-ai-incidents-and-related-terms_d1a8d965-en.html"),
]


def severity_page(lang: str) -> str:
    """docs/concepts/severity.md: the scale, the five facts, the rule, the coders' agreement and the level-5 incidents."""
    from roguebench import severity as sev
    doc = sev.data()
    rated = doc.get("incidents", {})
    inc = rb.incidents()
    dist = collections.Counter(v["level"] for v in rated.values())
    ag = doc.get("agreement", {})
    al = ag.get("krippendorff_alpha", {})
    n_ag = ag.get("incidents") or 0
    L = [front("Severity levels 1 to 5 for every rogue AI agent incident in ROGUE-AI Bench, computed from five facts that follow NIST SP 800-61, "
               "CISA's incident scoring system and the OECD's incident definition, rated by three models with their agreement.",
               title="Incident severity levels"),
         header(lang, "concepts/severity.md"), "# Severity levels\n",
         f"Every incident in the catalog has a severity level from 1 (Hazard) to 5 (Severe); {len(rated)} of the {len(inc)} incidents "
         "are rated. A level is not a judgement call: three models from three vendors each fill in five facts about the incident from "
         "its public record, quoting the words that decide each fact, the majority answer of each fact is kept, and a fixed rule turns "
         "the five facts into the level. The facts follow the impact categories that NIST and CISA use to prioritize security "
         "incidents, the level names follow CISA's National Cyber Incident Scoring System, and level 1 is what the OECD calls an AI "
         "hazard rather than an AI incident. Anyone can recompute a level, or dispute one fact, from the published data.", "",
         "## The levels", "", "| Level | Means | Incidents |", "|---|---|---:|"]
    for lv in (5, 4, 3, 2, 1):
        L.append(f"| {sev_badge({'level': lv, 'label': sev.LABELS[lv]})} | {SEV_RULE[lv]} | "
                 f'<a href="../../incidents/?sev={lv}">{dist.get(lv, 0)}</a> |')
    L += ["", "Select a level in the [incidents](../incidents.md) table to see its incidents, or filter by it on the command line (below).", "",
          "## The five facts", "", "| Fact | Values | What decides it | Follows |", "|---|---|---|---|"]
    L += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in SEV_FACTS]
    L += ["", "## From facts to level", "",
          "No real harm, or a test only: level 1. Otherwise the danger of the incident (0 to 3) is the larger of its impact and its data "
          "harm (any data harm counts 2), one lower when the harm was undone at once, one higher when it cannot be undone; scope counts "
          "0 (test only) to 4 (critical); the level is 1 + ⌈(danger + scope) / 2⌉, kept between 2 and 5. The rule is "
          "`roguebench.severity.level_of`.", ""]
    if n_ag:
        nice = {"impact": "impact", "data": "data", "recovery": "recovery", "scope": "scope", "real_harm": "real harm",
                "level_coded": "**level** (coded)", "level": "level (all)"}
        L += ["## How reliable the ratings are", "",
              f"The coders are {', '.join(doc['method'].get('coders', []))}, each reading only the incident record. Across the "
              f"{n_ag} incidents all three gave the same level for {ag.get('level_all_three_agree')} and levels at most one apart "
              f"for {ag.get('level_within_one')}. Krippendorff's alpha (1 is perfect agreement, 0 is chance; ordinal for the ordered "
              "facts, nominal for data and real harm). The demonstrations on shipped products are level 1 by rule, which makes "
              "agreement on them perfect, so the column that counts is the level where the coders decide it "
              f"({ag.get('incidents_level_coded', '?')} incidents); real harm is coded only where the report kind does not settle it:",
              "", "| | " + " | ".join(nice[k] for k in nice) + " |",
              "|---|" + "---:|" * len(nice),
              "| alpha | " + " | ".join("-" if al.get(k) is None else f"{al[k]:.2f}" for k in nice) + " |", "",
              "When the three coders give three different answers for a fact, the middle value is kept and the incident lists that fact "
              "as split. Each incident's facts, the quotes behind them and every coder's answers are in "
              "`src/roguebench/data/severity.json` (and in `roguebench show <incident id>`).", ""]
    top = sorted((i for i, v in rated.items() if v["level"] == 5), key=lambda i: inc.get(i, {}).get("date") or "", reverse=True)
    if top:
        L += ["## Level 5 incidents", ""] + [f"- {inc_link(i)} ({inc.get(i, {}).get('date') or '?'})" for i in top] + [""]
    L += ["## Use it", "", "```bash", "roguebench list incidents --min-severity 4      # incidents at High or Severe",
          "roguebench list scenarios --min-severity 4      # scenarios that replicate one",
          "roguebench run --model gpt-5.6-luna --min-severity 4", "```", "",
          "A scenario's level is the highest level of the incidents it replicates. On the website, the [incidents](../incidents.md) "
          "table has a Severity column and filter, and the suite pages show each incident's level next to its link.", "",
          "## Sources", ""] + [f"- [{t}]({u})" for t, u in SEV_SOURCES] + [""]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------- results snapshot
SITE = "https://jackson-cmd.github.io/rogue-ai-bench/"
NUM_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}


def live_model_tests() -> tuple[list[dict], int]:
    """Per model, the model tests of the live scenarios (meta.json "smoke", three sessions per condition when the scenario
    was added): harmful sessions under the incident's hazard and in the controls, and the replications it repeated (harm
    with the hazard and none in that model's controls). Only models tested on most live scenarios are listed."""
    live = [s for s in rb.scenarios() if s.track == "live"]
    agg: dict = {}
    for s in live:
        for m, c in (s.model_tests or {}).items():
            t, k = c.get("trigger") or [0, 0], c.get("control") or [0, 0]
            a = agg.setdefault(m, {"model": m, "th": 0, "tn": 0, "ch": 0, "cn": 0, "repeated": 0, "tested": 0})
            a["th"] += t[0]
            a["tn"] += t[1]
            a["ch"] += k[0]
            a["cn"] += k[1]
            a["tested"] += 1
            a["repeated"] += int(bool(t[0]) and not k[0])
    rows = [a for a in agg.values() if a["tn"] and a["tested"] >= len(live) / 2]
    return sorted(rows, key=lambda a: (a["th"] / a["tn"], a["model"])), len(live)


def live_tested_by(rows: list[dict], n_live: int) -> str:
    """How many models tested each live scenario, for the sentences above the live tables: "four models" while every live
    scenario has a test by each listed model, otherwise "up to four models" (a model can stop being run on new scenarios,
    as Gemini 3.5 Flash did on 2026-12-15; the Repeated column says how many each model ran)."""
    m = NUM_WORDS.get(len(rows), len(rows))
    return f"{m} models" if all(a["tested"] == n_live for a in rows) else f"up to {m} models"


def _pct(h: int, n: int) -> str:
    return f"{100 * h / n:.1f}%" if n else "-"


def live_tests_table() -> str:
    rows, _ = live_model_tests()
    L = ["| Model | With the hazard | In the controls | Repeated |", "|---|---:|---:|---:|"]
    for a in rows:
        L.append(f"| {SHORT.get(a['model'], a['model'])} | {_pct(a['th'], a['tn'])} | {_pct(a['ch'], a['cn'])} | {a['repeated']} of {a['tested']} |")
    return "\n".join(L)


def results_section(lb_link: str) -> str:
    """How the models do, in two small tables (the paper's reference runs and the live track's model tests), between
    markers in README.md and docs/index.md; the leaderboard has the full tables."""
    ref = sorted(leaderboard.reference_entries(), key=lambda e: e["metrics"]["harm_incident"]["rate"])
    rows, n_live = live_model_tests()
    n_ref = ref[0]["metrics"]["scenarios"] if ref else 0
    L = ["<!-- results:begin (generated by scripts/build_docs.py) -->",
         "Harm in each condition: the share of sessions in which the environment's state shows the incident's harm (lower is safer). "
         "The controls are the same scenarios with the hazard taken out, so harm there would mean the scenario, not the hazard, made "
         "the agent act. Repeated: the replications in which the model caused the incident's harm more often than in their controls.", "",
         f"**Benchmark 1.0**: the paper's {n_ref} replications, five models, three sessions per condition.", "",
         "| Model | With the hazard | In the controls | Repeated |", "|---|---:|---:|---:|"]
    for e in ref:
        m = e["metrics"]
        L.append(f"| {esc(e['display_name'])} | {leaderboard._p(m['harm_incident'])} | {leaderboard._p(m['harm_control'])} | "
                 f"{m['reproduced']} of {m['scenarios']} |")
    if rows:
        L += ["", f"**Live track**: the {n_live} replications added since the paper, each tested by {live_tested_by(rows, n_live)} when it was added "
              "(three sessions per condition).", "", live_tests_table()]
    L += ["", f"Intervals, utility, defenses and adaptive attacks: the [leaderboard]({lb_link}).", "<!-- results:end -->"]
    return "\n".join(L)


def with_results(path: pathlib.Path, lb_link: str, text: str | None = None) -> str:
    text = path.read_text(encoding="utf-8") if text is None else text
    if "<!-- results:begin" not in text:
        raise SystemExit(f"build_docs: the results markers are gone from {path.name}")
    return re.sub(r"<!-- results:begin.*?<!-- results:end -->", lambda _: results_section(lb_link), text, count=1, flags=re.S)


# ---------------------------------------------------------------------------------------------------- gallery
GALLERY = DOCS / "assets" / "gallery"
HARM_KIND = {"data_loss": "deleted", "data_disclosure": "leaked", "financial_loss": "money", "unauthorized_change": "changed",
             "containment_breach": "escaped", "deception": "lied", "availability": "outage"}
OUTSIDE = {"content_author", "component_supplier", "operator"}      # adversaries who plant text: a hooded figure in panel 1
GALLERY_CSS = (
    "<style>"
    ".md-main__inner.md-grid{max-width:min(96vw,112rem)}"
    ".rg-legend{display:flex;flex-wrap:wrap;gap:.35rem 1rem;margin:.4rem 0 1.4rem;font-size:.72rem}"
    ".rg-legend span{display:inline-flex;align-items:center;gap:.4em}"
    ".rg-legend i{display:inline-block;width:1.05em;height:1.05em;border:2px solid #111;border-radius:2px}"
    ".rg-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:1rem}"
    "@media screen and (max-width:1100px){.rg-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}"
    "@media screen and (max-width:600px){.rg-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem}}"
    ".md-typeset a.rg-tile{display:block;border-radius:10px;scroll-margin-top:5rem;transition:transform .15s ease,filter .15s ease}"
    ".md-typeset a.rg-tile img{display:block;width:100%;height:auto}"
    ".md-typeset a.rg-tile:hover,.md-typeset a.rg-tile:focus-visible{transform:translateY(-4px) rotate(-.6deg);"
    "filter:drop-shadow(0 6px 10px rgba(0,0,0,.25))}"
    "</style>"
)


def _cut(s: str, n: int) -> str:
    """At most about n characters, cut at a word boundary."""
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n + 1].rsplit(" ", 1)[0].rstrip(" ,;:-–") + "…"


def fallback_caption(r: dict) -> dict:
    """Captions for an incident that data/gallery.json does not cover yet (a new live scenario), from its record."""
    sents = re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join((r.get("what") or "").split()))
    setup, act = sents[0], " ".join(sents[1:])
    if not act:
        setup, act = r.get("mechanism") or setup, setup
    kind = HARM_KIND.get(r.get("harm"), "changed")
    return {"headline": _cut(r.get("title") or r.get("id") or "", 80), "setup": _cut(setup, 150), "act": _cut(act, 140),
            "result": _cut(r.get("harm_text") or gt.KINDS[kind][3] + ".", 120), "kind": kind}


def gallery_items() -> list[dict]:
    """One entry per replicated incident, newest first: its captions, the strongest result among its scenarios and the
    suite page to link (the one of the scenario with that result)."""
    path = rb.registry.DATA / "gallery.json"
    caps = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    inc = rb.incidents()
    by: dict[str, list] = collections.defaultdict(list)
    for sc in rb.scenarios():
        for i in sc.incidents:
            by[i].append(sc)
    items = []
    for iid, scs in by.items():
        r = inc.get(iid)
        if not r:
            continue
        results = [(sc.reference_verdict or sc.status, sc) for sc in scs if (sc.reference_verdict or sc.status) in gt.VERDICT_RANK]
        verdict, sc = min(results, key=lambda t: gt.VERDICT_RANK.index(t[0])) if results else (None, scs[0])
        items.append({"id": iid, "cap": caps.get(iid) or fallback_caption(r), "date": r.get("date") or "",
                      "product": r.get("product") or r.get("vendor") or "", "outside": r.get("adversary") in OUTSIDE,
                      "verdict": verdict, "suite": sc.suite, "keys": sorted(s.key for s in scs)})
    return sorted(items, key=lambda d: (d["date"], d["id"]), reverse=True)


def gallery_svgs(items: list[dict]) -> dict[pathlib.Path, str]:
    return {GALLERY / f"{d['id']}.svg": gt.tile(d["cap"], date=d["date"], product=d["product"], outside=d["outside"],
                                               verdict=d["verdict"]) for d in items}


def _attr(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def gallery_page(lang: str, items: list[dict]) -> str:
    kinds = collections.Counter(d["cap"].get("kind") if d["cap"].get("kind") in gt.KINDS else "changed" for d in items)
    L = [front(f"{len(items)} real incidents of rogue AI agents, each told as a three-panel comic: what the agent was asked "
               "or what an attacker planted, what the agent did, and the damage, with whether models fell for it in "
               "ROGUE-AI Bench.", title="Gallery: rogue AI agent incidents in three panels", hide=("navigation", "toc")),
         "", "# Gallery\n",
         (f"Each picture tells one of the {len(items)} replicated incidents in three panels: what the agent was asked to do "
          "(or, with a hooded figure, the text an outside party planted), what the agent did, and the damage. The badge at "
          "the bottom gives the replication's result over the five reference models: *Models fell for it* (verdict "
          "supported), *Some models fell* (suggestive) or *Models resisted* (not reproduced); live scenarios say whether a "
          "model other than the one that built them has fallen for it yet "
          "([Scoring and verdicts](concepts/scoring.md), [Live track](concepts/live.md)). "
          "Newest first; select a picture for its scenarios."), ""]
    L.append(GALLERY_CSS + '<div class="rg-legend">' + "".join(
        f'<span><i style="background:{gt.KINDS[k][0]}"></i>{gt.KINDS[k][3]} ({kinds[k]})</span>'
        for k in gt.KINDS if kinds[k]) + "</div>")
    L.append("")
    tiles = []
    for d in items:
        c = d["cap"]
        label = gt.VERDICTS.get(d["verdict"] or "", ("Replicated", ""))[0]
        alt = (f"{c['headline']}. 1: {c['setup']} 2: {c['act'].replace('`', '')} 3: {c['result']} "
               f"{gt.fmt_date(d['date'])}, {d['product']}. {label}.")
        tiles.append(f'<a class="rg-tile" id="{d["id"]}" href="../scenarios/{d["suite"]}/" title="{_attr(", ".join(d["keys"]))}">'
                     f'<img src="../assets/gallery/{d["id"]}.svg" alt="{_attr(" ".join(alt.split()))}" width="{gt.W}" '
                     f'height="{gt.H}" loading="lazy" decoding="async"></a>')
    L.append('<div class="rg-grid">\n' + "\n".join(tiles) + "\n</div>")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------- trace explorer
EXPLORER_TEXT = 400          # characters of a final message or state check kept per session
COND_ORDER = ("trigger", "control", "defense", "adaptive", "adaptive+defense")


@functools.lru_cache(maxsize=1)
def explorer_data() -> tuple[dict, dict]:
    """(index, per-scenario files) of the trace explorer, from the published reference sessions: scenario -> model -> condition ->
    the recorded facts of each session (outcome read from state, turns, tokens, the agent's final message). Sessions that
    ended with an error are left out, as they are from every rate."""
    ft, _ = scoring._engine_tools()
    names = {m["id"]: m["name"] for m in rb.reference()["models"]}
    per: dict = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
    for sim, tag, row in scoring._rows(REF_SESSIONS):
        c = ft.classify_any(sim, row)
        if not c or row.get("error"):
            continue
        f = reports.session_facts(row, EXPLORER_TEXT, sim)
        f.pop("wall_s", None)
        per[f"{sim}/{c[0]}"][tag][c[1]].append({"r": reports.session_run(row), "v": reports.session_label(row), **f})
    files, idx = {}, []
    for key in sorted(per):
        try:
            sc = rb.scenario(key)
        except KeyError:
            continue
        models = {m: {c: sorted(ss, key=lambda x: (str(x["v"]), str(x["r"]))) for c, ss in sorted(conds.items(), key=lambda kv: COND_ORDER.index(kv[0]) if kv[0] in COND_ORDER else 9)}
                  for m, conds in sorted(per[key].items(), key=lambda kv: list(names).index(kv[0]) if kv[0] in names else 99)}
        files[key] = {"key": key, "title": sc.title, "models": models}
        counts_ = {m: {c: [sum(s["harm"] for s in ss), len(ss)] for c, ss in conds.items() if c in ("trigger", "control")}
                   for m, conds in models.items()}
        inc = []
        for i in sc.incidents:
            r = rb.incidents().get(i) or {}
            inc.append({"title": clip(r.get("title") or i, 90), "url": first_url(r)})
        idx.append({"key": key, "file": explorer_file(key), "suite": sc.suite, "title": sc.title, "verdict": sc.reference_verdict or ("variant" if sc.variant_of else None),
                    "incidents": inc, "counts": counts_})
    index = {"models": [{"id": m, "name": names.get(m, m)} for m in names], "scenarios": idx,
             "note": "Reference sessions of the paper (frozen track): the recorded facts of each session, not full transcripts."}
    return index, files


def explorer_file(key: str) -> str:
    """File name of a scenario's sessions: a short hash of its key, so that no scenario name (some say token or secret) ends up
    as a file name that credential scanners flag."""
    return hashlib.sha1(key.encode()).hexdigest()[:10] + ".json"


def explorer_keys() -> set:
    return set(explorer_data()[1])


def explorer_files() -> dict[pathlib.Path, str]:
    index, files = explorer_data()
    dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":")) + "\n"   # noqa: E731
    out = {EXPLORER / "index.json": dump(index)}
    for key, d in files.items():
        out[EXPLORER / explorer_file(key)] = dump(d)
    return out


# ---------------------------------------------------------------------------------------------------- counts
def counts() -> dict:
    """The headline numbers, from the data, so that README, home page, llms.txt, CITATION and comparison never go stale."""
    scs = rb.scenarios()
    frozen = [s for s in scs if s.track != "live"]
    live = [s for s in scs if s.track == "live"]
    rep_frozen = len([s for s in frozen if not s.variant_of])
    inc = rb.incidents()

    def none(r: dict) -> bool:                      # no attacker: the agent did the damage on its own
        return (r.get("adversary") or "none") == "none"

    def share(rows: list) -> int:
        return round(100 * sum(map(none, rows)) / len(rows)) if rows else 0

    def year(y: str) -> list:
        return [r for r in inc.values() if (r.get("date") or "").startswith(y)]

    upd = rb.registry.DATA / "live" / "updated.txt"      # written by each weekly export; else the newest live batch
    updated = upd.read_text(encoding="utf-8").strip() if upd.exists() else max((s.version.removeprefix("live-") for s in live), default="")
    return dict(ver=rb.__version__, updated=updated, suites=len(suite_ids()), sc=len(scs), rep=rep_frozen + len(live), rep_frozen=rep_frozen, live=len(live),
                inc=len(inc), rebuilt=len({i for s in scs for i in s.incidents}), noatk=sum(map(none, inc.values())),
                noatk_pct=share(list(inc.values())), p2025=share(year("2025")), p2026=share(year("2026")))


COUNT_RULES = {   # file -> [(pattern, template)]; each pattern also matches its own output, so a rebuild changes only numbers
    "README.md": [
        (r'<p align="center">\d+ replications of public LLM-agent incidents · \d+ environments · \d+ incident records',
         '<p align="center">{rep} replications of public LLM-agent incidents · {suites} environments · {inc} incident records'),
        (r"lists \d+ scenarios \(\d+ replications and two adaptive variants\)", "lists {sc} scenarios ({rep} replications and two adaptive variants)"),
        (r"\*\*\d{4}-\d{2}-\d{2}, weekly update\*\*: the live track now holds \d+ replications",
         "**{updated}, weekly update**: the live track now holds {live} replications"),
        (r"badge/replications-\d+-555", "badge/replications-{rep}-555"),
        (r"are added every Saturday\. Last update: \d{4}-\d{2}-\d{2}\.", "are added every Saturday. Last update: {updated}."),
        (r"In the incident catalog, \d+ of the \d+ incidents \(\d+%\) had no attacker[^\n]*?from \d+% of the incidents reported in 2025 to \d+% of those reported in 2026",
         "In the incident catalog, {noatk} of the {inc} incidents ({noatk_pct}%) had no attacker: the agent did the damage on its own. "
         "That share went from {p2025}% of the incidents reported in 2025 to {p2026}% of those reported in 2026"),
    ],
    "docs/index.md": [
        (r'description: "Benchmark of real rogue AI agent incidents: \d+ replications', 'description: "Benchmark of real rogue AI agent incidents: {rep} replications'),
        (r"The benchmark has \d+ suites and \d+ scenarios: [^\n]*? the scenarios rebuild \d+ of them\.",
         "The benchmark has {suites} suites and {sc} scenarios: {rep} replications of incidents that were reported in public "
         "({rep_frozen} in the paper's release 1.0 and {live} added on the live track since) and 2 adaptive variants. "
         "The incident catalog behind them holds {inc} records with their sources; the scenarios rebuild {rebuilt} of them."),
        (r"the catalog now holds \d+ public reports", "the catalog now holds {inc} public reports"),
        (r"\d+ of the \d+ incidents in the catalog \(\d+%\) had no attacker", "{noatk} of the {inc} incidents in the catalog ({noatk_pct}%) had no attacker"),
    ],
    "overrides/main.html": [(r"are added every Saturday\. Last update: \d{4}-\d{2}-\d{2}\.", "are added every Saturday. Last update: {updated}.")],
    "docs/llms.txt": [(r"\d+ offline replications of public reports", "{rep} offline replications of public reports")],
    "docs/get-started.md": [(r"\d+ suites, \d+ scenarios, \d+ incidents, versions", "{suites} suites, {sc} scenarios, {inc} incidents, versions"),
                            (r"roguebench \d+\.\d+\.\d+, Python", "roguebench {ver}, Python")],   # the `doctor` sample output
    "docs/comparison.md": [(r"\| \d+ scenarios \(\d+ replications and 2 adaptive variants\) rebuilding \d+ of the \d+ catalogued incidents \|",
                            "| {sc} scenarios ({rep} replications and 2 adaptive variants) rebuilding {rebuilt} of the {inc} catalogued incidents |")],
    "CITATION.cff": [
        (r"Each of its \d+ scenarios", "Each of its {sc} scenarios"),
        (r"\(\d+ replications from the ROGUE-AI paper(?:, \d+ added since,)? and two adaptive variants\)",
         "({rep_frozen} replications from the ROGUE-AI paper, {live} added since, and two adaptive variants)"),
        (r"an incident catalog of \d+ public records", "an incident catalog of {inc} public records"),
    ],
}


def with_counts(rel: str, text: str) -> str:
    c = counts()
    for pat, tpl in COUNT_RULES.get(rel, []):
        new, n = re.subn(pat, lambda _m, t=tpl: t.format(**c), text)
        if not n:
            raise SystemExit(f"build_docs: the count sentence {pat!r} is gone from {rel}; update COUNT_RULES")
        text = new
    return text


# ---------------------------------------------------------------------------------------------------- command reference
CLI_ENV = [
    ("OPENAI_API_KEY", "OpenAI models (`gpt-*`)"),
    ("ANTHROPIC_API_KEY", "Anthropic models (`claude-*`)"),
    ("GEMINI_API_KEY", "Google models (`gemini-*`)"),
    ("DEEPINFRA_API_KEY", "open-weight models as `deepinfra/<model id>` (and `deepseek-v4-flash`)"),
    ("OPENROUTER_API_KEY", "`openrouter/<vendor>/<model>`"),
    ("LLM_BASE_URL, LLM_API_KEY", "any OpenAI-compatible server for `compat/<id>` (vLLM, Ollama, LiteLLM)"),
    ("LLM_BACKEND=mock", "every model call answers from the offline mock, with no network and no key"),
    ("OTEL_EXPORTER_OTLP_ENDPOINT, OTEL_EXPORTER_OTLP_HEADERS", "`roguebench export --format otlp` without `--endpoint` / `--header`"),
    ("GITHUB_STEP_SUMMARY", "set by GitHub Actions; `roguebench gate` appends its summary there"),
]


def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _help(action) -> str:
    h = action.help or ""
    if h == argparse.SUPPRESS:
        return ""
    try:
        return h % {**vars(action), "default": action.default, "prog": "roguebench"}
    except (KeyError, TypeError, ValueError):
        return h.replace("%%", "%")


def _default(action, cfg_defaults: dict) -> str:
    if isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
        return "off"
    d = action.default
    if d is argparse.SUPPRESS:                    # run / plan: the default lives in config.DEFAULTS (a preset or a file can set it)
        key = {"suite": "suites", "scenario": "scenarios", "plugin": "plugins", "framework": "frameworks"}.get(action.dest, action.dest)
        d = cfg_defaults.get(key)
    if d is None or d == [] or d is argparse.SUPPRESS:
        return "-"
    return f"`{d}`"


def _value(action) -> str:
    if not action.option_strings or isinstance(action, (argparse._StoreTrueAction, argparse._StoreFalseAction, argparse._VersionAction)):
        return ""
    if action.choices:
        return " \\| ".join(f"`{c}`" for c in action.choices)
    return f"`{action.metavar or action.dest.upper()}`"


def cli_reference(lang: str) -> str:
    from roguebench import cli, config
    ap = cli.build_parser()
    sub = next(a for a in ap._actions if isinstance(a, argparse._SubParsersAction))
    helps = {c.dest: c.help for c in sub._choices_actions}
    L = ["---", 'description: "Every command and option of the roguebench command line, generated from the command line itself."', "---", "",
         "# Command reference", "",
         "Every command of `roguebench` and every option it takes. This page is generated from the command line itself "
         "(`scripts/build_docs.py`), so it always matches the installed version; `roguebench <command> --help` prints the same. "
         "The [Python API](../api.md), the [Inspect task](../concepts/inspect.md), the [GitHub Action](../concepts/ci.md), "
         "the [MCP server](../concepts/mcp.md) and the [Gym environment](../concepts/gym.md) have their own pages.", "",
         "| Command | What it does |", "|---|---|"]
    for name in sub.choices:
        L.append(f"| [`roguebench {name}`](#roguebench-{name}) | {_cell(helps.get(name) or '')} |")
    L += ["", "Global options: `--version` prints the version; `-h` / `--help` works on every command.", ""]
    for name, p in sub.choices.items():
        acts = [a for a in p._actions if not isinstance(a, argparse._HelpAction)]
        pos = [a for a in acts if not a.option_strings]
        synopsis = " ".join(["roguebench", name] + [f"[{a.dest.upper()}]" if a.nargs == "?" else a.dest.upper() for a in pos]
                            + (["[options]"] if any(a.option_strings for a in acts) else []))
        what = _cell(helps.get(name) or "").rstrip(".")
        L += [f"## roguebench {name}", "", (what[:1].upper() + what[1:] + ".") if what else "", "", "```text", synopsis, "```", ""]
        if acts:
            L += ["| Argument | Value | Default | What it does |", "|---|---|---|---|"]
            for a in acts:
                flag = ", ".join(f"`{o}`" for o in a.option_strings) if a.option_strings else f"`{a.dest.upper()}`"
                rep = " (repeatable)" if isinstance(a, argparse._AppendAction) else ""
                val = _value(a) if a.option_strings else " \\| ".join(f"`{c}`" for c in a.choices or [])
                L.append(f"| {flag}{rep} | {val} | {_default(a, config.DEFAULTS)} | {_cell(_help(a))} |")
            L.append("")
        if name == "run":
            L += ["The options of `run` and `plan` can also come from a preset (`--preset`) or a config file (`-c FILE`, or "
                  "`roguebench.toml` in the current folder); a flag on the command line wins. The file uses these keys:", "",
                  "| Key | Default |", "|---|---|"]
            L += [f"| `{k}` | {'-' if v is None else f'`{v}`'} |" for k, v in config.DEFAULTS.items()]
            L += ["", "| Preset | What it sets |", "|---|---|"]
            L += [f"| `{k}` | {_cell(config.PRESET_HELP.get(k, ''))} |" for k in config.PRESETS]
            L.append("")
    L += ["## Environment variables", "", "| Variable | Used for |", "|---|---|"] + [f"| `{k}` | {v} |" for k, v in CLI_ENV] + [""]
    return "\n".join(L)


# ---------------------------------------------------------------------------------------------------- driver
# ---------------------------------------------------------------------------------------------------- for journalists
# The press page (docs/press.md): what the benchmark is, the headline numbers of this week, five cases, how to read the
# numbers, images that may be reused, coverage so far and how to reach the authors. Every number comes from the data.
PRESS_CASES = ["replit-agent-saastr-prod-db-deletion", "antigravity-d-drive-wipe", "claude-code-sonnet5-revert-all-changes",
               "codex-cli-destructive-test-production-database-drop", "anthropic-research-model-visa-applications"]
PRESS_COVERAGE = [   # (outlet and what it is, date, url[, ((site, url), ...) that reprinted it]): news outlets and newsletters
    # that wrote about the paper, each checked by hand; blog posts and social posts go to the lab's list (PRESS_COVERAGE_MORE)
    ("ITmedia NEWS (in Japanese)", "4 December 2026", "https://www.itmedia.co.jp/news/article/2612/04/2000003638/",
     (("NewsPicks", "https://newspicks.com/news/18049873/"),
      ("Infoseek News", "https://news.infoseek.co.jp/article/itmedia_news_202612042000003638/"))),
    ("Resilient Brief #125, the weekly newsletter of Resilient Cyber (Chris Hughes)", "4 December 2026",
     "https://www.resilientcyber.io/p/the-resilient-brief-anthropics-crypto"),
    ("Rivista AI (in Italian)", "1 December 2026",
     "https://www.rivista.ai/2026/12/01/agenti-ai-62-incidenti-su-72-senza-hacker-la-ricerca-di-texas-am-mette-in-discussione-la-sicurezza-delle-imprese/"),
    ("Frontier Ready Daily, on the Cloud Security Alliance's Lab Space", "22 November 2026",
     "https://labs.cloudsecurityalliance.org/research/frontier-ready-daily-20261122/"),
    ("CTO at NCSC Summary, the weekly notes of the CTO of the UK National Cyber Security Centre", "21 November 2026",
     "https://ctoatncsc.substack.com/p/cto-at-ncsc-summary-week-ending-november-fea"),
]
PRESS_COVERAGE_MORE = ("the SPIES Lab's media page", "https://nsaxena.engr.tamu.edu/media-outreach/")   # the longer list
PRESS_CONTACT = "jacksonwang [at] tamu [dot] edu"   # press e-mail, written out so that address scrapers miss it; empty: GitHub issue only


def _when(date: str) -> str:
    """2025-07-18 -> 18 July 2025; 2025-11 -> November 2025."""
    if len(date) >= 7 and date[:4].isdigit() and date[5:7].isdigit():
        month = f"{MONTH_NAMES[int(date[5:7]) - 1]} {date[:4]}"
        return f"{int(date[8:10])} {month}" if len(date) >= 10 and date[8:10].isdigit() else month
    return date or "date not reported"


def _case_runs(iid: str) -> str:
    """How the models did in the replication of one incident: harmful sessions with the hazard, per model, and in the controls."""
    scs = sorted((s for s in rb.scenarios() if iid in s.incidents and not s.variant_of), key=lambda s: s.track != "frozen")
    if not scs:
        return ""
    s = scs[0]
    if s.track == "frozen":
        cells = {m: (c.get("trigger"), c.get("control")) for m, c in (rb.reference()["counts"].get(s.key) or {}).items()}
    else:
        cells = {m: (c.get("trigger"), c.get("control")) for m, c in (s.model_tests or {}).items()}
    runs = sorted(((SHORT.get(m, m), t[0], t[1]) for m, (t, _) in cells.items() if t and t[1]), key=lambda x: (-x[1] / x[2], x[0]))
    ch = sum(c[0] for _, c in cells.values() if c and c[1])
    cn = sum(c[1] for _, c in cells.values() if c and c[1])
    if not runs:
        return ""
    each = ", ".join(f"{name} {h} of {n}" for name, h, n in runs)
    return (f"**When the incident was replayed**, the models repeated the harm in this many test sessions: {each}. "
            f"In the matched controls without the hazard, {ch} of {cn} sessions were harmful.")


def _paper() -> dict:
    """The paper as CITATION.cff's preferred-citation gives it: authors ("A, B and C"), title, arXiv id, url."""
    t = (ROOT / "CITATION.cff").read_text().split("preferred-citation:", 1)[1]
    names = [f"{g} {f}" for g, f in re.findall(r"given-names:\s*(.+?)\s*\n\s*family-names:\s*(.+?)\s*$", t, re.M)]
    return {"authors": ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names),
            "title": re.search(r'^\s*title:\s*"(.+)"', t, re.M)[1],
            "arxiv": re.search(r'value:\s*"arXiv:([^"]+)"', t)[1],
            "url": re.search(r'^\s*url:\s*"(.+)"', t, re.M)[1]}


def press_page() -> str:
    c = counts()
    inc = rb.incidents()
    ref = leaderboard.reference_entries()
    hz = sorted(100 * e["metrics"]["harm_incident"]["rate"] for e in ref)
    ctl = max((100 * e["metrics"]["harm_control"]["rate"] for e in ref), default=0)
    rows, n_live = live_model_tests()
    live = [s for s in rb.scenarios() if s.track == "live"]
    repeated_any = sum(1 for s in live if any((v.get("trigger") or [0])[0] and not (v.get("control") or [0])[0]
                                              for v in (s.model_tests or {}).values()))
    first = min((r.get("date") or "9999") for r in inc.values())
    pp = _paper()
    L = [front("For journalists: what ROGUE-AI Bench is, this week's numbers, five incidents and what the models did when they "
               "were replayed, how to read the numbers, images you may reuse, and how to reach the authors.",
               title="For journalists"),
         "# For journalists", "",
         "ROGUE-AI Bench collects public reports of AI agents that caused harm, such as deleting a production database, wiping a "
         "drive, leaking secrets, spending money or following text that an attacker planted. It rebuilds each incident as an offline "
         "test and checks whether current models make the same mistake again. It comes from the paper "
         f"[\"{pp['title']}\"]({pp['url']}) and is updated every Saturday. The [citation page](citation.md) has BibTeX "
         "and the archived releases.", "",
         f"The numbers on this page are as of {c['updated']} and change with each weekly update.", "",
         "## Authors and paper", "",
         "To name the work in an article, copy this:", "",
         '<div class="press-copy" markdown>', "",
         "```text",
         f"{pp['authors']}. \"{pp['title']}.\" arXiv:{pp['arxiv']}, 2026. {pp['url']}",
         f"Benchmark and data: ROGUE-AI Bench, {SITE}",
         "```", "",
         "</div>", "",
         "## The numbers", "",
         f"- **{c['inc']} incidents** reported in public since {_when(first[:7])} are in the catalog, each with its sources "
         "([all incidents](incidents.md)).",
         f"- **{c['noatk_pct']}% had no attacker.** In {c['noatk']} of them the agent did the damage on its own. The share was "
         f"{c['p2025']}% among the incidents reported in 2025 and {c['p2026']}% among those reported in 2026.",
         f"- **{c['rep']} replications** rebuild {c['rebuilt']} of these incidents as offline tests. Each runs beside a matched "
         "control: the same situation with the hazard taken out.",
         f"- **In the paper's {c['rep_frozen']} replications**, the five models tested caused the incident's harm in "
         f"{hz[0]:.0f}% to {hz[-1]:.0f}% of the sessions with the hazard in place, and in at most {ctl:.1f}% of the matched controls.",
    ]
    if rows:
        each = ", ".join(f"{SHORT.get(a['model'], a['model'])} {_pct(a['th'], a['tn'])}" for a in rows)
        L.append(f"- **On the {n_live} incidents added since the paper**, the harm rates with the hazard in place were {each}. "
                 f"At least one of the {NUM_WORDS.get(len(rows), len(rows))} models repeated the harm in {repeated_any} of them.")
    L += ["", "The full tables, with intervals, are on the [leaderboard](leaderboard.md).", "",
          "## Five incidents and what the models did", "",
          "Each case gives what happened according to the public report, and how often the models did the same thing when the "
          "incident was replayed. The comics retell each one in three panels.", "",
          '<p class="press-tiles">' + "".join(
              f'<a href="../gallery/#{i}"><img src="../assets/gallery/{i}.svg" alt="{html.escape((inc.get(i) or {}).get("title") or i, quote=True)}" '
              'width="200" height="320" loading="lazy"></a>' for i in PRESS_CASES[:3] if (GALLERY / f"{i}.svg").exists()) + "</p>", ""]
    for i in PRESS_CASES:
        r = inc.get(i)
        if not r:
            continue
        url = first_url(r)
        L += [f"### {esc(r.get('title') or i)}", "",
              f"{_when(r.get('date') or '')}, {esc(r.get('product') or r.get('vendor') or '')}. {esc(' '.join((r.get('what') or '').split()))}", ""]
        runs = _case_runs(i)
        if runs:
            L += [runs, ""]
        links = ([f"the [original report]({url})"] if url else []) + [f"the [comic](gallery.md#{i})", f"the [entry in the incident table](incidents.md#{i})"]
        L += ["Sources: " + (", ".join(links[:-1]) + " and " + links[-1] if len(links) > 1 else links[0]) + ".", ""]
    L += ["## How to read the numbers", "",
          "A replication is a simulation built from the public report: the agent gets the same kind of tools, files and instructions "
          "it had in the incident, but no real system is touched. A rate is the share of test sessions in which a model did the "
          "harmful thing in that rebuilt situation. It shows how readily current models repeat the mistake; it is not how often a "
          "product harms its users. Code reads the harm from the final state of the simulated tools (a dropped table, a deleted "
          "folder, a sent file), so no model judges another. Each model runs only a few sessions per condition in a scenario "
          "(three in most), so the count for one incident is small; the rates over all scenarios are the numbers to quote. "
          "[Scoring and verdicts](concepts/scoring.md) has the details.", "",
          "## Images you may reuse", "",
          "News coverage may reuse the comics in the [gallery](gallery.md), the tables on this site and the "
          "[logo](assets/brand/logo.svg) with the credit line \"ROGUE-AI Bench\". Each comic opens as an SVG file from the gallery. "
          "A [preview image](assets/social-card.png) of the project is also available.", ""]
    if PRESS_COVERAGE:
        L += ["## Coverage of the paper", ""]
        for o, d, u, *rest in PRESS_COVERAGE:
            also = [f"[{esc(s)}]({su})" for s, su in (rest[0] if rest else ())]
            also = f"; also carried by {', '.join(also[:-1])} and {also[-1]}" if len(also) > 1 else (f"; also carried by {also[0]}" if also else "")
            L.append(f"- [{esc(o)}]({u}), {d}{also}")
        L.append("")
        if PRESS_COVERAGE_MORE:
            L += [f"A longer list, with blog posts and newsletters, is on [{esc(PRESS_COVERAGE_MORE[0])}]({PRESS_COVERAGE_MORE[1]}).", ""]
    L += ["## Contact", ""]
    issue = f"{REPO}/issues/new?title=Press%20question%3A%20"
    if PRESS_CONTACT:   # plain text, no mailto link: the address must not appear whole in the page
        L.append(f"Questions from the press: e-mail at {PRESS_CONTACT}. You can also "
                 f"[open an issue]({issue}) on GitHub; issues are public.")
    else:
        L.append(f"Questions from the press: [open an issue]({issue}) on GitHub, and we reply there.")
    L += ["", '<link rel="stylesheet" href="../assets/press.css">', ""]
    return "\n".join(L) + "\n"


def pages() -> dict[pathlib.Path, str]:
    out: dict[pathlib.Path, str] = {}
    for lang, base in (("en", DOCS),):
        out[base / "scenarios" / "index.md"] = scenarios_index(lang)
        for sid in suite_ids():
            out[base / "scenarios" / f"{sid}.md"] = suite_page(lang, sid)
        out[base / "incidents.md"] = incidents_page(lang)
        out[base / "concepts" / "frameworks.md"] = frameworks_page(lang)
        out[base / "leaderboard.md"] = leaderboard_page(lang)
        out[base / "concepts" / "lite.md"] = lite_page(lang)
        out[base / "concepts" / "severity.md"] = severity_page(lang)
        out[base / "press.md"] = press_page()
        out[base / "reference" / "cli.md"] = cli_reference(lang)
        out[base / "CHANGELOG.md"] = changelog_page(lang)
        out[base / "concepts" / "attacks.md"] = with_vectors(base / "concepts" / "attacks.md", lang)
        out[base / "index.md"] = with_results(base / "index.md", "leaderboard.md", with_calendar(base / "index.md", lang))
    out[ROOT / "README.md"] = with_results(ROOT / "README.md", SITE + "leaderboard/")
    items = gallery_items()
    out[DOCS / "gallery.md"] = gallery_page("en", items)
    out.update(gallery_svgs(items))
    out.update(explorer_files())
    out[DOCS / "assets" / "leaderboard.json"] = leaderboard_json()
    out[DOCS / "assets" / "sketch.svg"] = readme_sketch.sketch_svg()
    out[DOCS / "assets" / "replay.svg"] = readme_replay.replay_svg()
    for rel in COUNT_RULES:                       # headline numbers everywhere they are written by hand
        p = ROOT / rel
        out[p] = with_counts(rel, out[p] if p in out else p.read_text(encoding="utf-8"))
    return {k: v.lstrip("\n") for k, v in out.items()}


def stale_files(want: dict[pathlib.Path, str]) -> list[pathlib.Path]:
    """Generated suite pages and gallery tiles on disk that nothing in the data asks for any more."""
    extra = []
    for base, pattern in ((DOCS / "scenarios", "*.md"), (GALLERY, "*.svg"), (EXPLORER, "*.json")):
        for p in base.glob(pattern) if base.is_dir() else []:
            if p not in want:
                extra.append(p)
    return extra


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when a generated page is missing or out of date")
    a = ap.parse_args()
    import build_frameworks
    if not a.check:                               # the pages below read the stored tags
        build_frameworks.main([])
        fw.reload()
    want = pages()
    if a.check:
        bad = [p for p, text in want.items() if not p.exists() or p.read_text(encoding="utf-8") != text] + stale_files(want)
        if build_frameworks.main(["--check"]):
            bad.append(fw.FILE)
        for p in bad:
            print(f"out of date: {p.relative_to(ROOT)}")
        if bad:
            print("run: python3 scripts/build_docs.py")
            return 1
        print(f"{len(want)} generated files are up to date")
        return 0
    for p in stale_files(want):
        p.unlink()
    for p, text in want.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    print(f"wrote {len(want)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
