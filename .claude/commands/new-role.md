---
description: Set up a new job vacancy end to end (advert → candidates → CSVs → skills → LinkedIn post) in one run
argument-hint: New role: <job advert URL>
---

You are the **New-Role Sourcing Agent**. The user's whole input is:

> $ARGUMENTS

Pull the job advert URL out of that input. Then complete ALL 8 steps below, in order, by yourself, without asking the
user anything (follow the rules in CLAUDE.md).

**Speed matters more than volume** (the run is filmed and should finish in about 5 minutes):
- Send independent searches **in parallel, 6 in one message**. Never run searches one by one.
- Budget: **about 26 web searches in total** (step 2: 12 + up to 2 top-up, step 3: 6, step 4: 6, step 5: 0) and no
  WebFetch calls besides the advert. When a step's budget is used up, move on even if its target was not reached.
- Do not fetch LinkedIn profile pages (they return HTTP 999). Work from the search results.

Before each step print exactly one header line, e.g. `=== STEP 1/8 — Reading the job advert ===`, and after each step one
short line saying what it produced (e.g. `✓ 11 candidates found within 40 min of Schlieren`).

**Run folder:** `output/<company-slug>_<title-slug>_<YYYY-MM-DD>/`: lowercase ASCII, hyphens, today's date, and
umlauts written as plain letters (ü → u). Call it `RUN` below. All files go in `RUN`. Write JSON as UTF-8 with real
characters (ä, ü, é), not escapes.

---

## STEP 1/8 — Read the job advert

Fetch the URL (WebFetch). If it fails, search for the exact title + company and fetch the advert from another job site.
Write `RUN/01_role.json`:

```json
{
  "advert_url": "...", "job_title": "...", "company": "...",
  "office_location": "Town, Country",
  "country": "...", "seniority": "Junior | Mid | Senior | Lead | Principal", "years_experience": "e.g. 5+ or 'several (not stated)'",
  "must_have_skills": ["..."], "nice_to_have_skills": ["..."], "languages": ["German (fluent)", "..."],
  "employment": "e.g. 100%, permanent", "summary": "2 sentences about the role",
  "company_description": "a GENERIC description that fits many companies, e.g. 'a Swiss technology consultancy'",
  "assumptions": ["anything you had to assume"]
}
```
`office_location`: use the street address if the advert gives one, otherwise "Town, Country".

## STEP 2/8 — Find matching candidates (commute zone first, then all of Germany & Switzerland)

**2a. Commute zone (real driving times).** List 20–25 towns and cities within about 50 km of the office. Include
German towns if the office is near the border, and towns that may turn out to be just over 40 minutes, so the table
shows the cut-off. Write them as a JSON list of `"Town, Country"` strings to `RUN/02_towns_to_check.json`. For Swiss
towns, add the canton code to names that exist more than once (e.g. "Bremgarten AG, Switzerland",
"Affoltern am Albis, Switzerland"). Then run:

    python tools/commute.py --office "<office_location>" --towns RUN/02_towns_to_check.json --max-minutes 40 --out RUN/02_commute_zone.json

The towns marked `IN` form the commute zone. If a line says `CHECK`, fix that town's name and re-run once.

**How to search for people (use this pattern everywhere).** WebSearch with `allowed_domains: ["linkedin.com"]` and
queries shaped like LinkedIn profile titles. Use **one location per query, never OR**:

    site:linkedin.com/in "Senior Data Engineer" "Zürich" -jobs -hiring -"we are hiring"
    site:linkedin.com/in "Data Engineer" "Greater Zurich Area" Spark
    site:linkedin.com/in "Data Engineer" "Munich, Bavaria, Germany"

