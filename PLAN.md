# PLAN: riverwaterlevels.com

History: `docs/plan-history.md` (the whole pre-trim file is there under "Trimmed 2026-11-27"). Rules: `CLAUDE.md`.

## NOW
- PAUSED 11-28 to 2026-12-26 (data/release-pause-until.txt; delete to resume): new pages. Re-date data/fixed-causes.txt on restart. Open: prove the first skip; trace whether the practice release can reach main; narrow the NWS exemptions in check.py; re-read Corps terms.
  Edge cases: a mapped lake whose target is constant all year reads as seasonal (Barren, 11-28): no automatic test yet.
- Adsterra dashboard: 11-27 56 showings $0.01; 11-28 partial 18, $0.03.
- Cloudflare 100,000 requests a day is account-wide; asmrregistry used 90-95% on over-cap days, this site 7-12k (history, Trimmed 2026-11-28).
- Cap fix and asmrregistry kill (owner 11-27) not verified: read full UTC-day request totals for 11-28.
- Spain sameness 11-27: 2 identical word pairs, 17 pairs 95%+ (history).
- Google fall 11-20: no manual action, no security issue (11-27). Cause unproven. Compare again 12-03.
  Not built: official bathing list (ministry download has a bot check: owner downloads censoaguasbano_2025.zip, CC BY 4.0); weather warnings (AEMET key and warning-feed terms unconfirmed); fishing and boating rules per reservoir (reuse unconfirmed, not researched per reservoir). Still no ads on /es/. Map-place edge cases open: distance uses outline corners; names not checked on the ground; one beach name may appear twice when over 300 m apart.
- Bug, not fixed: collect.py fetch_es does not wait a day after a parse or zip failure (re-downloads hourly). Nits: chart aria label lower-cases names; CLAUDE.md still says English only and "same tags" (Spain has no ad loader).
- NEXT BUILD: full pool + today's Corps guide curve on lake pages; live on Allatoona, Lanier, Hartwell. Next: more lakes (level must move over a year), title alias. Edge cases: datum mismatch held, no curve = no line, CWMS down = Unknown. Packet: docs/chatgpt-prompts/2026-11-27-number-one.md.
- Candidate: Kinneret (Sea of Galilee) level page, Israel Water Authority daily level; first read its reuse terms (decision 7), then demand check. Edge cases: Hebrew-only source, level below sea level (negative metres), red-line thresholds quoted only from the agency.
- Open Spain gaps: no Spanish consent or privacy page; Analytics consent-denied pings UNVERIFIED; first changed weekly file not yet seen.

## Goal
OBJECTIVE ABOVE ALL (owner 2026-11-20): make as much money as possible. Release 25 pages a day until the queue is empty (owner 2026-11-20); no keyword or water is dropped for being small. The most useful page for a person deciding about this river today, anywhere (reader: CLAUDE.md), is how the money is earned. AdSense earnings from people helped.
Earns $0 from AdSense until approved. Plan figure after approval: $150-$250 a month average (model, 2026-11-21, made before the 11-20 fall was measured); owner goal $1,500 a month by 2027-11-10.
Release: 25 a day (owner 2026-11-24 "25 a day keep it").

## Reader
A person at or near this water today, on a phone, with 30 seconds (full text: CLAUDE.md "Reader"). One page per place people search for, even when it shows the same feed or gauge as another page (owner 2026-11-08).

## Dated numbers
- Search impressions a day (API, read 11-27): about 200 until 11-19 (187); 8-19 from 11-20 to 11-26. Queries: 615 (11-12..19), 28 (11-20..27).
- Bing did not fall (about 1.2K impressions a day, read 11-24).
- Crawl stats to 11-24: 6.75K requests, 74 server errors (73 on 11-18 and 11-19: 57 /river/, 17 /live/; both Worker-first paths). Three failed pages read 200 on 11-27.
- Worker requests in 24 h of 100,000 (watchdog logs): 167,181 peak seen 11-18; 98,536 on 11-26; 81,926 on 11-27. Earlier note: asmrregistry used 123,517 on 11-18 and /river/ answered 429 until midnight UTC.
- Adsterra: 11-24 107 impressions $0.08; 11-25 partial 59, $0.04. 11-27 LIVE: banner moved under the reading on Now tabs (proof: /coast/fort-lauderdale/ slot before footer); compare daily impressions 11-28 vs 11-24.

## Checkpoints (tools/gsc_read.py)
| Date | Pages | Views/month | Google clicks/month | Lever if missed |
| 2027-01-10 | ~1,800 | 8,000 | 2,000 | AdSense approved? indexing (index_inspect) |
| 2027-04-10 | ~4,000 | 40,000 | 12,000 | position: page-two pages vs top results, links |
| 2027-07-10 | ~6,300 | 100,000 | 35,000 | CTR on pages at position 1-5 |
| 2027-11-10 | ~9,000 | 200,000 | 70,000 | RPM: measure; more lakes and coasts (higher searches) |

## Next steps

## Waiting
- 2026-12-07: Rio Grande at Albuquerque title test (details: history).
- 2026-12-11: Search Console Links (referring domains) after outreach.
- 2026-12-21: tide-table pages, impressions after 6 weeks; a page with none is improved or pulled.
- 2027-01-06: refresh run time reaches its 45 min limit near 1,761 pages (live ledger 2026-11-11, worst runs: shard collect 553 s and truth_live 433 s at 367 pages; was 1,011 before 16 shards). Fix then: data/pipeline.json shards 16 to 20 (GitHub free cap on parallel jobs); past that, truth_live checks a sample of unchanged pages. The watchdog warns 30 days ahead.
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
7. Five outreach forms with a CAPTCHA (Claude may not solve): upstateca.com/contact-us, callvillebay.com/contact, cartersvillemuseumcity.com/contact-us, kerrlakeguide.com/contact-us, Lake Canyon Yacht Club. Text in docs/outreach-emails.md.
8. Phone check: open the site on your phone, Claude confirms the visit in Analytics Realtime (your desktop Chrome blocks the tag).
9. Say "send" and Claude emails AirNow one line (site, URL, contact@); optional.
10. Free sign-ups in your name before those countries: SEPA (Scotland), OPW courtesy email (Ireland), NRW key (Wales); later Norway NVE, NZ Canterbury.
- Decisions that stay yours: publisher name, pages to Google beyond 25 a day, ads and consent, keys, money, cutting a block.
