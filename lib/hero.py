"""Gauge context, hero, tiles, answer lines, sun and moon."""
import statistics, os, re, json, math, collections, hashlib, datetime, zoneinfo
from lib.common import *
from lib.core import *
from lib.core import _normalise
from lib import wx


def cdec_avg(G):
    """CDEC lake: latest storage against CDEC's own capacity and 1991-2020 average for that month; one calculation for the hero line and the reservoir card (review 2026-11-07 #8)."""
    c = G["rec"].get("cdec_res")
    st_ = series(G["rec"], "00054") if c else None  # a record with no reading rows (selftest fixtures) has nothing to divide
    if not st_:
        return None
    v, t_ = st_[-1][1], st_[-1][0]
    lt = t_.astimezone(G["zone"])
    avg = c["avg_af"].get(str(lt.month)) or c["avg_af"].get(lt.month)
    return {"c": c, "v": v, "t": t_, "mon": lt.strftime("%B"), "avg": avg, "pct_cap": "%.1f%%" % (100 * v / c["cap_af"]), "pct_avg": "%.1f%%" % (100 * v / avg) if avg else "Unknown"}


def ctx(site, row, rec, now):
    """Everything derived once per gauge; blocks only read this."""
    tables = bool(row.get("coast")) and bool((rec.get("coops") or {}).get("tables"))  # tide tables (owner decision 3, 2026-11-08): NOAA predictions only, no reading; the page's time is when the predictions were fetched
    if tables and not (rec.get("coops") or {}).get("hilo"):
        raise CriticalFail("no NOAA tide predictions in cache")
    if not tables and not (rec.get("usgs") or {}).get("rows"):  # a cache without USGS readings skips this gauge, never the whole build
        raise CriticalFail("no USGS readings in cache")
    rec = _normalise(rec)
    tzname = usgs_tz(rec) or rec.get("tz") or "UTC"
    zone = zoneinfo.ZoneInfo(tzname)
    fl, sg = series(rec, "00060"), series(rec, "00065")
    lake = None
    if not sg or row.get("lake"):  # a lake or reservoir: the page lives on the elevation USGS publishes, with its datum named (plan 2026-11-05 step 1)
        lake = next((c for c in (("MLLW",) if row.get("coast") else LAKE_CODES) if series(rec, c)), "MLLW" if tables else None)  # a coast page lives on the NOAA water level above MLLW
        sg = series(rec, lake) if lake else sg
    if row.get("lake") and not lake:  # lake review #11: a /lake/ address never carries a river page
        raise CriticalFail("lake listed in data/lakes.csv but USGS publishes no lake elevation")
    # ice: USGS withholds flow for weeks and keeps the stage (1,922 gauges in cold states); the page lives on the stage, never on an old flow
    month = datetime.timedelta(days=30)
    stage_only = bool(sg) and (now - sg[-1][0] < month or not fl) and (not fl or now - fl[-1][0] > month)  # break test 2026-11-07: a lake or coast with no flow, silent 40 days, crashed and kept its old page; it now builds with its real age and the not-reporting banner
    if tables:
        fl, sg = [], []
        lt, lv, lrow = parse_t(rec["coops"]["fetched_at"]), None, None
    elif stage_only:
        fl = []
        lt, lv, lrow = sg[-1][0], None, sg[-1][2]
    elif not fl:
        raise CriticalFail("no flow series")
    else:
        lt, lv, lrow = fl[-1]
    age_min = (now - lt).total_seconds() / 60
    stats = rec.get("stats") if (rec.get("stats_code") or "00060") == (lake or "00060") else None  # percentiles of another parameter or datum are never compared (review 2026-11-06)
    ldate = lt.astimezone(zone).date()
    mmdd = ldate.isoformat()[5:10]
    cmp_v = lv if lv is not None else (sg[-1][1] if lake and sg else None)  # a lake is compared on its elevation against USGS's own daily percentiles for it; lv stays the flow (None), so no list shows an elevation as cfs
    srow = stats.get(mmdd) if stats and cmp_v is not None else None
    win = [x for x in fl if x[0] > lt - datetime.timedelta(hours=24)]
    mdate = md(ldate)
    basis, method = cmp_v, "latest reading compared with USGS daily percentiles for %s" % mdate
    if len(win) >= 4:
        steps = sorted((win[i][0] - win[i - 1][0]).total_seconds() for i in range(1, len(win)))
        step = steps[len(steps) // 2] or 900
        if len(win) >= 0.8 * 86400 / step and (win[-1][0] - win[0][0]).total_seconds() >= 20 * 3600:
            basis = sum(x[1] for x in win) / len(win)
            method = "trailing 24-hour mean compared with USGS daily percentiles for %s" % mdate
            if basis and abs(lv / basis - 1) > 0.3 and not oscillating(fl) and max(x[1] for x in win) < 1.5 * max(1e-9, min(x[1] for x in win)):  # the day's mean says little about a river that has just moved by a third or more: judge the latest reading (tidal and oscillating gauges keep the mean)
                basis, method = cmp_v, "latest reading compared with USGS daily percentiles for %s" % mdate
    p = interp_pct(srow, basis) if srow else None
    ago = min(fl or [(lt,)], key=lambda x: abs((x[0] - (lt - datetime.timedelta(hours=24))).total_seconds()))
    steps = sorted((fl[i][0] - fl[i - 1][0]).total_seconds() for i in range(max(1, len(fl) - 200), len(fl)))
    tol = max(1200, 0.6 * (steps[len(steps) // 2] if steps else 900))
    osc = bool(fl) and oscillating(fl)  # tidal only when the flow itself cycles within the day; a nearby NOAA station shows a tide table but does not make this gauge tidal (Potomac at Little Falls and Delaware at Trenton sit just above the head of tide)
    wc24 = b3.window_change(fl, lt, 24) if fl else None
    chg = wc24[2] if (not osc) and wc24 and abs((ago[0] - (lt - datetime.timedelta(hours=24))).total_seconds()) <= tol else None  # the same smoothed value as the rate table
    _pn = rec.get("nwps")
    if isinstance(_pn, dict) and isinstance(_pn.get("name"), str):
        _pn["name"] = re.sub(r"\s*\(IN MLLW\)", "", _pn["name"], flags=re.I)  # a datum note in the NWS point name is not part of the place
    out = {"site": site, "row": row, "rec": rec, "now": now, "zone": zone, "tzname": tzname, "fl": fl, "sg": sg, "lt": lt, "lv": lv, "lrow": lrow, "age_min": age_min, "stats": stats, "ldate": ldate,
            "srow": srow, "p": p, "method": method, "chg": chg, "obs": tzl(lt, zone), "flow_then24": (wc24[1] if (not osc) and wc24 else None), "river": row["river"], "place": usgs_place(row, rec)[0], "st": row["state"], "st_shown": usgs_place(row, rec)[1],
            "lat": rec["lat"], "lon": rec["lon"], "has_forecast": bool(((rec.get("nwps") or {}).get("forecast") or {}).get("points")), "fc_page": bool(((rec.get("nwps") or {}).get("forecast") or {}).get("points")), "offline": flow_is_old(age_min), "osc": osc, "tide_cycle": osc and tide_cycle(fl), "basis": basis, "basis_mean": method.startswith("trailing")}
    out["tidal"] = out["tide_cycle"] and bool((rec.get("tides") or {}).get("rows"))  # audit 2026-11-10 #2: a dam's daily release cycle near a tide station (Cowlitz at Kosmos) is not a tide
    out["stage_only"] = stage_only
    out["tables"] = tables
    out["lake"] = lake
    out["agy"] = AGENCIES.get((rec.get("usgs") or {}).get("agency"))  # CDEC and the like: no USGS line on this page
    out["agy_st"] = (rec.get("usgs") or {}).get("station")
    if out["agy"] and out["agy"].get("day_tz"):  # a daily agency value is dated in the agency's own day (Mead: Reclamation, Arizona), never the page zone's previous evening
        out["ldate"] = lt.astimezone(zoneinfo.ZoneInfo(out["agy"]["day_tz"])).date()
    if out["agy"] and out["agy"]["every"].startswith("daily"):  # a daily value is 1.5-3 days old when Reclamation posts it (Mead 2026-11-07: Nov 4 value posted Nov 5 13:58 UTC): "not reporting" only past 4 days
        out["offline"] = age_min > 96 * 60
    out["lake_note"] = ""
    if lake in ("62614", "62615", "72020", "00062") and sg:  # USGS lake elevation only; the limit never tightens the 24 h rule for a fast lake
        out["offline"] = age_min > max(24.0, lake_stale_h([x[0] for x in sg])) * 60
        out["lake_note"] = wx.suspect([(x[0].isoformat(), x[1]) for x in sg], "ft", now, lake=True)[1]
    out["coast"] = bool(row.get("coast"))  # USGS parameter code of the lake elevation, or None
    out["feed"] = rec.get("feed") or {}
    day_ago = min(sg, key=lambda x: abs((x[0] - (sg[-1][0] - datetime.timedelta(hours=24))).total_seconds())) if stage_only else None
    out["stage_chg"] = sg[-1][1] - day_ago[1] if day_ago and abs((day_ago[0] - sg[-1][0]).total_seconds() + 86400) <= 7200 else None  # no flow, so the 24 h change is in height
    if fl and flow_jitter(out):
        out["chg"] = None  # flow that does not follow the gage height gives no honest 24 h percent
    return out


def tide_cycle(fl):
    """True only when the flow repeats every 12.4 h and reverses at half that: the world pages' tide test (lib/wx.py tidal), never a daily swing plus a nearby tide station."""
    return bool(fl) and wx.tidal([(t.isoformat(), v) for t, v, _ in fl]) is True


# TAILWATER (below a dam) now lives in lib/common.py, imported above, one rule for the caption, the score and the lake pages


def flow_jitter(G):
    """Flow that swings more than 1.8x inside 24 h while it does not move with the gage height (correlation under 0.5 over the aligned readings): lock-and-dam, tide or backwater effects, so the flow is not a reliable direction.
    Gauges where flow and stage rise and fall together (dam releases, floods) are never flagged. Returns (low, high, correlation) or None."""
    if G["osc"] or not G["sg"] or not stage_is_ft(G["sg"][-1][2]):
        return None
    t0 = G["lt"] - datetime.timedelta(hours=24)
    fl = {x[0]: x[1] for x in G["fl"] if x[0] >= t0 and x[1] > 0}
    sg = {x[0]: x[1] for x in G["sg"] if x[0] >= t0}
    ks = [k for k in fl if k in sg]
    if len(ks) < 20:
        return None
    a_, b_ = [fl[k] for k in ks], [sg[k] for k in ks]
    if max(a_) / min(a_) < 1.8 or len(set(b_)) < 3 or len(set(a_)) < 3:
        return None
    r_ = statistics.correlation(a_, b_)
    return (min(a_), max(a_), r_) if r_ < 0.5 else None


def fast_change(span, pct, lv):
    """Moved 25% or more in 6 h and by at least 10 cfs (2 to 3 cfs on a trickle is +50% and is not fast)."""
    return span == "6 h" and abs(pct) >= 25 and pct > -100 and bool(lv) and abs(lv - lv * 100 / (100 + pct)) >= 10


DIR_WORD = {"up": ("Rising", "up"), "down": ("Falling", "down"), "steady": ("Steady", "steady")}  # flow_dir() as the trend tile's word and icon


OSC_WORDS = {"cap": ("This gauge is tidal", "Flow at this gauge swings through the day"), "chip": ("Tidal reach", "Rose and fell"), "fc": ("Tidal reach", "Daily swings")}  # "rises and falls within the day:" is spelled out once, in daily_swing, with its numbers; the first screen must not repeat it (practice run 2026-10-29, Greendale: 3 times)


def osc_word(G, use):
    """How a gauge whose flow cycles within the day is named (tidal when a NOAA tide table backs it): every wording in one table."""
    return OSC_WORDS[use][0 if G["tidal"] else 1]


def daily_swing(G):
    """'' or a line when flow swung by more than half within a day on 3 or more of the last 7 gauge-local days (releases, locks or tides)."""
    if G.get("tidal"):
        return ""  # a tidal reach already shows its range
    days = {}
    for t, v, _ in G["fl"]:
        if t >= G["lt"] - datetime.timedelta(days=7) and v is not None and v > 0:
            days.setdefault(t.astimezone(G["zone"]).date(), []).append(v)
    big = [(min(v), max(v)) for v in days.values() if len(v) >= 12 and max(v) >= 1.5 * min(v) and abs(v[-1] / v[0] - 1) <= 0.25]  # a day that rose and fell back, not a storm rise (full review: Albuquerque 214 to 999 cfs over a rising week)
    if len(big) < 3:
        return ""
    return '<p class="src swing">Flow here rises and falls within the day: on %d of the last 7 days it swung by more than half (widest day: %s to %s cfs). The 6 h change and the daily comparison can miss this; read the 7-day chart.</p>' % (
        len(big), *map(fmtc, max(big, key=lambda x: x[1] / x[0])))


def future_note(G):
    """Gate audit 0a: USGS sent a reading stamped later than now; it is held and the page shows the last good one, at its real time, and says why."""
    parts = []  # both notes can apply to one lake (Opus review 2026-11-21): the stuck mark no longer hides the future-time note
    if G.get("lake_note"):
        parts.append(esc(G["lake_note"].strip()))
    if set(G["rec"].get("held_future") or ()) & {"00060", "00065", G.get("lake")}:  # only the series the first screen reads (a water-temperature slip is not the headline)
        parts.append("USGS sent a newer reading stamped later than the current time; it is held as a likely clock error, and the reading shown is the latest with a valid time.")
    return '<p class="src">%s</p>' % " ".join(parts) if parts else ""


def model_gap(G, first):
    """A note when the model's first hour is more than 20% away from the measured flow: read its shape, not its numbers."""
    lv = G.get("lv")
    if G.get("age_min", 0) > 180:  # an old reading is not "the gauge measured"
        return ""
    if not lv or first is None or lv <= 0 or abs(first - lv) / lv <= 0.05:  # hater r4: an 8% gap at Billings had no note
        return ""
    return '<p class="src">The model starts at %s cfs while the gauge measured %s cfs (%+.0f%%): read the model for the direction it shows, not its numbers.</p>' % (fmtc(first), fmtc(lv), 100 * (first - lv) / lv)



def point_temp_note(G, f):
    """A line when the station's air temperature is more than 5F from the NWS hourly forecast for the gauge point this hour (hater r5: Wilkerson Pass 34F, gauge forecast 42F)."""
    hs = [(abs((parse_t(h["startTime"]) - G["now"]).total_seconds()), h) for h in (G["rec"].get("nws") or {}).get("hourly") or [] if h.get("startTime") and h.get("temperature") is not None and h.get("temperatureUnit") == "F"]
    d, h = min(hs, key=lambda x: x[0]) if hs else (None, None)
    if d is None or d > 3 * 3600 or abs(h["temperature"] - f) <= 5:
        return ""
    return '<small>NWS forecast for the gauge, %s: %d&deg;F (the station sits elsewhere)</small>' % (esc(tzl(parse_t(h["startTime"]), G["zone"], date=False)), h["temperature"])



def usgs_place(row, rec):
    """(place, state) as the USGS site name words them: 'near Clayton', 'GA' for CHATTOOGA RIVER NEAR CLAYTON, GA on an SC site."""
    nm = ((rec.get("meta") or {}).get("loc") or {}).get("monitoring_location_name") or row.get("raw_name") or ""
    nm = nm.strip().rstrip(".")  # "ARKANSAS RIVER NEAR AVONDALE, CO."
    m = re.search(r"\b(NEAR|NR|AT|ABOVE|ABV|BELOW|BLW)\s+([A-Z .'-]+?),\s*([A-Z]{2})$", nm.upper())
    place, st = row["place"], row["state"]
    if m and m.group(2).strip().lower() == (place or "").lower():
        place = {"NR": "near", "ABV": "above", "BLW": "below"}.get(m.group(1), m.group(1).lower()) + " " + place
        st = m.group(3)
    return place, st


SENT_END = re.compile(r"(?<!\b[A-Z])(?<!\bSt)(?<!\bMt)(?<!\bFt)(?<!\bRd)(?<!\bCo)(?<!\bNo)(?<!\bHwy)(?<!\bAve)\.\s(?=[A-Z0-9])")


def sent_ends(txt):
    """Positions of the full stops that end a sentence; "S. Main St. Bridge" ends none."""
    return [m.start() for m in SENT_END.finditer(txt)]


assert sent_ends("Water spreads across S. Main St. Bridge. Then more.") == [39]


def fc_cur(G, gap):
    """The current stage on the NWS scale, in ft, that forecasts, flood stages, impacts and low-water ranges are measured against: the NWS reading across a zero-point gap,
    else the USGS gage height, else the NWS-observed stage (Memphis: USGS publishes flow only); None when there is none. Every such comparison calls this (w14: Memphis cards fell back to "none")."""
    if gap:
        return gap[0]
    if G["sg"] and stage_is_ft(G["sg"][-1][2]):
        return G["sg"][-1][1]
    return (nws_stage(G) or (None, None))[1]


def nws_stage(G, max_h=24):
    """(time, value) of the NWS-observed stage at this gauge's forecast point when under max_h hours old, else None."""
    o = (G["rec"].get("nwps") or {}).get("obs_stage")
    try:
        t, v = parse_t(o["t"]), float(o["v"])
    except (KeyError, TypeError, ValueError):
        return None
    return (t, v) if (G["now"] - t).total_seconds() <= max_h * 3600 and v > -999 else None


def stage_pair(G):
    """(NWS stage, USGS stage, time) for the NWS-observed stage and the USGS gage height read closest to it, within 10 minutes; None when either is missing, so the two cannot be compared."""
    o = (G["rec"].get("nwps") or {}).get("obs_stage")
    sg = G["sg"]
    if not o or not sg or not stage_is_ft(sg[-1][2]):
        return None
    try:
        t, v = parse_t(o["t"]), float(o["v"])
    except (KeyError, TypeError, ValueError):
        return None
    u = min(sg, key=lambda x: abs((x[0] - t).total_seconds()))
    if abs((u[0] - t).total_seconds()) > 600:
        return None
    return v, u[1], t


DATUM_TOL_FT = 0.3  # NWS and USGS stages further apart than this are on different zero points


def datum_gap(G):
    """(NWS stage, USGS stage, time) when the two agencies read the same gauge on different zero points: the NWS-observed stage and the USGS reading closest to it (within 10 minutes) differ by more than 0.3 ft.
    None when they agree or cannot be compared (stage_pair tells the two apart)."""
    p = stage_pair(G)
    return p if p and abs(p[0] - p[1]) > DATUM_TOL_FT else None


def upstream_dams(G):
    """About how many dams the EPA counts in the watershed upstream of the gauge (density per sq km x drainage area); 0 when unknown."""
    sc = ((G["rec"].get("streamcat") or {}).get("vals") or {}).get("damdensws")
    area = G["row"].get("drainage_sqmi") or ((G["rec"].get("meta") or {}).get("loc") or {}).get("drainage_area")  # the inventory lacks the area for some gauges; USGS station metadata has it
    try:
        return round(float(sc) * float(area or 0) * 2.58999)
    except (TypeError, ValueError):
        return 0


GLOSS = '<p class="src gloss">cfs = cubic feet of water passing the gauge each second. Gage height is the gauge&rsquo;s own scale, not water depth. <a href="/glossary/">Glossary</a></p>'  # newcomer clarity: the two units on the tiles, said once under them


def tile_dir_word(chip):
    """The flow tile's sub-line: the direction word alone ('Steady'); the % sits on the change card and the answer strip. Other chips (tidal range, 'Trend unknown (gauge not reporting)') stay whole."""
    m = re.match(r"^((?:Steady|Rising(?: fast)?|Falling(?: fast)?|Unsteady|Unclear)(?:, leveling off)?): ", chip)
    return m.group(1) if m else chip


def status_line(G, norm, dirw, cls=""):
    """One plain sentence above the numbers (owner 2026-11-09 "readable at a glance"; audit 2026-11-10 #7), built only from the comparison and direction labels the tiles show.
    No number in it, so the Worker's newer reading never contradicts it; dv, so it is read as of the build. Nothing to say (no comparison, no clear direction, gauge silent, coast): no sentence."""
    if G.get("offline") or G.get("coast"):
        return ""
    d = dirw.lower() if re.match(r"(?:(?:Rising|Falling)(?: fast)?(?:, leveling off)?|Steady)$", dirw or "") else ""
    n = norm[:1].lower() + norm[1:] if norm else ""
    if not (n or d):
        return ""
    return '<p class="status dv%s">The %s here is %s.</p>' % ((" " + cls) if cls and n else "", "lake" if G.get("lake") else "river", esc(" and ".join(x for x in (n, d) if x)))


def strip_dir_word(chip):
    """The trend chip without its leading direction word: the answer strip says the change, the flow tile and the change card say the word."""
    return re.sub(r"^(?:Steady|Rising(?: fast)?|Falling(?: fast)?|Unsteady|Unclear)(?:, leveling off)?: ", "", chip)


def _nt_txt(G):
    """The answer strip's coast part: the next NOAA predicted high or low, its time (the tide tile says the same)."""
    nx = [x for x in ((G["rec"].get("coops") or {}).get("hilo") or []) if parse_t(x[0]) > G["now"]]
    return ("%s %.1f ft at %s" % ("high" if nx[0][2] == "H" else "low", nx[0][1], tzl(parse_t(nx[0][0]), G["zone"], date=False))) if nx else "Unknown"


def level_of(G):
    """The nearby NOAA station a prediction-only tide page reads its water level from ({id, name, km}), or None (the station reads its own)."""
    return ((G.get("rec") or {}).get("coops") or {}).get("level") if G.get("coast") else None


def level_at(G):
    """Edge case 3 (handoff 2026-11-08a): a reading from another place says which place, on the tile itself. check.py claims_vs_cache fails a page without it."""
    lv = level_of(G)
    return ('<small class="lvl">At NOAA station %s, %s, %.1f km away, %s; this station has tide predictions only</small>' % (esc(lv["id"]), esc(lv["name"]), lv["km"], esc(G["obs"]))) if lv else ""  # review major 4: the time in the tile


def coast_anomaly(G):
    """(word, caption) comparing the latest NOAA water level with NOAA's predicted tide for the same 6-minute time; our calculation, said so.
    Within 0.25 ft reads 'Close to predicted'. None when no prediction matches the reading's time."""
    pr = dict((parse_t(t), v) for t, v in ((G["rec"].get("coops") or {}).get("pred") or []))
    if not G["sg"] or G["sg"][-1][0] not in pr:
        return None
    t, v = G["sg"][-1][0], G["sg"][-1][1]
    d = v - pr[t]
    word = "Close to predicted" if abs(d) < 0.25 else "Above predicted" if d > 0 else "Below predicted"
    lv = level_of(G)  # the comparison is made where the reading is, never at this page's place
    return word, ("At %s: o" % lv["name"] if lv else "O") + "bserved %.2f ft against NOAA's predicted tide of %.2f ft at %s: %+.2f ft (our calculation)." % (v, pr[t], tzl(t, G["zone"], date=False), d)


def beyond(srow, v, unit="cfs"):
    """('above 90th', caption) or ('below 25th', caption) when the reading is past the highest or lowest percentile USGS publishes for this date; else None.
    Bogachiel 2026-11-03: in flood, 95th not published, the page wrongly said no statistics existed. Lake Powell 2026-11-06: only the 25th to 75th published."""
    if not srow or v is None:
        return None
    pub = [(PCT_SLOT[i], srow[i]) for i in range(1, 10) if srow[i] is not None]
    if not pub:
        return None
    show = lambda x: fmtc(x) if unit == "cfs" else "%.2f" % x
    (lp, lo), (hp, hi) = pub[0], pub[-1]
    if v > hi:
        return "above %s" % ordinal(hp), "Above the %s percentile (%s %s), the highest USGS publishes for this date, from %d years." % (ordinal(hp), show(hi), unit, srow[0])
    if v < lo:
        return "below %s" % ordinal(lp), "Below the %s percentile (%s %s), the lowest USGS publishes for this date, from %d years." % (ordinal(lp), show(lo), unit, srow[0])
    for (p0, v0), (p1, v1) in zip(pub, pub[1:]):  # fix list 2026-11-16 (Ocoee at Copperhill, 8 years: 20th to 80th only): a reading inside a short record said "no published statistics"
        if v0 <= v <= v1:
            return "%s to %s" % (ordinal(p0), ordinal(p1)), "Between the %s (%s %s) and %s (%s %s) percentiles USGS publishes for this date, from %d years." % (ordinal(p0), show(v0), unit, ordinal(p1), show(v1), unit, srow[0])
    return None


PCT_SLOT = {1: 5, 2: 10, 3: 20, 4: 25, 5: 50, 6: 75, 7: 80, 8: 90, 9: 95}  # srow index -> percentile (years first, as in tools/fetch_stats.py)


def hero(G, pages=None):
    from lib import ui
    c = b3.conditions(G, pages)
    p, srow = G["p"], G["srow"]
    out_ = beyond(srow, G["basis"], "ft" if G.get("lake") else "cfs") if p is None else None  # lake review #7: an elevation percentile is in feet
    pv = ("below 5th" if p == -1 else "above 95th" if p == 101 else ordinal(p)) if p is not None else out_[0] if out_ else "–"
    if p is not None and srow:
        pct_med = "" if G.get("lake") else "%.0f%% of the median" % (G["basis"] / srow[5] * 100) if srow[5] else ""  # a share of an elevation above sea level means nothing
        what = ("the trailing 24 h mean (%s cfs)" % fmtc(G["basis"])) if G["basis_mean"] else ("the %s reading" % tzl(G["lt"], G["zone"], date=False))
        cap = "Estimated from %s against %d years of USGS daily statistics for %s." % (what, srow[0], md(G["ldate"]))
        if G.get("lake"):
            cap += "" if G["row"].get("natural") else " An operator raises and lowers a reservoir on purpose; this compares with past years, not with the operator's target."  # Great Salt Lake has no operator
    else:
        pct_med, cap = "", "" if G["feed"] or G.get("coast") else out_[1] if out_ else ("No daily percentile in the %s feed this page reads." % G["agy"]["short"]) if G.get("agy") else "No percentile: USGS is not publishing flow here now, and its daily statistics for this gauge are for flow." if G.get("stage_only") and G["rec"].get("stats") and (G["rec"].get("stats_code") or "00060") == "00060" and not G.get("lake") else "No percentile: no published statistics for this date."  # fix list 2026-11-28 (Barren River at Finney, Salcha, Muskegon, Chicago River): flow withheld, gage height only; the flow statistics exist, so "no published statistics" was false
    sg = G["sg"]
    stage_txt = ("%.2f" % sg[-1][1]) if sg else "–"
    stage_unit = UNITS.get(sg[-1][2].get("unit_of_measure"), sg[-1][2].get("unit_of_measure") or "ft") if sg else "ft"
    if G["feed"].get("unit") == "cm" and sg:
        stage_txt, stage_unit = "%.0f" % (sg[-1][1] * 30.48), "cm"  # the agency's unit first, feet in the line under it
    if G["feed"].get("unit") == "m" and sg:
        stage_txt, stage_unit = "%.2f" % (sg[-1][1] / 3.28084), "m"
    chg = G["chg"]
    ndam = upstream_dams(G)
    if p is not None and ndam >= 1:
        cap += " About %s upstream (our estimate: EPA StreamCat&rsquo;s density of National Inventory of Dams entries in this watershed, times the drainage area) may have changed flows during this record." % ("1 dam" if ndam == 1 else "%s dams" % format(ndam, ","))  # audit 2026-11-10 #11: the count is our arithmetic, said so with its source
    if p is not None and G["osc"]:
        cap += " " + osc_word(G, "cap") + ": the comparison uses the daily mean."
    if p is not None and TAILWATER.search(G["row"].get("raw_name") or ""):
        cap += " This gauge is below a dam, so flow follows releases, and the record may include years before the dam."
    d24 = G["lt"] - datetime.timedelta(hours=24)
    cmp_ = None  # tiles are assembled flow, stage, direction, comparison, then the rest
    strip, late_ = "", ""
    daily_ = bool(G.get("agy") and G["agy"]["every"].startswith("daily"))  # a daily agency value is old by nature: only "not reporting" removes its colour
    wcls = "" if G["offline"] or (not daily_ and (G["now"] - G["lt"]).total_seconds() > STALE_H["chip_ageing"] * 3600) else ww_cls(p)  # a reading the age chip calls stale is not coloured as now
    bcls = wcls and "b-" + wcls
    if G["feed"]:
        tiles = ""  # this agency publishes level only: no flow tile to explain
    elif G.get("coast"):  # a coast page leads with the next NOAA tide prediction (predictions, never readings)
        nx = [x for x in ((G["rec"].get("coops") or {}).get("hilo") or []) if parse_t(x[0]) > G["now"]]
        tl_ = ";".join("%s|%.3f|%s" % (esc(x[0]), x[1], x[2]) for x in nx[:12])  # audit 2026-11-10 #15: TIDE_JS (lib/page.py) moves the tile to the next of these once the shown one has passed
        tiles = ui.tile("flow", "flow", "Next tide (NOAA prediction)", ('<span data-tide="%s|%.3f" data-tides="%s">%s</span> <small data-tideh>%.1f ft</small>' % (esc(nx[0][0]), nx[0][1], tl_, "High" if nx[0][2] == "H" else "Low", round(nx[0][1], 1) + 0.0)) if nx else "Unknown",  # data-tide: tools/truth_live.py checks it against NOAA's own high/low list
                        ('<small><span data-tidet>%s</span>, above MLLW. A prediction, not a reading.</small>' % esc(tzl(parse_t(nx[0][0]), G["zone"]))) if nx else "<small>No NOAA tide prediction after this page was built is in the cache.</small>")
    elif G.get("lake"):  # a lake has no river flow: the tile shows the storage USGS publishes, or says it does not
        st_ = series(G["rec"], "00054")
        tw_, lc_ = G["rec"].get("twdb") or {}, b3.lc_day(G)  # hater review 2026-11-07: "Not published" beside the page's own TWDB or Reclamation storage table
        alt_ = (lc_[2], "Water stored, Reclamation daily table, %s" % fdate(lc_[0])) if lc_ else (tw_["storage_af"], "Total storage, all pools, TWDB daily estimate, %s (conservation storage is in the table below)" % fdate(tw_["date"])) if not st_ and tw_.get("storage_af") is not None and b3.b_reservoir(G) else None
        uf_ = None if st_ or alt_ else b3.usace_full(G)
        uf_ = uf_ if isinstance(uf_, dict) else None  # unavailable says Unknown in its block; the tile shows only a valid target
        if not (st_ or alt_):  # no storage number: the page still says so (never blank), after the elevation; truth_tests lake contract. Gate 2026-11-11: the full-pool branch dropped it and Hartwell, Lanier, Barren were carried
            late_ = (ui.tile("flow", "flow", "Storage", "Not applicable", "<small>A Great Lake has no reservoir storage.</small>") if G["lake"] == "IGLD" else
                     ui.tile("flow", "flow", "Storage", "Unknown" if G.get("agy") or (G["rec"].get("usgs") or {}).get("truncated") else "Not published",
                             "<small>%s</small>" % ("The operator's storage could not be read this build." if G.get("agy") else "The USGS answer was cut short this run." if (G["rec"].get("usgs") or {}).get("truncated") else "USGS publishes no storage for this lake.")))  # phone review 2026-11-07 (Mead): "Not published" was false for an operator's lake
        if st_ or alt_:
            tiles = (ui.tile("flow", "flow", "Storage", '%s <small><abbr title="acre-feet">acre-ft</abbr></small>' % "{:,.0f}".format(alt_[0]), "<small>%s</small>" % esc(alt_[1])) if alt_ and not st_ else
                     ui.tile("flow", "flow", "Storage", '%s <small><abbr title="acre-feet">acre-ft</abbr></small>' % "{:,.0f}".format(st_[-1][1]), "<small>Water stored in the reservoir, USGS, %s</small>" % esc(tzl(st_[-1][0], G["zone"]))))
        elif uf_:  # audit 2026-11-10 #8: what lake searchers check, from the USACE row the reservoir block already shows
            tiles = ui.tile("flow", "flow", "Compared with the Corps seasonal target", ("Near" if b3.gap_01(uf_["gap"]) <= 0.2 else '%.1f <small>ft %s</small>' % (b3.gap_01(uf_["gap"]), "below" if uf_["gap"] < 0 else "above")),
                            "<small>%s. US Army Corps of Engineers, ft %s; the difference from the USGS reading is our calculation.</small>" % (esc(b3.target_words(uf_)), esc(uf_["datum"])))
        else:  # audit 2026-11-10 #8: a tile with no number never leads; it follows the elevation (late_ above)
            tiles = ""
        late_, tiles = tiles + late_, ""  # owner 2026-11-18 "one set template": the lake level leads like every page's water level; storage or full pool follows it
    elif G.get("stage_only"):  # ice: never an old flow; the Worker keeps out too, it swaps only a reading that has a value
        tiles = ui.tile("flow", "flow", "Latest flow", "Not published", "<small>USGS is publishing gage height but no flow for this gauge now.</small>@@DIR@@", bcls)
    else:
        tiles = ui.tile("flow", "flow", "Latest flow", '<span data-live="flow">%s</span> <small><abbr title="cubic feet per second">cfs</abbr></small>' % fmtc(G["lv"]), ui.spark([x[1] for x in G["fl"] if x[0] >= d24], live="flow") + "@@DIR@@", bcls)
    if sg:
        tiles += ui.tile("stage", "stage", "Gage height", '<span data-live="stage">%s</span> <small>%s</small>' % (stage_txt, esc(stage_unit)),
                         ui.spark([x[1] for x in sg if x[0] >= d24], live="stage") + '<small class="dv">%s</small>' % ((('<b class="qual">%s</b>' % qual_text(sg[-1][2])) if qual_text(sg[-1][2]) else "") or ((next_impact(G) + "</small><small>Height above the gauge's zero point, not water depth") if next_impact(G) else "") or ("Below the gauge\'s zero point, a fixed reference level, not the riverbed" if sg[-1][1] < 0 else "Height above the gauge's zero point, not water depth"))
                         + (('<small>Reading of <span data-live="stageobs" data-t="%s">%s</span></small>' % (iso(sg[-1][0]), esc(tzl(sg[-1][0], G["zone"])))) if sg[-1][0] != G["lt"] else "") + level_at(G))
    else:  # Memphis 2026-10-26: USGS publishes flow only; the NWS forecast point at the same place observes the stage
        o, n_ = nws_stage(G), G["rec"].get("nwps") or {}
        if o:
            tiles += ui.tile("stage", "stage", "Gage height", '%.2f <small>%s</small>' % (o[1], esc(n_.get("stage_units") or "ft")),
                             '<small>NWS observed at %s, %s; USGS reports no gage height here%s</small>' % (esc(n_.get("name") or "its forecast point"), esc(tzl(o[0], G["zone"])), "; below zero means under the gauge's fixed reference level, not a dry river" if o[1] < 0 else "") + (('<small class="dv">%s</small>' % next_impact(G)) if next_impact(G) else ""))
        elif G.get("tables"):  # tide tables (owner decision 3): the nearest live NOAA level is named and linked, never shown as this place's reading
            nr = G["rec"]["coops"]["near"]
            tiles += ui.tile("stage", "stage", "Gage height", "Not measured", '<small>No sensor at this station. Nearest live NOAA water level: <a href="https://tidesandcurrents.noaa.gov/stationhome.html?id=%s" rel="noopener">%s</a>, %.0f km (%.0f mi) away.</small>' % (esc(nr["id"]), esc(nr["name"]), nr["km"], nr["km"] / 1.609344))
        else:
            tiles += ui.tile("stage", "stage", "Gage height", "Not measured", "<small>%s</small>" % (
                ("USGS reports none here; NWS %s has no reading in the last 24 h" % esc(nws_pt(n_))) if n_.get("lid") else "USGS reports no gage height here and no NWS forecast point is linked"))
    tiles += late_
    an_ =coast_anomaly(G) if G.get("coast") and p is None else None
    if p is None:
        word, plain = G["feed"].get("label") or (band_word(int(re.sub(r"\D", "", out_[0])) + (0.5 if out_[0].startswith("above") else -0.5)) if out_ else "–"), G["feed"].get("label_note") or ""  # lake review 2026-11-06: past the published range read "–" beside a caption that compares
        if an_:
            word, plain = an_
    else:
        word = band_word(p)  # single source of truth for the class label (was a duplicate of common.band_word that could drift)
        yrs = srow[0] if srow else 0
        on = md(G["ldate"])
        plain = ("Lower than at least 95%% of past years on %s (%d years of USGS records)." % (on, yrs) if p == -1 else
                 "Higher than at least 95%% of past years on %s (%d years of USGS records)." % (on, yrs) if p == 101 else
                 "Lower than %d%% of past years on %s (%d years of USGS records)." % (100 - round(p), on, yrs) if p < 50 else
                 "Higher than %d%% of past years on %s (%d years of USGS records)." % (round(p), on, yrs))
        _de = (((G["rec"].get("meta") or {}).get("ts") or {}).get("flow_daily") or [None, None])[1]
        if _de and _de[:4].isdigit() and int(_de[:4]) < G["ldate"].year - 1:
            plain = plain.rstrip(".") + " (USGS daily record ended %s)." % fdate(_de)  # hater r4/r5: Freeport's record ends 2015
        if G["basis_mean"]:
            plain = "24 h average %s cfs: %s" % (fmtc(G["basis"]), plain[0].lower() + plain[1:]) + latest_band_note(srow, G["lv"], word, tzl(G["lt"], G["zone"], date=False))  # hater r4: the latest reading sat in the band while the verdict said below
    norm_word, norm_plain = word, plain  # the trend tile below reuses the name `word`
    pre, dir_chip, word_note = tiles, "", ""
    if G["osc"]:
        pass  # the 24 h range already sits on the flow tile and in the answer sentence of a tidal reach (no third copy)
    elif flow_jitter(G) and c.get("sg6") is not None:
        lo_, hi_, rg_ = flow_jitter(G)
        d6 = c["sg6"]
        word, ico = ("Rising", "up") if d6 > 0.1 else ("Falling", "down") if d6 < -0.1 else ("Steady", "steady")
        dir_chip = "%s: gage height %+.2f ft in 6 h" % (word, d6)
        tiles += ui.tile("trend dv " + word.lower(), ico, "Gage height, last 6 h", '%s%.2f <small>ft</small> <small class="word">%s</small>' % ("+" if d6 > 0 else "", d6, word),
                         '<small id="ccap">Flow readings here swing between %s and %s cfs within 24 h and do not move with the gage height (correlation %.2f), so the flow is not a reliable direction and the gage height is used.</small>' % (fmtc(lo_), fmtc(hi_), rg_))
    else:
        if G.get("coast"):
            pass  # coast review 2026-11-06: a 24 h change compares two tide phases and says nothing; the tide tiles carry what is coming
        elif G.get("stage_chg") is not None:
            sc = G["stage_chg"]
            sc_txt = {"cm": "%+.0f <small>cm</small>" % (sc * 30.48), "m": "%+.2f <small>m</small>" % (sc / 3.28084)}.get(G["feed"].get("unit"), "%+.2f <small>ft</small>" % sc)
            tiles += ui.tile("trend", "steady", "24 h change", sc_txt, '<small id="ccap">Height against the reading 24 hours earlier</small>')
            if G.get("lake"):  # parity review 2026-11-06: Powell +1.30 ft read "Direction unclear"; 0.15 ft is past one 0.1 ft reading step (Great Salt Lake)
                dir_chip = "%s: %+.2f ft in 24 h" % ("Rising" if sc >= 0.15 else "Falling" if sc <= -0.15 else "Steady", sc)
        elif chg is None:
            tiles += ui.tile("trend", "steady", "24 h change", "–", '<small id="ccap">No reading 24 h earlier</small>')
        else:
            c6 = c["chg"].get(6)
            use, span = (c6, "6 h") if c6 is not None else (chg, "24 h")
            c1 = c["chg"].get(1)
            word, ico = DIR_WORD[flow_dir(round(use, 1), G["lv"] * use / (100 + use) if G["lv"] and use > -100 else None)]  # the printed % decides (Suwannee: -1.96 printed -2.0% was "Steady")  # cfs change = now - earlier, earlier = now / (1 + pct/100) (Fort Collins: -30.1% was 6 cfs, not 4)  # one rule, the same as the rate table and the glossary (w18: seven special cases deleted)
            turned = c6 is not None and abs(chg) >= 5 and abs(c6) >= 2 and (chg > 0) != (c6 > 0)
            other = [(n_, v) for n_, v in (("1 h", c1), ("6 h", c6), ("24 h", chg), ("7 days", c["chg"].get(168))) if v is not None and n_ != span]
            parts = " &middot; ".join("%s: %s%.1f%%" % (n, "+" if v >= 0 else "", v) for n, v in other)
            uz = round(use)
            dir_chip = ("Steady: no change in %s" % span) if word == "Steady" and abs(use) < 0.05 else "%s: %s%.1f%% flow in %s" % (("%s, leveling off" % ("Falling" if use < 0 else "Rising")) if word == "Leveling off" else word, "+" if use > 0 else "-" if use < 0 else "", abs(use), span)
            if word in ("Rising", "Falling") and fast_change(span, use, G["lv"]):
                dir_chip = dir_chip.replace(word + ":", word + " fast:", 1)
            if word == "Unsteady" and c1 is not None:
                dir_chip += ", %+.1f%% in the last hour" % c1
            word_note = word_note or {"Leveling off": "<small>It moved over %s but has changed by less than 0.5%% in the last hour.</small>" % span, "Unsteady": "<small>The last hour points the other way from the last %s.</small>" % span}.get(word, "")
            if G["offline"]:  # a silent gauge has no trend: no word, no percent (audit run 2, row 2)
                tiles += ui.tile("trend dv", "steady", "Change, last %s" % span, "Trend unknown", '<small>Gauge not reporting.</small><small id="ccap" hidden></small>')
            else:
              tiles += ui.tile("trend dv " + word.lower().split()[0], ico, "Change, last %s" % span, '%s%.1f%%' % ("+" if use > 0 else "-" if use < 0 else "", abs(use)),  # the direction word lives on the flow tile (audit run 2, row 6)
                             '<small>%s%s</small>' % (parts, (" &middot; gage %+.2f ft/h" % gr) if (gr := gage_rate(G)) is not None else "") + (word_note if word == "Unclear" else "")
                             + '<small id="ccap" hidden>Flow 24 h earlier: %s cfs.</small>' % fmtc(G["flow_then24"] if G.get("flow_then24") else G["lv"] / (1 + chg / 100)))
    if G["offline"] and not G["osc"]:
        dir_chip = "Trend unknown (gauge not reporting)"
    ca_t = cdec_avg(G) if G.get("agy") and p is None else None
    if ca_t and ca_t["avg"]:  # phone review 2026-11-07 (Shasta): the tile said "–" while the strip and the reservoir card gave CDEC's monthly-average comparison
        norm_word, norm_plain = ca_t["pct_avg"], "of the %s %s-%s average storage (CDEC; our calculation)" % (ca_t["mon"], ca_t["c"]["avg_from"], ca_t["c"]["avg_to"])
    if G.get("tables"):  # tide tables: no reading, so nothing to compare with the predicted tide (the tile stays and says so: never a blank)
        norm_word, norm_plain = "Not compared", "No water level is measured here to compare with NOAA's predicted tide."
    norm_html = ui.tile("norm", "map", "Compared with NOAA's predicted tide" if G.get("coast") else "Is this normal for %s?" % md(G["ldate"]), norm_word,
                     ('<small class="nt">%s</small>' % esc(norm_plain) if norm_plain else "") + ui.rangebar(p) + (('<small>A year earlier, on %s: %s cfs (USGS daily mean).</small>' % (ly[1], fmtc(ly[0]))) if (ly := last_year_flow(G)) is not None else "") + '<small id="pcap">%s</small>' % esc(cap), ("wide dv " + bcls).strip())
    nwl = nws_pt(G["rec"].get("nwps")) if (G["rec"].get("nwps") or {}).get("lid") else None  # the point by name; the code stays in Source text (audit run 1, row 9)
    trend_html = tiles[len(pre):]
    if G["osc"]:  # a tidal reach has no 6 h direction: the day's range is the honest trend line, on the tile and in the answer alike
        v24_ = [x[1] for x in G["fl"] if x[0] > G["lt"] - datetime.timedelta(hours=24)]
        if v24_:
            dir_chip = "%s: %s to %s cfs over 24 h%s" % (osc_word(G, "chip"), fmtc(min(v24_)), fmtc(max(v24_)), " (below zero: the tide pushes water upstream)" if min(v24_) < 0 else "")
    tiles = pre.replace("@@DIR@@", ('<small class="neg">%s</small>' % NEG_FLOW_NOTE if G["lv"] is not None and G["lv"] < 0 and not G["osc"] else "") + '<small class="dv">%s</small>' % (('<b class="qual">%s</b>' % qual_text(G["fl"][-1][2])) if G["fl"] and qual_text(G["fl"][-1][2]) else esc(tile_dir_word(dir_chip) if dir_chip else "Last 24 hours"))) + norm_html  # the trend lives in the answer pills and the change tile; the flow tile spells out its unit (a hover title does not work on a phone)  # flow, stage, comparison: the answer on the first phone screen
    strip = trend_html + strip  # change, then forecast, alerts, air, rain, sunset ride in one swipe row
    if c["fc"]:
        fcw = c["fc"]
        unit = fcw["unit"]
        above = fcw["cur"] is not None and fc_cmp(fcw["v"], fcw["cur"], unit) == "below"  # the reading is above the whole forecast
        val = ('%.1f <small>ft</small>' % fcw["v"]) if unit == "ft" else ('%s <small>cfs</small>' % fmtc(fcw["v"]))
        _pn = nws_point_note(G)
        sub = '<small>%s%s &middot; NWS %s</small>' % ("first reached " if fcw["repeat"] else "", esc(fcw["t"]), (('forecast point named “%s”, not this gauge’s place' % esc((G["rec"].get("nwps") or {}).get("name") or "")) if _pn else esc(nws_pt(G["rec"].get("nwps")))))  # the point by name; the code stays in Source text
        _end = ("%.1f ft" % fcw["end_v"]) if unit == "ft" else ("%s cfs" % fmtc(fcw["end_v"]))
        _old = fcw.get("age_h") is not None and fcw["age_h"] > stale_after("river_forecast")  # the same 24 h as the River forecast block's amber tag
        _parts = ["issued %s%s" % (esc(fcw["issued"]), (", %s ago" % fcw["ago"]) if _old and fcw.get("ago") else "")] if fcw.get("issued") else []
        _fs = flood_status(G)
        if _fs:
            _parts.append(_fs)
        if G["osc"]:
            _parts.append("%s: the level here rises and falls within the day around this forecast" % osc_word(G, "fc"))
        elif unit == "ft" and fcw["cur"] is not None and not fcw["datum"] and not above:
            _d = float("%.1f" % fcw["v"]) - float("%.2f" % fcw["cur"])
            _parts.append(("%.1f ft above now" % _d) if _d >= FC_TOL_FT and fc_cmp(fcw["v"], fcw["cur"], unit) == "above" else "about level with the latest reading")  # phone review 2026-11-07 (Rough River): the label (fc_cmp on raw values) said no rise while this line, on rounded values, said 0.1 ft above; one comparison for both
        if above and not G["osc"]:
            _parts.append("%s below the latest reading" % (("%.1f ft" % (fcw["cur"] - fcw["v"])) if unit == "ft" else ("%s cfs" % fmtd(fcw["cur"] - fcw["v"]))))
        if fcw.get("swing"):
            _parts.append("swings daily between %s and %s until %s" % (("%.1f ft" % fcw["swing"][0]) if unit == "ft" else ("%s cfs" % fmtc(fcw["swing"][0])), ("%.1f ft" % fcw["v"]) if unit == "ft" else ("%s cfs" % fmtc(fcw["v"])), esc(fcw["swing"][1])))
        if fcw["falls"]:
            _parts.append(("then down to %s by %s" if not above and not G["osc"] else "down to %s by %s") % (_end, esc(fcw["end_t"])))
        if fcw["datum"]:
            _parts.append("NWS and USGS read this gauge on different zero points: on the USGS scale this forecast is about %.1f ft, %s the latest USGS reading" % (fcw["v"] + fcw["datum"][1] - fcw["datum"][0], ("%.1f ft above" % (fcw["v"] + fcw["datum"][1] - fcw["datum"][0] - G["sg"][-1][1])) if fcw["v"] + fcw["datum"][1] - fcw["datum"][0] > G["sg"][-1][1] else ("%.1f ft below" % (G["sg"][-1][1] - fcw["v"] - fcw["datum"][1] + fcw["datum"][0]))))
        if fcw.get("offset"):
            _parts.append("forecast out of step with the gauge reading (details under River forecast)")
        if _parts:
            sub += '<small class="dv"%s>%s%s</small>' % ((' data-h="%.1f"' % fcw["age_h"]) if fcw.get("age_h") is not None else "", ('<span class="ab stale">Older than %d h</span> ' % stale_after("river_forecast")) if _old else "", " &middot; ".join(_parts))
        strip += ui.tile("fcst" + (" stale" if _old else ""), "crest", FC_LABEL[fcw["word"]] if unit == "ft" and fcw.get("word") else ("NWS forecast" if above and not G["osc"] else ("NWS forecast (falling)" if fcw["cur"] is not None and fc_cmp(fcw["v"], fcw["cur"], unit) == "below" else ("Forecast high (NWS stage)" if fcw["datum"] else "Forecast high"))) if unit == "ft" else ("NWS forecast flow" if above and not G["osc"] else "Forecast high flow"), val, sub)
    elif nwl and G["has_forecast"]:
        strip += ui.tile("fcst none", "crest", "River forecast", "Out of date", '<small>The latest NWS forecast for point %s is old or not in feet, so it is not shown. The weather forecast below is not a river forecast.</small>' % esc(nwl))
    elif nwl:
        strip += ui.tile("fcst none", "crest", "River forecast", "Not issued", '<small>NWS %s has no current river forecast. The weather forecast below is not a river forecast.</small>' % esc(nwl))
    elif G.get("coast"):  # coast review 2026-11-06: a dead river tile; today's NOAA tide predictions answer "what is coming"
        loc = lambda x: parse_t(x[0]).astimezone(G["zone"])
        today = [x for x in ((G["rec"].get("coops") or {}).get("hilo") or []) if loc(x).date() == G["now"].astimezone(G["zone"]).date()]
        strip += ui.tile("fcst", "crest", "Today's tides (NOAA prediction)", "<br>".join('<span class="nb">%s %s %.1f&nbsp;ft</span>' % (loc(x).strftime("%-I:%M %p").lower() if os.name != "nt" else loc(x).strftime("%I:%M %p").lstrip("0").lower(), "high" if x[2] == "H" else "low", round(x[1], 1) + 0.0) for x in today) or "Unknown",
                         "<small>Times %s; heights above MLLW. Predictions, not readings.</small>" % esc(loc(today[0]).strftime("%Z")) if today else "<small>No NOAA prediction for today in the cache.</small>")
    else:
        strip += ui.tile("fcst none", "crest", "River forecast", "Not linked", '<small>The National Weather Service has no river forecast point for this gauge. The weather forecast below is not a river forecast.</small>')
    if c["alerts"] is not None and not c["alerts"]["n"] and c["alerts"].get("age_h") is not None and c["alerts"]["age_h"] > stale_after("alerts"):  # a fresh answer is said by the answer line and the alerts block; only an old or missing answer gets a tile
        al = c["alerts"]
        strip += ui.tile("alrt unknown stale", "bell", "NWS alerts", "Unknown", '<small>Last NWS alert check %s ago (%s); check weather.gov.</small>' % (al["ago"], esc(al["asof"])))
    elif c["alerts"] is None:
        strip += ui.tile("alrt unknown", "bell", "NWS alerts", "Unknown", '<small>We have no answer from the National Weather Service alert service for this location. Check weather.gov.</small>')
    if c["wt"]:
        wf = round(c["wt"]["f"])  # the tile prints %.0f: the warning judges that same number
        cold = ('<small class="cold">Below 50&deg;F: cold-water shock and loss of swimming ability within minutes of immersion (<a href="https://www.weather.gov/safety/coldwater" rel="noopener">NWS cold water safety</a>)</small>' if wf < 50 else
                '<small class="cold">Below 60&deg;F: cold-water shock risk on immersion (<a href="https://www.weather.gov/safety/coldwater" rel="noopener">NWS cold water safety</a>)</small>' if wf < 60 else "")
        strip += ui.tile("wtemp", "thermo", "Water temperature", '%.0f<small>&deg;F</small>' % wf, cold + '<small>USGS sensor, %s</small>' % esc(c["wt"]["t"]))
    nw = G["rec"].get("near_wtemp")
    if not c["wt"] and nw and nw.get("t") and isinstance(nw.get("f"), (int, float)) and isinstance(nw.get("mi"), (int, float)) and (G["now"] - parse_t(nw["t"])).total_seconds() < NEAR_WTEMP_H * 3600:  # a null value skips the tile, never the page
        _nm = re.sub(r", (\w\w)$", lambda m: ", " + m.group(1).upper(), nw["name"].title())
        _nm = re.sub(r" (At|Below|Above|Near|Of|On|In)\b", lambda m: " " + m.group(1).lower(), _nm)
        _same = nw["name"].split()[0].lower() == G["river"].split()[0].lower()
        if not (G.get("lake") and not _same):  # phone review 2026-11-07 (Allatoona): river water below the dam is not the lake's water
            _lab = "Water temperature nearby" if _same else "Water temperature, %s (not this river), %.0f mi" % (esc(re.split(r"\s(?:at|near|nr|below|above|bl|ab)\s", _nm, 1, re.I)[0]), nw["mi"])  # a creek's temperature must not read as this river's
            strip += ui.tile("wtemp near", "thermo", _lab, '%.0f<small>&deg;F</small>' % nw["f"], '<small>Measured at %s, %.0f mi away%s, %s. This gauge has no temperature sensor.</small>' % (esc(_nm), nw["mi"], "" if _same else " (a different river)", esc(tzl(parse_t(nw["t"]), G["zone"]))))
    lk_wt = bool(G.get("lake")) and G["lake"] != "IGLD" and not G.get("coast") and 'class="tile wtemp' not in strip
    if lk_wt:  # audit 2026-11-10 #8: a lake searcher looks for the water temperature; its absence is said on the tile, with the reason (a Great Lake has GLERL's lake-wide block)
        _nwf = bool(nw and nw.get("t") and isinstance(nw.get("mi"), (int, float)) and (G["now"] - parse_t(nw["t"])).total_seconds() < NEAR_WTEMP_H * 3600)
        strip += ui.tile("wtemp", "thermo", "Water temperature", "Unknown", "<small>%s</small>" % (("Last USGS reading %s ago, too old to show as now." % c["old"]["wt"]) if c["old"].get("wt") else
                                                                                               "No current USGS water temperature for this lake%s." % ((": the nearest sensor, %.0f mi away, is not in the lake" % nw["mi"]) if _nwf else "")))
    if c["up"]:
        up = c["up"]
        strip += ui.tile("upst", "up", "Upstream gauge" if up["name"].split()[0].lower() == G["river"].split()[0].lower() else "Tributary upstream", '%s <small>cfs</small>' % fmtc(up["flow"]), '<small><a href="%s">%s</a>%s</small>' % (up["url"], esc(up["name"]), "" + ((" &middot; " + esc(up["time"])) if up.get("time") else "")) + ('<small>A much smaller stream than this river: a tributary, not a stand-in for the water on its way.</small>' if G["lv"] and up["flow"] < 0.2 * G["lv"] else ""))
    ban = ui.banner(c["alerts"]["n"], esc("; ".join(dict.fromkeys(c["alerts"]["names"]))), c["alerts"].get("col"), nws_url(G), c["alerts"].get("flood")) if c["alerts"] and c["alerts"]["n"] else ""
    al_ = c["alerts"]
    if al_ is None:
        a_txt, a_cls = "NWS alerts unknown", "ax"
    elif al_["n"]:
        a_txt, a_cls = "%d active NWS alert%s" % (al_["n"], "" if al_["n"] == 1 else "s"), "ay"
    elif al_.get("age_h") is not None and al_["age_h"] > stale_after("alerts"):
        a_txt, a_cls = "NWS alert check is %s old" % al_["ago"], "ax"
    else:
        a_txt, a_cls = "No active NWS alerts", "an"
    fc_ = c.get("fc") or {}
    if fc_.get("cur") is not None and fc_.get("v") is not None and fc_.get("t"):
        fu_ = "cfs" if (fc_.get("unit") or "ft") == "cfs" else "ft"
        big_rise = (fc_["v"] - fc_["cur"] >= 1.0) if fu_ == "ft" else (fc_["cur"] > 0 and fc_["v"] >= 1.25 * fc_["cur"])
        if big_rise:
            dir_chip = (dir_chip or "Direction unclear") + "; NWS forecast rises to %s by %s" % (("%.1f ft" % fc_["v"]) if fu_ == "ft" else ("%s cfs" % fmtc(fc_["v"])), fc_["t"])
    shown_ = not (G["fl"] and qual_text(G["fl"][-1][2]))  # the flow tile prints dir_chip unless a USGS qualifier takes its place
    strip_chip = strip_dir_word(dir_chip) if shown_ else dir_chip  # "Steady" is said by the flow tile and the change card, not a third time
    lv = G.get("lv")
    lead = ("%s cfs" % fmtc(lv)) if lv is not None else None
    lead_lvl = ("Level %s %s" % (stage_txt, stage_unit)) if lead is None and sg and not G.get("tables") else None  # fresh check 2026-11-19: a lake or world summary line opened without its own level (Lake Conroe, Kaub)
    feed_chg = ({"m": "%+.2f m in 24 h" % (G["stage_chg"] / 3.28084)}.get(G["feed"].get("unit"), "%+.0f cm in 24 h" % (G["stage_chg"] * 30.48))) if G["feed"] and G.get("stage_chg") is not None else ""
    norm_txt = G["feed"]["norm"] if G["feed"] else ("%s for %s" % (norm_word.replace(" for this date", ""), md(G["ldate"]))) if p is not None or out_ else ("%s at %s now" % (norm_word, level_of(G)["name"]) if level_of(G) else "%s now" % norm_word) if an_ else "No past-years comparison for this date"
    if G.get("tables"):
        norm_txt = "No live water level at this station"
    ca_ = cdec_avg(G) if G.get("agy") and p is None and not out_ else None
    if ca_ and ca_["avg"]:  # hater review 2026-11-07 (Shasta): "no past-years comparison" beside CDEC's own 1991-2020 monthly average
        norm_txt = "%s of the %s %s-%s average storage (CDEC; our calculation)" % (ca_["pct_avg"], ca_["mon"], ca_["c"]["avg_from"], ca_["c"]["avg_to"])
    # lead the summary with the actual reading so the line answers "how much / is it normal / which way / any alert" at a glance; each part stays a sourced fact, no verdict
    # dv = derived from the reading: when a newer reading is swapped in (worker/index.js, LIVE_JS) each dv element is stamped with the reading time it was computed from
    # owner 2026-12-07 "biggest search volume answers on the top for all the pages forever" (keyword-tiers-water.csv: river level 255k > flow 124k; coast tide 2.07M > temperature 426k > level 250; lake level 2.4M): a river opens with its height, a coast with its next tide
    first = ('<span class="a1" data-live="lead">%s</span>' % esc(lead)) if lead else ('<span class="a1 dv">%s</span>' % esc(lead_lvl)) if lead_lvl else ""
    third = esc(strip_chip or feed_chg or (("Next tide: %s" % _nt_txt(G)) if G.get("coast") else "Direction unclear"))
    if G.get("coast") and _nt_txt(G) != "Unknown":  # tide, then the level its comparison words describe, then the direction
        first = '<span class="a1 dv">Next tide: %s</span><span class="a1 dv">%s</span>' % (esc(_nt_txt(G)), esc(lead_lvl or "Water level Unknown"))
        third = esc(strip_chip or feed_chg or "")
    elif lead and sg and sg[-1][0] == G["lt"] and not qual_text(sg[-1][2]) and not G.get("lake") and not G.get("coast") and not G.get("tables"):  # only a height read with the flow, unflagged: an older or qualified one keeps its own time and word on the tile
        first = '<span class="a1"><span data-cs>%s</span> %s</span>' % (stage_txt, esc(stage_unit)) + first  # data-cs: the edge and the page script refresh every [data-cs] with the new height
    answer = ('<p class="answer" aria-label="Summary">%s<span class="a2 dv">%s</span>%s%s</p>' % (
        first, esc(norm_txt), ('<span class="a1 dv">%s</span>' % third) if third else "", ('<span class="a3 %s">%s</span>' % (a_cls, esc(a_txt))) if a_txt else ""))
    answer = status_line(G, norm_txt if (p is not None or out_) and not G["feed"] else "", tile_dir_word(dir_chip) if dir_chip else "", wcls) + answer
    if c["rain"]:
        rn_ = c["rain"]
        if rn_["age_h"] is None or rn_["age_h"] > stale_after("rain_totals"):  # an old estimate is not "the last 24 h"
            strip += ui.tile("rain stale", "drop", "Rain, last 24 h", "Unknown", '<small>Last estimate %s ago.</small><small class="old">Old value: %.2f in, NWS estimate for this spot%s</small>' % (esc(rn_["ago"] or "time not stated"), rn_["in"], ((" to " + esc(rn_["to"])) if rn_["to"] else "")))
        else:
            strip += ui.tile("rain", "drop", "Rain, last 24 h", '%.2f <small>in</small>' % rn_["in"], '<small data-h="%.1f">NWS estimate for this spot%s</small>' % (rn_["age_h"], (" to " + esc(rn_["to"])) if rn_["to"] else ""))
    if c["air"]:
        a = c["air"]
        wtxt = "" if (G.get("lake") or G.get("coast")) and a["wind"] is not None else ", ".join(x for x in (("wind calm" if a["wind"] < 1 else ("wind %s %.0f mph" % (esc(a["dir"]), a["wind"])) if a["dir"] else ("wind %.0f mph" % a["wind"])) if a["wind"] is not None else "", ("gusts %.0f mph" % a["gust"]) if a["gust"] is not None else "") if x)
        # a station name that opens with a sensor code ("070W10895RWS1RP1 at Canyon Creek Rd") keeps only the place
        strip += ui.tile("air", "wind", "Air temperature", '<span data-wx="temp0">%.0f</span><small>&deg;F</small>' % a["f"], ('<small data-wx="wind0">%s</small>' % wtxt if wtxt else "") + '<small>Weather station %s%s%s, <span data-wx="t">%s</span></small>' % (esc(a["st"]), (" (" + esc(re.sub(r"^\S*\d\S*\s+(at|near)\s+", "", a["name"])) + ")") if a.get("name") else "", (", %d mi away" % a["mi"]) if a.get("mi") is not None else "", esc(a["t"])) + point_temp_note(G, a["f"]).replace("<small>", '<small data-wx="note">', 1) + ('<span hidden data-wxst="%s" data-t="%s"></span>' % (esc(a["st"]), esc(a["iso"])) if a.get("iso") else ""))  # inside the tile (hater r6: the note floated loose)
    if c["air"] and (G.get("lake") or G.get("coast")) and c["air"]["wind"] is not None:  # ChatGPT review 2026-11-18, kept: on open water wind decides a paddle; the station's own reading, refreshed by WX_JS like the air tile
        a = c["air"]
        wd_ = "Calm" if a["wind"] < 1 else ("%s %.0f mph" % (esc(a["dir"]), a["wind"]) if a["dir"] else "%.0f mph" % a["wind"])
        strip += ui.tile("air", "wind", "Wind", '<span data-wx="wind">%s</span>' % wd_,
                         '<small>Gusts <span data-wx="gust">%s</span></small><small>Weather station %s%s, <span data-wx="t">%s</span></small>' % (("%.0f mph" % a["gust"]) if a["gust"] is not None else "not reported", esc(a["st"]), (", %d mi away" % a["mi"]) if a.get("mi") is not None else "", esc(a["t"])))
    td_ = G["now"].astimezone(G["zone"]).date()  # today at the gauge (a gauge offline for days must not show an old sunset as today's)
    st_ = sun_times(G["lat"], G["lon"], td_)
    nx_ = sun_times(G["lat"], G["lon"], td_ + datetime.timedelta(days=1)) if st_ and G["now"] > st_[1] else None
    if nx_:  # after sunset the next thing a reader plans around is sunrise (hater 2026-10-27: "Sunset today" shown at night)
        rh, _, rz = tzl(nx_[0], G["zone"], date=False).replace("\u00a0", " ").rpartition(" ")
        strip += ui.tile("sun", "sun", "Sunrise tomorrow", '%s <small>%s</small>' % (esc(rh), esc(rz)), '<small>Sunset today was %s &middot; computed from location and date</small>' % esc(tzl(st_[1], G["zone"], date=False)))
    elif st_:
        sh, _, sz = tzl(st_[1], G["zone"], date=False).replace("\u00a0", " ").rpartition(" ")
        strip += ui.tile("sun", "sun", "Sunset today", '%s <small>%s</small>' % (esc(sh), esc(sz)), '<small>Sunrise %s%s &middot; %s, %.0f%% lit &middot; computed from location and date</small>' % (esc(tzl(st_[0], G["zone"], date=False)), (" &middot; last light " + esc(tzl(ct_[1], G["zone"], date=False))) if (ct_ := sun_times(G["lat"], G["lon"], td_, -6.0)) else "", moon_phase(td_)[0].lower(), moon_phase(td_)[1]))
    # "Calm daylight hours" tile deleted 2026-10-27: "calm" was our own threshold, not a source's; it failed 3 of 6 hater pages (gusts ignored, an hour past sunset). The hourly table shows wind, gusts and thunder per hour.
    gone = []
    if lk_wt:
        pass  # the lake's water temperature tile already says Unknown and why
    elif c["old"].get("wt"):  # hidden for age: name it with the age and where the reading still is
        gone.append("water temperature at this gauge: last reading %s ago, shown below under Water quality sensors" % c["old"]["wt"])
    elif not c["wt"] and not series(G["rec"], "00010") and not (nw and nw.get("t") and (G["now"] - parse_t(nw["t"])).total_seconds() < NEAR_WTEMP_H * 3600):
        gone.append("live water temperature (no USGS temperature sensor at this gauge or within 40 mi on this river%s)" % ("; monthly history is shown below" if (G["rec"].get("wtemp") or {}).get("months") else ""))
    if b_quality(G) is None:
        gone.append("clarity (no USGS turbidity or water-quality sensor at this gauge)")
    if not c["rain"]:
        rn0 = G["rec"].get("rain") or {}
        inch0 = rn0.get("inches") or {}
        why = "no NWS River Forecast Center estimate for this location" if not inch0 else ("the NWS estimate has no 24-hour total for this location" if inch0.get("last_24h") is None else "the estimate is not cleared for display")
        gone.append("Rain, last 24 h (%s) and the NWS radar rain estimate for the last 6 h (rain measured at nearby stations is shown below where reported)" % why)
    if not c["air"]:
        gone.append(("air observation (last NWS station report %s ago, older than %d h)" % (c["old"]["air"], HIDE_H["air_obs"])) if c["old"].get("air") else "air observation (no NWS station report in the last %d h)" % HIDE_H["air_obs"])
    if not ((G["rec"].get("airnow") or {}).get("rows")):
        gone.append("air quality (no EPA AirNow monitor reports for this location)")
    if not ((G["rec"].get("nws") or {}).get("hourly")) and not (((G["rec"].get("nws") or {}).get("grid") or {}).get("hours")):  # the hourly table also draws from the grid (hater 2026-10-27, Freeport: "not available" above a full table)
        gone.append("hourly weather (no NWS hourly forecast for this location)")
    if b3.lro_ended(G):
        gone.append("NWS long-range flood outlook: none current (last one produced %s)" % b3.lro_ended(G))
    if G.get("tide_cycle") and not (G["rec"].get("tides") or {}).get("rows"):
        gone.append("tide predictions (no NOAA station within 50 mi)")
    strip_html = daily_swing(G) + future_note(G) + ("" if G["feed"] else GLOSS) + (('<div class="cstrip" role="group" aria-label="Conditions at the gauge" tabindex="0">%s</div>' % strip) if strip else "") + (('<p class="gaps">Not available for this gauge: %s.</p>' % "; ".join(gone)) if gone else "")
    lbn = '<p id="lbn" class="src lf2">Charts, tables and comparisons below are as of the page build, %s.</p>' % esc(tzl(G["now"], G["zone"])) if not (G.get("lake") or G.get("stage_only") or G.get("coast") or G.get("feed")) else ""  # audit #6: the line the live update rewrites is in place from the start, so updating it never pushes the tiles down; it says what is true until then
    return ban + answer + lbn + '<div class="hero hero2" data-t="%s">%s</div>' % (iso(G["lt"]), tiles) + strip_html


def cite_line(G):
    """The paste-ready citation line with its Copy button; it sits in the Official pages block at the bottom (the first screen is for the water)."""
    # Lakebrief comparison 2026-10-21: one line a forum post or local paper can paste, built only from fields already on the page.
    # Water level comes from the same source as the gage tile (Memphis 2026-10-27: tile showed the NWS stage, cite said "not measured").
    cite ='<p class="cite"><small>Cite: %s, %s: water level %s, flow %s (USGS %s, observed %s). %s. Data: USGS, NWS.</small> <button type="button" class="cp" data-cite>Copy</button></p>' % (
        esc(river_at(G["river"], G["place"])), esc(G.get("st_shown") or G["st"]), (('<span data-cs>%.2f</span> ft' % G["sg"][-1][1]) + ((" (gage height at %s)" % esc(tzl(G["sg"][-1][0], G["zone"]))) if G["sg"][-1][0] != G["lt"] else "")) if G["sg"] else (("%.2f ft (NWS %s)" % (nws_stage(G)[1], esc(nws_pt(G["rec"].get("nwps"))))) if nws_stage(G) else "not measured"), ('<span data-cf>%s</span> cfs' % fmtc(G["lv"])) if G["lv"] is not None else "not reporting", G["site"], '<span data-co>%s</span>' % esc(G["obs"]), SITE_URL + G["row"]["dashboard_url"])
    if G.get("tables"):  # tide tables: predictions, never a reading or an observed time
        nx = [x for x in G["rec"]["coops"]["hilo"] if parse_t(x[0]) > G["now"]]
        cite = '<p class="cite"><small>Cite: %s, %s: %s (NOAA CO-OPS %s tide predictions, fetched %s). %s. Data: NOAA CO-OPS.</small> <button type="button" class="cp" data-cite>Copy</button></p>' % (
            esc(river_at(G["river"], G["place"])), esc(G.get("st_shown") or G["st"]), ("next %s tide %.1f ft above MLLW at %s" % ("high" if nx[0][2] == "H" else "low", nx[0][1], esc(tzl(parse_t(nx[0][0]), G["zone"])))) if nx else "no future tide prediction in the cache",
            G["site"], esc(G["obs"]), SITE_URL + G["row"]["dashboard_url"])
    return cite


def last_year_flow(G):
    """(USGS daily mean flow, "Nov 10, 2025") on this calendar date one year ago; None when USGS has no value for that exact date in the cache.
    Audit 2026-11-10 #3: never another day (the old code took the window's last day, Nov 4 for Nov 10) and never a claim that USGS has not published it."""
    m = G["rec"].get("multiyear") or {}
    if m.get("pc", "00060") != "00060":  # a lake's elevation series (PLAN 0i) is never a flow
        return None
    d = G["ldate"]
    ly = d.replace(year=d.year - 1, day=28) if (d.month, d.day) == (2, 29) else d.replace(year=d.year - 1)
    v = (m.get("ly") or {}).get(ly.isoformat())
    if v is None and m.get("series") and m.get("span") and m.get("as_of"):  # a cache from before "ly": the aligned window, only when it holds that exact date
        try:
            idx = m["span"] - 1 - (datetime.date.fromisoformat(m["as_of"]) - d).days
        except ValueError:
            return None
        row = m["series"].get(str(ly.year)) or []
        v = row[idx] if 0 <= idx < len(row) else None
    return (v, "%s, %d" % (md(ly), ly.year)) if v is not None else None


def gage_rate(G):
    """Gage height change over the last hour in ft/h (two readings an hour apart); None when under 0.05 ft/h or no stage."""
    sg = G["sg"]
    if not sg:
        return None
    t1, v1, _ = sg[-1]
    past = [x for x in sg if x[0] <= t1 - datetime.timedelta(minutes=55)]
    if not past:
        return None
    t0, v0, _ = past[-1]
    hrs = (t1 - t0).total_seconds() / 3600
    if hrs <= 0:
        return None
    r = (v1 - v0) / hrs
    return r if abs(r) >= 0.05 else None


def storm_line(G):
    """Lightning is the on-water danger that river levels do not show: the hours in the next 24 that the NWS hourly forecast calls thunderstorms, or an explicit 'none' (silence would read as fine). Text comes from the NWS short forecast, not from us."""
    n = G["rec"].get("nws") or {}
    hr = n.get("hourly") or []
    age = hours_old(n.get("hourly_updated"), G["now"]) if n.get("hourly_updated") else None
    if not hr or age is None or not any(p.get("shortForecast") for p in hr):  # no sky words (Met Office until its code table is read): a "none" would be a guess
        return ""
    if age > stale_after("hourly_forecast"):
        return '<p class="storm warn">Thunderstorm outlook: the NWS hourly forecast for this location is %d h old; check weather.gov for the current thunderstorm risk before going on the water.</p>' % age
    nxt = [p for p in hr if parse_t(p["startTime"]) > G["now"] - datetime.timedelta(hours=1)][:24]
    if len(nxt) < 12:
        return ""
    runs, cur = [], None
    for p in nxt:
        hit = "thunder" in (p.get("shortForecast") or "").lower()
        t = parse_t(p["startTime"])
        if hit and cur is None:
            cur = [t, t]
        elif hit:
            cur[1] = t
        elif cur is not None:
            runs.append(cur)
            cur = None
    if cur is not None:
        runs.append(cur)
    per = [p for p in n.get("periods") or [] if p.get("startTime") and parse_t(p["startTime"]) < G["now"] + datetime.timedelta(hours=24) and parse_t(p.get("endTime") or p["startTime"]) > G["now"] and re.search(r"(?i)t-?storm|thunder", (p.get("shortForecast") or "") + " " + (p.get("detailedForecast") or ""))]
    if not runs and per:  # full review: "not in the forecast wording" above "Tonight: Slight Chance T-storms"
        sf_ = per[0].get("shortForecast") or ""
        if not re.search(r"(?i)t-?storm|thunder", sf_):  # coast review 2026-11-06: "says Rain Likely" under a thunder heading; quote the NWS sentence that names thunder
            sf_ = next((x.strip() for x in re.split(r"(?<=\.)\s+", per[0].get("detailedForecast") or "") if re.search(r"(?i)t-?storm|thunder", x)), "thunderstorms possible").rstrip(".")
        return '<p class="storm warn"><b>Thunderstorms in the forecast:</b> the NWS forecast for %s says %s.</p>' % (esc(per[0]["name"]), esc(sf_.replace("T-storms", "thunderstorms")))
    if not runs:  # the forecast words name no thunderstorm; the hourly grid may still carry a small chance (hater 2026-10-27: "none" above "Thunder % 9 11")
        pk = 0
        for h in [h for h in ((n.get("grid") or {}).get("hours") or []) if parse_t(h["t"]) > G["now"] - datetime.timedelta(hours=1)][:24]:  # the same hours the table shows (full review: "up to 15%" over a row of zeros)
            pk = max(pk, h.get("thunder") or 0)
        if pk:
            return '<p class="storm ok">Thunderstorms: not in the National Weather Service forecast wording for the next %d hours; the hourly grid gives a thunder chance of up to %d%%.</p>' % (len(nxt), round(pk))
        return '<p class="storm ok">Thunderstorms: none in the National Weather Service forecast for the next %d hours.</p>' % len(nxt)
    td_ = G["now"].astimezone(G["zone"]).date()
    dd_ = lambda a, b: (b - a) >= datetime.timedelta(hours=11) or a.astimezone(G["zone"]).date() != td_ or (b + datetime.timedelta(hours=1)).astimezone(G["zone"]).date() != td_  # phone review 2026-11-07 (Corpus Christi): "6:00 AM to 1:00 PM" for tomorrow read as this morning
    when = "; ".join("%s to %s" % (tzl(a, G["zone"], date=dd_(a, b)), tzl(b + datetime.timedelta(hours=1), G["zone"], date=dd_(a, b))) if a != b else tzl(a, G["zone"], date=dd_(a, a)) for a, b in runs)
    return '<p class="storm warn"><b>Thunderstorms in the forecast:</b> %s (gauge-local time).</p>' % esc(when)



def impact_flow(G):
    """True when the NWS impact thresholds are flows, not stages: a point can publish ft categories beside cfs impacts (Boise 13206000: minor 10.1 ft, impacts from 4,200)."""
    n = G["rec"].get("nwps") or {}
    cats = [v for v in (n.get("categories") or {}).values() if isinstance(v, (int, float)) and v > 0]
    imp = [i["stage"] for i in n.get("impacts") or [] if isinstance(i.get("stage"), (int, float))]
    if not cats:  # fix list 2026-11-16 (Cowlitz below Mayfield Dam, Snoqualmie): no flood stages published, so measure the impacts against the gage height itself
        g_ = G.get("sg") or []
        cats = [max(g_[-1][1], 10.0)] if g_ and isinstance(g_[-1][1], (int, float)) and g_[-1][1] > 0 and stage_is_ft(g_[-1][2]) else []  # floor 10 ft: a stage impact under 100 ft is never read as flow on a low-water day
    return bool(cats and imp and min(imp) > 10 * max(cats))


def impact_list(G):
    """{stage: [statement, ...]} of NWS impact statements, cleaned once for every place that shows them: a rain scenario ("2 TO 3 INCH IN 24 HOUR ... WILL CAUSE THE RIVER TO RISE TO 4.7 FEET") is not a stage impact and is left out; all-capitals text is set in sentence case; the point code reads as its name."""
    n = G["rec"].get("nwps") or {}
    by = {}
    for i in n.get("impacts") or []:
        if not isinstance(i.get("stage"), (int, float)):
            continue
        t = re.sub(r"<[^>]+>", "", html.unescape(i.get("statement") or "")).strip()
        t = re.sub(r"\s*\+\s*$", "", re.sub(r"(?i)\s*for more information,?\s*(please\s*)?click here\.?", "", t)).strip()  # full review: dead link text and a stray "+"
        if len(t) < 30 or re.match(r"(?i)no known impacts", t) or re.search(r"(?i)\binch(es)?\b[^.]{0,40}\b\d+\s*hours?\b", t):
            continue
        if sum(ch.isupper() for ch in t) > 0.6 * max(1, sum(ch.isalpha() for ch in t)):
            t = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t.lower())
        if n.get("lid"):
            t = re.sub(r"(?i)\b%s\b" % re.escape(n["lid"]), n.get("name") or "the NWS forecast point", t)
        by.setdefault(i["stage"], [])
        if t not in by[i["stage"]]:
            by[i["stage"]].append(t)
    return by


NEG_FLOW_NOTE = "Negative flow: water moving upstream at this gauge (backwater), as USGS reports it"  # USGS publishes negative discharge where the flow reverses; shown as reported, with this one line (truth_tests accepts a negative flow only beside it)


def scale_clash(G):
    """The NWS stage reading when it sits more than 100 ft above every impact and flood stage the same NWS point publishes: the point reads elevation, its impacts are gage heights (Minnesota at Lac qui Parle dam tail: 922.65 ft beside a top impact of 41.45 ft), so the reading cannot be measured against them. None otherwise."""
    n = G["rec"].get("nwps") or {}
    tops = [v for v in list((n.get("categories") or {}).values()) + [i.get("stage") for i in n.get("impacts") or []] if isinstance(v, (int, float))]
    cur = fc_cur(G, datum_gap(G))
    lim = 30 if G.get("lake") else 100  # phone review 2026-11-07: Lake Corpus Christi reads 91 ft elevation beside river-stage impacts of 12-25 ft; ponytail: a lake 30 ft below every NWS level of its own scale would be read as a clash (none seen)
    return cur if cur is not None and tops and cur - max(tops) > lim else None


def impact_cur(G, gap):
    """The reading impacts are measured against: fc_cur, or None when the NWS reading is on another scale than its own impacts (scale_clash). The impacts block, the gage tile's next-impact line and the truth test all call this."""
    if G.get("lake"):  # phone review 2026-11-07 (Barren River Lake): a lake's NWS statements mix rising and falling effects (ramps closed below a level), so "reached" and "next" cannot be told; quoted by level only
        return None
    return None if scale_clash(G) is not None else fc_cur(G, gap)


def next_impact(G):
    """The next NWS impact statement above the latest reading, short, for the gage tile: the first thing a wader or boater wants to know about the level."""
    n = G["rec"].get("nwps") or {}
    gap = datum_gap(G)
    cur = impact_cur(G, gap)
    if cur is None:
        return ""
    unit = (n.get("stage_units") or "ft").lower()
    _ref = ("the NWS reading of %.2f %s, on a different zero point from USGS" % (cur, unit)) if gap else "the latest reading"  # full review: Suwannee distances from 53.51 beside a 54.34 headline
    usg = (lambda v: "; %.1f %s on the USGS gauge scale" % (v - gap[0] + gap[1], esc(unit))) if gap else (lambda v: "")  # audit 2026-11-10 #5 (Baxley 1.66 ft beside 72.5 ft): each NWS stage also on the tile's own scale, by the offset the page measured
    by = impact_list(G)  # the same list the impacts block shows (full review: tile 10.0 ft, block 7.0 ft)
    if impact_flow(G):  # thresholds published as flow: compared with the flow reading, never with the gage height
        up_ = [s_ for s_ in sorted(by) if G["lv"] is not None and s_ > G["lv"]]
        return ("Next NWS impact at %s cfs (%s cfs above the latest flow)" % (fmtc(up_[0]), fmtd(up_[0] - G["lv"]))) if up_ else ""
    if not gap and G["sg"] and stage_is_ft(G["sg"][-1][2]) and stage_pair(G) is None:  # no NWS reading to measure the two zero points against: no distance, never a USGS reading against an NWS stage
        cats = {k: v for k, v in (n.get("categories") or {}).items() if isinstance(v, (int, float)) and v > 0}
        return ("NWS %s stage %.1f %s, on the NWS stage scale; whether it shares this gauge's zero point is Unknown (no NWS reading to compare)" % (min(cats, key=cats.get), min(cats.values()), esc(unit))) if cats else ""
    ahead = [s_ for s_ in sorted(by) if s_ > cur]
    if not ahead:
        cats = {k: v for k, v in (n.get("categories") or {}).items() if isinstance(v, (int, float)) and v > cur}
        return ("NWS %s stage %.1f %s (%.1f %s above %s%s)" % (min(cats, key=cats.get), min(cats.values()), esc(unit), r1(min(cats.values()) - cur), esc(unit), _ref, usg(min(cats.values())))) if cats else ""  # full review: Moody showed no distance to its action stage
    i = {"stage": ahead[0]}
    txt = " / ".join(by[ahead[0]])
    end = next(iter(sent_ends(txt)), -1)
    if 20 <= end < 160:
        txt = txt[:end + 1]
    elif len(txt) > 160:
        cut = txt.rfind(" ", 0, 157)
        txt = txt[:cut if cut > 40 else 157] + "\u2026"
    cats = {k: v for k, v in (n.get("categories") or {}).items() if isinstance(v, (int, float)) and cur < v < i["stage"]}
    pre = ("NWS %s stage %.1f %s (%.1f %s above %s%s); " % (min(cats, key=cats.get), min(cats.values()), esc(unit), r1(min(cats.values()) - cur), esc(unit), "the NWS reading" if gap else "the latest reading", usg(min(cats.values())))) if cats else ""  # full review: Salt River showed the 42 ft impact, not Action 24 / Minor 30
    base = pre + "Next NWS impact at %.1f %s (%.1f %s above %s%s)" % (i["stage"], esc(unit), r1(i["stage"] - cur), esc(unit), _ref, usg(i["stage"]))
    gr = gage_rate(G)  # time-to-flood: pure arithmetic from the rate of rise already on the page, labelled "at the current rate", no verdict
    fpk = max((s_ for _, s_, _ in fc_points(n.get("forecast") or {}) if s_ is not None), default=None) if (n.get("forecast") or {}).get("points") else None
    if gr and gr > 0 and not daily_swing(G) and not G.get("osc") and (fpk is None or fpk >= i["stage"]):  # full review: "12 h away" beside an NWS forecast that falls (Hudson)
        hrs = (i["stage"] - cur) / gr
        if hrs <= 72:  # only a near-term, actionable estimate; past ~3 days a straight-line rate says nothing
            base += "; %s away at the current +%.2f %s/h rise" % ("under 1 h" if hrs < 1 else ("about %d h" % round(hrs)), gr, esc(unit))
    return base


def sun_times(lat, lon, d, alt=-0.833):
    jd0 = (datetime.datetime(d.year, d.month, d.day, tzinfo=datetime.timezone.utc).timestamp() / 86400) + 2440587.5
    n = math.ceil(jd0 - 2451545.0 + 0.0008)
    js = n + 0.0009 - lon / 360
    rad = math.radians
    M = (357.5291 + 0.98560028 * js) % 360
    C = 1.9148 * math.sin(rad(M)) + 0.02 * math.sin(rad(2 * M)) + 0.0003 * math.sin(rad(3 * M))
    lam = (M + C + 180 + 102.9372) % 360
    jt = 2451545.0 + js + 0.0053 * math.sin(rad(M)) - 0.0069 * math.sin(rad(2 * lam))
    dec = math.asin(math.sin(rad(lam)) * math.sin(rad(23.4397)))
    cw = (math.sin(rad(alt)) - math.sin(rad(lat)) * math.sin(dec)) / (math.cos(rad(lat)) * math.cos(dec))
    if cw < -1 or cw > 1:
        return None
    w = math.degrees(math.acos(cw))
    to = lambda J: datetime.datetime.fromtimestamp((J - 2440587.5) * 86400, datetime.timezone.utc)
    return to(jt - w / 360), to(jt + w / 360)


def moon_phase(d):
    """Moon phase from the date (computed, mean synodic month from the 2000-01-06 new moon): name and percent lit."""
    age = ((datetime.datetime(d.year, d.month, d.day, 12, tzinfo=datetime.timezone.utc).timestamp() / 86400 + 2440587.5) - 2451550.1) % 29.530588853
    names = ["New moon", "Waxing crescent", "First quarter", "Waxing gibbous", "Full moon", "Waning gibbous", "Last quarter", "Waning crescent"]
    return names[int((age / 29.530588853) * 8 + 0.5) % 8], 50 * (1 - math.cos(2 * math.pi * age / 29.530588853))


FLOOD_CAT = {"no_flooding": "no flooding", "action": "action stage", "minor": "minor flooding", "moderate": "moderate flooding", "major": "major flooding"}


def flood_status(G):
    """The NWS flood category for the latest observation and the forecast, from the gauge record; only when the observation is under 6 h old and both are named categories."""
    st = (G["rec"].get("nwps") or {}).get("status") or {}
    o, f = st.get("observed") or {}, st.get("forecast") or {}
    if o.get("cat") not in FLOOD_CAT or not o.get("t") or hours_old(o["t"], G["now"]) > 6:
        return ""
    if o["cat"] == "no_flooding" and f.get("cat") == "no_flooding":
        return "NWS: no flooding now or forecast"
    return "NWS: %s now%s" % (FLOOD_CAT[o["cat"]], ("; %s forecast" % FLOOD_CAT[f["cat"]]) if f.get("cat") in FLOOD_CAT else "")


def nws_point_note(G):
    """When the NWS forecast point is named for another place than this gauge (Hudson River at Troy for the gauge at Green Island), say so: its flood stages and impact statements belong to that point."""
    n = G["rec"].get("nwps") or {}
    def norm(t):
        t = re.sub(r"\b(st|saint)\b\.?", "saint", (t or "").lower())
        t = re.sub(r"\bmt\b\.?", "mount", t)
        t = re.sub(r"\bft\b\.?", "fort", t)
        return re.sub(r"[^a-z0-9 ]", " ", t).split()
    nm, pl = norm(n.get("name")), [w for w in norm(G["place"]) if w not in ("near", "nr", "at", "above", "abv", "below", "blw")]
    if not nm or not pl:
        return ""
    if all(w in nm for w in pl) or "".join(pl) in "".join(nm):  # every word of the gauge's place is in the NWS name ("Desoto" in "De Soto")
        return ""
    lw = [w for w in norm(G.get("river")) if w not in ("lake", "lk", "reservoir", "res")] if G.get("lake") else []
    if lw and all(w in nm for w in lw):  # phone review 2026-11-07: "Green River (KY) at Green River Lake" is this lake, not a nearby place (Green River, Murray, Monroe, Nolin)
        return ""
    # PLAN 39: collect.py accepts a point only when its usgsId is this gauge (or within 1 km), so it is never 'a nearby place' (Louisville: McAlpine Lower is the dam the gauge sits at)
    return "The NWS forecast point matched to this USGS gauge is named \u201c%s\u201d. %s" % (n.get("name"), "Its flood stages are on the NWS stage scale; its impact statements are NWS flow thresholds, compared with the latest USGS flow." if impact_flow(G) else "Its flood stages and impact statements are on the NWS stage scale; where the NWS and USGS read this gauge on different zero points, the margins below use the NWS reading.")