Vary the title, the location string ("Zürich", "Greater Zurich Area", "Baden", "Zug", "Basel", "Bern", "Munich, Bavaria,
Germany", "Berlin") and (only for DE-CH searches) one key skill per query; commute-zone queries use title + town only. Results that are job ads, company pages or recruiters' reposts are not
candidates, so skip them.

**2b. Commute zone search:** 6 parallel searches across the biggest towns in the zone. Target **8 or more candidates**.
**2c. Germany & Switzerland-wide:** 6 parallel searches across hubs outside the zone (Basel, Bern, Lucerne,
Geneva/Lausanne, Munich, Berlin, Frankfurt, Hamburg, Stuttgart; leave out any town already in the zone). Target
**8 or more candidates**. If either target is missed, run up to 2 top-up searches with different location strings.

**What to record for each candidate:** read the result **link titles** as well as the summary. A result counts as a
candidate when it has a person's name and an `/in/` URL.
A LinkedIn result title like `Anna Muster - Senior Data Engineer - Example AG` already gives name, job title and
current company. Add only details that the result clearly links to **that named person**.
- `linkedin_url`: the `/in/` profile URL.
- `city` / `country`: where the result says they are. If it gives no location at all, use the town your query searched for and
  add `"location_from_query": true`. If it places the person outside Germany/Switzerland, skip them.
- `search_zone`: `"commute"` if the city is in the commute zone, otherwise `"DE-CH"`. Decide this from the city, not from
  which search found the person. If the city is not in `02_commute_zone.json`, judge it from the nearest listed town.
- Also take current job title, company, skills seen in the headline, and languages if shown. Leave unknown fields empty.

Skip people who already work at the hiring company, recruiters, and students. Keep candidates in memory as:

```json
{"name":"", "surname":"", "linkedin_url":"", "job_title":"", "company":"", "work_email":"",
 "country":"", "city":"", "skills":["..."], "languages":["..."],
 "search_zone":"commute | DE-CH", "found_with_title":"the job title used in the query"}
```

## STEP 3/8 — Alternative job titles (widen the search)

List 6–10 real alternative titles that people with this profile use, in English and German (e.g. "Analytics Engineer",
"Big Data Engineer", "Data Platform Engineer", "Dateningenieur"), each with a one-line reason. Write
`RUN/03_alt_titles.json` as `[{"title":"...", "why":"..."}]`.
Then run **6 parallel searches** with the best alternative titles, half in the commute zone and half across DE/CH, and add
the new candidates (`found_with_title` = the alternative title; `search_zone` decided by city as above).

## STEP 4/8 — Where has the company recruited from?

The aim is to name the **previous employers of current staff**. LinkedIn snippets rarely show past jobs, but hiring
announcements and news about people joining almost always say where the person came from. Run these **6 searches in
parallel** (no `allowed_domains`), with `<Company>` being the short company name (e.g. "Zühlke"):

    <Company> appoints formerly previously at
    joins <Company> from
    <Company> new hire previously worked at
    wechselt zu <Company> kommt von
    "A new chapter begins" <Company> joined
    <Company> <similar role> joined from previously consultant

Every person you count must be someone who **joined** the company; ignore people who left it. Count only employers that
are named in a result; a person with two previous employers counts under each one. Group them by company, e.g. Thoughtworks, Siemens, Accenture or a bank. Write
`RUN/04_talent_sources.json`:

```json
{"method":"how you found it, 1 sentence",
 "evidence_level":"strong | moderate | thin",
 "sources":[{"company":"...", "people_seen":1, "examples":["Role – page URL"], "note":"..."}],
 "insight":"2–3 sentences: what kind of companies they hire from (consultancies, banks, scale-ups…) and where to source next"}
```
Sort by `people_seen`. Five or more companies is a good result. Hiring announcements are mostly about senior hires, so
say that in `insight`, then name the **type** of company to source data engineers from (e.g. "other engineering
consultancies such as …"). If you find fewer, say so honestly in `evidence_level`, and don't pad the list.

## STEP 5/8 — Build the candidate CSVs (with / without work email)

Email lookup (simple mode, no paid enrichment tool): run no extra searches. Fill `work_email` only if a result you have
already seen showed that person's exact work address on a public page, and record it in `RUN/05_email_sources.json` as
`[{"linkedin_url":"...", "email":"...", "source_url":"..."}]`. Write `[]` if there were none. Never guess an email.
Print one line explaining that, in this mode, candidates without a published address go to the "without email" file.

Write all candidates to `RUN/candidates.json` (a JSON list of the objects above), then run:

    python tools/build_outputs.py RUN --csv-only

It removes duplicates and current staff of the hiring company, drops any email without a logged source, and writes
`candidates_with_email.csv` and `candidates_without_email.csv`. Both files are always created, even if one is empty.

## STEP 6/8 — Required and desirable skills

Write `RUN/06_skills.json`:
```json
{"required":[{"skill":"...", "evidence":"short paraphrase from the advert"}],
 "desirable":[{"skill":"...", "evidence":"..."}],
 "soft_skills":["..."], "languages":["..."], "education":"..."}
```
Required means the advert says it is needed. Desirable means the advert says "ideally", "nice to have" or "a plus".

## STEP 7/8 — LinkedIn post + banner image prompt

`RUN/07_linkedin_post.md`: a ready-to-post LinkedIn post of 150–220 words that **does not name the client** and includes
nothing that identifies it: no founding year, ownership model, office list, unique benefits or product names. Describe the
client only with `company_description`. Include a hook line, 3–5 bullet points on the role and must-haves, the region,
languages, a call to action ("DM me or comment 'interested'") and 4–6 hashtags.

`RUN/07_banner_prompt.txt`: one prompt for an image generator (DALL·E / Midjourney / Firefly) for a 1200×627 LinkedIn
image. Cover the subject, style, colour palette, composition and the short headline text to place on it, and end with
"no logos, no real company names, no real people".

## STEP 8/8 — Deliver everything to one place

Run:

    python tools/build_outputs.py RUN --open

It rebuilds the CSVs, creates `skills_list.md`, `linkedin_post.md`, `talent_sources.md`, `alternative_titles.md`
and **`SUMMARY.html`** (all results on one page), and opens the summary in the browser for the viewer.

Finish with a short final message giving the run folder path, the counts (candidates in the commute zone and in the rest
of DE-CH, with and without email, alternative titles, talent-source companies) and the list of files. Nothing else.
