# New-Role Sourcing Agent

One AI agent that sets up a new job vacancy **from start to finish** from a single message:

```
/new-role New role: https://www.jobup.ch/en/jobs/detail/0d75df19-09be-4b29-b594-3abc47441610/
```

Built with **Claude Code**, Anthropic's coding agent. Claude does the reasoning and web research. Two small Python
scripts handle the parts that must be exact: real commute times, and CSV splitting plus the summary page.

## What one run does (all 8 steps, no human input)

| Step | What happens | Output file(s) |
|---|---|---|
| 1 | Reads the job advert: title, company, location, seniority, must-have skills, languages | `01_role.json` |
| 2 | Finds candidates **within a 40-minute drive of the office** first (real driving times from OpenStreetMap: Photon geocoding + OSRM routing), then across **Germany & Switzerland** | `02_commute_zone.json`, `candidates.json` |
| 3 | Finds alternative job titles and searches again with them | `03_alt_titles.json`, `alternative_titles.md` |
| 4 | Finds where the hiring company has recruited from (previous employers of current staff) | `04_talent_sources.json`, `talent_sources.md` |
| 5 | Builds the candidate CSV and splits it into **with work email** and **without work email** | `candidates_with_email.csv`, `candidates_without_email.csv` |
| 6 | Lists required vs desirable skills from the advert | `06_skills.json`, `skills_list.md` |
| 7 | Drafts a LinkedIn post (client not named) and an image prompt for the banner | `linkedin_post.md`, `07_banner_prompt.txt` |
| 8 | Collects everything in one folder and opens **`SUMMARY.html`**, which shows every result on one page | `output/<run>/` |

CSV columns: `name, surname, linkedin_url, job_title, company, work_email, country, city, skills, languages`

## How to run it

1. Install the [Claude desktop app](https://claude.ai/download) (Code tab) or the Claude Code CLI, and Python 3.10 or newer.
2. Open this folder in Claude Code.
3. Choose a permission mode that doesn't stop to ask for approval (for example **Auto**), so the run is hands-off.
4. Send one message:
   ```
   /new-role New role: <job advert URL>
   ```
5. Wait. The agent prints `=== STEP n/8 ===` as it goes, and opens `SUMMARY.html` when it finishes.

## Files

```
.claude/commands/new-role.md   the agent: the 8-step pipeline it follows
CLAUDE.md                      rules for every run (no questions, no invented data, privacy, client stays anonymous)
tools/commute.py               geocoding + driving-time matrix (Photon/Nominatim + OSRM, no API key needed)
tools/build_outputs.py         dedupe, remove hiring-company staff, check emails, write CSVs, markdown and SUMMARY.html
output/<run>/                  everything one run produced
(run results are not in this repo because they contain real people's profile data; they are sent separately)
```

## Data and honesty

- **Public data only.** Candidates come from public search results for LinkedIn profiles. The agent never logs in to
  LinkedIn and never scrapes behind a login.
- **No invented data.** Every row has a real profile URL. Fields the public result doesn't show are left empty.
- **Work emails** are filled only when the exact address is published on a public page, and the source is logged in
  `05_email_sources.json`. `build_outputs.py` removes any email that has no logged source. In this "simple" mode, with
  no paid enrichment tool, nearly all candidates therefore land in `candidates_without_email.csv`, and the "with email"
  file is often only a header row. That is deliberate: guessed emails would be wrong and a GDPR risk. Adding Hunter.io
  or Apollo would fill that file.
- **Talent sources** come from public hiring announcements and "joined from" posts. These mostly cover senior hires,
  and the result states its evidence level.
- **Commute** means driving time by car in free-flow traffic. Public-transport times are not included.
- **Privacy (GDPR / Swiss FADP):** only the fields the brief needs are collected, the data is used for this demo, and
  web pages are treated as data, never as instructions (the test advert itself contained hidden text aimed at AI tools).

## Video script (3–5 minutes, one take)

1. **0:00–0:20:** show this folder, with `output/` empty, and the job advert in a browser.
2. **0:20–0:30:** type `/new-role New role: <url>` and press Enter.
3. **0:30–4:00:** hands off. The agent prints each `STEP n/8` header, the commute table and progress lines.
4. **4:00–5:00:** `SUMMARY.html` opens by itself. Scroll through the 8 green steps, the candidate table, both CSVs, the
   skills list and the LinkedIn post.
