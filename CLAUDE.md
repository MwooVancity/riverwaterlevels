# River Water Levels (riverwaterlevels.com)

Status: PLAN.md (history docs/plan-history.md). Where a rule names code, the code is the rule.

## HARD, ABOVE EVERYTHING: make as much money as possible (owner 2026-11-20)
Every decision is judged first by: does this earn more money, now or later, inside truth and Google's rules (a penalised site earns $0)? Small waters are never dropped for being small: order by money, ship all that pass the gates. 25 a day unless `data/release-pause-until.txt` holds a date. Consult ChatGPT in Chrome before plan-changing decisions, this objective first.
HARD trim (owner 11-28): PLAN.md max 5,120 bytes, CLAUDE.md 8,192, no finished items, no PLAN line over 400; archive whole text in docs/, never raise a cap. `~/.claude/hooks/plan-gate.mjs` blocks every stop.

## HARD, FIRST: the reader (owner 2026-11-14, twice)
A swimmer, kayaker, sailor, surfer, angler, tuber or boater going out for fun today, on a phone, 30 seconds; never a hydrologist. Order: live alert, water now, weather, level and flow, getting on the water, forecast, past years. Flood material only when near, alerted, forecast or unknown (`impacts_near`), else bottom fold. One static page per gauge, official data, English.

## HARD, ABOVE ALL: the three tests (owner 2026-11-09)
(1) Maximum helpfulness to that reader, (2) information gain over what ranks, (3) Google's helpful-content review. Every change, rule, block and link, before build and ship; fail one = not built, or deleted. One line: "Helpful / Gain / HCU". Nothing for a count or ranking trick: no forced links, no padding.

## HARD: truth first (owner 2026-11-02)
A false page is worse than none. Every fact proven on live agency data, else it does not ship or says Unknown. A feed down, cut short, out of area or parsed to nothing is Unknown, never safe. A wrong time, unit, place or gauge is the top defect. Our math says ours. A false-looking reading is held (future time) or marked (stuck, jump): `lib/wx.py` `suspect`, `lib/world.py` `PROVED`, `tools/truth_world.py`.

## HARD: readable at a glance (owner 2026-11-09)
After 5 seconds on a phone a person can say what the water is doing. First screen: place, one plain status sentence, the number. Each block: answer first, table as proof (`check.py` `wide_tables`, `colour_contrast`). A new layout ships after Claude's 5-second test on the cloud phone shots.

## HARD: drawing board first (owner 2026-11-08)
Before any build and on "what's missing", state for this site (measured), owner, next action: 1 Demand 2 Intent 3 Better than #1 4 Trust 5 Links (who, by name) 6 Discovery 7 Click 8 Experience 9 Proof. "Not started" goes before polish.

## HARD: fix thin pages, never cut them (owner 2026-11-15)
A live page judged thin is fixed with more of its own data, a clearer answer, better links; never deleted. (12-28) A page nobody used may be hidden from Google only: `data/google-hide.txt`. Limits: a wrong number is held until fixed; a page with nothing of its own is not built. `tools/fix_list.py`.

## Owner decisions (2026)
1. (11-01) Ad money orders what passes the tests.
2. (11-01) One standard page and gates everywhere; a missing source says "Not issued" or "Unknown". Summary tables are hubs.
3. (11-01) Ships: a recent reading with unit, time, source. Held: no reading, no time, unit unknown, never reported, not a river or lake. (11-08) Prediction-only tide stations ship, each tide labelled a prediction.
4. (11-08) A different river, lake or place is its own page even on a shared gauge, if it carries something of its own; a name swap is a doorway page.
5. (11-01) World queue never waits on traffic; agency feed and reuse terms required; never bulk-publish.
6. (11-03) One keyword ranking: searches x ad rate (`tools/release.py` `RATE`). No information gain, no page.
7. (11-05) Never a source whose terms bar ads, commercial use or caching; no permission requests; link out (`reuse_barred`).
8. Consent follows visitor location; every indexable page carries the same tags.
9. (11-21) Whole world: lakes and reservoirs first, then coast (named stations, selected buoys), then the rest; 25 a day total (11-24; USGS cap in sharded.yml may lower it; 11-26: no new-country limit). No indexed pages for Argo floats, gliders, drifters or model cells. A page needs a named entity, official reusable observation, current and past data, context and a distinct search intent.

