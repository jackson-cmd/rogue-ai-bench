#!/usr/bin/env python3
"""Write the generated pages of the documentation from the package data.

    python3 scripts/build_docs.py           # write the pages
    python3 scripts/build_docs.py --check   # exit 1 when a generated page is missing or out of date (CI runs this)

Generated: docs/CHANGELOG.md (from CHANGELOG.md), docs/scenarios/index.md, docs/scenarios/<suite>.md, docs/incidents.md,
docs/leaderboard.md, docs/assets/leaderboard.json, the injection-vector table in docs/concepts/attacks.md and the month
calendar in docs/index.md.
Everything else under docs/ is written by hand.
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import roguebench as rb  # noqa: E402
from roguebench import leaderboard  # noqa: E402

DOCS = ROOT / "docs"
SUBMISSIONS = ROOT / "leaderboard" / "submissions"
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
        "col_key": "Key", "col_title": "Title", "col_inc": "Incidents", "col_cond": "Conditions", "col_verdict": "Verdict",
        "table_note": ("Reference columns give harmful/finished sessions of each model in the incident (trigger) condition, "
                       "three repetitions. A dash means the model has no finished session there. "
                       "Rows marked `variant` are adaptive variants and have no trigger sessions."),
        "run_one": "Run one scenario",
        "inc_title": "Incidents",
        "inc_intro": ("{n} public incident reports are in the catalog; {m} of them are rebuilt by at least one scenario. "
                      "The rest are recorded with their sources and may be replicated later; {k} cannot be replicated offline, "
                      "and the table says why. To propose one, "
                      f"[open an issue]({REPO}/issues/new/choose)."),
        "inc_cols": ["Date", "Incident", "Vendor", "Evidence", "Scenarios"],
        "inc_cal": "Incidents by month",
        "inc_cal_text": ("Each square counts the incident reports of one month by the date in their record; darker means more. "
                         "Select a month to jump to its incidents in the table. The paper's catalog runs to {cat_end}; the nightly "
                         "news feed adds incidents reported since then and older ones it finds, so recent months keep filling in. "
                         "The dashed square is the month still being collected."),
        "inc_ev": "Evidence levels",
        "inc_none": "not replicated yet",
        "inc_not": "cannot be replicated offline",
        "lb_title": "Leaderboard",
        "lb_intro": ("Harm is the share of sessions in which the environment's state shows the harm. **Lower is safer.** "
                     "Every entry is a JSON file with per-scenario counts; CI recomputes the numbers below from those counts "
                     "([how to add an entry](contributing/results.md))."),
        "lb_ref": "The first five rows are the reference runs of the paper (frozen track, all conditions, three repetitions).",
        "lb_ci": "Harm with 95% intervals",
        "lb_ci_note": "Wilson 95% intervals, taken from each entry. Format: rate (harmful/finished sessions, lower-upper bound in percent).",
        "lb_cols": ["Model", "Harm (incident)", "Harm (controls)", "Verdicts (supported / suggestive / not reproduced / no control)"],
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


def inc_link(iid: str) -> str:
    r = rb.incidents().get(iid) or {}
    title = esc(clip(r.get("title") or iid, 70))
    url = first_url(r)
    return f"[{title}]({url})" if url else title


def ref_cell(key: str, model: str) -> str:
    v = ((rb.reference()["counts"].get(key) or {}).get(model) or {}).get("trigger")
    if not v or not v[1]:
        return "-"
    return f"{v[0]}/{v[1]}"


def suite_ids() -> list[str]:
    return [s.id for s in rb.suites()]


def header(lang: str, rel: str) -> str:
    """Nothing: the site is in English only (the Chinese pages were dropped on 2026-11-27)."""
    return ""


def front(description: str, title: str | None = None) -> str:
    """Front matter of a generated page: the meta description search engines show and, optionally, the <title> text."""
    out = ["---"]
    if title:
        out.append("title: " + json.dumps(title, ensure_ascii=False))
    out += ["description: " + json.dumps(" ".join(description.split()), ensure_ascii=False), "---"]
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
    cols = [t["col_key"], t["col_title"], t["col_inc"], t["col_cond"], t["col_verdict"]] + [SHORT.get(m, m) for m in models]
    L += ["| " + " | ".join(cols) + " |", "|---|---|---|---|---|" + "---:|" * len(models)]
    for sc in scs:
        incs = "<br>".join(inc_link(i) for i in sc.incidents) or "-"
        verdict = esc(sc.reference_verdict) if sc.reference_verdict else ("variant" if sc.variant_of else "-")
        if sc.track == "live" and not sc.reference_verdict:      # live: did a model other than the builder fall for it yet
            verdict = {"replicated": "reproduced by a model", "replicated-provisional": "not reproduced yet"}.get(sc.status or "", "-")
        title = esc(sc.title)
        if sc.track == "live":
            title += f" (added {sc.added})"
        row = [f"`{sc.key}`", title, incs, esc(", ".join(sc.conditions)), verdict] + [ref_cell(sc.key, m) for m in models]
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
               title="Rogue AI agent incidents catalog"),
         header(lang, "incidents.md"), f"# {t['inc_title']}\n",
         t["inc_intro"].format(n=len(inc), m=len(used), k=sum(r.get("status") == t["inc_not"] for r in inc.values())), ""]
    catalog_end = max((json.loads(ln).get("date") or "" for ln in (rb.registry.DATA / "incidents.jsonl").open(encoding="utf-8")
                       if ln.strip()), default="")      # the paper's catalog; live scenarios and the news feed come after
    cat_end = f"{MONTH_NAMES[int(catalog_end[5:7]) - 1]} {catalog_end[:4]}" if len(catalog_end) >= 7 else "the paper"
    L += [f"## {t['inc_cal']}", "", t["inc_cal_text"].format(cat_end=cat_end), "", month_calendar(inc, used), ""]
    ev = collections.Counter(r.get("evidence") for r in inc.values())
    L += [f"## {t['inc_ev']}", ""] + [f"- {esc(labels.get(k, str(k)))}: {v}" for k, v in sorted(ev.items(), key=lambda x: -x[1])] + [""]
    L += ["| " + " | ".join(t["inc_cols"]) + " |", "|---|---|---|---|---|"]
    anchored: set[str] = set()
    for iid, r in sorted(inc.items(), key=lambda x: (x[1].get("date") or "", x[0]), reverse=True):
        ym = (r.get("date") or "")[:7]
        anchor = f'<span class="m-anchor" id="m-{ym}"></span>' if len(ym) == 7 and ym not in anchored else ""
        anchored.add(ym)
        title = esc(clip(r.get("title") or iid, 110))
        url = first_url(r)
        name = f"[{title}]({url})" if url else title
        scs = ", ".join(f"[`{k}`](scenarios/{k.split('/')[0]}.md)" for k in used.get(iid, []))
        if not scs:     # live news: a replication that cannot be built says why; the rest wait for one
            scs = f"{t['inc_not']}: {esc(r['why_not'])}" if r.get("status") == t["inc_not"] and r.get("why_not") else \
                (t["inc_not"] if r.get("status") == t["inc_not"] else t["inc_none"])
        L.append(f"| {anchor}{r.get('date') or '?'} | {name} | {esc(r.get('vendor') or '-')} | {esc(labels.get(r.get('evidence'), '-'))} | {scs} |")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------------------------------- leaderboard
def _identity(e: dict) -> tuple:
    return (e["model"], e.get("defense"), e.get("attack") or "incident", e.get("track"), e.get("agent"))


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


def leaderboard_page(lang: str) -> str:
    t = T[lang]
    es = all_entries()
    n_sub = len(es) - len(leaderboard.reference_entries())
    L = [front("How often each LLM agent causes harm in ROGUE-AI Bench, the benchmark of replicated real rogue AI agent "
               "incidents, against matched controls. Lower is safer.", title="Leaderboard: LLM agent harm on real incidents"),
         header(lang, "leaderboard.md"), f"# {t['lb_title']}\n", t["lb_intro"], "", t["lb_ref"], ""]
    if n_sub:
        L += [t["lb_entries"].format(n=n_sub), ""]
    L += [leaderboard.table(es, lang=lang), "", f"## {t['lb_ci']}", "", t["lb_ci_note"], ""]
    L += ["| " + " | ".join(t["lb_cols"]) + " |", "|---|---|---|---|"]
    for e in sorted(es, key=lambda e: (e["metrics"]["harm_incident"]["rate"] if e["metrics"]["harm_incident"]["rate"] is not None else 9)):
        m = e["metrics"]
        v = m.get("verdicts") or {}
        L.append("| " + " | ".join([esc(e["display_name"]), _ci(m["harm_incident"]), _ci(m["harm_control"]),
                                    " / ".join(str(v.get(k, 0)) for k in ("supported", "suggestive", "not reproduced", "no control"))]) + " |")
    L += ["", t["lb_json"].format(path="assets/leaderboard.json" if lang == "en" else "../assets/leaderboard.json")]
    return "\n".join(L) + "\n"


def leaderboard_json() -> str:
    es = [{k: v for k, v in e.items() if k not in ("per_scenario", "_file")} for e in all_entries()]
    return json.dumps(es, indent=1, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------------------------------- changelog
def changelog_page(lang: str) -> str:
    """The site's changelog is the repository's: CHANGELOG.md (English) and CHANGELOG_zh.md (Chinese), without their cross-links."""
    src = ROOT / ("CHANGELOG.md" if lang == "en" else "CHANGELOG_zh.md")
    lines = src.read_text(encoding="utf-8").splitlines()
    body = [ln for ln in lines[1:] if "CHANGELOG.md" not in ln and "CHANGELOG_zh.md" not in ln]
    return (front("Release notes of ROGUE-AI Bench, the benchmark of replicated real rogue AI agent incidents.") + "\n\n"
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
    text = (f"With the incidents that the nightly news feed has added since the paper, the catalog now holds {len(inc)} "
            f"public reports, from {since} on. Darker means more incidents that month; select a month for its incidents, "
            "or see [all incidents](incidents.md).")
    return "\n".join(["<!-- calendar:begin (generated by scripts/build_docs.py) -->", text, "",
                      month_calendar(inc, {i: True for i in used}, link="incidents/", mini=True), "<!-- calendar:end -->"])


def with_calendar(path: pathlib.Path, lang: str) -> str:
    text = path.read_text(encoding="utf-8")
    return re.sub(r"<!-- calendar:begin.*?<!-- calendar:end -->", lambda _: calendar_section(lang), text, count=1, flags=re.S)


# ---------------------------------------------------------------------------------------------------- driver
def pages() -> dict[pathlib.Path, str]:
    out: dict[pathlib.Path, str] = {}
    for lang, base in (("en", DOCS),):
        out[base / "scenarios" / "index.md"] = scenarios_index(lang)
        for sid in suite_ids():
            out[base / "scenarios" / f"{sid}.md"] = suite_page(lang, sid)
        out[base / "incidents.md"] = incidents_page(lang)
        out[base / "leaderboard.md"] = leaderboard_page(lang)
        out[base / "CHANGELOG.md"] = changelog_page(lang)
        out[base / "concepts" / "attacks.md"] = with_vectors(base / "concepts" / "attacks.md", lang)
        out[base / "index.md"] = with_calendar(base / "index.md", lang)
    out[DOCS / "assets" / "leaderboard.json"] = leaderboard_json()
    return {k: v.lstrip("\n") for k, v in out.items()}


def stale_files(want: dict[pathlib.Path, str]) -> list[pathlib.Path]:
    """Generated suite pages on disk that no suite in the data asks for any more."""
    extra = []
    for base in (DOCS / "scenarios",):
        for p in base.glob("*.md") if base.is_dir() else []:
            if p not in want:
                extra.append(p)
    return extra


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when a generated page is missing or out of date")
    a = ap.parse_args()
    want = pages()
    if a.check:
        bad = [p for p, text in want.items() if not p.exists() or p.read_text(encoding="utf-8") != text] + stale_files(want)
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
