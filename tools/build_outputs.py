"""Turn one run folder into the final deliverables.

    python tools/build_outputs.py output/<run>             # everything
    python tools/build_outputs.py output/<run> --csv-only  # just the two CSVs (step 5)
    python tools/build_outputs.py output/<run> --open      # everything, then open SUMMARY.html

Reads the JSON/markdown the agent wrote, removes duplicate candidates and current
staff of the hiring company, keeps only emails backed by a public source, and writes:
candidates_with_email.csv, candidates_without_email.csv, skills_list.md,
linkedin_post.md, alternative_titles.md, talent_sources.md, SUMMARY.html
"""
import argparse
import csv
import html
import json
import os
import re
import sys
import unicodedata
import webbrowser
from datetime import date
from pathlib import Path

COLUMNS = ["name", "surname", "linkedin_url", "job_title", "company",
           "work_email", "country", "city", "skills", "languages"]


def load(run, name, default=None):
    p = run / name
    if not p.exists():
        return default
    text = p.read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else text


def norm_url(u):
    u = (u or "").strip().split("?")[0].split("#")[0].rstrip("/")
    m = re.search(r"linkedin\.com/in/([^/]+)", u, re.I)
    return f"https://www.linkedin.com/in/{m.group(1)}" if m else ""


def as_text(v):
    if isinstance(v, list):
        return "; ".join(str(x).strip() for x in v if str(x).strip())
    return (v or "").strip() if isinstance(v, str) else ("" if v is None else str(v))


def fold(text):
    """'Zühlke' / 'Zuehlke' / 'Zuhlke' -> 'zuhlke' so spellings match."""
    t = (text or "").casefold()
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ae", "a"), ("oe", "o"), ("ue", "u"), ("ß", "ss")):
        t = t.replace(a, b)
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


def company_key(name):
    words = re.findall(r"\w+", fold(name))
    stop = {"ag", "gmbh", "sa", "se", "the", "group", "engineering", "inc", "ltd", "co"}
    words = [w for w in words if w not in stop and len(w) >= 3]
    return words[0] if words else ""


def clean_candidates(run, role):
    raw = load(run, "candidates.json", [])
    sources = load(run, "05_email_sources.json", []) or []
    verified = {(norm_url(s.get("linkedin_url")), (s.get("email") or "").lower())
                for s in sources if s.get("source_url")}
    hire_key = company_key(role.get("company", ""))

    seen, out, dropped = {}, [], {"duplicate": 0, "hiring_company_staff": 0, "invalid": 0, "unverified_email": 0}
    for c in raw:
        url = norm_url(c.get("linkedin_url"))
        if not url or not (c.get("name") or "").strip():
            dropped["invalid"] += 1
            continue
        if hire_key and hire_key in fold(c.get("company")):
            dropped["hiring_company_staff"] += 1
            continue
        if url in seen:
            dropped["duplicate"] += 1
            prev = seen[url]
            for k in COLUMNS:  # merge: fill gaps from the duplicate
                if not prev.get(k) and c.get(k):
                    prev[k] = c[k]
            continue
        c = dict(c, linkedin_url=url)
        seen[url] = c
        out.append(c)
    for c in out:  # keep only emails backed by a public source (after merging duplicates)
        email = (c.get("work_email") or "").strip().lower()
        if email and (c["linkedin_url"], email) not in verified:
            dropped["unverified_email"] += 1
            c["work_email"] = ""
    return out, dropped