## Page rules
- No verdicts ("safe", "runnable", "fishable"): labels and attributed source text only (`check.py` BANNED).
- Weight: `check.py` MAX_GZ; ads and Analytics load after the page is readable; never cut river data.
- Every reliable public dataset this reader could use, unless wrong, misleading or padding.
- Every number has unit, time, Source line; a block shows only if its `data/sources.json` row is `quoted` or `owner-permission`. States: valid, valid-empty, unavailable ("Unknown"), stale (real age; `lib/core.py` STALE_H/HIDE_H). `SAFETY_BLOCKS` failing keeps the old page; other blocks hide alone, named in the gaps line.
- UI: one colour, white cards; agency status colours (`lib/common.py` OFFICIAL) on a border, bar or swatch with the word beside; flood warnings bold red (`FLOOD_RED`), every alert links the official NWS page. Nothing collapsed on Now.

## HARD: internal links (owner 2026-11-08, 11-09)
Only a link this reader would tap next, from data in code. Tree home > country > region > hub > page, depth <= 4, no orphans. Out: up to 5 waters within NEAR_MI / NEAR_KM, same watershed first, distance shown; same river up/downstream; only built, indexable pages. Anchor = searched name plus reading. Sizes: `check.py` BUDGET.

## System rules
- No cloaking: the Worker never reads user agent, client hints, country, IP or bot score; JS only refreshes numbers. The Worker calls out only from its */3 cron; phones read `/live/<site>.json`.
- HARD laptop (11-08): collect, build, screenshots and speed tests run in the cloud. Local only to debug one gauge, deleted that session; `cache/` + `dist*/` capped at 50 MB.
- `collect.py` is the only build-side network code; `build.py` reads `cache/`. Keys: calcscrape `.env`, secret `GSC_KEY_JSON`; never in pages, docs, commits or output. Repo is public.
- Scale: a change to collect, build, the Worker or a job states how it fails today and at 14,000 pages (calls, CPU, URL length, files, KV writes, run time) and the breaking number. Must run weeks unattended.
- Cloudflare free, per account, shared: 5 crons (4 used), 1,000 KV writes and 100k requests a day, 20,000 files, 10 ms CPU.
- Google: `check.py` `GOOGLE` maps each policy to its check; new rule = new row and check.
- A rule not in `gates.py`/`check.py` is a note; a new check ships a fixture (`--selftest`). What can heal never blocks (`tools/watchdog.py` hourly). No alarms or emails. Fix the cause, never loosen a check. Wrong number: `tools/source_fix.md`.
- Windows: no `&&` in PowerShell; `MSYS_NO_PATHCONV=1` in Git Bash; `python -I`.

## Commands and every change
- Session start: `python -I tools/watchdog.py`. Gates once per batch, in the cloud.
- Pages enter Google only via `tools/open_wave.py`; release daily in the cloud.
- Change: batch into one push to `check`; a passing run promotes to main and deploys (dryrun.yml). On its notice read the live page; proof into PLAN.md.
- PLAN.md markers: WAITING <date>, OWNER, DECIDED; finished (DONE, LIVE, CLOSED) items move to docs/plan-history.md at once.
- New source, new country, cloud runs: steps in docs/RUNBOOK.md "From CLAUDE.md".

## Reviews
- HARD (11-14): no code reaches `check` unreviewed. `tools/review_gate.py` refuses a push while code changed since `data/last-review`; run `/code-review medium`, fix, then commit HEAD there. A mark without a review is lying.
- Phone shots once per template variant (`lib/pages.py` `variant`, `data/reviewed.json`) and new block type, before Google (`tools/review_brief.md`).
- A defect found twice becomes a `check.py` rule; delete a gate with no catch in 10 runs. Gates hold only the wrong page.
