# PLAN: riverwaterlevels.com

History: `docs/plan-history.md` (the whole pre-trim file is there under "Trimmed 2026-11-27"). Rules: `CLAUDE.md`.

## NOW
- PAUSED 11-28 to 2026-12-26 (data/release-pause-until.txt; delete to resume): new pages. Re-date data/fixed-causes.txt on restart. Open: prove the first skip; trace whether the practice release can reach main; narrow the NWS exemptions in check.py; re-read Corps terms.
- WAITING 2026-12-03 Allatoona "Why the numbers differ" pilot (read live 11-29 04:00 UTC, /lake/allatoona-lake/): widen only after Search Console. Edge cases: negative gauge reading wording (fix before widening); "Corps publishes X" is our straight-line value (reword).
- Cap fix and asmrregistry kill (owner 11-27) not verified: read full UTC-day request totals for 11-28.
- Google fall 11-20: no manual action, no security issue (11-27). Cause unproven. Compare again 12-03.
- Spain not built (bathing list, weather warnings, per-reservoir rules): history.
- Bug: collect.py fetch_es re-downloads hourly after a parse or zip failure.
- NEXT BUILD: full pool + today's Corps guide curve on lake pages; live on Allatoona, Lanier, Hartwell. Next: more lakes (level must move over a year), title alias. Edge cases: datum mismatch held, no curve = no line, CWMS down = Unknown. Packet: docs/chatgpt-prompts/2026-11-27-number-one.md.
- Candidate: Sea of Galilee level page; first its reuse terms (details: history).
- Open Spain gaps: no Spanish consent or privacy page; Analytics consent-denied pings UNVERIFIED; first changed weekly file not yet seen.

- ChatGPT 12-07 (docs/chatgpt-prompts/2026-12-07-why-no-traffic.md): fall sits inside Google's November core update (11-10..11-24). Do: audit top 50 pre-fall pages (Medina 6.9->76.5, Danube, Squamish first); fix waves.csv status (161 live pages marked queue); judge a week after the December update ends.
- Answer line, most-searched first (owner 12-07, edge_tests is the rule): river height then flow, coast next tide then level. Pushed 722315e; NOT yet read live or phone-shot.
- Google index 12-08 (all 829 inspected): 585 indexed; 61 still 'noindex' from the 11-10 crawl (Allatoona among them), 124 discovered not crawled, 57 unknown. Request indexing blocked for Claude: OWNER clicks, or re-enable task river-request-indexing.

## Goal
Make as much money as possible (CLAUDE.md first rule).
Earns $0 from AdSense until approved. Plan figure after approval: $150-$250 a month average (model, 2026-11-21, made before the 11-20 fall was measured); owner goal $1,500 a month by 2027-11-10.
Release: 25 a day, paused to 2026-12-26 (data/release-pause-until.txt).

## Reader
CLAUDE.md "the reader".

## Dated numbers
- Search impressions a day (API, read 11-27): about 200 until 11-19 (187); 8-19 from 11-20 to 11-26. Queries: 615 (11-12..19), 28 (11-20..27).
- Google 11-28..12-05 (read 12-07): 12-50 impressions a day, 1 click a week, position ~60 (was ~30); home page 115 of 222. GA4 week: ChatGPT 55 sessions, direct 47, Bing 12, Google 2.
- Bing did not fall (about 1.2K impressions a day, read 11-24).
- Adsterra: 11-24 107 showings $0.08; 11-27 56, $0.01; 11-28 partial 18, $0.03. Banner moved up 11-27: compare full days.

## Checkpoints
2027-01-10: 8,000 views a month; 2027-11-10: 200,000. Full table: history.

## Next steps

## Waiting
- 2026-12-07: Rio Grande at Albuquerque title test (details: history).
- 2026-12-11: Search Console Links (referring domains) after outreach.
- 2026-12-21: tide-table pages, impressions after 6 weeks; a page with none is improved or pulled.
- 2027-01-06: refresh run time nears its 45 min limit at about 1,761 pages; fix in history.
- 2026-12-03 main Search Console re-read; 12-04 and 12-25 /es/ re-read.
- 2026-12-11 outreach replies (FWC email, batch 3). Dana Richardson: E-Z Boat Storage consent for the Lake Conroe camera.
- Stocking pages for GA, MA, NH: read the first page the release opens there. Float-time, floods and "years like this one" blocks: phone reviews as they fill (history, items 13, 19, 36, 37).
- Embeds pitch (item 38): reply to Dana drafted, needs owner "send".

## Limits
Moved whole to docs/plan-history.md ("Trimmed 2026-11-28"); read before any scale change.

## Owner only
- AdSense: reapply possible since 11-26 (owner's call; advice: after the traffic cause is clearer). Turn on consent mode in Privacy & messaging.
- Cloudflare Workers Paid $5 a month, if the free fix for the request cap is not enough. Needed anyway before about 5,300 gauges (WORKERS_PAID=1).
- Replace Google robot key livedatacalc-automation (shown in chat 2026-10-31, starts 73f0baf9).
7. Five outreach forms with a CAPTCHA: list in history, text in docs/outreach-emails.md.
8. Phone check: open the site on your phone, Claude confirms the visit in Analytics Realtime (your desktop Chrome blocks the tag).
9. Say "send" and Claude emails AirNow one line (site, URL, contact@); optional.
10. Free sign-ups in your name before those countries: SEPA (Scotland), OPW courtesy email (Ireland), NRW key (Wales); later Norway NVE, NZ Canterbury.
- Decisions that stay yours: publisher name, pages to Google beyond 25 a day, ads and consent, keys, money, cutting a block.