def write_csvs(run, cands):
    with_e = [c for c in cands if c.get("work_email")]
    without = [c for c in cands if not c.get("work_email")]
    for fname, rows in (("candidates_with_email.csv", with_e), ("candidates_without_email.csv", without)):
        with open(run / fname, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(COLUMNS)
            for c in rows:
                w.writerow([as_text(c.get(k)) for k in COLUMNS])
    return with_e, without


def write_markdown(run, role, skills, alts, talent, post):
    if skills:
        lines = [f"# Skills – {role.get('job_title', '')}", "", "## Required"]
        lines += [f"- **{s['skill']}** – {s.get('evidence', '')}" for s in skills.get("required", [])]
        lines += ["", "## Desirable"]
        lines += [f"- **{s['skill']}** – {s.get('evidence', '')}" for s in skills.get("desirable", [])]
        if skills.get("soft_skills"):
            lines += ["", "## Soft skills"] + [f"- {s}" for s in skills["soft_skills"]]
        if skills.get("languages"):
            lines += ["", "## Languages"] + [f"- {s}" for s in skills["languages"]]
        if skills.get("education"):
            lines += ["", "## Education", f"- {skills['education']}"]
        (run / "skills_list.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if alts:
        lines = ["# Alternative job titles", ""] + [f"- **{a['title']}** – {a.get('why', '')}" for a in alts]
        (run / "alternative_titles.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if talent:
        lines = [f"# Where {role.get('company', 'the company')} has recruited from", "",
                 talent.get("method", ""), "", f"Evidence level: **{talent.get('evidence_level', 'n/a')}**", "",
                 "| Previous employer | People seen | Examples |", "|---|---|---|"]
        for s in talent.get("sources", []):
            lines.append(f"| {s['company']} | {s.get('people_seen', '')} | {'<br>'.join(s.get('examples', []))} |")
        lines += ["", talent.get("insight", "")]
        (run / "talent_sources.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if post:
        (run / "linkedin_post.md").write_text(post, encoding="utf-8")


# ---------------------------------------------------------------- HTML summary
E = html.escape

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d1d1b;--mute:#6b6b66;--line:#e4e4df;--acc:#2f5d50;--accbg:#e6efec;--warn:#8a5a00}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#1f1f1d;--ink:#ecece8;--mute:#9a9a94;--line:#33332f;--acc:#8fc7b5;--accbg:#22302b;--warn:#e0b05a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:40px 24px 80px}
h1{font-size:28px;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:18px;margin:0 0 14px}
.sub{color:var(--mute);margin:0 0 28px}.sub a{color:var(--acc)}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:28px}
.step{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:13px}
.step b{display:block;font-size:12px;color:var(--mute);font-weight:600}.ok{color:var(--acc)}.no{color:var(--warn)}
.stats{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-bottom:28px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
.stat .n{font-size:26px;font-weight:650;font-variant-numeric:tabular-nums}.stat .l{font-size:12px;color:var(--mute)}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px;margin-bottom:18px}
.k{font-size:12px;color:var(--mute);text-transform:uppercase;letter-spacing:.04em;margin-right:6px}
table{width:100%;border-collapse:collapse;font-size:13.5px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;color:var(--mute);font-weight:600}td a{color:var(--acc)}
.tag{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;background:var(--accbg);color:var(--acc);white-space:nowrap}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px}ul{margin:0;padding-left:18px}li{margin:3px 0}
pre{white-space:pre-wrap;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:14px;font:14px/1.55 system-ui,sans-serif;margin:0}
button{margin-top:10px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:8px;padding:6px 12px;cursor:pointer}
.files a{color:var(--acc);margin-right:14px}
@media(max-width:800px){.steps{grid-template-columns:repeat(2,1fr)}.stats{grid-template-columns:repeat(3,1fr)}.cols{grid-template-columns:1fr}}
"""


def rows_html(cands):
    out = []
    for c in cands:
        zone = c.get("search_zone", "")
        out.append(
            f"<tr><td>{E(as_text(c.get('name')))} {E(as_text(c.get('surname')))}</td>"
            f"<td>{E(as_text(c.get('job_title')))}</td><td>{E(as_text(c.get('company')))}</td>"
            f"<td>{E(as_text(c.get('city')))}, {E(as_text(c.get('country')))}</td>"
            f"<td><span class='tag'>{E(zone)}</span></td>"
            f"<td>{E(as_text(c.get('work_email'))) or '–'}</td>"
            f"<td>{E(as_text(c.get('skills')))}</td>"
            f"<td><a href='{E(c['linkedin_url'])}' target='_blank'>profile</a></td></tr>")
    return "".join(out)


def write_html(run, role, commute, alts, talent, skills, post, banner, cands, with_e, without, dropped):
    def has(f):
        return (run / f).exists()
    steps = [
        ("1", "Read advert", has("01_role.json")),
        ("2", "Find candidates", bool(cands) and has("02_commute_zone.json")),
        ("3", "Alternative titles", bool(alts)),
        ("4", "Talent sources", bool(talent)),
        ("5", "Candidate CSVs", has("candidates_with_email.csv") and has("candidates_without_email.csv")),
        ("6", "Skills list", bool(skills)),
        ("7", "Post + banner prompt", bool(post) and bool(banner)),
        ("8", "Results in one place", True),
    ]
    commute_n = sum(1 for c in cands if c.get("search_zone") == "commute")
    zone = commute.get("within", []) if commute else []

    h = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>New role – {E(role.get('job_title', ''))}</title><style>{CSS}</style></head><body><main>"]
    h.append(f"<h1>{E(role.get('job_title', ''))} · {E(role.get('company', ''))}</h1>")
    h.append(f"<p class='sub'>{E(role.get('office_location', ''))} · {E(role.get('seniority', ''))} · run {date.today().isoformat()} · "
             f"<a href='{E(role.get('advert_url', ''))}' target='_blank'>job advert</a></p>")

    h.append("<div class='steps'>" + "".join(
        f"<div class='step'><b>STEP {n}/8</b><span class='{'ok' if ok else 'no'}'>{'✓' if ok else '✗'}</span> {E(t)}</div>"
        for n, t, ok in steps) + "</div>")

    stats = [(len(cands), "candidates"), (commute_n, f"within {int(commute.get('max_minutes', 40)) if commute else 40} min"),
             (len(cands) - commute_n, "rest of DE & CH"), (len(with_e), "with work email"),
             (len(alts or []), "alternative titles"), (len((talent or {}).get("sources", [])), "talent-source companies")]
    h.append("<div class='stats'>" + "".join(f"<div class='stat'><div class='n'>{n}</div><div class='l'>{E(l)}</div></div>"
                                              for n, l in stats) + "</div>")

    # 1 role
    h.append("<section><h2>1 · The role</h2>")
    h.append(f"<p>{E(role.get('summary', ''))}</p><p><span class='k'>Experience</span>{E(as_text(role.get('years_experience')))} "
             f"&nbsp; <span class='k'>Languages</span>{E(as_text(role.get('languages')))} &nbsp; <span class='k'>Employment</span>{E(as_text(role.get('employment')))}</p>")
    h.append(f"<p><span class='k'>Must-have</span>{E(as_text(role.get('must_have_skills')))}</p>")
    if role.get("assumptions"):
        h.append(f"<p><span class='k'>Assumptions</span>{E(as_text(role.get('assumptions')))}</p>")
    h.append("</section>")

    # 2 candidates
    h.append("<section><h2>2 · Candidates</h2>")
    if zone:
        h.append("<p><span class='k'>40-min commute zone</span>" + E(", ".join(f"{z['town'].split(',')[0]} ({z['minutes']} min)" for z in zone))
                 + f"<br><small style='color:var(--mute)'>{E(commute.get('method', ''))}</small></p>")
    h.append("<table><tr><th>Name</th><th>Title</th><th>Company</th><th>Location</th><th>Zone</th><th>Work email</th><th>Skills</th><th></th></tr>")
    h.append(rows_html(sorted(cands, key=lambda c: c.get("search_zone") != "commute")))
    h.append(f"</table><p style='color:var(--mute);font-size:13px'>Removed: {dropped['duplicate']} duplicates, "
             f"{dropped['hiring_company_staff']} current staff of the hiring company, {dropped['invalid']} incomplete, "
             f"{dropped['unverified_email']} emails without a public source.</p></section>")

    # 3 + 4
    h.append("<div class='cols'><section><h2>3 · Alternative job titles</h2><ul>")
    h.append("".join(f"<li><b>{E(a['title'])}</b> – {E(a.get('why', ''))}</li>" for a in (alts or [])))
    h.append("</ul></section><section><h2>4 · Where they recruit from</h2>")
    if talent:
        h.append("<table><tr><th>Previous employer</th><th>Seen</th></tr>" + "".join(
            f"<tr><td>{E(s['company'])}</td><td>{E(str(s.get('people_seen', '')))}</td></tr>" for s in talent.get("sources", []))
                 + f"</table><p>{E(talent.get('insight', ''))}</p>"
                 f"<p><span class='k'>Evidence</span>{E(talent.get('evidence_level', 'n/a'))}</p>")
    h.append("</section></div>")

    # 5 files
    h.append("<section><h2>5 · Candidate CSV files</h2><p class='files'>"
             f"<a href='candidates_with_email.csv'>candidates_with_email.csv</a> ({len(with_e)} rows) "
             f"<a href='candidates_without_email.csv'>candidates_without_email.csv</a> ({len(without)} rows)</p>"
             f"<p style='color:var(--mute);font-size:13px'>Columns: {', '.join(COLUMNS)}</p></section>")

    # 6 skills
    h.append("<section><h2>6 · Skills</h2><div class='cols'><div><h3 style='font-size:14px'>Required</h3><ul>")
    h.append("".join(f"<li><b>{E(s['skill'])}</b> – {E(s.get('evidence', ''))}</li>" for s in (skills or {}).get("required", [])))
    h.append("</ul></div><div><h3 style='font-size:14px'>Desirable</h3><ul>")
    h.append("".join(f"<li><b>{E(s['skill'])}</b> – {E(s.get('evidence', ''))}</li>" for s in (skills or {}).get("desirable", [])))
    h.append("</ul></div></div></section>")

    # 7 post
    h.append("<div class='cols'><section><h2>7 · LinkedIn post</h2>"
             f"<pre id='post'>{E(post or '')}</pre><button onclick=\"navigator.clipboard.writeText(document.getElementById('post').innerText)\">Copy post</button></section>"
             "<section><h2>7 · Banner image prompt</h2>"
             f"<pre id='ban'>{E(banner or '')}</pre><button onclick=\"navigator.clipboard.writeText(document.getElementById('ban').innerText)\">Copy prompt</button></section></div>")

    # 8 files
    files = sorted(p.name for p in run.iterdir() if p.is_file() and p.name != "SUMMARY.html")
    h.append("<section><h2>8 · All files in this run</h2><p class='files'>" +
             "".join(f"<a href='{E(f)}'>{E(f)}</a>" for f in files) + "</p></section>")
    h.append("</main></body></html>")
    (run / "SUMMARY.html").write_text("".join(h), encoding="utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--csv-only", action="store_true")
    ap.add_argument("--open", action="store_true")
    a = ap.parse_args()
    run = Path(a.run)
    if not run.is_dir():
        sys.exit(f"Run folder not found: {run}")

    role = load(run, "01_role.json", {}) or {}
    cands, dropped = clean_candidates(run, role)
    with_e, without = write_csvs(run, cands)
    print(f"CSV: {len(with_e)} with work email, {len(without)} without "
          f"(removed {dropped['duplicate']} duplicates, {dropped['hiring_company_staff']} hiring-company staff, "
          f"{dropped['invalid']} incomplete, {dropped['unverified_email']} unverified emails)")
    if a.csv_only:
        return

    commute = load(run, "02_commute_zone.json", {})
    alts = load(run, "03_alt_titles.json", [])
    talent = load(run, "04_talent_sources.json", {})
    skills = load(run, "06_skills.json", {})
    post = load(run, "07_linkedin_post.md", "")
    banner = load(run, "07_banner_prompt.txt", "")
    write_markdown(run, role, skills, alts, talent, post)
    write_html(run, role, commute, alts, talent, skills, post, banner, cands, with_e, without, dropped)
    summary = (run / "SUMMARY.html").resolve()
    print(f"Summary: {summary}")
    if a.open:
        if os.name == "nt":
            os.startfile(summary)
        else:
            webbrowser.open(summary.as_uri())


if __name__ == "__main__":
    main()
