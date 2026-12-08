What I am really asking: why does riverwaterlevels.com get almost no Google traffic, when we release pages for the most-searched water keywords, and what exactly do we change first? Restate my question in one line before answering.

Owner's exact words: "But why is traffic not increasing? We should have hundreds of pages, thousands and thousands of traffic." / "Are we not releasing the proper pages? I mean, we have global search volumes for all our pages. I think we fucked up somewhere. I don't get it. We're releasing the most popular search pages." / "Ask ChatGPT what the fuck is going on. Give it a zip file with as much information as we can."

GOAL: make as much money as possible from display ads, inside truth and Google's rules (a penalised site earns $0).

THE ZIP (all files are real exports, read 2026-12-07):
- gsc_daily.csv: Search Console clicks/impressions/position per day, 2026-10-01..12-05.
- gsc_pages_before.csv / gsc_pages_after.csv: per page, 11-05..11-19 vs 11-20..12-05. Same for gsc_queries_*, gsc_country_*, gsc_device_*.
- gsc_ga4_summary_30d.log: 30-day summary plus GA4 sessions by source.
- keyword-tiers-water.csv: our keyword list (53k rows). "tier" = Google Keyword Planner volume bucket (monthly searches), bid_high_cad = top-of-page bid.
- waves.csv: our page queue. status live = released (449 rows), queue = not yet. score/activity/reach = our ranking of which page to release next.
- live_*.html: the live HTML of home, sample lake/river/coast pages, a state hub, robots.txt, sitemap.xml (829 URLs).
- git_log_nov10-24.log: every code change around the drop.
- CLAUDE.md (our rules) and PLAN.md (our plan and numbers).

FACTS (my measurements, VERIFIED on the API unless marked):
- Google impressions per day: 130-260 from 11-05 to 11-19, then 8-19 from 11-20 (one day, all page types), 12-50 since 11-28. Average position about 30 before, about 60 now. Google clicks: 1 in the last week.
- Pages with at least one impression in 30 days: 302 of 829 in the sitemap. Home page has 115 of 222 impressions in the last week.
- Search Console: no manual action, no security issue (owner read it 11-27). 6 of 6 sampled pages "indexed" (URL inspection, 11-2x).
- GA4 last 7 days: ChatGPT 55 sessions, direct 47, Bing 12, Google 2.
- New pages paused since 11-22 (owner decision), until 12-26.
- Site is about 2 months old, few or no backlinks (UNVERIFIED count; Links report re-read planned 12-11).
- Quick check of top-volume keywords vs our pages (my crude URL match): lake powell (page exists, 14 impressions, pos 53), lake travis (25, pos 53), medina lake (117, pos 6.9), lake lanier (2, pos 45), hartwell lake (no page under that slug), San Diego / Norfolk / Myrtle Beach tides (my match found no page; /coast/san-diego/ exists, so my match is incomplete). Keyword Planner tiers are buckets, not exact volume.

RULES (verbatim from our rules):
- "Every fact proven on live agency data, else it does not ship or says Unknown."
- "No verdicts ("safe", "runnable", "fishable"): labels and attributed source text only."
- "Nothing for a count or ranking trick: no forced links, no padding."
- "A live page judged thin is fixed with more of its own data, a clearer answer, better links; never deleted or noindexed."
- "No cloaking."

MY QUESTION:
1. From the files, what most likely caused the 11-20 drop and why we sit at position ~60? Rank causes with the evidence from the files for each.
2. Are we releasing the right pages? Compare waves.csv (what is live, in what order) with keyword-tiers-water.csv volumes. Name the top 20 high-volume keywords where we have no page, a weak page, or a wrong URL/title.
3. Look at the live HTML: title, H1, first screen, schema, internal links, sameness between pages. What would Google's helpful-content or scaled-content review dislike?
4. What should we do in the next 14 days, in order, with the number each step should move? My recommendation: stop new pages, fix the top 50 pages that had impressions before 11-20, get real backlinks, re-check Search Console in 2 weeks. Agree or disagree, and why.

ANSWER FORMAT: (a) ranked cause table (cause | evidence file and rows | confidence); (b) top 20 keyword gaps table; (c) page problems list; (d) 14-day plan; (e) verdict on my recommendation. Say "could not open" for any file you could not read; do not guess.

GAP CHECK before you answer: list what is MISSING from my situation or this prompt that would change your answer (facts, numbers, files, constraints, risks, alternatives, and the questions an expert reviewer would ask me first), ranked by how much each would change your verdict. For each item say how I can check it. Name the assumption in my prompt most likely to be wrong. If nothing is missing, say 'nothing missing' and list what you checked. Do not fill gaps with guesses.

---
REPLY (ChatGPT, 2026-12-07, 10 min, all 26 files opened). Claims checked:
- VERIFIED (searchengineland/seroundtable): Google November 2026 core update ran 11-10 to 11-24. Our fall started 11-20, inside it.
- UNKNOWN: a December 2026 core update started 11-24 and is still running (only "preannounced" seen).
- VERIFIED (sitemap vs waves.csv): 671 detail URLs in sitemap = 449 live + 161 status "queue" + 61 no row. Queue ones are live and indexable (detroit-lake, davidson-river/brevard, cheat-river/parsons): waves.csv status is stale bookkeeping.
- WRONG: "share/embed panel shows before the reading". It is a closed <dialog id="embed">; the level comes first on the page.
- VERIFIED: Hartwell has a page (/lake/lake-hartwell/); my crude match missed it. Medina 117 imp pos 6.9 -> 2 imp pos 76.5.
- Verdict taken: no new pages; Keyword Planner tiers are not a release list; audit top 50 pre-fall pages (66.5% of impressions); final judgement a week after the December update ends.
