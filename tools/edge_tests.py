"""Fixtures for paths only a rare real event reaches: an ice flag, a frozen feed, an outage over a live page, a lost cache in a new year. Run by check.py --selftest."""
import datetime, email.utils, json, os, re, sys, tempfile, types, zoneinfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import collect
from lib import world
from lib import wx as wx_mod


def es_edges():
    """Spain reservoirs: asserts for each PLAN.md 'OWNER 2026-11-26' edge case, on made-up data (no cache needed)."""
    import io, shutil, urllib.request, zipfile, csv as csvm
    from lib import render  # noqa: F401  (build import order)
    import check as ck
    from lib import es, es_data, indexing
    today = datetime.date(2026, 11, 26)
    names = es.top_names()
    with open(os.path.join(ROOT, "data", "es-reservoirs.csv"), encoding="utf-8") as fh:
        basins = {r["name"]: r["basin"] for r in csvm.DictReader(fh)}
    head = "AMBITO_NOMBRE,EMBALSE_NOMBRE,FECHA,AGUA_TOTAL,AGUA_ACTUAL,ELECTRICO_FLAG"
    # decimal comma and hm3; a blank row; a capacity that changed over the years
    lines = [head] + ['Tajo,A,%s,"%s","%s",0' % r for r in (("2025-11-18", "1.000,0", "500,0"), ("2026-11-17", "1.505,0", "752,5"), ("2026-11-24", "2.000,0", ""))]
    got = es_data.parse(lines, {"A"})[0]["A"]
    assert got[1][1:] == (1505.0, 752.5) and got[2][2] is None, "es edge: decimal comma misread, or a blank read as a number"
    f = es_data.figures(got, today)
    assert f["date"] == datetime.date(2026, 11, 17) and f["pct"] == 50.0 and f["last_year"] is None, "es edge: blank shown as 0, or a year on another capacity (1,000 vs 1,505 hm3) compared"
    # slug clash and accents
    slugs = [es.slug(n) for n in names]
    assert len(set(slugs)) == 50 and all(re.fullmatch(r"[a-z0-9-]+", x) for x in slugs) and es.slug("Iznájar") == "iznajar" and es.slug("Riaño") == "riano", "es edge: slug clash or a broken accent"
    real_slug, es.slug = es.slug, lambda n: "same"
    try:
        es.top_names()
        raise AssertionError("es edge: two reservoirs with one address passed")
    except ValueError:
        pass
    finally:
        es.slug = real_slug
    # 50 made-up reservoirs, 12 years weekly; the first has a blank week and a capacity that changed
    last = datetime.date(2026, 11, 24)
    data = {n: [(last - datetime.timedelta(weeks=k), 800.0 if k > 300 else 1000.0 + i, 300.0 + i + (k % 7)) for k in range(620, -1, -1)] for i, n in enumerate(names)}
    data[names[0]][-2] = data[names[0]][-2][:2] + (None,)
    cache = dict(es_data.pack(data, {n: basins[n] for n in names}), modified="Tue, 24 Nov 2026 13:24:21 GMT")
    pages, nobad = es.pages(cache, today)
    assert len(pages) == 51 and not nobad, "es edge: not 50 reservoirs and a hub: %s" % nobad[:3]
    rel = lambda u: u.strip("/") + "/index.html"
    for day in (today, today + datetime.timedelta(days=30)):  # fresh, and old
        for u, h in es.pages(cache, day)[0].items():
            h = h.replace("\xa0", " ")
            probs = ck.check_html(h, rel(u)) + ck.wide_tables(h) + ck.es_rules(h, rel(u)) + ck.es_claims(h, rel(u), cache, day) + ck.ad_gaps(rel(u), h)
            assert not probs, "es edge: a good page fails %s: %s" % (u, probs[:4])
            assert ck.link_count(h) <= ck.BUDGET[ck.kind_of(rel(u))], "es edge: over the link budget %s" % u
    assert ck.kind_of("es/index.html") == "eshub" and ck.kind_of("es/embalse/x/index.html") == "es" and ck.kind_of("about/index.html") == "trust"
    u = es.url_of(names[0])
    h, r = pages[u], rel(u)

    def swap(old, new):
        assert old in h, "es fixture text gone: " + old
        return h.replace(old, new, 1)

    for what, page, want in (
            ("weekly data shown as live", swap("Dato semanal del", "En directo, dato del"), "shown as live"),
            ("a today claim", swap("<h1>", "<p>El nivel hoy</p><h1>"), "shown as live"),
            ("no weekly wording", re.sub("(?i)dato semanal", "dato", h), "weekly"),
            ("no source", h.replace("Fuente: <a", "<a"), "credit"),
            ("no update date", h.replace("Archivo actualizado por la fuente el ", "Archivo "), "last-update"),
            ("an ad script", swap("</head>", '<script src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"></script></head>'), "ad code"),
            ("an ad slot", swap("<footer>", '<aside id="adsl"></aside><footer>'), "ad code"),
            ("English leak", swap("<h1>", "<p>Unknown</p><h1>"), "English"),
            ("a US unit", swap("<h1>", "<p>12 cfs</p><h1>"), "English"),
            ("English aria label", swap('aria-label="Sitio"', 'aria-label="About"'), "English"),
            ("a decimal point", swap("<h1>", "<p>75.8 %</p><h1>"), "decimal point"),
            ("negative zero", swap("<h1>", "<p>-0,0 puntos</p><h1>"), "negative zero"),
            ("a Spanish verdict", swap("<h1>", "<p>Apto para el baño</p><h1>"), "verdict"),
            ("English lang", swap('<html lang="es"', '<html lang="en"'), "lang=es")):
        assert any(want in x for x in ck.es_rules(page, r)), "es gate missed %s: %s" % (what, ck.es_rules(page, r))
    assert any("source line" in x for x in ck.check_html(h.replace('<p class="src">Fuente', '<p class="src">Nota'), r)), "es gate: a block with no source passed"
    assert any("source line" in x for x in ck.check_html(h, "about/index.html")), "es edge: 'Fuente' must not count as a source line outside /es/"
    # numbers on the page equal es_data.figures
    fg = es_data.figures(data[names[0]], today)
    for what, page in (("headline percent", re.sub(r"(font-size:2\.4rem[^>]*>)[^&<]+", r"\g<1>99,9", h)),
                       ("volume", swap("%s hm³ embalsados" % es.hm(fg["volume"]), "1,0 hm³ embalsados")),
                       ("blank shown as 0", swap("<td>Desconocido</td><td>Desconocido</td>", "<td>0,0&nbsp;%</td><td>0,0</td>"))):
        assert page != h and ck.es_claims(page, r, cache, today), "es gate: a wrong %s passed" % what
    other = {**cache, "rows": {**cache["rows"], names[0]: [[d, c and c * 2, v] for d, c, v in cache["rows"][names[0]]]}}
    assert ck.es_claims(h, r, other, today), "es gate: a percent from the wrong capacity passed"
    assert ck.es_claims(h, r, {**cache, "rows": {}}, today), "es gate: a page with no cached row passed"
    wrong_hub = pages["/es/"].replace(" de %s</td>" % es.hm(fg["capacity"]), " de 1,0</td>")
    assert wrong_hub != pages["/es/"] and ck.es_claims(wrong_hub, "es/index.html", cache, today), "es gate: a wrong hub row passed"
    assert ck.es_claims(h, r, cache, today + datetime.timedelta(days=30)), "es gate: an old reading shown as current passed"
    # review 2026-11-26: dated wording, old carried copies, no invented file date, Spain never stops the deploy
    assert "esta semana" not in h and "En la semana del 24 de noviembre de 2026" in h and "/og.png" not in h and "/og-es.png" in h, "es edge: undated 'this week' or the English share image"
    for u_, h_ in ((u, h), ("/es/", pages["/es/"])):
        marked = es.mark_old(h_, today + datetime.timedelta(days=30))
        assert es.mark_old(h_, today) == h_ and es.OLD_ID in marked and es.mark_old(marked, today + datetime.timedelta(days=60)) == marked, "es edge: an old carried copy is not marked %s" % u_
        assert not ck.es_rules(marked, rel(u_)), "es edge: the old-copy banner fails the gate"
    nodate = es.pages(dict(cache, modified=""), today)[0][u]
    assert "Archivo actualizado" not in nodate and not ck.es_rules(nodate, r), "es edge: a file date was invented"
    unread = pages["/es/"].replace('</a></td><td>', '</a></td><td class="x">', 1)
    assert ck.es_claims(unread, "es/index.html", cache, today), "es gate: an unreadable hub row passed"
    assert ck.es_claims(re.sub(r"(con dato reciente: )[\d,]+", r"\g<1>1,0", pages["/es/"], count=1), "es/index.html", cache, today), "es gate: a wrong basin median passed"
    d_ = tempfile.mkdtemp()
    real_open, urllib_open = ck.ROOT, urllib.request.urlopen
    try:
        def put(name, text):
            os.makedirs(os.path.dirname(os.path.join(d_, name)), exist_ok=True)
            with open(os.path.join(d_, name), "w", encoding="utf-8") as fo:
                fo.write(text)

        put("es/embalse/x/index.html", h)
        put("index.html", 'a<p class="sub">Reservoirs in Spain, in Spanish: <a href="/es/">E</a></p>b')
        put("es/index.html", pages["/es/"])
        put("sitemap.xml", "<urlset><url><loc>https://riverwaterlevels.com/es/</loc></url><url><loc>https://riverwaterlevels.com/es/embalse/x/</loc></url></urlset>")

        def absent(q, timeout=0):
            raise urllib.error.HTTPError("u", 404, "no", {}, None)

        urllib.request.urlopen, ck.ROOT = absent, d_
        assert ck.spain_to_live(d_) and not os.path.exists(os.path.join(d_, "es", "index.html")), "es edge: an unpublished Spain set was not removed"
        for name, want in (("index.html", "ab"), ("sitemap.xml", "<urlset></urlset>")):
            with open(os.path.join(d_, name), encoding="utf-8") as fi:
                assert fi.read() == want, "es edge: %s still names the removed Spain pages" % name
    finally:
        urllib.request.urlopen, ck.ROOT = urllib_open, real_open
        shutil.rmtree(d_, ignore_errors=True)
    # a bad NEW page is left out and nothing links to it; with a live copy it stays linked and build.py carries the copy
    flag = lambda w, h_: ["boom"] if w == u else []
    out, why = es.checked(cache, today, flag, lambda w: None)
    assert u not in out and len(out) == 50 and not any('href="%s"' % u in x for x in out.values()) and why, "es edge: a failing new page shipped or is still linked"
    out = es.checked(cache, today, flag, lambda w: "old copy")[0]
    assert u not in out and 'href="%s"' % u in out["/es/"], "es edge: a failing page with a live copy lost its hub link"
    assert es.checked(cache, today, lambda w, h_: ["boom"] if w == "/es/" else [], lambda w: None)[0] == {}, "es edge: reservoirs shipped without their hub"
    # noindex until "/es/" is in data/reviewed.json
    cfg = {"open": True, "site_pages": True, "allow": set()}
    with open(os.path.join(ROOT, "data", "reviewed.json"), encoding="utf-8") as fh:
        listed = "/es/" in json.load(fh).get("passed", [])
    assert indexing.indexable(u, cfg) == listed and indexing.indexable("/es/", cfg) == listed and indexing.indexable("/about/", cfg), "es edge: a Spain page indexable without its review entry"
    from lib import page as pg
    was, pg.INDEX_CFG = pg.INDEX_CFG, cfg
    try:
        assert ('content="noindex' in es.pages(cache, today)[0][u]) != listed, "es edge: an unreviewed Spain page carries no noindex"
    finally:
        pg.INDEX_CFG = was
    assert ck.unlinked_ok(u, "es", {u: True, "/": False}) and ck.noindex_link(False, u, {u: r}, {u: True}), "es edge: orphan or noindexed-link rule wrong"
    # doorway census reads Spain pages
    a, b = (ck.door_sig(pages[es.url_of(n)]) for n in names[1:3])
    assert a and b and a[0] == b[0] == "es", "es edge: doorway census skips Spain pages"
    es_short = es.short_report
    assert es_short({"es_pages": 51, "es_newest": "2026-11-24"}, today) == "" and es_short({"es_pages": 51, "es_newest": "2026-11-03"}, today) and es_short({"es_pages": 40, "es_newest": "2026-11-24"}, today), "es edge: watchdog misses old or missing Spain data"
    # file moved, cut short or changed format: the cache stays byte for byte, so the old pages stay
    tmp = tempfile.mkdtemp()
    saved = collect.CACHE, collect.es_export, urllib.request.urlopen
    try:
        collect.CACHE = tmp
        path = os.path.join(tmp, "_es.json")
        body = json.dumps(dict(cache, modified="old", fetched_at="2026-11-01T00:00:00Z"))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w") as z:
            z.writestr("a.mdb", "x" * 1000)
        zb = zb.getvalue()

        class Resp(io.BytesIO):
            def __init__(self, b_):
                super().__init__(b_)
                self.headers = {"Last-Modified": "new", "Content-Length": str(len(zb))}

        def export(text):
            def write(mdb, out):
                with open(out, "w", encoding="utf-8") as fo:
                    fo.write(text)
            return write

        def kept(what):
            marker = os.path.join(tmp, "_es-refused.json")
            if os.path.exists(marker):
                os.remove(marker)
            collect.fetch_es()
            with open(path, encoding="utf-8") as fr:
                assert fr.read() == body, "es edge: %s replaced the cache" % what

        full = [head] + ['%s,"%s",%s,"1000,00","500,00",0' % (basins[n], n, d.isoformat()) for n in names for d, c, v in data[n]]
        for what, served, text in (("a cut-short download", zb[:len(zb) // 2], "\n".join(full)),
                                   ("not a zip", b"<html>moved</html>".ljust(len(zb)), ""),
                                   ("changed columns", zb, "a,b\n1,2\n"),
                                   ("a truncated table", zb, "\n".join(full[:len(full) // 2]))):
            urllib.request.urlopen = lambda q, timeout=0, _b=served: Resp(_b)
            collect.es_export = export(text)
            kept(what)

        def moved(*a_, **k_):
            raise OSError("HTTP 404")

        urllib.request.urlopen = moved
        kept("a moved file")
    finally:
        collect.CACHE, collect.es_export, urllib.request.urlopen = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print("es edge tests OK")


def run():
    import gates as g_  # gate catch census: a page gate counts each caught page, a self-test only its own failure (fixtures print FAULT on purpose)
    out_ = "FAIL river/a/index.html\n    no Source line\nCARRIED previous live page for b\n  MISMATCH c: 5 vs 6\nKAUB FAULT page says no alerts\nworld truth: 1 fault(s)\npages 9, failing 1"
    assert g_.catches("page checks", out_, 1) == 4 and g_.catches("truth fixtures", out_, 0) == 0 and g_.catches("truth fixtures", "", 1) == 1 and g_.catches("built pages vs USGS/NWS", "truth_live: 0 mismatches", 0) == 0, "edge: gate catches miscounted"
    from tools import world_queue as wq_  # PLAN step 6: two same-name lakes in two states; a bare keyword credits neither, a keyword naming the state credits that one
    two_ = {wq_.core("clear lake"): {"CA", "IA"}, wq_.core("lake mead"): {"NV"}}
    assert wq_.namesake(wq_.core("clear lake"), "IA", "clear lake level", two_).startswith("held: 2 states"), "edge: a bare same-name keyword was credited to one state's lake"
    assert wq_.namesake(wq_.core("clear lake"), "IA", "clear lake iowa water level", two_) == "" and wq_.namesake(wq_.core("clear lake"), "CA", "clear lake ca", two_) == "", "edge: a keyword naming the state was held"
    assert wq_.namesake(wq_.core("clear lake"), "CA", "clear lake iowa water level", two_).startswith("held"), "edge: Iowa's search credited to California's Clear Lake"
    assert wq_.namesake(wq_.core("lake mead"), "NV", "lake mead water level", two_) == "", "edge: a one-state name was held"
    assert wq_.namesake(wq_.core("clear lake"), "KS", "clear lake arkansas", {wq_.core("clear lake"): {"KS", "AR"}}).startswith("held"), "edge: 'arkansas' read as naming Kansas"
    # full audit 2026-11-10: a coast station on a pier sits outside every marine zone; the nearest zone within the ring is used, an NWS outage raises
    real = collect.thr_json
    try:
        collect.thr_json = lambda u, *a, **k: {"features": [{"properties": {"id": "PZZ210"}}]} if "point=46.2073,-123.8683" in u else {"features": []}
        assert collect.marine_zone(46.2073, -123.7683, ring=True) == "PZZ210", "edge: coast station outside its marine zone found no zone"
        assert collect.marine_zone(46.2073, -123.7683) == "", "edge: a river gauge searched the ring"
        assert collect.marine_zone(10.0, 10.0, ring=True) == "", "edge: no zone nearby is not ''"
        collect.thr_json = lambda u, *a, **k: (_ for _ in ()).throw(OSError("down"))
        try:
            collect.marine_zone(46.2, -123.7, ring=True)
            raise AssertionError("edge: NWS down was stored as 'no marine zone'")
        except OSError:
            pass
    finally:
        collect.thr_json = real
    from lib import render  # noqa: F401  (build import order)
    from lib.directory import hub_summary  # river hub summary (Search Console 2026-11-11: thin 2-row hubs not indexed)
    nw = datetime.datetime.now(datetime.timezone.utc)
    hg = lambda **k: dict({"offline": False, "osc": False, "chg": -5.0, "p": 50, "now": nw, "rec": {"nws": {"alerts": []}}}, **k)
    hr = [{"site": "1", "place": "Marianna"}, {"site": "2", "place": "Altha"}, {"site": "3", "place": "Blountstown"}]
    hs = hub_summary(hr, {"1": hg(), "2": hg(chg=12.0, p=95, rec={"nws": {"alerts": [{"event": "Flood Warning", "ends": (nw + datetime.timedelta(hours=5)).isoformat()}]}}), "3": hg(offline=True)})
    assert "Marianna is typical" in hs and "falling" in hs and "Altha is much above normal and rising" in hs.lower().replace("altha", "Altha") and "Blountstown is not reporting" in hs and "Flood Warning (Altha)" in hs, "edge: river hub summary wrong: %s" % hs
    assert not re.search(r"\d+ ?(cfs|ft|%)", hs), "edge: hub summary carries a number the live table can contradict"
    assert hub_summary(hr[:1], {"1": hg(chg=None, p=None)}) == "", "edge: hub with nothing known says something"
    from lib.directory import hub_page  # the whole hub page builds (2026-11-11: the summary broke the page's own string formatting and stopped the build)
    hp_ = hub_page("chipola-river", "FL", [dict(r, river="Chipola River", drainage_sqmi="464", water_url="/river/chipola-river/x/") for r in hr[:2]],
                   2, {"1": hg(obs="Nov 10, 8:00 PM CST", lv=274.0, flow=274.0), "2": hg(obs="Nov 10, 8:00 PM CST", lv=706.0, flow=706.0)})
    assert "Right now: Marianna is" in hp_ and "2 of 2 gauges in Florida" in hp_, "edge: river hub page did not build with its summary"
    assert 'id="river_flow"' not in hp_ and 'id="river_forecast_all"' not in hp_ and 'id="river_access"' not in hp_, "edge: hub sections drawn with no data"
    # owner 2026-11-11 option 2: the hub's own data (all gauges' 7 days on one chart, each forecast crest, access along the river with its nearest gauge)
    zn = zoneinfo.ZoneInfo("America/Chicago")
    fl_ = lambda base: [(nw - datetime.timedelta(hours=h), base + h, None) for h in range(48, -1, -6)]
    fc_ = {"issued": (nw - datetime.timedelta(hours=3)).isoformat(), "primary_units": "ft", "points": [{"t": (nw + datetime.timedelta(hours=h)).isoformat(), "primary": 5.0 + h / 10, "secondary": None} for h in (6, 12, 18)]}
    ac_ = lambda mi: {"rows": [{"name": "Hwy 20 Landing", "type": "Boat ramp", "mi": mi}, {"name": "", "type": "Boat ramp", "mi": 1.0}]}
    hp2 = hub_page("chipola-river", "FL", [dict(r, river="Chipola River", drainage_sqmi="464", water_url="/river/chipola-river/x/") for r in hr[:2]], 2,
                   {"1": hg(obs="x", lv=274.0, flow=274.0, fl=fl_(270.0), zone=zn, rec={"nws": {"alerts": []}, "nwps": {"forecast": fc_}, "access": ac_(3.2)}),
                    "2": hg(obs="x", lv=706.0, flow=706.0, fl=fl_(700.0), zone=zn, rec={"nws": {"alerts": []}, "access": ac_(1.4), "related": {"items": [{"site": "1", "relation": "upstream", "lag_h": 9, "lag_r": 0.93}]}})})
    assert 'id="river_lag"' in hp2 and "about 9 h" in hp2 and "not a measured travel time" in hp2, "edge: hub lag between neighbouring gauges missing or claims a travel time"
    assert 'id="river_flow"' in hp2 and hp2.count("<polyline") == 4, "edge: hub flow chart missing (2 gauges, 2 sizes)"
    assert 'id="river_forecast_all"' in hp2 and "6.8 ft" in hp2 and "No NWS river forecast is issued for the other 1 gauge." in hp2, "edge: hub forecast table wrong"
    # state hub: the state today (rankings need 4 gauges with data; a gauge not reporting is never ranked)
    from lib.directory import state_blocks
    sr = [{"site": str(i), "place": "P%d" % i, "river": "R%d River" % i, "water_url": "/river/r%d/p/" % i} for i in range(6)]
    sg = {str(i): hg(p=p, chg=c) for i, (p, c) in enumerate(((95, 40.0), (50, 0.0), (5, -30.0), (80, 10.0), (20, -5.0), (99, 90.0)))}
    sg["5"]["offline"] = True
    sb = state_blocks(sr, sg)
    assert 'id="state_extremes"' in sb and sb.index("R0 River") < sb.index("R3 River") and "P5" not in sb.split('id="state_movers"')[0], "edge: state ranking wrong or ranks a silent gauge"
    assert 'id="state_movers"' in sb and "+40%" in sb and "-30%" in sb and "0%" not in re.sub(r"[+-]\d+%", "", sb), "edge: state movers wrong (a steady gauge listed as a mover)"
    assert state_blocks(sr[:3], {k: sg[k] for k in ("0", "1", "2")}) == "", "edge: a state ranking drawn from 3 gauges"
    zc = zoneinfo.ZoneInfo("America/Chicago")
    fresh, stale = (nw - datetime.timedelta(minutes=20)).isoformat(), (nw - datetime.timedelta(hours=5)).isoformat()
    fw = {"event": "Flood Warning", "severity": "Severe", "ends": (nw + datetime.timedelta(hours=10)).isoformat()}
    sa = {"0": hg(zone=zc, rec={"nws": {"fetched_at": fresh, "alerts": [fw, {"event": "Test Message"}, dict(fw, event="Flood Watch", ends=(nw - datetime.timedelta(hours=1)).isoformat())]}}),
          "1": hg(zone=zc, rec={"nws": {"fetched_at": stale, "alerts": [dict(fw, event="Old Warning")]}}), "2": hg(zone=zc, rec={"nws": {"fetched_at": fresh, "alerts": None}}), "3": hg(zone=zc, rec={"nws": {"fetched_at": fresh, "alerts": []}})}
    sb2 = state_blocks(sr[:4], sa)
    assert 'id="state_alerts"' in sb2 and sb2.count("Flood Warning") == 1 and "R0 River" in sb2.split('id="state_alerts"')[1], "edge: state hub misses an NWS alert in force at a gauge"
    assert "Test Message" not in sb2 and "Flood Watch" not in sb2 and "Old Warning" not in sb2 and "unknown for 2 gauges" in sb2, "edge: state hub shows a test, ended or stale alert, or counts a failed check as no alert"
    assert 'id="state_alerts"' not in state_blocks(sr[:4], {k: hg(zone=zc, rec={"nws": {"fetched_at": fresh, "alerts": []}}) for k in "0123"}), "edge: state hub draws an empty alert section"
    assert 'id="river_access"' in hp2 and hp2.count("Hwy 20 Landing") == 1 and "Altha, 1.4 mi" in hp2, "edge: hub access list not deduplicated to the nearest gauge"
    from lib.blocks3 import acis_name  # PLAN 0b: station codes in plain words
    for raw, want in (("SAN DIEGO 6.6 S", "6.6 mi south of San Diego"), ("NORTH ISLAND NAS", "North Island Naval Air Station"), ("SAN DIEGO INTL AP", "San Diego International Airport"),
                      ("CHEVY CHASE 1.2 SW", "1.2 mi southwest of Chevy Chase"), ("BOULDER 2 NNE", "2 mi north-northeast of Boulder"), ("ZZ 3 XQ", "Zz 3 Xq"), ("", "")):
        assert acis_name(raw) == want, "edge: station name %r gave %r" % (raw, acis_name(raw))
    from lib.world import fc_top  # full audit #9: a BfG row PEGELONLINE marks as an estimate is said as one in the tile
    nw_ = datetime.datetime.now(datetime.timezone.utc)
    f_ = lambda typ: {"fc": {"at": nw_.isoformat(), "pts": [[(nw_ + datetime.timedelta(hours=6)).isoformat(), 57.0, typ], [(nw_ + datetime.timedelta(hours=3)).isoformat(), 40.0, "forecast"]]}, "zone": "Europe/Berlin"}
    assert fc_top(f_("estimate"), nw_)[1:] == (57.0, True) and fc_top(f_("forecast"), nw_)[2] is False and fc_top(f_(None), nw_)[2] is False, "edge: a BfG estimate shown as a forecast"
    # PLAN 0i: lakes read their past years in their own elevation code; never as flow, never in another datum than the page shows
    assert collect.lake_code({"usgs": {"rows": [{"parameter_code": "00062"}, {"parameter_code": "00065"}]}}) == "00062", "edge: lake history not in the lake's code"
    assert collect.lake_code({"usgs": {"rows": [{"parameter_code": "00060"}, {"parameter_code": "00062"}]}}) == "00060", "edge: a gauge with flow lost its flow history"
    assert collect.lake_code({}) == "00060", "edge: empty record"
    from lib.charts import b_multiyear
    from lib.hero import last_year_flow
    td = datetime.date.today()
    my = {"as_of": td.isoformat(), "span": 3, "series": {str(td.year): [1000.0, 1001.0, 1002.0], str(td.year - 1): [990.0, 991.0, 992.0]}, "pc": "00062"}
    bl = b_multiyear({"rec": {"multiyear": my}, "ldate": td, "lake": "00062"})
    assert bl and "1001.00 ft" in bl["body"] and "cfs" not in bl["body"] + bl["source"], "edge: lake past years not shown in ft"
    assert b_multiyear({"rec": {"multiyear": my}, "ldate": td, "lake": "62614"}) is None, "edge: lake history in another datum than the page"
    assert last_year_flow({"rec": {"multiyear": my}, "ldate": td}) is None, "edge: a lake level read as last year's flow"
    # gauge page: a water year counts once at its highest stage (PLAN 17)
    from lib import blocks3 as _b3r
    sy_g = {"rec": {"nwps": {"categories": {"minor": 10.0}}, "peaks": {"rows": [["%d-03-01" % y, 1.0, 9.0, None, ""] for y in range(2000, 2012)] + [["2005-04-01", 1.0, 11.0, None, ""]]}}}
    sp_, dg_ = _b3r.stage_pair, _b3r.datum_gap
    _b3r.stage_pair, _b3r.datum_gap = (lambda G: (1, 1, None)), (lambda G: None)
    try:
        sy = _b3r.stage_years(sy_g)
    finally:
        _b3r.stage_pair, _b3r.datum_gap = sp_, dg_
    assert sy and len(sy[0]) == 12 and sum(1 for x in sy[0] if x[2] >= 10.0) == 1, "edge: a secondary stage peak counted as its own year on the gauge page"
    # peer review 2026-11-12 fixes
    sp_, dg_ = _b3r.stage_pair, _b3r.datum_gap
    _b3r.stage_pair, _b3r.datum_gap = (lambda G: (1, 1, None)), (lambda G: None)
    try:
        hg = {"rec": {"nwps": {"categories": {"minor": 10.0}}, "peaks": {"rows": [["1832-03-01", 9e5, 30.0, None, "HISTORIC"]] + [["%d-03-01" % y, 1.0, 9.0, None, ""] for y in range(2000, 2012)]}}}
        assert len(_b3r.stage_years(hg)[0]) == 12 and not any(r[0].startswith("1832") for r in _b3r.stage_years(hg)[0]), "review #1: a historic stage (flow row coded HISTORIC) counted on the gauge page"
        dd = {"rec": {"nwps": {"categories": {"minor": 10.0}}, "peaks": {"rows": [["%d-03-01" % y, 1.0, 30.0, None, ""] for y in range(1980, 1990)] + [["1990-03-01", 1.0, 9.0, "['DIFFDATUM']", ""]] + [["%d-03-01" % y, 1.0, 9.0, None, ""] for y in range(1991, 2003)]}}}
        assert all(r[0] > "1990" for r in _b3r.stage_years(dd)[0]), "review #1: stages before the last datum change counted"
    finally:
        _b3r.stage_pair, _b3r.datum_gap = sp_, dg_
    # gain audit 2026-11-14: the usual peak month moved from the cut research page onto each gauge's Largest annual peaks block
    from lib.charts import peak_month_line as pml_
    pk_r = [["%d-03-15" % y, 100.0, None, None, ""] for y in range(1990, 2015)] + [["%d-06-15" % y, 90.0, None, None, ""] for y in range(2015, 2020)]
    pk_r += [["1950-03-15", 999.0, None, None, "HISTORIC"], ["2020-10-02", 50.0, None, None, ""], ["2020-11-02", 60.0, None, None, ""]]  # a dropped code; Oct and Nov 2020 are one water year (2021), counted once
    assert "most often in March: 25 of 31 water years, then June (5)" in pml_(pk_r), "peak month: count, water year or dropped code wrong: %r" % pml_(pk_r)
    assert "other months" not in pml_([["%d-06-01" % y, 5.0, None, None, ""] for y in range(1980, 2020)]), "peak month: every year in one month still said 'other months'"
    assert pml_(pk_r[:10]) == "" and pml_([r[:4] for r in pk_r]) == "" and pml_([["%d-%s-01" % (y, "03" if y % 2 else "04"), 5.0, None, None, ""] for y in range(1980, 2020)]) == "", "peak month: under 20 years, an old cache row, or a tie said a month"
    assert collect.stat_range("Statistic Date Range: 10/01/1915 - 09/30/2017") == [1916, 2017] and collect.stat_range("Statistic Date Range: 1931 - 2021") == [1931, 2021] and collect.stat_range("Statistic Date Range: 10/01/2000 - 10/15/2017") == [2001, 2018] and collect.stat_range("") is None and collect.stat_range("Statistic Date Range: 2020 - 1990") is None, "23: StreamStats date range parse wrong (the live form is MM/DD/YYYY; the old pattern matched nothing)"
    assert collect.fetch_floodfreq.__doc__ and "rangev" in open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "collect.py"), encoding="utf-8").read().split('"dur": durs')[1][:40], "23: a duration-only StreamStats record lacks rangev, so the early refresh refetches it every run"
    # owner 2026-11-12: what happened next in years like this one (collect.next_days + charts.b_like_today)
    from lib.charts import b_like_today
    d = datetime.date(2026, 11, 12)
    val = {}
    for y in range(1990, 2026):  # 36 years; even years flow 100 then 150 a week on, odd years 400
        for i in range(21):
            val[(datetime.date(y, 11, 9) + datetime.timedelta(days=i)).isoformat()] = (100.0 if i <= 3 else 150.0) if y % 2 == 0 else 400.0
    val["2026-11-10"] = 1.0  # this year never enters the past years
    nx = collect.next_days(val, d)
    assert nx["start"] == "2026-11-09" and "2026" not in nx["years"] and len(nx["years"]) == 36, "edge: next_days window or years wrong"
    assert collect.next_days(val, datetime.date(2028, 3, 3))["start"] == "2028-02-29" and collect.next_days({"2027-02-28": 5.0}, datetime.date(2028, 3, 3))["years"] == {}, "edge: Feb 29 start crashed or a thin year was kept"
    G = {"rec": {"multiyear": {"next": nx}}, "basis": 110.0, "ldate": d}
    lt = b_like_today(G)
    assert lt and "In 18 of 36 years" in lt["body"] and "higher in 18" in lt["body"] and "+50%" in lt["body"] and "not a forecast" in lt["body"], "edge: like-today counts wrong: %s" % (lt and lt["body"][:300])
    assert b_like_today(dict(G, basis=250.0)) is None, "edge: no year within 25% still built a block"
    assert b_like_today(dict(G, ldate=d + datetime.timedelta(days=14))) is None, "edge: window no longer holds today + 7, block still built"
    assert b_like_today(dict(G, lake="00062")) is None and b_like_today(dict(G, osc=True)) is None and b_like_today(dict(G, basis=None)) is None, "edge: lake, tidal or no-flow page got a like-today block"
    assert b_like_today({"rec": {"multiyear": {"next": {"start": "2026-11-09", "years": {k: v for k, v in list(nx["years"].items())[:8]}}}}, "basis": 110.0, "ldate": d}) is None, "edge: under 10 years of record built a block"
    ago = lambda **k: datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(**k)
    new = {"parameter_code": "00060", "time": "t1", "value": "11000", "qualifier": None}
    from lib import directory
    from lib import core as core_
    iso = lambda d: d.isoformat()
    fut = core_.series({"usgs": {"rows": [dict(new, time=iso(ago(minutes=30)), unit_of_measure="ft^3/s", value="900"), dict(new, time=iso(ago(minutes=-120)), unit_of_measure="ft^3/s", value="5000")]}}, "00060")
    fr_ = {"usgs": {"rows": [dict(new, time=iso(ago(minutes=30)), unit_of_measure="ft^3/s", value="900"), dict(new, time=iso(ago(minutes=-120)), unit_of_measure="ft^3/s", value="5000")]}}
    fut = core_.series(fr_, "00060")
    assert [v for _, v, _ in fut] == [900.0], "a US reading stamped 2 h in the future was kept as the latest (gate audit 0a)"
    from lib import hero as hero_
    assert "held as a likely clock error" in hero_.future_note({"rec": fr_, "lake": None}) and not hero_.future_note({"rec": {"held_future": ["00010"]}, "lake": None}) and not hero_.future_note({"rec": {}, "lake": None}), "a held future reading was not said on the page, or a water-temperature slip was (gate audit 0a)"
    __import__("json").dumps(fr_)  # the held mark keeps a rec JSON
    from lib import render  # noqa: F401 (lib.page imports through render)
    from lib import blocks2 as b2_
    t0_ = datetime.datetime(2026, 11, 9, 15, tzinfo=datetime.timezone.utc)
    fl_ = [(t0_ - datetime.timedelta(minutes=15 * k), 1160.0 if k == 0 else (1210.0 if k >= 96 else 1200.0), {}) for k in range(100, -1, -1)]
    rb_ = str(b2_.b_rate({"fl": fl_, "sg": [], "zone": zoneinfo.ZoneInfo("America/Denver"), "offline": False, "osc": False, "site": "x"}))
    assert "Last 1 h (same for 1 to 12 h)" in rb_ and rb_.count("Last 3 h") == 0 and "Last 24 h" in rb_ and "Full table" not in rb_, "rate of change: identical 1-12 h windows were printed four times, or the duplicate full table is back (fresh review 2026-11-09, Madison)"
    ok_ = "stationID,time,tide_time_category,Water_Level_ODMalin\n,UTC,,metres\nKinsale,2026-11-09T04:40:00Z,HIGH,1.534\nCobh,2026-11-09T05:00:00Z,HIGH,2.1\nKinsale,2026-11-09T11:00:00Z,LOW,-1.556\n"
    assert collect.imi_hilo(ok_, "Kinsale") == [["2026-11-09T04:40:00+00:00", 1.534, "H"], ["2026-11-09T11:00:00+00:00", -1.556, "L"]], "Ireland tides: another station's row kept, or time/height misread"
    try:
        collect.imi_hilo(ok_.replace("metres", "feet"), "Kinsale")
        raise AssertionError("Ireland tides: a changed unit row was read as metres")
    except RuntimeError:
        pass
    lv_ = collect.imi_live("station_id,longitude,latitude,time,Water_Level_OD_Malin\n,degrees_east,degrees_north,UTC,metres\nGalway Port,-9.048,53.269,2026-11-10T02:20:00Z,0.409\nGalway Port 2,-9.047911,53.26926,2026-11-10T02:20:00Z,0.534\nGalway Port,-9.048,53.269,2026-11-10T02:10:00Z,0.38\nHowth Water Level 2,-6.06,53.39,2026-11-10T02:20:00Z,NaN\n")
    assert lv_["Galway Port"]["series"] == [["2026-11-10T02:10:00+00:00", 0.38], ["2026-11-10T02:20:00+00:00", 0.409]] and lv_["Galway Port 2"]["series"][-1][1] == 0.534 and "Howth Water Level 2" not in lv_, "Irish live tides: sensors mixed, order wrong, or a NaN kept"
    from lib import blocks3 as b3_
    up_ = {"office": "SAM", "loc": "Allatoona", "fetched_at": "2026-11-09T14:00:00+00:00", "datum": "NGVD29", "curve": [["2026-10-01T00:00:00Z", 840.0], [iso(t0_ - datetime.timedelta(days=1)), 831.9284], [iso(t0_ + datetime.timedelta(days=1)), 831.376], ["2026-12-31T00:00:00Z", 823.0]], "bottom_ft": 800.0, "shift": {"from": "NGVD29", "to": "NAVD88", "ft": 0.075}}
    ug_ = lambda lake, vd, alt, lv, p=up_, site="02393500": {"site": site, "lake": lake, "now": t0_, "zone": zoneinfo.ZoneInfo("America/New_York"), "sg": [(t0_, lv, {})], "rec": {"usace_pool": p, "meta": {"loc": {"vertical_datum": vd, "altitude": alt}}}}
    u_ = b3_.usace_full(ug_("00062", "NAVD88", 0.18, 829.65))  # Allatoona 2026-11-27: gauge datum 0.18 ft NAVD88, Corps NGVD29, NCAT +0.075 ft
    assert abs(u_["top"] - 831.7272) < 1e-6 and abs(u_["level"] - 829.83) < 1e-6 and b3_.target_words(u_) == "About 1.9 ft below the Corps seasonal target (831.7 ft today)", "Corps target: shift or gauge-datum altitude not applied, or wording/rounding wrong: %r" % (u_,)
    assert b3_.usace_full(ug_("62614", "", None, 831.0))["shift"] == 0.0, "Corps target: same datum (NGVD29) must compare without a shift"
    assert b3_.target_words(dict(u_, gap=-0.2)).startswith("Near the Corps seasonal target") and b3_.target_words(dict(u_, gap=0.25)) == "About 0.3 ft above the Corps seasonal target (831.7 ft today)" and b3_.target_words(dict(u_, gap=-0.04)).startswith("Near"), "Corps target: near-target band (0.2 ft) or 0.1 ft rounding wrong"
    assert isinstance(b3_.usace_full(ug_("00062", "NAVD88", 0.18, 829.65, dict(up_, shift={"from": "NGVD29", "to": "NAVD88", "ft": None}))), str), "Corps target: NCAT failed but the line was not held"
    assert isinstance(b3_.usace_full(ug_("00062", "NAVD88", 0.18, 829.65, dict(up_, shift={"from": "NGVD29", "to": "NAVD88", "ft": 0.41}))), str), "Corps target: a datum shift over 0.3 ft was applied"
    assert isinstance(b3_.usace_full(ug_("00062", "IGLD85", 0.0, 829.65)), str) and isinstance(b3_.usace_full(ug_("00062", "NAVD88", None, 829.65)), str), "Corps target: unknown gauge datum or altitude not held"
    assert isinstance(b3_.usace_full(ug_("00062", "NAVD88", 0.0, 790.0)), str), "Corps target: a 30 ft gap (another project or scale) was shown"
    assert b3_.usace_full(ug_("00062", "NAVD88", 0.18, 829.65, site="00000000")) is None and b3_.b_reservoir(ug_("00062", "NAVD88", 0.18, 829.65, site="00000000")) is None, "Corps target: a lake with no CWMS level must show nothing"
    ue_ = b3_.b_reservoir(ug_("00062", "NAVD88", 0.18, 829.65, {}))
    assert ue_ and "Unknown" in ue_["body"] and "seasonal target (" not in ue_["body"], "Corps target: CWMS empty or not read must say Unknown"
    ub_ = b3_.b_reservoir(ug_("00062", "NAVD88", 0.18, 829.65))
    assert "About 1.9 ft below the Corps seasonal target (831.7 ft today)." in ub_["body"] and "Bottom of operating pool" in ub_["body"] and "800.08 ft" in ub_["body"] and "full" not in ub_["body"].lower() and not ub_["amber"], "Corps target block: lead, bottom of operating pool or wording wrong"
    un_ = b3_.usace_full(dict(ug_("00062", "NAVD88", 0.18, 829.65), now=t0_ + datetime.timedelta(days=1)))
    assert abs(un_["top_raw"] - 831.376) < 1e-6, "Corps target: a day-old read still showed the read day's target as today"
    uc_ = b3_.usace_full(ug_("00062", "NAVD88", 0.18, 529.5, dict(up_, curve=[["2026-05-28T00:00:00Z", 552.0], ["2027-05-28T00:00:00Z", 552.0]])))
    assert isinstance(uc_, str) and "seasonal" in uc_, "Corps target: a level constant all year was shown as seasonal (Barren River Lake 2026-11-28)"
    assert isinstance(b3_.usace_full(ug_("00062", "NAVD88", 0.18, 829.65, dict(up_, curve=up_["curve"][:2]))), str), "Corps target: the curve was carried past its last point"
    assert isinstance(b3_.usace_full(ug_("00062", "NAVD88", 0.18, 829.65, {"fetched_at": up_["fetched_at"], "datum": "NGVD29", "top_ft": 831.6})), str), "Corps target: an old-shape cache (one value) was shown as today"
    assert b3_.curve_at([["2026-01-01T00:00:00Z", 1.0], ["2026-01-01T00:00:00Z", 2.0]], datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)) == 2.0, "Corps curve: a repeated point divided by zero"
    assert "At %s USGS read 829.65 ft above" % core_.tzl(t0_, zoneinfo.ZoneInfo("America/New_York")) in ub_["body"], "why the numbers differ: the reading carries no time"
    assert "1.00 ft below NAVD88" in b3_.why_differ(ug_("00062", "NAVD88", -1.0, 830.65), b3_.usace_full(ug_("00062", "NAVD88", -1.0, 830.65))) and "USGS read 829.65 ft on NAVD88" in b3_.why_differ(ug_("00062", "NAVD88", 0.0, 829.65), b3_.usace_full(ug_("00062", "NAVD88", 0.0, 829.65))), "why the numbers differ: below-zero or same-base gauge wording wrong"
    assert "USGS read 829.65 ft above its gauge zero, which USGS puts 0.18 ft above NAVD88. The Corps publishes its target as 831.65 ft on NGVD29. Both moved to NAVD88, they are 829.83 ft (lake) and 831.73 ft (target)." in ub_["body"], "why the numbers differ: a number, base or order is wrong"
    assert "Why the numbers differ" not in b3_.b_reservoir(ug_("00062", "NAVD88", 0.18, 829.65, site="02334400"))["body"], "why the numbers differ: shown outside the pilot lake"
    assert b3_.b_reservoir(dict(ug_("00062", "NAVD88", 0.18, 829.65), now=t0_ + datetime.timedelta(hours=80)))["amber"], "Corps target: a value older than STALE_H (72 h) was not marked stale"
    uo_ = b3_.b_reservoir(dict(ug_("00062", "NAVD88", 0.18, 829.65), now=t0_ + datetime.timedelta(days=8)))
    assert uo_ and "Unknown" in uo_["body"] and "seasonal target (" not in uo_["body"], "Corps target: a value past HIDE_H (7 days) still printed as today"
    js_ = {"location-levels": {"location-levels": [{"name": "Allatoona.Elev.Inst.0.Top of Conservation", "values": {"parameter": "Elev (ft NGVD29)", "segments": [{"interpolate": "true", "values": [[iso(ago(hours=-24)), 831.4], [iso(ago(hours=24)), 831.9114]]}]}},
                                                   {"name": "Allatoona.Elev.Inst.0.Bottom of Operating", "values": {"parameter": "Elev (ft NGVD29)", "segments": [{"values": [[iso(ago(minutes=5)), 800], [iso(ago(hours=-24)), 800]]}]}},
                                                   {"name": "Allatoona.Elev.Inst.0.Top of Conservation Zone 2", "values": {"parameter": "Elev (ft NGVD29)", "segments": [{"values": [[iso(ago(minutes=5)), 824.7]]}]}}]}}
    cl_ = collect.usace_levels(js_, "Allatoona")
    assert [v for _, v in cl_["top"][0]] == [831.9114, 831.4] and cl_["top"][1] == "NGVD29" and cl_["bottom"] == (800.0, "NGVD29"), "CWMS parse: zone 2 taken for the target, points out of order, or datum misread"
    js2_ = __import__("json").loads(__import__("json").dumps(js_).replace('"interpolate": "true"', '"interpolate": "false"'))
    j_ = __import__("json").dumps(js_)
    mv_ = __import__("json").loads(j_.replace("800]]", "799]]"))
    assert "bottom" not in collect.usace_levels(mv_, "Allatoona"), "CWMS parse: a moving bottom level was picked at a guess"
    nz_ = __import__("json").loads(j_.replace("+00:00", ""))
    sg2_ = __import__("json").loads(j_)
    sg2_["location-levels"]["location-levels"][0]["values"]["segments"] *= 2
    for bad_ in (js2_, nz_, sg2_, {"location-levels": {"location-levels": []}}, {"location-levels": {"location-levels": [dict(js_["location-levels"]["location-levels"][0], values={"parameter": "Elev (m)", "segments": [{"values": [["t", 253.4]]}]})]}}):
        try:
            collect.usace_levels(bad_, "Allatoona")
            raise AssertionError("CWMS parse: an empty reply or a parameter without unit ft and datum was accepted")
        except RuntimeError:
            pass
    lcg_ = lambda days: {"lake": True, "sg": [(t0_, 1039.66, {})], "rec": {"usbr_lc": {"days": days, "cap_af": 26120000, "cap_elev_ft": 1219.6}}}
    assert b3_.lc_day(lcg_({"2026-11-07": [1039.55, 6947000], "2026-11-08": [1039.66, 6954000]})) == ("2026-11-08", 1039.66, 6954000) and b3_.lc_day(lcg_({"2026-11-07": [1039.55, 6947000]})) == ("2026-11-07", 1039.55, 6947000), "Lake Mead storage: the matching day was not used, or a table one day behind RISE left storage Unknown (live 2026-11-09)"
    nw = datetime.datetime(2026, 11, 7, 18, tzinfo=datetime.timezone.utc)
    lk = lambda i, **k: dict({"full_name": "Lake %03d" % i, "short_name": "L%d" % i, "timestamp": "2026-11-07", "elevation": 677.15, "conservation_pool_elevation": 681.0, "percent_full": 93.5, "conservation_storage": 9.0, "conservation_capacity": 10.0}, **k)
    assert directory.lake_state_page({"rows": {str(i): lk(i) for i in range(49)}}, {}, nw) is None, "a TWDB file cut short (under 50 reservoirs) still made the Texas page"
    tx = directory.lake_state_page({"fetched_at": "2026-11-07T17:00:00Z", "rows": dict({str(i): lk(i) for i in range(60)}, dry=lk(98, full_name="Addicks Reservoir", percent_full=None, elevation=76.38, conservation_pool_elevation=67.5), late=lk(99, full_name="Lake Old", timestamp="2026-11-01"))}, {}, nw)
    assert "677.15 ft" in tx and "3.85 ft below full pool" in tx and "Addicks Reservoir</td><td class=\"r\">Unknown" in tx and "8.88 ft above" not in tx and "6 days old" in tx, "Texas lake page: a published elevation was rounded, a dry flood dam got a pool figure, or an old row hid its age"
    cm = lambda vid, fl, w, a, dist, **k: {"properties": dict({"field_visit_id": vid, "time": "2026-08-0%sT18:00:00+00:00" % vid, "channel_flow": str(fl), "channel_width": str(w), "channel_area": str(a), "channel_velocity": "2.1", "channel_location_distance": dist, "channel_location_direction": "Downstream", "channel_width_unit": "ft", "channel_area_unit": "ft^2", "channel_flow_unit": "ft^3/s"}, **k)}
    ch = collect.chan_rows([cm("1", 71000, 1690, 33600, "5000.00"), cm("1", 900, 300, 600, "5000.00"), cm("1", 72000, 1700, 34000, "5000.00", channel_name="Check"), cm("2", 255000, 1780, 59000, "64000.00"), cm("3", 50, 20, 30, ""), cm("4", 10, 5, 0, "0"), cm("5", 10, 5, 9, "0", channel_width_unit="m")])
    assert [(r[1], r[2], r[3]) for r in ch] == [(71000, 1690, 33600)], "depth: a measurement 12 mi away, a side channel, a blank distance, a zero area or metres got into the depth table (Louisville, Omaha 2026-11-09)"
    assert collect.nwps_cats({"flood": {"categories": {"action": {"stage": 0}, "minor": {"stage": 55.0}, "major": {"stage": -9999}, "moderate": {"stage": None}}}}) == {"minor": 55.0}, "NWS flood stage 0, -9999 or blank kept as a flood level"
    pe = collect.pegel_end([{"timestamp": "2026-11-09T05:00:00+01:00", "value": 141.0}, {"timestamp": "2026-11-09T05:15:00+01:00", "value": 144.0}], {"timestamp": "2026-11-09T04:15:00Z", "value": 146.0})
    assert [p["value"] for p in pe] == [141.0, 146.0], "pegelonline: the series' last point disagreed with the current measurement at the same time (Wuerzburg carried twice 2026-11-09)"
    real, asked = collect.retry_json, []  # PLAN limit 9: one PEGELONLINE call for every station's current reading and marks of a page
    try:
        collect.retry_json = lambda u, *a, **k: asked.append(u) or [{"shortname": "KÖLN"}, {"shortname": "Trier UP"}]
        b_ = collect.pegel_bulk("https://x/stations/", ["KÖLN", "Trier UP", "NOPE"])
        assert set(b_) == {"KÖLN", "Trier UP"} and len(asked) == 1 and "ids=K%C3%96LN,Trier%20UP,NOPE&" in asked[0] and asked[0].startswith("https://x/stations.json?"), "pegelonline bulk: not one call for the page, a name not quoted, or a station keyed wrongly: %s" % asked
        collect.retry_json = lambda u, *a, **k: (_ for _ in ()).throw(OSError("down"))
        assert collect.pegel_bulk("https://x/stations/", ["KÖLN"]) == {}, "pegelonline bulk: a failed call did not fall back to one call per station"
    finally:
        collect.retry_json = real
    from lib import blocks3
    G = {"rec": {"fieldmeas": {"fetched_at": "2026-11-09T00:00:00Z", "chan": [["2026-08-04T18:49:06+00:00", 71000.0, 1690.0, 33600.0, 2.11, 5000.0, "Downstream"], ["2025-08-14T15:00:00+00:00", 48000.0, 1680.0, 17300.0, 1.9, 3000.0, "Downstream"]]}}, "lv": 48100.0, "zone": zoneinfo.ZoneInfo("America/New_York")}
    h = blocks3.b_depth(G)["body"]
    assert "average depth of 19.9 ft" in h and "About 10 ft deep on average</b> at a flow like today's (48,100 cfs)" in h and "average depth of 10.3 ft" in h and "pools and the main channel are deeper" in h and "5,000 ft downstream" in h, "depth block: wrong area/width, nearest-flow pick or distance label"
    assert blocks3.b_depth(dict(G, rec={"fieldmeas": {"chan": []}})) is None and blocks3.b_depth(dict(G, rec={})) is None, "depth block shown with no measurement"
    from lib.core import tzl as tzl_
    ny_, U_ = zoneinfo.ZoneInfo("America/New_York"), datetime.timezone.utc
    tzl_ = (lambda f: lambda *a: f(*a).replace("\u00a0", " "))(tzl_)  # times use no-break spaces on the page
    assert (tzl_(datetime.datetime(2026, 11, 1, 5, 30, tzinfo=U_), ny_), tzl_(datetime.datetime(2026, 11, 1, 6, 30, tzinfo=U_), ny_), tzl_(datetime.datetime(2026, 3, 8, 7, 30, tzinfo=U_), ny_)) == ("Nov 1, 1:30 AM EDT", "Nov 1, 1:30 AM EST", "Mar 8, 3:30 AM EDT"), "time zone label wrong on a clock-change night (each reading must carry its own EDT/EST)"
    ac = {"rec": {"acis": {"fetched_at": "2026-11-09T02:00:00Z", "days": ["2026-11-%02d" % d for d in range(3, 10)], "stations": [{"name": "TEST STN", "km": 3.0, "vals": ["0.10", "0.00", "T", "0.00", "0.00", "0.20", "M"]}]}}, "now": datetime.datetime(2026, 11, 9, 3, tzinfo=datetime.timezone.utc), "zone": zoneinfo.ZoneInfo("America/Chicago")}
    assert "not reported" not in blocks3.b_acis(ac)["body"], "rain table: a US page after midnight UTC showed tomorrow as 'not reported' (review 2026-11-09)"
    rows, add, fixed = collect.merge_rows([dict(new, value="10500"), dict(new, time="t0", value="9")], [new, dict(new, time="t2")])
    assert {r["time"]: r["value"] for r in rows}["t1"] == "11000" and (add, fixed) == (1, 1), "a USGS correction to a reading we already had was dropped"
    assert collect.merge_rows([new], [dict(new)])[1:] == (0, 0), "an unchanged reading counted as a correction"
    late = dict(new, time="t3", value="12400")  # Animas 2026-11-03: latest-continuous kept 12,400 at a time the continuous series no longer had
    assert [r["value"] for r in collect.add_latest([new], [late, dict(new, value="99")])] == ["11000", "12400"], "the page lacks the latest reading the edge shows, or a latest value overrode a continuous correction"
    z = lambda prov, std, lon=-70, lat=55: collect.eccc_zone({"PROV_TERR_STATE_LOC": prov, "DATETIME_LST": "2026-01-01T00:00:00" + std}, lon, lat)
    assert (z("NU", "-05:00"), z("NU", "-06:00"), z("NU", "-07:00"), z("QC", "-04:00", -60, 51), z("QC", "-04:00", -61.8, 47.4), z("QC", "-05:00"), z("SK", "-07:00")) == ("America/Iqaluit", "America/Rankin_Inlet", "America/Cambridge_Bay", "America/Blanc-Sablon", "America/Halifax", "America/Toronto", "America/Edmonton"), "a Canadian station in a split province read the wrong time zone (Nunavut read Toronto, 2026-11-04)"
    calls, rec_, log_ = [], {"access": "old"}, []
    def dead():
        calls.append(1)
        raise TimeoutError("The read operation timed out")
    for _ in range(6):
        collect.run_source(rec_, "access", dead, log_)
    collect.run_source(rec_, "land", lambda: (_ for _ in ()).throw(OSError("HTTP Error 404: Not Found")), log_)
    assert len(calls) == collect.DOWN_AFTER and rec_["access"] == "old" and collect.DOWN.get("land", 0) == 0, "a dead source was asked at every gauge (32 of 33 release minutes, 2026-11-04), lost its previous value, or a 404 counted as down"
    collect.DOWN.clear()
    src = open(os.path.join(ROOT, "collect.py"), encoding="utf-8").read()
    assert "&last_modified=" in src[src.index("def fast_usgs"):src.index("SLOW_KEYS")], "the hourly fetch cannot see a correction to an older reading"
    assert "g.f[0] !== m[3]" in open(os.path.join(ROOT, "worker", "index.js"), encoding="utf-8").read(), "the edge cannot correct a reading of the same time"
    from lib import blocks2
    t0 = datetime.datetime(2026, 11, 2, 16, tzinfo=datetime.timezone.utc)
    G = {"lt": t0, "zone": datetime.timezone.utc, "now": t0 + datetime.timedelta(hours=7), "sg": [(t0, 11.51, None), (t0 + datetime.timedelta(hours=6), 12.58, None)]}
    b = blocks2.b_flow_behind(G)
    assert b and "1.07 ft higher" in b["body"] and "7 h" in b["body"], "flow ending in a flood was not said"
    assert not blocks2.flow_behind(dict(G, sg=G["sg"][:1])), "a current flow was called behind"
    import io, zipfile
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as zf:
        zf.writestr("x.geojson", json.dumps({"crs": {"properties": {"name": "EPSG:3857"}}, "features": [{"properties": {"DM": 2}, "geometry": {"type": "Polygon", "coordinates": [[[123.456, 234.567], [0, 0], [99, 0], [123.456, 234.567]]]}}]}))
    assert wx_mod.drought_map(b.getvalue())[0][2][0][0][1] != round(wx_mod.drought_map(b.getvalue())[0][2][0][0][1], 3), "drought coordinates were rounded: false gaps open in solid areas"
    row = lambda m, c: {"geometry": {"coordinates": [-123.0, 49.0]}, "properties": {"CLIMATE_IDENTIFIER": "A", "STATION_NAME": "A", "MONTH": m, "VALUE": 1.0, "PERIOD_BEGIN": 1981, "PERIOD_END": 2010, "YEAR_COUNT_NORMAL_PERIOD": c}}
    near = {"lat": 49.0, "lon": -123.0}
    real_json = collect.http_json
    try:
        collect.http_json = lambda *a, **k: {"features": [row(10, 1)]}
        assert collect.normals_canada(near) is None, "one October passed as a 30-year normal"
        collect.http_json = lambda *a, **k: {"features": [row(m, 30) for m in range(1, 13)]}
        assert collect.normals_canada(near)["temp"]["10"] == 1.0, "a real normal was refused"
    finally:
        collect.http_json = real_json
    beob = "\n".join(["surface observations;Parameter description;dry_bulb_temperature_at_2_meter_above_ground", "10628;Unit;C", "Datum;Uhrzeit;Temperatur", "03.11.26;02:00;---", "03.11.26;01:00;7,2"])
    assert wx_mod.dwd_obs(beob, "10628", [50, 8, "X"])["obs"]["temp_c"] == 7.2, "an empty newest DWD row hid the station's weather"
    from lib.hero import beyond
    row = [13, None, 398.2, None, 624.0, 1470.0, 2525.0, None, 4516.0, None]
    assert beyond(row, 9000)[0] == "above 90th" and "4,520 cfs" in beyond(row, 9000)[1] and beyond(row, 100)[0] == "below 10th" and beyond(row, 1000)[0] == "25th to 50th" and beyond([8, None, None, 337.0, 406.0, 692.0, 1130.0, 1280.0, None, None], 350)[0] == "20th to 25th", "a flood past the published percentiles read as no statistics"
    assert beyond([7, None, None, None, 3543.6, 3572.2, 3590.7, None, None, None], 3537.3, "ft")[0] == "below 25th", "a lake under the lowest published percentile (Powell: 25th) read as no statistics"
    import check as check_
    pg = lambda t: '<html><head><link rel="canonical" href="x"></head><body><h1>x</h1><main>%s</main></body></html>' % t
    assert not [b for b in check_.check_html(pg("Walla Walla River | Ro Ro Anlage | Paw Paw Tunnel Campsite | La Wis Wis Campground"), "x") if "doubled" in b], "a real place name with a doubled word failed the page"
    assert [b for b in check_.check_html(pg("the on on campground"), "x") if "doubled" in b], "a doubled word typo passed"
    _nq = '<section id="flood_impacts"><p>Columns Drive near the bridge..and Lakeview licensed areas inaccessible.</p></section>'  # fix list 2026-11-28: the NWS's own words, quoted
    assert not [b for b in check_.check_html(pg(_nq), "x") if "full stop" in b or "licen" in b] and [b for b in check_.check_html(pg("<p>near the bridge..and</p>"), "x") if "full stop" in b] and [b for b in check_.check_html(pg("<p>our licence</p>"), "x") if "licen" in b], "quoted NWS text failed the spelling rules, or our own '..' or 'licence' passed"
    assert check_.kind_of("danube/pfelling/index.html") in check_.CARRYABLE and check_.kind_of("river/x/y/index.html") in check_.CARRYABLE, "a failing world or gauge page stops the whole deploy instead of keeping its live copy"
    with tempfile.TemporaryDirectory() as t:
        nd, od = os.path.join(t, "next"), os.path.join(t, "dist")
        for p_, b_ in ((nd, {"/rhine/kaub/": {"at": "new"}, "/rhine/maxau/": {"at": "new"}}), (od, {"/rhine/kaub/": {"at": "old"}, "/rhine/maxau/": {"at": "old"}})):
            os.makedirs(p_)
            json.dump([], open(os.path.join(p_, "live-sites.json"), "w"))
            json.dump(b_, open(os.path.join(p_, "_built.json"), "w"))
        keep_root, check_.ROOT = check_.ROOT, t
        try:
            check_.keep_old_times(nd, ["rhine/kaub/index.html"])
        finally:
            check_.ROOT = keep_root
        assert json.load(open(os.path.join(nd, "_built.json"))) == {"/rhine/kaub/": {"at": "old"}, "/rhine/maxau/": {"at": "new"}}, "a carried world page read as just built, so the 6 h alarm never sees it"
    assert collect.nwm_due({}),"a gauge with no model forecast must be due"
    collect.NWM_EMPTY[0] = 3
    assert not collect.nwm_due({}), "an empty model service kept being called every gauge, stretching the run"
    collect.NWM_EMPTY[0] = 0
    z = collect.eccc_zone
    on = {"PROV_TERR_STATE_LOC": "ON", "DATETIME_LST": "2026-11-02T10:00:00-05:00"}
    assert z(dict(on, DATETIME_LST="2026-11-02T10:00:00-06:00"), -94.5) == "America/Winnipeg", "Kenora kept Toronto time"
    assert z(on, -79.4) == "America/Toronto", "Toronto lost its zone"
    assert z({"PROV_TERR_STATE_LOC": "NL", "DATETIME_LST": "2026-11-02T10:00:00-04:00"}, -60) == "America/Halifax", "Labrador kept Newfoundland time"
    assert z({"PROV_TERR_STATE_LOC": "BC"}, -116.9) == "America/Edmonton" and z({"PROV_TERR_STATE_LOC": "BC"}, -123) == "America/Vancouver", "BC split wrong"

    class Reply:
        def __init__(self, age, headers=None):
            self.headers = headers or {"Last-Modified": email.utils.format_datetime(age)}
        read = lambda self: b"file"
    real_open = collect.urllib.request.urlopen
    try:
        collect.urllib.request.urlopen = lambda *a, **k: Reply(ago(hours=5))
        try:
            collect.fresh_raw("http://x", 3)
            raise AssertionError("a frozen alert file passed as current")
        except RuntimeError:
            pass
        collect.urllib.request.urlopen = lambda *a, **k: Reply(ago(minutes=5))
        assert collect.fresh_raw("http://x", 3) == b"file", "a fresh alert file was refused"
        collect.urllib.request.urlopen = lambda *a, **k: Reply(None, {"x-rwl-usgs-remaining": "120"})
        assert collect.usgs_low() is True, "a nearly spent USGS key did not pause history"
        collect.urllib.request.urlopen = lambda *a, **k: Reply(None, {"x-rwl-usgs-remaining": "900"})
        assert collect.usgs_low() is False, "a healthy key paused history"
        collect.urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(OSError("down"))
        assert collect.usgs_low() is False, "a dead site paused history"
    finally:
        collect.urllib.request.urlopen = real_open

    st = [{"shortname": "W", "currentMeasurement": {"value": 1, "timestamp": ago(hours=1).isoformat()}},
          {"shortname": "WT", "unit": "C", "longname": "WASSERTEMPERATUR", "currentMeasurement": {"value": 9, "timestamp": ago(hours=2).isoformat()}},
          {"shortname": "LT", "unit": "C", "longname": "LUFTTEMPERATUR", "currentMeasurement": {"value": 5, "timestamp": ago(hours=30).isoformat()}}]
    got = collect.side_readings(st)
    assert list(got) == ["WT"] and got["WT"][3] == st[1]["currentMeasurement"]["timestamp"], "a side reading lost its time or outlived 24 h"

    base = {"name": "01AB", "cm": 1.0, "time": "2026-11-02T12:00:00Z", "series": [["2026-11-02T12:00:00Z", 1.0]], "lat": 50.0, "lon": -100.0, "unit": "m", "zone": "America/Winnipeg", "months": {"11": [100.0] * 40 + [0.5, 0.8, 0.9, 1.0, 1.0, 1.0, 1.1, 1.2, 1.5, 2.0] * 2}}
    assert world.canada_label(base, datetime.datetime(2026, 11, 2))[0] == "Normal", "an old datum made today read Low"
    assert "Agency flag on this reading: Ice" in world.to_rec({"feed": "eccc", "river": "X", "slug": "x"}, dict(base, flag="Ice"))["feed"]["label_note"], "an ice flag did not reach the page"

    from lib import coverage, wx
    from lib import core as _core
    _n = "7 days: Source: A. Shaded band: x to y. Flow in cfs. 30 days: Source: B. Shaded band: x to y. Flow in cfs."
    assert _core.say_once(_n) == "7 days: Source: A. Shaded band: x to y. Flow in cfs. 30 days: Source: B.", _core.say_once(_n)
    import csv as _csv
    from lib import page as _pg
    _cs = {r["state"] for r in _csv.DictReader(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "coasts.csv"), encoding="utf-8"))}
    assert _cs <= set(_pg.BEACH_WATER), "coast state(s) with no beach-water program link: %s" % sorted(_cs - set(_pg.BEACH_WATER))
    from lib import blocks3 as _b3
    _now = datetime.datetime(2026, 11, 11, 18, tzinfo=datetime.timezone.utc)
    _aq = lambda cat: _b3.b_air_quality({"rec": {"airnow": {"fetched_at": "2026-11-11T18:00:00+00:00", "rows": [{"date": "2026-11-11", "hour": "17:00", "aqi": 60, "category": cat, "pollutant": "OZONE", "site": "X", "agency": "A"}]}}, "zone": datetime.timezone.utc, "now": _now})["body"]
    assert 'background:#ffff00' in _aq("Moderate") and "<i " not in _aq("Not a category").split('class="aq">')[1][:4], "AQI dot missing, or a dot guessed for an unknown category"
    square = [[1, [0, 2, 0, 2], [[[0, 0], [0, 2], [2, 2], [2, 0], [0, 0]]]], [3, [0.5, 1, 0.5, 1], [[[0.5, 0.5], [0.5, 1], [1, 1], [1, 0.5], [0.5, 0.5]]]]]
    assert wx.drought_at(0.7, 0.7, square) == 3 and wx.drought_at(1.5, 1.5, square) == 1 and wx.drought_at(3, 3, square) is None, "drought class wrong"
    assert world.metric("<td>2.3 mi</td>") == "<td>3.7 km</td>", "a decimal distance broke"
    with tempfile.TemporaryDirectory() as d:
        for i in range(20):
            os.makedirs(os.path.join(d, "river", str(i)))
            open(os.path.join(d, "river", str(i), "index.html"), "w").write('"BreadcrumbList"<div class="hero hero2"><section data-g="now" class="card blk" data-f="x" id="%s"></section>' % ("a" if i < 5 else "b"))
            os.makedirs(os.path.join(d, "embed", "river", str(i)))
            open(os.path.join(d, "embed", "river", str(i), "index.html"), "w").write('<div class="hero hero2">')
        got = coverage.scan(d, {"best": {"US": {"a": 0.9}}})
        assert "Germany" not in got["shares"], "embed panels were counted as German gauge pages"
        assert got["shares"]["US"]["blocks"]["a"] == 0.25 and "US a" in got["drops"][0], "a block vanishing across pages went unseen"
        assert not coverage.scan(d, {"best": {"US": {"a": 0.25}}})["drops"], "a steady block alarmed"
        assert not coverage.scan(d, {"best": {"US": {"a": 0.4}}})["drops"], "a block that comes and goes with the weather alarmed"
        assert not coverage.scan(d, {"best": {"US": {"a": 0.57}}})["drops"], "alerts that end with the weather alarmed"

    far = dict(base, name="F", lat=60.0, then=1.0)
    near = dict(base, name="N", lat=50.3, then=1.0)
    got = world.along({"flat": True, "feed": "eccc", "slug": "x"}, base, [base, far, near])
    assert [g[1] for g in got] == ["N"] and got[0][0] == "Nearby", "a far gauge read as nearby"


    real = world.page, world.missing, world.os.path.exists, world.GATE
    p = {"slug": "x", "gauge_pages": ["01AB"], "river": "X"}
    try:
        world.page, world.missing, world.GATE = lambda *a, **k: ("/u/", "<html>"), lambda h, r: ["alerts"], True
        world.os.path.exists = lambda q: False
        world.missing, world.GAPS = lambda h, r: [], {}
        world.choose([(p, {"rows": [base]})], None)
        assert world.GAPS.get("01AB") == ["flood warning note"], "a world page without the flood line passed"
        world.missing = lambda h, r: ["alerts"]
        assert world.choose([(p, {"rows": [base]})], None)["x"] == set(), "a new gauge with a gap was not held"
        world.os.path.exists = lambda q: True
        assert world.choose([(p, {"rows": [base]})], None)["x"] == {"01AB"}, "an outage pulled a live page"
        world.missing, world.page = lambda h, r: [], lambda *a, **k: ("/u/", "<html data-flood>")
        two = dict(p, gauge_pages=["01AB", "02CD"])
        assert world.choose([(two, {"rows": [base, dict(base, name="02CD")]})], None)["x"] == {"01AB"} and "same address" in world.THIN["02CD"][0], "two gauges whose titles slug alike both published to one address"
    finally:
        world.page, world.missing, world.os.path.exists, world.GATE = real

    england(ago)
    england_page()

    class Later(datetime.date):
        @classmethod
        def today(cls):
            return cls(2028, 1, 5)
    keep = collect.CACHE, collect.http_raw, collect.datetime
    with tempfile.TemporaryDirectory() as d:
        try:
            collect.CACHE, collect.datetime = d, types.SimpleNamespace(date=Later)
            def raw(url, timeout=0):
                if "2026" in url:
                    return b'{"g": {"2026-11-02": [2, 9]}}'
                raise collect.urllib.error.HTTPError(url, 404, "gone", {}, None)
            collect.http_raw = raw
            collect.archive({"slug": "rhine"}, [])
            assert json.load(open(os.path.join(d, "_archive-rhine-2026.json")))["g"], "a lost cache dropped a past year"
            assert json.load(open(os.path.join(d, "_archive-rhine-2027.json"))) == {}, "a year never archived did not stay empty"
        finally:
            collect.CACHE, collect.http_raw, collect.datetime = keep
    # full audit 2026-11-10 (tools/full_audit_last.md items 2-5, 7, 8, 10, 11, 15): synthetic US gauges through the real ctx and hero
    import math as m_, re as r_
    n0 = datetime.datetime.now(datetime.timezone.utc).replace(second=0, microsecond=0)
    n0 -= datetime.timedelta(minutes=n0.minute % 15)
    rw = lambda code, f, unit: [{"parameter_code": code, "time": (n0 - datetime.timedelta(minutes=15 * k)).isoformat(), "value": "%.3f" % f(k), "unit_of_measure": unit} for k in range(8 * 96)]
    def mk(flow, stage, extra=None, row=None, codes=()):
        rec = dict({"site": "1", "lat": 46.0, "lon": -122.0, "tz": "America/Los_Angeles", "usgs": {"rows": (rw("00060", flow, "ft^3/s") if flow else []) + rw("62614" if (row or {}).get("lake") else "00065", stage, "ft") + [x for c in codes for x in rw(*c)], "truncated": []}}, **(extra or {}))
        return render.ctx("1", dict({"river": "Test River", "place": "Kosmos", "state": "WA", "raw_name": "TEST RIVER NEAR KOSMOS, WA", "dashboard_url": "/river/t/k/", "hub_url": "/river/t/"}, **(row or {})), rec, n0)
    tides = {"tides": {"station": "9440000", "name": "Somewhere", "mi": 30, "fetched_at": n0.isoformat(), "rows": [{"t": (n0 + datetime.timedelta(hours=hh)).strftime("%Y-%m-%d %H:%M"), "v": 5.0, "type": "H"} for hh in (2, 14)]}}
    pulse = lambda k: 3000 if ((k // 4) % 24) in (6, 7, 8, 16, 17, 18, 19) else 800  # a dam's two releases a day (Cowlitz at Kosmos: osc True, lib/wx.py tidal False on live USGS data 2026-11-10)
    dam = mk(pulse, lambda k: pulse(k) / 600, tides)
    tide = mk(lambda k: 5000 + 3000 * m_.sin(2 * m_.pi * k * 15 / 745.2), lambda k: 5 + 2 * m_.sin(2 * m_.pi * k * 15 / 745.2), tides)
    assert dam["osc"] and not dam["tidal"] and render.b3.b_tides(dam) is None and "Tidal reach" not in render.hero(dam, None) and tide["tidal"], "audit #2: a dam's daily release cycle near a tide station read as tidal with a tide table (Cowlitz at Kosmos), or a 12.4 h tide did not read as tidal"
    rows_ = [[(datetime.date.today() - datetime.timedelta(days=3 + i)).isoformat(), 100.0 + i] for i in range(3700, -1, -1)]
    my_ = collect.multiyear(rows_)
    tdy = datetime.date.today()
    lyd = tdy.replace(year=tdy.year - 1, day=28) if (tdy.month, tdy.day) == (2, 29) else tdy.replace(year=tdy.year - 1)
    assert my_ and lyd.isoformat() in my_["ly"], "audit #3: the daily window stops last year at this year's newest daily mean, not at today's date"
    d3 = dam["ldate"]
    ly3 = d3.replace(year=d3.year - 1, day=28) if (d3.month, d3.day) == (2, 29) else d3.replace(year=d3.year - 1)
    G3 = dict(dam, rec=dict(dam["rec"], multiyear={"as_of": (d3 - datetime.timedelta(days=6)).isoformat(), "span": 50, "series": {str(ly3.year): [111.0] * 50}, "ly": {ly3.isoformat(): 2280.0, (ly3 - datetime.timedelta(days=6)).isoformat(): 111.0}}))
    assert render.last_year_flow(G3) == (2280.0, "%s, %d" % (render.md(ly3), ly3.year)) and "newest daily mean USGS has published" not in render.hero(G3, None), "audit #3: last year's value taken from another day (Nehalem: Nov 4 for Nov 10), or the false 'newest USGS has published' line is back"
    assert render.last_year_flow(dict(G3, rec=dict(G3["rec"], multiyear=dict(G3["rec"]["multiyear"], ly={})))) is None, "audit #3: a missing last-year day was filled from another date"
    lake_row = {"lake": "1", "river": "Lake Lanier", "place": "Buford Dam"}
    h4 = render.hero(mk(None, lambda k: 1062.4, row=lake_row, codes=[("72036", lambda k: 1643, "Kacre-ft")]), None)
    assert r_.search(r'<p class="answer"[^>]*><span class="a1 dv">Level 1062\.40 ft</span>', h4), "summary: a lake's answer line opened without its own level (fresh check 2026-11-19)"
    assert "1,643,000" in h4 and "publishes no storage" not in h4 and r_.findall(r'<div class="tile (\w+)', h4)[:2] == ["stage", "flow"], "audit #4 (and owner 2026-11-18, level first): USGS storage published as 72036 (thousand acre-ft) not read; the page said USGS publishes none (Lanier, Allatoona)"
    h8 = render.hero(mk(None, lambda k: 1062.4, row=lake_row), None)
    assert r_.findall(r'<div class="tile (\w+)', h8)[0] == "stage" and "publishes no storage" in h8 and r_.search(r'class="tile wtemp[^"]*">(?:(?!</div>).)*<b>Unknown</b>', h8, r_.S), "audit #8: an empty storage tile leads the lake page, or a missing water temperature has no word"
    G5 = dict(dam, sg=[(n0, 1.69, {"unit_of_measure": "ft"})], rec=dict(dam["rec"], nwps={"lid": "BAXG1", "name": "Baxley", "stage_units": "ft", "categories": {"action": 72.5, "minor": 74.5}, "obs_stage": {"t": n0.isoformat(), "v": 63.2}}))
    assert "11.0 ft on the USGS gauge scale" in render.next_impact(G5), "audit #5: an NWS stage shown beside a USGS gage height on another zero point without the conversion (Baxley 1.66 vs 72.5 ft)"
    ni0 = render.next_impact(dict(G5, rec=dict(G5["rec"], nwps=dict(G5["rec"]["nwps"], obs_stage=None))))
    assert "above" not in ni0 and "Unknown" in ni0, "audit #5: with no NWS reading to compare zero points, a distance from the USGS reading to an NWS stage was printed"
    md7 = n0.astimezone(zoneinfo.ZoneInfo("America/Los_Angeles")).date().isoformat()[5:10]
    G7 = mk(lambda k: 500, lambda k: 2.0, {"stats": {md7: [40, 100, 200, 300, 400, 800, 1500, 1800, 2500, 3000]}, "streamcat": {"vals": {"damdensws": 0.1}}}, row={"drainage_sqmi": "1000"})
    h7 = render.hero(G7, None)
    assert r_.match(r'<p class="status dv w3">The river here is typical for \w+ \d+ and steady\.</p><p class="answer"', h7), "audit #7: no plain status sentence above the answer strip"
    assert "About 259 dams upstream (our estimate: EPA StreamCat" in h7, "audit #11: the dams-upstream count does not name EPA StreamCat or say it is our arithmetic"
    hl_ = lambda hh, v, k: [(n0 + datetime.timedelta(hours=hh)).isoformat(), v, k]
    cst = mk(None, lambda k: 3.2, {"coops": {"fetched_at": n0.isoformat(), "pred": [[(n0 + datetime.timedelta(minutes=6 * i)).isoformat(), 4.0] for i in range(-10, 240)], "hilo": [hl_(-1, 8.0, "H"), hl_(5, 1.0, "L"), hl_(11, 9.1, "H")]}},
             row={"coast": "1", "river": "Astoria", "place": "Astoria", "state": "OR"}, codes=[("MLLW", lambda k: 3.2, "ft")])
    sc = render.b2.b_stage_chart(cst)["source"]
    assert "NOAA CO-OPS predicted tide" in sc and "National Weather Service forecast point" not in sc, "audit #10: the coast chart source names a blank NWS forecast point for NOAA's predicted tide"
    nt = r_.search(r'data-tide="([^"|]+)\|[^"]*" data-tides="([^"]*)">(\w+)', render.hero(cst, None))
    assert nt and render.parse_t(nt.group(1)) > n0 and nt.group(3) == "Low" and nt.group(2).count(";") == 1 and "data-tides" in render.TIDE_JS, "audit #15: the next tide is not after the build time, or the tile carries no tide list for the browser to step forward"
    assert "No NOAA tide prediction after this page was built" in render.hero(dict(cst, rec=dict(cst["rec"], coops=dict(cst["rec"]["coops"], hilo=[hl_(-1, 8.0, "H")]))), None), "audit #15: no future tide prediction did not say so"
    world_hub()
    nid_facts()


def world_hub():
    """PLAN 'Every page its own' item 4: a world hub carries data of its own (km order, one chart, warnings, BfG forecast highs) from rows already in cache."""
    from lib.directory import world_page
    nw = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    iso = lambda h: (nw - datetime.timedelta(hours=h)).isoformat()
    ser = lambda base: [[iso(h), base + h % 5] for h in range(168, -1, -1)]
    wxok = {"alerts": [], "fetched_at": iso(1)}
    g = lambda name, km, **k: dict({"name": name, "km": km, "cm": 200.0, "then": 190.0, "time": iso(1), "state": "normal", "series": ser(200), "wx": wxok}, **k)
    # Danube: km counts from the mouth, so it falls downstream; the list starts upstream, its middle out of order
    rows = [g("ULM", 2586.0, wx={"abroad": True}), g("KELHEIM", 2414.0, fc={"at": iso(2), "pts": [[iso(-6), 250.0, "forecast"], [iso(-30), 270.0, "estimate"]]}), g("INGOLSTADT", 2458.0),
            g("REGENSBURG", 2379.0, time=iso(30)), g("HOFKIRCHEN", 2256.0), g("STRAUBING", 2321.0),
            g("PASSAU", 2225.0, wx={"alerts": [{"event": "Frost", "ends": (nw + datetime.timedelta(hours=6)).isoformat()}], "fetched_at": iso(1)})]
    page = {"slug": "danube", "river": "Danube", "lead": "Official gauges, upstream to downstream."}
    h = world_page(page, {"fetched_at": iso(1), "rows": rows}, nw, ())
    order = [n.title() for n in ("ULM", "INGOLSTADT", "KELHEIM", "REGENSBURG", "STRAUBING", "HOFKIRCHEN", "PASSAU")]
    assert [h.index(">%s<" % n) for n in order] == sorted(h.index(">%s<" % n) for n in order) and "by the agency's river kilometre" in h, "world hub: Danube not upstream to downstream by km (km falls downstream)"
    chart = h[h.index('id="world_level_chart"'):h.index("</section>", h.index('id="world_level_chart"'))]
    assert chart.count('<polyline') == 8 and "4 of 6 reporting gauges" in chart and "Regensburg" not in chart and "Ulm" in chart and "Passau" in chart, "world hub: chart not capped at 4 evenly spaced reporting lines, or a gauge not reporting drawn"
    assert "Not reporting" in h and ">Regensburg<" in h, "world hub: a gauge not reporting is not named in the table"
    al = h[h.index('id="world_alerts"'):]
    assert "Frost" in al and "Ulm (outside Germany" in al and "DWD" in al, "world hub: a DWD warning in force, or a gauge DWD does not cover, not said"
    fc = h[h.index('id="world_forecast"'):]
    assert "270 cm" in fc and "(estimate)" in fc and "8.9 ft" in fc and "other 6 gauges" in fc, "world hub: BfG forecast high, its estimate flag or the count without a forecast wrong"
    # feed down: every check stale, so the warnings section hides; the gauge list stays
    down = world_page(page, {"fetched_at": iso(1), "rows": [dict(r, wx={}) for r in rows]}, nw, ())
    assert 'id="world_alerts"' not in down and 'id="world_gauges"' in down, "world hub: a dead warnings feed showed a section (or 'none'), or the gauge list was lost"
    # one gauge: no chart, the gauge page has its own
    one = world_page(page, {"fetched_at": iso(1), "rows": rows[:1]}, nw, ())
    assert 'id="world_level_chart"' not in one and "Listed upstream" not in one, "world hub: one gauge drew a chart or claimed an order"
    # a country hub with mixed units: each in its own unit plus feet, no chart across different rivers and zero points, none in force said once
    ca = {"slug": "canada", "river": "Canada", "lead": "Official gauges.", "feed": "eccc", "flat": True}
    c = world_page(ca, {"fetched_at": iso(1), "rows": [g("01AB", 0, cm=1.25, then=1.2, unit="m", zone="America/Toronto"), g("02CD", 0, cm=125.0, zone="America/Toronto")]}, nw, ())
    assert "1.25 m" in c and "4.1 ft" in c and "125 cm" in c and 'id="world_level_chart"' not in c and "No Environment Canada weather alert in force" in c and "provincial flood forecasting centres" in c, "world hub: mixed units, a cross-river chart, or Canada's no-alert line wrong"


def england(ago):
    """England (feed ea): a tide never reads as a river, a cut-short warning list is Unknown, the label is the agency's normal range, a warning reaches only gauges inside its area,
    and a country without every proof adds no gauge and fails no gate."""
    import math
    stamp = lambda m: (ago(minutes=m)).strftime("%Y-%m-%dT%H:%M:00Z")
    tide = [[stamp(15 * i), 2 + 1.5 * math.sin(2 * math.pi * i * 15 / 745)] for i in range(700, -1, -1)]
    river = [[stamp(15 * i), 1 + 0.001 * (700 - i) + 0.02 * math.sin(i)] for i in range(700, -1, -1)]
    assert wx_mod.tidal(tide) is True and wx_mod.tidal(river) is False and wx_mod.tidal(river[:50]) is None, "a tide read as a river, or a river as a tide"
    stage = {"parameter": "level", "qualifier": "Stage", "unitName": "mASD", "notation": "S-level-stage-i-15_min-mASD", "latestReading": {"dateTime": stamp(0)}}
    station = lambda ms, lo=1.0, hi=3.0: {"items": {"label": "Colwick", "riverName": "River Trent", "lat": 52.95, "long": -1.08, "RLOIid": "2102", "measures": ms,
                                                    "stageScale": {"typicalRangeLow": lo, "typicalRangeHigh": hi, "maxOnRecord": {"value": 5.5, "dateTime": "2000-11-08T12:30:00"}, "minOnRecord": {"value": 0.7}}}}
    asked = []

    def fake(series, ms):
        def get(url, *a, **k):
            asked.append(url)
            if "/readings" in url:
                return {"items": [{"measure": "x/" + stage["notation"], "dateTime": t, "value": v} for t, v in series[::-1]]}
            return station(ms)
        return get
    real = collect.http_json
    try:
        collect.http_json = fake(river, [stage, {"qualifier": "Tidal Level", "unitName": "mAOD", "parameter": "level"}])
        got = collect.fetch_ea("S", None)
        assert got.get("tidal") and not any("/readings" in u for u in asked), "a station with a tidal measure was read as a river"
        collect.http_json = fake(tide, [stage])
        assert collect.fetch_ea("S", None).get("tidal") and not world.ready(collect.fetch_ea("S", {"tidal": True})), "a level that moves with the tide reached a page"
        for v, word in ((0.5, "low"), (2.0, "normal"), (3.5, "high")):
            collect.http_json = fake(river[:-1] + [[river[-1][0], v]], [stage])
            got = collect.fetch_ea("S", None)
            assert got["state"] == word and got["marks"] == {"TRL": 1.0, "TRH": 3.0, "HHW": 5.5} and got["mark_dates"] == {"HHW": "2000-11-08"}, "label or marks not the agency's normal range and dated records: %s" % got["state"]
        assert "Environment Agency label, against its normal range for this gauge, 1.00 m to 3.00 m" in world.to_rec({"feed": "ea", "river": "England", "slug": "england"}, got)["feed"]["label_note"], "the label note does not say whose range"
    finally:
        collect.http_json = real
    square = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[-2, 52], [0, 52], [0, 54], [-2, 54], [-2, 52]]]}}]}
    warn = {"floodAreaID": "A", "severityLevel": 2, "severity": "Flood warning", "description": "River Trent at Colwick", "message": "Flooding is expected."}
    floods = wx_mod.ea_floods({"meta": {}, "items": [warn, dict(warn, floodAreaID="B", severityLevel=4)]})
    assert [f["floodAreaID"] for f in floods] == ["A"], "a warning no longer in force was kept"
    al = wx_mod.ea_alerts(floods, {"A": wx_mod.ea_rings(square)})
    assert [a["event"] for a in wx_mod.alerts_at(52.95, -1.08, al)] == ["Flood warning"] and wx_mod.alerts_at(51.5, -0.1, al) == [], "a warning missed the gauge inside its area, or reached one outside"
    tri = wx_mod.ea_alerts(floods, {"A": [[(52, -2), (54, -2), (54, 0)]]})
    assert wx_mod.alerts_at(53.9, -1.9, tri, collect.EA_NEAR_M) and not wx_mod.alerts_at(52.2, -0.2, tri, collect.EA_NEAR_M), "a gauge inside the area's box but 20 km outside its shape got the warning"
    bank = wx_mod.ea_alerts(floods, {"A": [[(52.9530, -1.0790), (52.9530, -1.0780), (52.9540, -1.0780), (52.9540, -1.0790)]]})  # a bank area 33 m north of the gauge, the channel left out
    assert wx_mod.alerts_at(52.9527, -1.0785, bank, collect.EA_NEAR_M) and not wx_mod.alerts_at(52.9527, -1.0785, bank) and not wx_mod.alerts_at(52.9400, -1.0785, bank, collect.EA_NEAR_M), "a warning for the bank missed the gauge in the channel, or reached one 1.4 km off"
    assert all(("within %d m" % collect.EA_NEAR_M) in t for t in (world.FEEDS["ea"]["flood_line"], dict(world.FEEDS["ea"]["swap"])["Source: Environment Agency alerts for the gauge location"])), "the page states another distance than the code tests"
    assert wx_mod.ea_floods({"meta": {"limit": 2}, "items": [warn, warn]}) is None and wx_mod.ea_floods({"meta": {}}) is None, "a cut-short warning list read as complete"
    assert wx_mod.ea_alerts(floods, {}) is None, "a warning area with no shape read as no warning"
    w = {"alerts": [{"event": "old"}], "fetched_at": "2026-11-01T00:00:00+00:00"}
    try:
        collect.http_json = lambda *a, **k: {"meta": {"limit": 500}, "items": [warn] * 500}
        collect.wx_england({"lat": 52.95, "lon": -1.08}, w, {})
    finally:
        collect.http_json = real
    assert w["fetched_at"] == "2026-11-01T00:00:00+00:00" and w["no_weather"], "a cut-short list refreshed the alert time, so the page could say none"
    hp = [{"slug": "x", "stations": ["A", "B"], "gauge_pages": ["A", "B"]}]
    assert world.drop_held(hp, {"A": ["thin"]}, "2026-11-01") == [] and hp[0]["held"] == {"A": "2026-11-01"}, "a first hold was not dated"
    assert world.drop_held(hp, {"A": ["thin"]}, "2026-11-07") == [] and world.drop_held(hp, None, "2026-12-01") == [], "a gauge dropped before 7 days, or on an unread status"
    assert world.drop_held(hp, {"A": ["thin"]}, "2026-11-08") == ["A"] and hp[0]["gauge_pages"] == ["B"] == hp[0]["stations"] and "thin" in hp[0]["dropped"]["A"] and "held" not in hp[0], "a gauge held 7 days kept its slot, or lost its reason"
    hp = [{"slug": "x", "gauge_pages": ["A"], "held": {"A": "2026-10-01"}}]
    assert world.drop_held(hp, {}, "2026-11-08") == [] and "held" not in hp[0], "a gauge that healed kept its old hold date"
    pages = [{"slug": "england", "feed": "ea", "gauge_pages": []}, {"slug": "rhine", "gauge_pages": ["KAUB"]}]
    unproven =dict(world.PROVED, ea={"reading": "seen on live data 2026-11-03"})
    assert world.listing(pages) == ["pegelonline"] and not world.proof_faults(world.listing(pages), unproven), "a country with no gauge page failed the proof gate"
    assert world.proof_faults(world.listing([dict(pages[0], gauge_pages=["4009"])]), unproven), "a country with a gauge page passed without every proof"
    keep, cache = world.PROVED, (collect.CACHE, world.common.CACHE, collect.http_raw)
    with tempfile.TemporaryDirectory() as d:
        try:
            collect.CACHE = world.common.CACHE = d  # never this machine's or the cloud's own proof
            collect.http_raw = lambda *a, **k: (_ for _ in ()).throw(collect.urllib.error.HTTPError("x", 404, "none yet", {}, None))
            world.PROVED = unproven
            assert world.room("ea", pages, {}) == 0, "a country without every proof had room to add gauges"
            no_alert = {k: "seen on live data, fixture" for k in world.PROOFS if k != "alerts"}
            assert not world.proof_faults(["ea"], {"ea": no_alert}) and world.proof_faults(["eccc"], {"eccc": no_alert}), "England needed an alert proof to ship, or another country shipped without one"
            world.PROVED = dict(keep, ea={k: "seen on live data, fixture" for k in world.PROOFS})
            assert world.room("ea", [dict(pages[0], gauge_pages=[])], {}) == 2, "a country with no page yet opened more than 2 a day"
            assert world.room("ea", pages, {}) > 0 and world.room("ea", [dict(pages[0], gauge_pages=list(range(25)))], {}) > 0, "a country cap is back"
            assert world.room("ea", [dict(pages[0], gauge_pages=["4009"])], {"4009": ["thin"]}) == 0 and world.room("ea", pages, None) == 0, "a country whose every page is thin, or an unread live status, still added gauges"
            world.PROVED = dict(keep, ea=dict(keep["ea"], alerts=""))
            probe(warn, square, pages)
            assert world.recorded([dict(pages[0], proof={"alerts": "carried by the release that listed the first gauge"})])["ea"] and not world.proof_faults(["ea"], world.proved([dict(pages[0], proof={"alerts": "carried by the release that listed the first gauge"})])), "a proof committed in world-pages.json was not read once the cache was lost"
        finally:
            world.PROVED = keep
            collect.CACHE, world.common.CACHE, collect.http_raw = cache


def england_page():
    """An England page before and after a live warning proves the point test, the rain tile in its four states, and the thin floor (owner 2026-11-03)."""
    import re as re_
    now = datetime.datetime.now(datetime.timezone.utc)
    iso = lambda m: (now - datetime.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:00Z")
    r = {"name": "4009", "title": "River Trent at Colwick", "lat": 52.95, "lon": -1.08, "unit": "m", "zone": "Europe/London", "cm": 1.2, "time": iso(5), "then": 1.1, "state": "normal", "range": [0.5, 2.0], "marks": {"TRL": 0.5, "TRH": 2.0},
         "series": [[iso(5 + 15 * i), 1.2 - 0.001 * i] for i in range(200, -1, -1)], "ea": {"flow": None}, "wx": {"fetched_at": now.isoformat(), "alerts": [], "no_weather": "Met Office data needs a key we do not hold"}}
    p = {"slug": "fixture-england", "river": "England", "flat": True, "feed": "ea"}
    sec = lambda h, i: re_.sub(r"<[^>]+>", " ", re_.search(r'<section[^>]*id="%s".*?</section>' % i, h, re_.S).group(0))
    tile = lambda h: re_.sub(r"<[^>]+>", " ", re_.search(r'<div class="tile rain[^"]*">.*?</div>', h, re_.S).group(0))
    keep = (collect.CACHE, world.common.CACHE)
    with tempfile.TemporaryDirectory() as d:
        try:
            collect.CACHE = world.common.CACHE = d  # no proof on file: never this machine's or the cloud's
            h = world.page(p, r, now)[1]
            al = sec(h, "alerts")
            assert "Unknown" in al and "check-for-flooding.service.gov.uk/alerts-and-warnings" in h.split('id="alerts"', 1)[1].split("</section>", 1)[0], "an unproven England alert block is not Unknown with the GOV.UK link"
            assert not re_.search(r"No (active |Environment Agency )?flood warning|No flood warnings in force|No active|could not be loaded|were returned", re_.sub(r"<[^>]+>", " ", h)), "an unproven England page said there are no warnings, or that alerts failed to load"
            assert not re_.search(r"\bnone\b", re_.sub(r"<[^>]+>", " ", world.EA_UNPROVEN_LINE + "".join(b for _, b in world.EA_UNPROVEN)), re_.I), "unproven England warning text says none, read as no warnings"
            assert "Flood warnings: Unknown on this page" in h and "within 150 m" not in h,"the flood line claims a check that is not proven"
            h2 = world.page(dict(p, proof={"alerts": "Environment Agency Flood warning (level 2), fixture"}), r, now)[1]
            assert "No Environment Agency flood warning or flood alert is in force for an area that holds this gauge" in h2 and "Flood warnings: Unknown" not in h2, "a proven England page lost its normal alert answer"
        finally:
            collect.CACHE, world.common.CACHE = keep
    assert "Unknown" in tile(h) and "No Environment Agency rain gauge read" in tile(h), "rain never collected did not say Unknown"
    for g, want in (({"station": "E7050", "km": 3.24, "mm": 4.6, "to": iso(30)}, ("4.6 mm", "E7050, 3.2 km away", "24 h to")),
                    ({"station": "E7050", "km": 3.2, "mm": 0.0, "to": iso(30)}, ("0.0 mm",)),
                    ({"station": "E7050", "km": 3.2, "mm": 4.6, "to": iso(8 * 60)}, ("Unknown", "Old value: 4.6 mm")),
                    ({"station": "E7050", "km": 3.2, "mm": None, "why": "90 of the 96 readings of the 24 h to its last one"}, ("Unknown", "90 of the 96")),
                    ({"why": "No Environment Agency rain gauge within 15 km"}, ("Unknown", "within 15 km"))):
        t = tile(world.page(p, dict(r, wx=dict(r["wx"], ea_rain=g)), now)[1])
        assert all(w in re_.sub(r"\s+", " ", t) for w in want) and ("Unknown" in want or "Unknown" not in t), "rain tile wrong for %s: %s" % (g, t[:200])
    day = {(now - datetime.timedelta(minutes=15 * i)).strftime("%Y-%m-%dT%H:%M:00Z"): 0.2 for i in range(100)}
    assert wx_mod.rain_total(day, 900)[0] == round(96 * 0.2, 1), "a 24 h total did not add exactly the 96 readings of its day"
    assert wx_mod.rain_total(dict(list(day.items())[:95]), 900)[0] is None and wx_mod.rain_total(dict(day, **{max(day): None}), 900)[0] is None and wx_mod.rain_total({}, 900)[0] is None, "a missing reading or no readings read as a total"
    row = lambda d, v, c="Complete", q="Good": {"date": d, "value": str(v), "completeness": c, "quality": q}
    lows = [row("%d-11-03" % y, 0.5 + y % 3) for y in range(2005, 2026)] + [row("2010-11-03", 0.1), row("2011-11-03", -9, q="Suspect"), row("2012-11-03", -9, c="Incomplete")] + [row((datetime.date(2020, 1, 1) + datetime.timedelta(i)).isoformat(), 0.7) for i in range(366)]
    highs = [dict(x, value=str(float(x["value"]) + 1)) for x in lows if x["value"] != "-9"]
    got = wx_mod.ea_days(lows, highs, 2026)
    assert got["days"]["11-03"][:3] == [0.1, None, 3.5] and got["day_years"] == 21, "a suspect or incomplete day reached the record, a repeated date was not its lowest, or the count is wrong: %s" % got["days"]["11-03"]
    assert [y[0] for y in got["years"]] == [2020] and got["years"][0][3] == 0.7, "a year with under 300 days, or this year, was listed"
    assert wx_mod.ea_days(lows[:9], highs[:9], 2026) == {}, "under 10 years said something"
    # the block keys by the LAST READING's local date, which is yesterday just after midnight (dry run 2026-11-07 00:03 UTC failed): fixture covers both
    rh = dict(r, **dict(got, days={(now + datetime.timedelta(days=k)).astimezone(zoneinfo.ZoneInfo("Europe/London")).strftime("%m-%d"): got["days"]["11-03"] for k in (-1, 0)}))
    hh =world.page(p, rh, now)[1]
    hist = sec(hh, "world_history")
    idx = {(52, -2): [(52.96, -1.10, "River Leen at Bulwell", "/england/river-leen-at-bulwell/", "1.00 m", "Normal")], (53, -2): [(53.9, -1.5, "Far River", "/england/far/", "2.00 m", "High")]}
    assert [x[1] for x in world.near({"lat": 52.95, "lon": -1.08}, idx, set())] == ["River Leen at Bulwell"] and [x[1] for x in world.near({"lat": 52.95, "lon": -1.08}, idx, {"/england/river-leen-at-bulwell/"})] == [], "nearby gauges: a gauge over 100 km away was listed (owner 2026-11-09: no forced links), or a skipped page shows"
    assert [x[1] for x in world.near({"lat": 10.0, "lon": 10.0}, idx, set(), 1)] == [], "nearby gauges: a page with no gauge within 100 km was given one thousands of km away (owner 2026-11-09)"
    hn = world.page(p, rh, now, (), (), idx)[1]
    hy = world.page(p, dict(rh, days=None, deciles=None), now)[1]
    rt = sec(hn, "rate_of_change") if 'id="rate_of_change"' in hn else ""
    assert "Last 1 h" in rt and "Last 24 h" in rt and "Highest in 7 days" in rt and "our arithmetic" in rt and " ft" not in rt, "a world page has no rate of change, or it shows feet as the level (0 of 37 live, 2026-11-04)"
    assert 'id="world_history"' in hy and "2020" in sec(hy, "world_history"), "yearly highs and lows hid because the gauge has no daily history (6 of 8 Canadian pages, 2026-11-04)"
    rp = dict(rh, peaks=[[2023, 1.234, "2023-04-18"], [2024, 2.5, "2024-04-02"]])
    hp = world.page(p, rp, now)[1]
    assert 'id="annual_peaks"' in hp and "2024-04-02" in sec(hp, "annual_peaks") and "annual_peaks" not in world.missing(hp, rp) and "annual_peaks" in world.missing(hp.replace('id="annual_peaks"', 'id="x"'), rp), "Canada's yearly peaks are cached but not on the page, or a page without them ships (COVER b_peaks have)"
    assert "openstreetmap.org/?mlat=" in hn and 'id="about_gauge"' in hn and "Station number" in sec(hn, "about_gauge"), "a world page has no About this gauge block (0 of 37 live, 2026-11-04)"
    assert 'id="nearby_gauges"' in hn and 'href="/england/river-leen-at-bulwell/"' in hn and "nearby_gauges" not in world.missing(hn, rh), "a world page with a gauge 2 km away shows no nearby gauges (0 of 37 live, 2026-11-04)"
    assert '<nav class="jump"' in hh and 'href="#world_history"' in hh, "an England page has no jump links while US and German pages do (UI review 2026-11-04)"
    assert " ft)" in hh and " ft)" not in hh, "a level and its feet can break across lines on a phone, '260 cm (2.5 / ft)' (UI review 2026-11-04)"
    assert "fetch(" not in world.LIVE and "data-live=stage" not in world.LIVE, "the world page swaps its level in the browser while its feet, change and label stay from the build (review 2026-11-04)"
    assert 'class="rb"' not in hh and "bottom 95%" not in hh, "an empty Lower-Typical-Higher scale with no marker, or the self-contradicting England range sentence, is back (UI review 2026-11-04)"
    assert hh.find("Not on this page yet") > hh.find('id="world_history"') > 0 and hh.count("Unknown on this page") <= 1, "the to-do list sits above the readings, or England repeats its Unknown flood line"
    assert "this date in 21 years" in hist and "Median" not in hist and "daily means" not in hist and "Hydrology API" in hist, "England history claims a median or daily means the agency does not publish, or lost its source: %s" % hist[:300]
    z = lambda m: (now + datetime.timedelta(hours=m)).strftime("%Y-%m-%dT%H:00Z")
    geo = lambda run, ts: {"features": [{"properties": {"modelRunDate": run, "timeSeries": ts}}]}
    hourly = geo(z(-1), [{"time": z(i), "screenTemperature": 9.4, "probOfPrecipitation": 40, "windSpeed10m": 5.0, "windDirectionFrom10m": 270} for i in range(30)] + [{"time": z(31)}])
    daily = geo(z(-1), [{"time": (now + datetime.timedelta(days=i)).strftime("%Y-%m-%dT00:00Z"), "dayMaxScreenTemperature": 12.6, "nightMinScreenTemperature": 3.2, "dayProbabilityOfPrecipitation": 20} for i in range(7)])
    met = wx_mod.met_forecast(hourly, daily, zoneinfo.ZoneInfo("Europe/London"))
    assert len(met["hourly"]) == 30 and met["hourly"][0]["windSpeed"] == "18 km/h" and met["hourly"][0]["windDirection"] == "W" and met["hourly"][0]["shortForecast"] == "", "Met Office hourly parse wrong, or it guessed sky words: %s" % met["hourly"][0]
    assert len(met["periods"]) == 14 and met["periods"][0]["temperature"] == 13 and met["periods"][1]["name"].endswith(" night"), "Met Office daily parse wrong"
    assert wx_mod.met_forecast(geo(z(-1), [{"time": z(1)}]), {}, zoneinfo.ZoneInfo("Europe/London")) == {}, "a forecast with no rows gave a time that would date old rows as new"
    hm = world.page(p, dict(rh, wx=dict(r["wx"], no_weather=None, **met)), now)[1]
    for b in ("hourly_forecast", "weather_forecast"):
        s = sec(hm, b)
        assert "Met Office" in s and "Environment Agency" not in s, "England weather is not credited to the Met Office: %s" % [x[max(0, x.find("Environment Agency") - 150):][:300] for x in [s]]
    assert "Powered by Met Office data" in re_.sub(r"<[^>]+>", " ", hm), "the Met Office attribution is missing"
    assert re_.search(r"<tbody>(.*?)</tbody>", re_.search(r'<section[^>]*id="hourly_forecast".*?</section>', hm, re_.S).group(0), re_.S).group(1).count("</tr>") == 8, "the hourly table is not 8 rows at 3-hour steps; 24 rows were 4 phone screens (UI review 2026-11-04)"
    assert ">Sky</th>" not in re_.search(r'<section[^>]*id="hourly_forecast".*?</section>', hm, re_.S).group(0), "a Sky column with no sky words showed blank on every row (live Colwick 2026-11-04)"
    assert not world.thin(h), "an England page with a reading and the alerts block was held for lacking weather: %s" % world.thin(h)
    assert world.thin(h.replace('id="alerts"', 'id="x"')) == [], "a page with a reading was held for a missing alerts block (owner 2026-11-08: only no reading holds)"
    world.THIN.clear()



def probe(warn, square, pages):
    """England's alert proof comes from a run, never a person: only a real warning in force (level 1 to 3), over an active non-tidal level station, with its area's shape."""
    import os as os_
    st = lambda **k: dict({"notation": "4009", "label": "Colwick", "lat": 52.95, "long": -1.08, "status": "x/statusActive", "measures": [{"qualifier": "Stage", "unitName": "mASD"}]}, **k)
    real = collect.http_json
    seen = os_.path.join(collect.CACHE, "_ea-proof.json")

    def run(floods, stations, shape=square):
        def get(url, *a, **k):
            if "/polygon" in url:
                if shape is None:
                    raise OSError("no shape")
                return shape
            return {"items": stations} if "id/stations" in url else floods
        collect.http_json = get
        try:
            collect.ea_probe({})
        finally:
            collect.http_json = real
        return os_.path.exists(seen) and world.alerts_proven(pages[0])
    level = lambda n: {"meta": {}, "items": [dict(warn, severityLevel=n)]}
    a2 = wx_mod.ea_alerts([warn], {"A": wx_mod.ea_rings(square)})[0]
    assert wx_mod.ea_proof([a2], [st()], 150) and wx_mod.ea_proof([dict(a2, level=4)], [st()], 150) is None and wx_mod.ea_proof([], [st()], 150) is None and wx_mod.ea_proof(None, [st()], 150) is None, "a warning no longer in force, or no warning at all, proved England"
    for why, floods, stations, shape in (("level 4", level(4), [st()], square), ("an empty list", {"meta": {}, "items": []}, [st()], square), ("a cut-short list", {"meta": {"limit": 1}, "items": [warn]}, [st()], square),
                                         ("a missing shape", level(2), [st()], None), ("a tidal station", level(2), [st(measures=[{"qualifier": "Stage", "unitName": "mASD"}, {"qualifier": "Tidal Level", "unitName": "mAOD"}])], square),
                                         ("a closed station", level(2), [st(status="x/statusClosed")], square), ("a station outside the area", level(2), [st(lat=51.5, long=-0.1)], square)):
        assert not run(floods, stations, shape), "%s unlocked England" % why
    assert run(level(2), [st()]), "a real level 2 warning over an active river station did not unlock England"
    assert "level 2" in json.load(open(seen, encoding="utf-8"))["ea"]["alerts"] and "4009" in json.load(open(seen, encoding="utf-8"))["ea"]["alerts"], "the proof does not name its warning and station"

    # RIDB facility details (2026-11-10): fee, reservations, address, directions, agency, email, first sentence, in RIDB's own words
    fac = lambda **k: dict({"FacilityID": "1", "FacilityName": "BOLDING MILL", "FacilityTypeDescription": "Campground", "FacilityLatitude": 34.30, "FacilityLongitude": -83.95, "ACTIVITY": [{"ActivityName": "BOATING"}],
                            "FacilityUseFeeDescription": "<p>Monday through Friday - $45.00</p>\n<p>Saturday and Sunday - $75.00</p>", "Reservable": True, "FacilityReservationURL": "", "FacilityPhone": "770-534-6960",
                            "FacilityEmail": "ranger@usace.army.mil", "ORGANIZATION": [{"OrgName": "US Army Corps of Engineers"}], "FacilityDirections": "<p>Take SR 400 north &amp; turn right.</p>",
                            "FACILITYADDRESS": [{"FacilityStreetAddress1": "4055 CHESTATEE ROAD", "City": "GAINESVILLE", "AddressStateCode": "GA", "PostalCode": "50506-0567"}],
                            "FacilityDescription": "<h2>Overview</h2>\nBolding Mill is on the lake.  <br/><br/>It has a beach. More text."}, **k)
    recs = [fac(), fac(), fac(FacilityID="2", FacilityName="Far Ramp", FacilityLatitude=36.0), fac(FacilityID="3", FacilityName="Shoal Creek Ramp", FacilityUseFeeDescription="", Reservable=False, FacilityEmail="not an email", FacilityDescription="Fishing license required."),
            fac(FacilityID="4", FacilityName="Long Fee Ramp", FacilityUseFeeDescription="x" * 400, FacilityReservationURL="https://www.recreation.gov/x")]
    real_gt, real_sec = collect.get_text, collect.secret
    collect.get_text, collect.secret = (lambda *a, **k: json.dumps({"RECDATA": recs})), (lambda n: "k")
    try:
        rd = collect.fetch_ridb(34.25, -84.0)
    finally:
        collect.get_text, collect.secret = real_gt, real_sec
    names = [s["name"] for s in rd["sites"]]
    assert names.count("BOLDING MILL") == 1 and "Far Ramp" not in names, "RIDB: a repeated facility listed twice, or one past 15 mi listed: %s" % names
    bm = rd["sites"][names.index("BOLDING MILL")]
    assert bm["fee"] == "Monday through Friday - $45.00 Saturday and Sunday - $75.00" and bm["directions"] == "Take SR 400 north & turn right." and bm["about"] == "Bolding Mill is on the lake.", "RIDB HTML not stripped to plain words: %r" % bm
    assert bm["address"] == "4055 Chestatee Road, Gainesville, GA" and "50506" not in json.dumps(bm) and bm["org"] == "US Army Corps of Engineers" and bm["reservable"] is True, "RIDB address, ZIP or agency wrong: %r" % bm
    from lib import blocks3 as b3r
    h = b3r.b_recreation({"rec": {"ridb": rd}, "zone": zoneinfo.ZoneInfo("America/New_York")})["body"]
    rows = [t for t in re.findall(r"<tr>.*?</tr>", h, re.S) if "<td" in t]
    assert len(rows) == 3 and h.count(">Bolding Mill<") == 1, "RIDB: wrong row count %d" % len(rows)
    assert "Recreation.gov lists it as reservable" in rows[0] and "href=\"https://www.recreation.gov/x\"" not in rows[0] and "$45.00" in rows[0], "RIDB: reservable with no URL must say so with no link"
    assert "Fee not stated by Recreation.gov" in h and "Not listed as reservable" in h and "not an email" not in h and "license" not in h, "RIDB: missing fee, not reservable, a bad email or a BANNED word mishandled"
    assert "Fees: see the site on Recreation.gov" in h and "x" * 400 not in h and '<a href="https://www.recreation.gov/x" rel="noopener">Reservable on Recreation.gov</a>' in h, "RIDB: a fee too long to show whole was cut, or a reservation URL not linked"
    assert not re.search(r"&lt;/?[a-zA-Z]|<p>Monday|\b(safe|open now)\b", h) and len(re.findall(r"<th ", h)) <= 5, "RIDB: HTML shown as text, a verdict, or more than 5 columns"
    old = {"fetched_at": "2026-11-09T00:00:00Z", "radius_mi": 15, "sites": [{"name": "OLD", "type": "Campground", "mi": 2.0, "activities": [], "water": [], "phone": "", "url": ""}]}
    assert "Unknown" in b3r.b_recreation({"rec": {"ridb": old}, "zone": zoneinfo.ZoneInfo("America/New_York")})["body"], "RIDB: a cache from before the fee field claimed 'Fee not stated'"
    # 2026-11-12: 28 live pages held by the sentence-repeat gate: sites run by one office share an address and a sentence of their descriptions
    fcfs = "This location is available on a first-come, first-served basis."
    sh = {"fetched_at": "2026-11-12T00:00:00Z", "radius_mi": 15, "sites": [dict(name=n, type="Campground", mi=float(i + 1), activities=[], water=[], phone="", url="", fee="",
          about="%s %s" % (fcfs, "Own words for %s here." % n), address="P.O. Box 309, Carbondale, CO") for i, n in enumerate(("ALPHA", "BETA", "GAMMA"))]}
    h2 = b3r.b_recreation({"rec": {"ridb": sh}, "zone": zoneinfo.ZoneInfo("America/New_York")})["body"]
    assert h2.count("first-come, first-served") == 1 and h2.count("P.O. Box 309, Carbondale, CO") == 1 and h2.count("Own words for") == 3 and h2.count("is listed once, under the first site") == 1 and "same as listed" not in h2, "RIDB: a shared address or sentence was repeated, an address was split, a note repeated, or a site's own words were dropped"
    assert not b3r._ridb_ok("Follow Highway 131 to the fork and and stay left.") and not b3r._ridb_ok("the picnic pavilion Pavilion is 15 miles") and not b3r._ridb_ok("Open (May to Sept.") and not b3r._ridb_ok("None.") and b3r._ridb_ok("Open (May to Sept.)") and not b3r._ridb_ok("take the second left ( Look for the sign )") and not b3r._ridb_ok("Blue Ridge Parkway in North Carolina..") and not b3r._ridb_ok("near the bridge..and water") and not b3r._ridb_ok("Ranger Station<p>60 Enloe Road") and b3r._ridb_ok("Turn at mile 4.5. Then left."), "RIDB: a doubled word, a lone bracket, a double full stop, raw HTML or 'None.' passed into a page"
    # PLAN 20: new block types without a review stay hidden
    from lib import page as _pgx
    rb_, rv_ = _pgx.reviewed_blocks, os.environ.pop("RWL_REVIEW", None)
    try:
        _pgx.reviewed_blocks = lambda: frozenset({"water_speed"})
        assert _pgx.block_ready("water_speed") and not _pgx.block_ready("like_today") and _pgx.block_ready("depth"), "20: a reviewed new block hidden, an unreviewed one shown, or an old block hidden"
        os.environ["RWL_REVIEW"] = "1"
        assert _pgx.block_ready("like_today"), "20: a review build hid the block it is meant to review"
    finally:
        _pgx.reviewed_blocks = rb_
        os.environ.pop("RWL_REVIEW", None)
        if rv_ is not None:
            os.environ["RWL_REVIEW"] = rv_
    # PLAN 19d: the biggest floods, day by day
    dly = [[(datetime.date(1990, 1, 1) + datetime.timedelta(days=k)).isoformat(), 100.0] for k in range(12000)]
    dv = dict(dly)
    for dd_, pk in (("2000-05-10", 9000.0), ("2010-03-01", 7000.0), ("2015-06-01", 5000.0)):
        d_ = datetime.date.fromisoformat(dd_)
        for k, f_ in enumerate((0.2, 0.6, 1.0, 0.9, 0.7, 0.4, 0.2)):
            dv[(d_ + datetime.timedelta(days=k - 2)).isoformat()] = pk * f_
    dly = sorted(dv.items())
    pks = {"rows": [["2000-05-10", 9500.0, None, None, ""], ["2000-05-15", 9400.0, None, None, ""], ["1950-01-01", 99999.0, None, None, ""], ["1985-01-01", 50000.0, None, None, "HISTORIC"],
                    ["2010-03-01", 7500.0, None, None, ""], ["2012-01-01", 8000.0, None, None, "MAXDAILYMEAN"], ["2015-06-01", 5500.0, None, None, "ESTIMATED"]]}
    bf = collect.big_floods(dly, pks)
    assert bf and [f["date"] for f in bf["floods"]] == ["2000-05-10", "2010-03-01", "2015-06-01"], "19d: wrong floods picked (before the daily record, historic, daily mean, or a second peak of one flood used): %s" % (bf and [f["date"] for f in bf["floods"]])
    assert collect.big_floods(dly, {"rows": [["2000-05-10", 9500.0, None, None]]}) is None and collect.big_floods([], pks) is None, "19d: old cache rows or no daily record still built floods"
    from lib.charts import b_floods
    bfb = b_floods({"rec": {"floods": bf}})
    assert bfb and "peaked at 9,500 cfs on May 10, 2000" in bfb["body"] and "9,000 cfs on May 10" in bfb["body"] and "<td class=\"r\">4</td>" in bfb["body"] and "May 13" in bfb["body"], "19d: flood row wrong (peak, highest daily mean, days above half, back under half): %s" % (bfb and bfb["body"][:500])
    assert b_floods({"rec": {"floods": bf}, "lake": "00062"}) is None, "19d: a lake got a floods block"
    # PLAN 19c: the hourly check, said once on /methodology/
    from lib import directory as _dir
    tj = os.path.join(tempfile.mkdtemp(), "_truth.json")
    nn = datetime.datetime(2026, 11, 13, 4, 0, tzinfo=datetime.timezone.utc)
    for st_, mm, want in (("ok", [], "229 pages compared, no number differed"), ("mismatch", ["a", "b"], "2 pages showed a number that differed"), ("skipped", [], "did not complete; the last complete check was Nov 12, 20:00 UTC")):
        json.dump({"checked_at": "2026-11-13T03:20:26+00:00", "status": st_, "compared": 229, "mismatches": mm, "last_ok_at": "2026-11-12T20:00:00+00:00"}, open(tj, "w"))
        cs = _dir.checks_section(nn, tj)
        assert want in cs and "Nov 13, 03:20 UTC" in cs and not re.search(r"\b20\d\d-\d\d-\d\d[T ]\d\d:\d\d", cs), "19c: check result wrong for %s: %s" % (st_, cs)
    assert "Last available check" in _dir.checks_section(nn + datetime.timedelta(days=3), tj.replace("_truth", "_x")) or "not available" in _dir.checks_section(nn, tj.replace("_truth", "_x")), "19c: a missing result file crashed or claimed numbers"
    json.dump({"checked_at": "2026-11-10T03:20:26+00:00", "status": "ok", "compared": 5, "mismatches": []}, open(tj, "w"))
    assert "Last available check" in _dir.checks_section(nn, tj), "19c: a 3-day-old result read as the latest"
    # PLAN 19a: float time from USGS channel velocity
    sg_ = {"rec": {"fieldmeas": {"chan": [["2024-06-01T10:00", 100.0, 50, 40, 2.0, 0, ""], ["2023-06-01T10:00", 110.0, 50, 40, 3.0, 0, ""], ["2022-06-01T10:00", 95.0, 50, 40, 2.5, 0, ""],
                                          ["2021-06-01T10:00", 900.0, 50, 40, 9.0, 0, ""], ["1990-06-01T10:00", 100.0, 50, 40, 1.0, 0, ""], ["2020-06-01T10:00", 100.0, 50, 40, 25.0, 0, ""]]}},
           "lv": 100.0, "ldate": datetime.date(2026, 11, 12)}
    bs = b3r.b_speed(sg_)
    assert bs and "about 1.4 to 2.0 mph" in bs["body"] and "on 3 visits at 95 to 110 cfs" in bs["body"] and "29 min to 44 min" in bs["body"] and "not a trip time" in bs["source"], "19a: float time wrong (a far flow, a 1990 visit or a 25 ft/s typo used?): %s" % (bs and bs["body"][:300])
    assert b3r.b_speed(dict(sg_, lv=500.0)) is None and b3r.b_speed(dict(sg_, lake="00062")) is None and b3r.b_speed(dict(sg_, osc=True)) is None and b3r.b_speed(dict(sg_, lv=None)) is None, "19a: float time shown with no visits near today's flow, on a lake, a tidal reach or with no flow"


def nid_facts():
    """NID dam facts (2026-11-10): match by name and distance, never a guess; a missing NID value is a missing row, never zero."""
    from lib import blocks3 as b3n
    nw = datetime.datetime.now(datetime.timezone.utc)
    bu = {"NIDID": "GA00824", "NAME": "Buford Dam", "OTHER_NAMES": "Lake Sidney Lanier", "IS_ASSOCIATED_STRUCTURE": "No", "LATITUDE": 34.1603, "LONGITUDE": -84.0739, "YEAR_COMPLETED": 1958,
          "FED_AGENCY_OWNERS": "US Army Corps of Engineers", "PURPOSES": "Flood Risk Reduction, Hydroelectric, Recreation", "NID_HEIGHT": 231, "SURFACE_AREA": 47182.0, "MAX_STORAGE": 2554000.0, "NORMAL_STORAGE": 1917000.0, "DATA_UPDATED": 1789473600000}
    dike = dict(bu, NAME="Buford Dam - Saddle Dike 1", OTHER_NAMES="Lake Sidney Lanier", IS_ASSOCIATED_STRUCTURE="Yes", LATITUDE=34.1627, LONGITUDE=-84.0755)
    pond = {"NIDID": "GA00597", "NAME": "Dover Dam", "IS_ASSOCIATED_STRUCTURE": "No", "LATITUDE": 34.1024, "LONGITUDE": -83.9165}
    m, why = collect.nid_match([pond, dike, bu], 34.1627, -84.0755, "lake", collect.nid_words("Lake Lanier"))
    assert m and m["id"] == "GA00824" and m["normal_af"] == 1917000.0 and m["year"] == 1958 and m["mi"] < 1, "NID: Lake Lanier did not match Buford Dam (saddle dike or pond taken instead): %s" % why
    assert collect.nid_match([pond, dike], 34.1627, -84.0755, "lake", collect.nid_words("Lake Lanier"))[0] is None, "NID: no named dam matched a saddle dike or another dam"
    twin = dict(bu, NIDID="GA99999", LATITUDE=34.1650, LONGITUDE=-84.0770)
    assert collect.nid_match([bu, twin], 34.1627, -84.0755, "lake", {"lanier"})[0] is None, "NID: two equally near dams named for the lake: one was guessed"
    assert collect.nid_match([dict(bu, LATITUDE=35.0)], 34.1627, -84.0755, "lake", {"lanier"})[0] is None, "NID: a dam outside the radius matched"
    assert collect.nid_key("x", {"river_name": "CHATTAHOOCHEE RIVER AT BUFORD DAM, NEAR BUFORD, GA"}) == ("dam", {"buford"}) and collect.nid_key("x", {"river_name": "CHATTAHOOCHEE RIVER NEAR NORCROSS, GA"}) is None, "NID: a river gauge's dam was not read from its name, or a gauge with no dam got a lookup"
    gap = collect.nid_match([dict(bu, NORMAL_STORAGE=None, SURFACE_AREA=None, YEAR_COMPLETED=0)], 34.1627, -84.0755, "lake", {"lanier"})[0]
    Gd = lambda mm: {"now": nw, "rec": {"nid": {"fetched_at": collect.now_iso(), "match": mm}}}
    if b3n.cleared("nid"):
        h = b3n.b_dam_facts(Gd(m))
        assert h and "1,917,000 acre-ft" in h["body"] and "47,182 acres" in h["body"] and "231 ft" in h["body"] and "GA00824" in h["source"] and "hazard" not in h["body"].lower(), "NID: Buford Dam facts not shown as NID states them"
        h = b3n.b_dam_facts(Gd(gap))
        assert "Normal storage" not in h["body"] and "Surface area" not in h["body"] and "Year completed" not in h["body"] and "acre-ft" in h["body"], "NID: a missing NID value showed a row (or zero) instead of being left out"
        assert b3n.b_dam_facts(Gd(None)) is None and b3n.b_dam_facts({"now": nw, "rec": {}}) is None, "NID: no match or no fetch showed a dam block"
        bare = {k: None for k in m} | {"id": "X1", "name": "Bare Dam", "mi": 2.0}
        assert b3n.b_dam_facts(Gd(bare))["empty"], "NID: a record with no facts was drawn as a full card"
        old = {"now": nw, "rec": {"nid": {"fetched_at": (nw - datetime.timedelta(days=80)).isoformat(), "match": m}}}
        assert b3n.b_dam_facts(old)["amber"] and not b3n.b_dam_facts(Gd(m))["amber"], "NID: an 80-day-old record was not marked old"


def google_hide():
    """Owner 2026-12-28: a page nobody used is hidden from Google only; it stays indexable for others, in the sitemap, and one deleted line brings it back."""
    from lib import indexing as ix
    cfg = ix.load(ROOT)
    u = sorted(x for x in cfg["google_hide"] if x.startswith("/river/"))[0]
    tag = ix.robots_meta(u, cfg)
    assert tag == '<meta name="googlebot" content="noindex,follow">' == ix.robots_meta(u + "forecast/", cfg), "google hide: a listed page or its forecast lacks the tag"
    assert ix.indexable(u, cfg) and ix.sitemap_ok(u, cfg), "google hide: the page left the sitemap or other search engines"
    assert ix.robots_meta("/rhine/", cfg) == "" and not [x for x in cfg["google_hide"] if x.startswith(("/rhine/", "/danube/"))], "google hide: a page readers use is hidden"
    assert "robots" in ix.robots_meta(u, dict(cfg, allow=set())), "google hide: a page not allowed at all lost its full noindex"
    page = "<head>%s</head><body>name=\"googlebot\"</body>"
    assert ix.tag_in(page % tag) == tag and ix.tag_in(page % "") == "", "google hide: the carried page's tag is misread, so it is never rebuilt"
    assert ix.robots_meta(u, dict(cfg, google_hide=set())) == "", "google hide: deleting the line does not undo it"


if __name__ == "__main__":
    google_hide()
    run()
    from tools.outreach_guard import selftest as outreach_selftest  # owner 2026-11-13: nobody is emailed twice
    outreach_selftest()
    # PLAN 29 king tides: NOAA's flood level is on the station datum, predictions on MLLW; a short reply, no level, past tides, a river page
    hj_, cg_ = collect.http_json, collect.coops_get
    yr_ = [{"t": "2027-%02d-01 12:00" % (1 + i % 12), "v": "3.0", "type": "H"} for i in range(700)] + [{"t": "2027-01-23 16:03", "v": "4.6", "type": "H"}, {"t": "2027-01-23 22:00", "v": "9.9", "type": "L"}]
    try:
        collect.coops_get = lambda st, q: yr_
        collect.http_json = lambda u, *a, **k: {"nos_minor": 6.24, "nws_minor": 7.19} if "floodlevels" in u else {"datums": [{"name": "STND", "value": 0.0}, {"name": "MLLW", "value": 1.73}]}
        ft_ = collect.fetch_floodtide("8726724")
        assert ft_["level"] == 4.51 and ft_["who"] == "nos" and ft_["over"] == [("2027-01-23T16:03:00+00:00", 4.6)],"king tide: flood level not moved from station datum to MLLW, or a low tide counted"
        collect.http_json = lambda u, *a, **k: {"nos_minor": None, "nws_minor": None}
        assert collect.fetch_floodtide("x")["level"] is None and collect.fetch_floodtide("x")["top"], "king tide: a station with no flood level lost its highest tides"
        def nf_(u, *a, **k):  # 2026-11-14 Clearwater 8726706: NOAA answers 404 where a station has no flood levels; its datums still answer
            if "floodlevels" in u:
                raise collect.urllib.error.HTTPError(u, 404, "x", {}, None)
            return {"datums": []}
        collect.http_json = nf_
        assert collect.fetch_floodtide("x")["level"] is None, "king tide: a 404 for flood levels showed Unknown instead of 'no level published'"
        def gone_(u, *a, **k):  # NOAA moved the URL: every metadata file 404s, which must stay Unknown (raise), never 'no level published'
            raise collect.urllib.error.HTTPError(u, 404, "x", {}, None)
        collect.http_json = gone_
        try:
            collect.fetch_floodtide("x")
            raise AssertionError("king tide: a moved NOAA URL read as 'no flood level published'")
        except collect.urllib.error.HTTPError:
            pass
        collect.http_json = lambda u, *a, **k: {"nos_minor": None, "nws_minor": None}
        collect.coops_get = lambda st, q: yr_[:40]
        try:
            collect.fetch_floodtide("x")
            raise AssertionError("king tide: a reply cut short could say 'none in 12 months'")
        except RuntimeError:
            pass
    finally:
        collect.http_json, collect.coops_get = hj_, cg_
    from lib import blocks3
    now_ = datetime.datetime(2026, 11, 13, tzinfo=datetime.timezone.utc)
    kt_ = lambda f, **k: blocks3.b_kingtide(dict({"coast": True, "site": "8726724", "zone": zoneinfo.ZoneInfo("America/New_York"), "now": now_, "rec": {"floodtide": f}}, **k))
    base_ = {"fetched_at": "2026-11-12T00:00:00+00:00", "who": "nos", "level": 4.51, "top": [["2027-08-02T15:50:00+00:00", 3.7], ["2026-11-01T15:00:00+00:00", 9.0]], "over": []}
    b_ = kt_(base_)["body"]
    assert "3.7 ft" in b_ and "0.8 ft below NOAA" in b_ and "9.0" not in b_, "king tide: gap to the flood level wrong, or a past tide shown as coming"
    assert "reach" in kt_(dict(base_, over=[["2027-01-23T16:03:00+00:00", 4.6]]))["body"] and "1 predicted high tide" in kt_(dict(base_, over=[["2027-01-23T16:03:00+00:00", 4.6]]))["body"], "king tide: a tide at the flood level not named"
    assert "publishes no flood level" in kt_(dict(base_, level=None))["body"], "king tide: no published level read as no flooding"
    assert "Aug 2, 2027" in b_, "king tide: a date 12 months ahead shown without its year (reads as a past date): %r" % re.findall(r"Aug[^<]{0,30}", b_)[:2]
    assert "Unknown" in kt_({})["body"] and "Unknown" in kt_(dict(base_, top=[["2026-11-01T15:00:00+00:00", 9.0]]))["body"], "king tide: missing or all-past data shown as a coming tide"
    assert kt_(base_, coast=False) is None, "king tide block on a river page"
    assert not re.search(r"\bwill flood\b|\bsafe\b", b_), "king tide: a verdict in the text"
    # PLAN 31 surf zone forecast: NWS's words attributed; none issued is said (never 'Low'); old is amber, older is Unknown; NWS times parsed
    assert blocks3.nws_issued("11/13/2026", "500 PM EST") == datetime.datetime(2026, 11, 13, 22, tzinfo=datetime.timezone.utc) and blocks3.nws_issued("11/13/2026", "1205 AM PDT").hour == 0 and blocks3.nws_issued("N/A", "N/A") is None and blocks3.nws_issued("11/13/2026", "500 PM XYZ") is None, "surf: NWS issue time misread"
    hj_ = collect.http_json
    try:
        collect.http_json = lambda u, *a, **k: {"features": [{"attributes": {"beachname": "N/A", "rip": None}}]}
        assert collect.fetch_surf(37.8, -122.4)["rows"] == [], "surf: NWS's N/A placeholder kept as a forecast"
        collect.http_json = lambda u, *a, **k: {"error": {"code": 500}}
        try:
            collect.fetch_surf(37.8, -122.4)
            raise AssertionError("surf: an NWS error reply was stored as 'no forecast issued'")
        except RuntimeError:
            pass
    finally:
        collect.http_json = hj_
    sr_ = {"fetched_at": "2026-11-13T23:00:00+00:00", "rows": [{"beachname": "Duval Beaches", "sitename": "WFO Jacksonville", "productdat": "11/13/2026", "producttim": "500 PM EST", "period": "Saturday", "rip": "High", "surf": "3 to 4 feet.", "srfprod": "https://forecast.weather.gov/product.php?site=jax&product=srf&issuedby=jax"}]}
    sf_ = lambda s, h=2, **k: blocks3.b_surf(dict({"coast": True, "zone": zoneinfo.ZoneInfo("America/New_York"), "now": datetime.datetime(2026, 11, 13, 22, tzinfo=datetime.timezone.utc) + datetime.timedelta(hours=h), "rec": {"surf": s}}, **k))
    b_ = sf_(sr_)
    assert "High" in b_["body"] and "3 to 4 feet" in b_["body"] and "Duval Beaches" in b_["body"] and "National Weather Service" in b_["source"] and not b_["amber"], "surf: NWS risk, surf or attribution missing"
    assert sf_(sr_, 40)["amber"] and "Unknown" in sf_(sr_, 80)["body"] and "Unknown" in sf_(None)["body"], "surf: an old forecast shown as current"
    em_ = sf_(dict(sr_, rows=[]))
    assert em_["empty"] and "issues no surf zone forecast" in em_["body"] and "Low" not in em_["body"], "surf: no forecast read as a low risk"
    assert sf_(sr_, coast=False) is None, "surf block on a river page"
    # PLAN 32 moon phases on river and lake pages: USNO UT shown in local time, past phases dropped, none ahead = Unknown, coasts keep b_moon
    mp_ = {"fetched_at": "2026-11-13T00:00:00+00:00", "phases": [["New Moon", "2026-11-09T07:02:00+00:00"], ["First Quarter", "2026-11-17T11:48:00+00:00"], ["Full Moon", "2026-11-24T14:53:00+00:00"], ["Last Quarter", "2026-12-01T06:08:00+00:00"], ["New Moon", "2026-12-09T00:52:00+00:00"]]}
    mf_ = lambda m, **k: blocks3.b_moonphase(dict({"zone": zoneinfo.ZoneInfo("America/Denver"), "now": now_, "rec": {"moonphase": m}}, **k))
    b_ = mf_(mp_)["body"]
    assert "Next full moon: Nov 24, 7:53 AM" in b_ or "Next full moon: Nov 24, 7:53 AM" in b_.replace(" ", " "), "moon: UT full moon not shown in local time: " + b_[:200]
    assert "Nov 9" not in b_ and "Nov 9," not in b_.replace(" ", " "), "moon: a past phase shown as coming"
    assert "Unknown" in mf_({})["body"] and "Unknown" in mf_(dict(mp_, phases=mp_["phases"][:1]))["body"], "moon: missing or all-past phases shown"
    assert mf_(mp_, coast=True) is None and not re.search(r"\b(bite|best time|good fishing)\b", b_, re.I), "moon: on a coast page twice, or a fishing verdict"
    pr_, hr_ = list(collect._PHASES), collect.http_raw
    try:
        collect._PHASES.clear()
        collect.http_raw = lambda u, *a, **k: json.dumps({"phasedata": [{"phase": "Full Moon", "year": 2026, "month": 11, "day": 24, "time": "14:53"}]}).encode()
        try:
            collect.fetch_moonphase()
            raise AssertionError("moon: a short USNO reply was stored")
        except RuntimeError:
            assert collect._PHASES == [], "moon: a short reply stayed in the shared list"
    finally:
        collect._PHASES[:], collect.http_raw = pr_, hr_
    # PLAN 30 red tide (HABSOS): highest count named with its site and date; all zero said as no cells found; no sample = 'no sample', never 'no red tide'
    hj_ = collect.http_json
    try:
        collect.http_json = lambda u, *a, **k: {"features": [{"attributes": {"DESCRIPTION": "Siesta Beach", "SAMPLE_DATE": 1794240000000, "CATEGORY": "very low", "CELLCOUNT": 333.0, "CELLCOUNT_UNIT": "cells/L", "LATITUDE": 27.265, "LONGITUDE": -82.553}},
                                                                {"attributes": {"DESCRIPTION": "X", "SAMPLE_DATE": None, "CATEGORY": "", "CELLCOUNT": 5.0, "CELLCOUNT_UNIT": "cells/L", "LATITUDE": 27.3, "LONGITUDE": -82.5}},
                                                                {"attributes": {"DESCRIPTION": "Y", "SAMPLE_DATE": 1794240000000, "CATEGORY": "", "CELLCOUNT": None, "CELLCOUNT_UNIT": "cells/L", "LATITUDE": 27.3, "LONGITUDE": -82.5}}]}
        rr_ = collect.fetch_redtide(27.3317, -82.545)
        assert [x["site"] for x in rr_["rows"]] == ["Siesta Beach"] and rr_["rows"][0]["date"] == "2026-11-09" and 7 < rr_["rows"][0]["km"] < 8, "red tide: a sample with no date or count kept, or date/distance wrong"
        collect.http_json = lambda u, *a, **k: {"error": {"code": 400}}
        try:
            collect.fetch_redtide(27.3, -82.5)
            raise AssertionError("red tide: an error reply stored as no samples")
        except RuntimeError:
            pass
    finally:
        collect.http_json = hj_
    rtn_ = datetime.datetime(2026, 11, 14, 12, tzinfo=datetime.timezone.utc)
    rt_ = lambda r, st="FL", now=rtn_: blocks3.b_redtide({"coast": True, "row": {"state": st}, "zone": zoneinfo.ZoneInfo("America/New_York"), "rec": {"redtide": r}, "now": now})
    assert "last read" in rt_({"fetched_at": "2026-11-13T12:00:00+00:00", "rows": []}, now=rtn_ + datetime.timedelta(days=10))["body"], "red tide: a 10-day-old copy said 'last 14 days' as if current"
    rd_ = {"fetched_at": "2026-11-13T12:00:00+00:00", "rows": [{"site": "Siesta Beach", "date": "2026-11-09", "count": 0.0, "cat": "not observed", "km": 2.0}, {"site": "North Lido Beach", "date": "2026-11-09", "count": 333.0, "cat": "very low", "km": 1.6}]}
    b_ = rt_(rd_)["body"]
    assert "333 cells per liter (very low) at North Lido Beach" in b_ and "Siesta Beach" in b_, "red tide: highest count, its category or a site missing"
    z1_ = rt_(dict(rd_, rows=[dict(rd_["rows"][0])]))["body"]
    import check as check_
    pg = lambda t: '<html><head><link rel="canonical" href="x"></head><body><h1>x</h1><main>%s</main></body></html>' % t
    assert "No Karenia brevis cells were found in the 1 red tide sample within" in z1_ and not [b for b in check_.check_html(pg(z1_), "x") if "banned" in b], "red tide: all-zero samples not said, or said in words check.py bans"
    e_ = rt_(dict(rd_, rows=[]))
    assert e_["empty"] and "No sample is not the same as no red tide" in e_["body"], "red tide: no sample read as no red tide"
    assert "Unknown" in rt_(None)["body"] and rt_(rd_, "CA") is None, "red tide: missing data shown, or the block on a non-Gulf coast"
    # PLAN 33a fish species (GBIF + ITIS): CC BY-NC never asked; ITIS down = scientific name only and asked again; 'recorded within', never 'in this river'
    hj_, nm_, ds_ = collect.http_json, dict(collect._GBIF_NAMES), dict(collect._GBIF_SETS)
    asked_ = []
    def fake_(u, *a, **k):
        asked_.append(u)
        if "occurrence/search" in u:
            return {"count": 30, "facets": [{"field": "SPECIES_KEY", "counts": [{"name": "1", "count": 20}, {"name": "2", "count": 10}]}, {"field": "DATASET_KEY", "counts": [{"name": "d1", "count": 25}]}]}
        if "/species/1" in u:
            return {"canonicalName": "Oncorhynchus nerka"}
        if "/species/2" in u:
            return {"canonicalName": "Salmo trutta"}
        if "/dataset/" in u:
            return {"title": "USGS Nonindigenous Aquatic Species database"}
        if "searchByScientificName" in u and "nerka" in u:
            return {"scientificNames": [{"tsn": "161979", "combinedName": "Oncorhynchus nerka"}]}
        if "getCommonNamesFromTSN" in u:
            return {"commonNames": [{"commonName": n, "language": "English"} for n in ("blueback salmon", "kokanee", "red salmon", "sockeye salmon")]}
        raise OSError("ITIS down")
    try:
        collect.http_json = fake_
        collect._GBIF_NAMES.clear(); collect._GBIF_SETS.clear()
        fi_ = collect.fetch_fish(39.36, -106.82)
        assert "CC_BY_NC" not in asked_[0] and "CC0_1_0" in asked_[0] and "CC_BY_4_0" in asked_[0], "fish: a non-commercial licence asked for, or an open one left out"
        assert fi_["rows"] == [["Oncorhynchus nerka", "blueback salmon, kokanee, red salmon", 20], ["Salmo trutta", None, 10]] and fi_["datasets"] == [["USGS Nonindigenous Aquatic Species database", 25]], "fish: names, counts or citation wrong"
        assert 2 not in collect._GBIF_NAMES and "2" not in collect._GBIF_NAMES, "fish: an ITIS failure was remembered for the whole run"
    finally:
        collect.http_json = hj_
        collect._GBIF_NAMES.clear(); collect._GBIF_NAMES.update(nm_); collect._GBIF_SETS.clear(); collect._GBIF_SETS.update(ds_)
    fb_ = lambda f: blocks3.b_fish({"zone": zoneinfo.ZoneInfo("America/Denver"), "rec": {"fish": f}})
    b_ = fb_(dict(fi_, fetched_at="2026-11-13T00:00:00+00:00"))["body"]
    assert "2 fish species have records within 10 km since 2000" in b_ and "blueback salmon" in b_ and "Salmo trutta" in b_ and "No common name listed" in b_ and "USGS Nonindigenous" in b_, "fish: lead, names or sources missing"
    assert not re.search(r"in this (river|lake)|\bbite\b|good fishing", b_, re.I), "fish: records claimed for this water, or a verdict"
    e_ = fb_(dict(fi_, fetched_at="2026-11-13T00:00:00+00:00", rows=[], species=0))
    assert e_["empty"] and "No record is not the same as no fish" in e_["body"] and "Unknown" in fb_(None)["body"], "fish: no record read as no fish, or missing data shown"
    # PLAN 35 solunar inputs on coasts: USNO's moon-overhead time shown in station time with the disputed-theory note; an older cache without it shows neither
    un_ = {"fetched_at": "2026-11-13T10:00:00+00:00", "days": [{"date": "2026-11-13", "moon": [["Rise", "2026-11-13T16:28:00+00:00"], ["Upper Transit", "2026-11-13T21:42:00+00:00"]], "closest": ["New Moon", "2026-11-09T07:02:00+00:00"]},
                                                                {"date": "2026-11-14", "moon": [], "closest": ["New Moon", "2026-11-09T07:02:00+00:00"]}]}
    mo_ = lambda u: blocks3.b_moon({"coast": True, "zone": zoneinfo.ZoneInfo("America/New_York"), "now": datetime.datetime(2026, 11, 13, 18, tzinfo=datetime.timezone.utc), "rec": {"usno": u}})["body"].replace(" ", " ")
    assert "Moon overhead today" in mo_(un_) and "4:42 PM" in mo_(un_) and "disputed" in mo_(un_), "solunar: moon overhead time missing, wrong zone, or the theory not called disputed"
    old_ = {**un_, "days": [dict(un_["days"][0], moon=[["Rise", "2026-11-13T16:28:00+00:00"]]), un_["days"][1]]}
    assert "overhead" not in mo_(old_) and "Solunar" not in mo_(old_), "solunar: a cache without the overhead time said 'none' or kept the note"
    # PLAN 36 Massachusetts stocking: points in the box, events by code (POST), species decoded from the layer's own list, a water beyond the radius dropped
    import io as io_
    gt_, uo_, sp_ = collect.get_text, collect.urllib.request.urlopen, dict(collect._MA_SP)
    try:
        collect._MA_SP.clear()
        collect.get_text = lambda u, *a, **k: json.dumps({"features": [{"attributes": {"STK_WB_ID": "1-1"}, "geometry": {"x": -72.6, "y": 42.26}}, {"attributes": {"STK_WB_ID": "2-2"}, "geometry": {"x": -70.0, "y": 42.26}}]}) if "Joined_View" in u else json.dumps({"fields": [{"name": "Species", "domain": {"codedValues": [{"code": "RT", "name": "Rainbow Trout"}]}}]})
        collect.urllib.request.urlopen = lambda req, *a, **k: io_.BytesIO(json.dumps({"features": [{"attributes": {"Species": "RT", "Stocked_Date": 1791928800000, "Waterbody": "Loon Pond - Springfield", "Water_Town_Code": "1-1"}},
                                                                                                {"attributes": {"Species": "ZZ", "Stocked_Date": 1791928800000, "Waterbody": "Far Pond", "Water_Town_Code": "2-2"}}]}).encode())
        ma_ = collect.fetch_stocking_ma(42.25, -72.6, 35)
        assert [(r["species"], r["water"], r["num"]) for r in ma_] == [("Rainbow Trout", "Loon Pond - Springfield", None)], "MA stocking: code not decoded, a far water kept, or a count invented"
    finally:
        collect.get_text, collect.urllib.request.urlopen = gt_, uo_
        collect._MA_SP.clear(); collect._MA_SP.update(sp_)
    # PLAN 36 stocking edge cases: a busy pond season never pushes the gauge's own river out; lake pages match their own lake; whole words only
    pond_ = [{"species": "Rainbow Trout", "date": "2026-10-%02d" % (1 + i % 28), "num": None, "water": "Pond %d" % i, "size": None, "mi": 20.0 + i} for i in range(40)]
    own_ = {"species": "Brown Trout", "date": "2026-09-01", "num": 500, "water": "Swift River - Belchertown", "size": None, "mi": 2.0}
    kept_ = collect.stock_keep(pond_ + [own_, dict(own_, date="2026-05-01")])
    assert own_ in kept_ and sum(1 for r in kept_ if r["water"] == own_["water"]) == 1 and kept_ == sorted(kept_, key=lambda r: r["date"], reverse=True), "stocking: the own river was pushed out, kept twice, or not newest first"
    assert len(collect.stock_keep(pond_ * 3, 25)) == 25, "stocking: the cap did not hold"
    assert blocks3._on_lake("Lake Saltonstall - Haverhill", "Lake Saltonstall") and not blocks3._on_lake("Meadow Pond", "Lake Mead") and not blocks3._on_lake("Saltonstall Brook", "Lake Saltonstall"), "stocking: lake match wrong"
    assert blocks3._on_river("Swift River - Belchertown", "Swift River") and not blocks3._on_river("Swiftwater Brook", "Swift River") and not blocks3._on_river("Swift River Pond", "Swift River"), "stocking: river match wrong"
    sk_ = lambda lake, river: blocks3.b_stocking({"lake": lake, "river": river, "zone": datetime.timezone.utc, "now": datetime.datetime(2026, 11, 13, tzinfo=datetime.timezone.utc),
                                                  "rec": {"stocking": {"fetched_at": "2026-11-13T00:00:00+00:00", "source": "S", "credit": "C", "miles": 35, "rows": [own_, {"species": "Rainbow Trout", "date": "2026-10-13", "num": None, "water": "Lake Saltonstall - Haverhill", "size": None, "mi": 3.0}]}}})
    assert "Lake Saltonstall" in sk_("00062", "Lake Saltonstall")["body"] and "Swift River" not in sk_("00062", "Lake Saltonstall")["body"] and "Swift River" in sk_(None, "Swift River")["body"], "stocking: a lake page missed its lake or showed a river's release"
    # PLAN 36 Georgia: a stream line's distance is its nearest vertex; the fixed species comes from the source entry; no count invented
    gt_ = collect.get_text
    try:
        collect.get_text = lambda u, *a, **k: json.dumps({"features": [{"attributes": {"Name": "Toccoa River (F) DH", "LastStock": 1793725200000}, "geometry": {"paths": [[[-84.0, 34.9], [-84.2, 34.61]]]}}]})
        ga_ = collect.fetch_stocking(34.6, -84.2)
        assert ga_["rows"][0]["species"] == "Trout" and ga_["rows"][0]["num"] is None and ga_["rows"][0]["mi"] < 1 and ga_["rows"][0]["date"] == "2026-11-03", "Georgia stocking: line distance, fixed species, count or date wrong"
    finally:
        collect.get_text = gt_
    # PLAN 37a NH and the MA/NH border: both states' releases kept, credits joined; NH codes decoded by the report key, water name readable
    ma0_, nh0_ = collect.fetch_stocking_ma, collect.fetch_stocking_nh
    try:
        collect.fetch_stocking_ma = lambda la, lo, mi: [{"species": "Rainbow Trout", "date": "2026-10-13", "num": None, "water": "Long Sought-for Pond - Westford", "size": None, "mi": 9.0}]
        collect.fetch_stocking_nh = lambda la, lo, mi: [{"species": "Brook Trout", "date": "2026-11-06", "num": 1000, "water": "Tewksbury Pond - Grafton", "size": None, "mi": 5.0}]
        bd_ = collect.fetch_stocking(42.8, -71.4)
        assert len(bd_["rows"]) == 2 and "MassWildlife" in bd_["source"] and "NH Fish and Game" in bd_["source"] and "; " in bd_["credit"], "border stocking: one state's releases or credit lost"
        collect.fetch_stocking_ma = lambda la, lo, mi: []
        assert collect.fetch_stocking(42.8, -71.4)["source"] == "NH Fish and Game fish stocking records", "border stocking: an empty state named as a source"
    finally:
        collect.fetch_stocking_ma, collect.fetch_stocking_nh = ma0_, nh0_
    assert collect.NH_SPECIES["EBT"] == "Brook Trout" and collect.NH_SPECIES["LLS"] == "Landlocked Salmon", "NH species key changed"
    # PLAN 37c Virginia parse: tags in the water name and county dropped, two species split, 'No Stockings Today' and unparsable dates skipped
    va_html_ = ("<tr><th>Date</th><th>County</th><th>Waterbody</th><th>Category</th><th>Species Stocked</th></tr>"
                "<tr><td>November 13, 2026</td><td>Bedford County</td><td>Liberty Lake <em>[Heritage Day Water]</em></td><td>A</td><td><p>Rainbow Trout</p><p>Brown Trout</p></td></tr>"
                "<tr><td>November 12, 2026</td><td>Statewide</td><td>No Stockings Today</td><td></td><td></td></tr><tr><td>TBD</td><td>Giles County</td><td>Wolf Creek</td><td>A</td><td>Rainbow Trout</td></tr>")
    assert collect.va_schedule(va_html_) == [("2026-11-13", "Bedford", "Liberty Lake", ["Rainbow Trout", "Brown Trout"])], "Virginia schedule parse wrong: %r" % collect.va_schedule(va_html_)
    # PLAN 37 merge: a refresh keeps earlier releases of the same source inside 550 days; another source replaces; nothing new keeps the old record
    old_ = {"source": "S", "rows": [{"species": "Trout", "date": "2026-10-01", "num": None, "water": "A Creek", "size": None, "mi": 1.0}, {"species": "Trout", "date": "2020-01-01", "num": None, "water": "Old Creek", "size": None, "mi": 1.0}]}
    nw_ = {"source": "S", "rows": [{"species": "Trout", "date": "2026-11-10", "num": None, "water": "B Creek", "size": None, "mi": 2.0}]}
    mg_ = collect.stock_merge(nw_, old_)
    assert [r["water"] for r in mg_["rows"]] == ["B Creek", "A Creek"], "stocking merge lost a recent release or kept a 2020 one"
    assert len(collect.stock_merge(dict(nw_, source="S and T", sources=["S", "T"]), old_)["rows"]) == 2, "stocking merge: a border page lost its releases when a second state joined"
    assert collect.stock_merge(dict(nw_, source="T"), old_)["rows"] == nw_["rows"] and collect.stock_merge(None, old_) is old_ and collect.stock_merge(None, None) is None, "stocking merge mixed sources or lost the old record"
    # PLAN 37d Utah: future dates held, bad rows dropped, abbreviations expanded so 'Deer Cr Res' reaches the Deer Creek Reservoir page
    ut_html_ = ("<tr><td>DEER CR RES</td><td>WASATCH</td><td>RAINBOW</td><td>2,730</td><td>9.42</td><td>11/10/2026</td></tr>"
                "<tr><td>DEER CR RES</td><td>WASATCH</td><td>RAINBOW</td><td>500</td><td>9.4</td><td>11/19/2026</td></tr><tr><td>X</td><td>Y</td><td>Z</td><td>n/a</td><td>1</td><td>11/01/2026</td></tr>")
    assert collect.ut_table(ut_html_, datetime.date(2026, 11, 13)) == [("DEER CR RES", "Rainbow", 2730, 9.42, "2026-11-10")], "Utah table: a future date shown, or a bad row kept"
    assert collect.ut_name("DEER CR RES") == "Deer Creek Reservoir" and collect.ut_name("BLACKS FK, E FK") == "Blacks Fork, East Fork", "Utah names not expanded"
    assert blocks3._on_lake("Deer Creek Reservoir", "Deer Creek Reservoir") and not blocks3._on_lake("Deer Creek", "Deer Creek Reservoir"), "lake rule: a creek-named lake dropped, or the creek itself kept"
    # PLAN 37e California: only done plantings asked (past, recent), the date said as a week, CC BY credit kept
    gt_, asked_ = collect.get_text, []
    try:
        collect.get_text = lambda u, *a, **k: asked_.append(u) or json.dumps({"features": [{"attributes": {"WaterName": "Big Pine Creek", "WeekOfPlantStart": "2026-09-27", "FishType": "Trout"}, "geometry": {"x": -118.3, "y": 37.1}}]})
        ca_ = collect.fetch_stocking(37.0, -118.4)
        assert "past" in collect.urllib.parse.unquote_plus(asked_[0]) and "future" not in collect.urllib.parse.unquote_plus(asked_[0]) and "current" not in collect.urllib.parse.unquote_plus(asked_[0]), "California: planned plantings asked for"
        assert ca_["rows"][0]["week"] and "CC BY" in ca_["credit"], "California: week flag or credit lost"
    finally:
        collect.get_text = gt_
    wk_ = blocks3.b_stocking({"river": "Big Pine Creek", "zone": datetime.timezone.utc, "now": datetime.datetime(2026, 11, 13, tzinfo=datetime.timezone.utc), "rec": {"stocking": dict(ca_, fetched_at="2026-11-13T00:00:00+00:00")}})
    assert "Week of Sep 27, 2026" in wk_["body"].replace(" ", " "), "California: a planting week shown as a single day"
    # review 2026-11-13: one state's outage leaves the others; all down keeps the cache (raises); merge by source name; Virginia empty parse fails once
    va0_, gt_ = collect.fetch_stocking_va, collect.get_text
    try:
        collect.fetch_stocking_va = lambda *a: (_ for _ in ()).throw(OSError("dwr down"))
        collect.get_text = lambda u, *a, **k: json.dumps({"features": [{"attributes": {"Species": "Rainbow", "ActivityDate": 1793000000000, "NumOfFish": 50, "LOCATION": "Big Hunting Creek"}, "geometry": {"x": -77.45, "y": 39.62}}]})
        md_ = collect.fetch_stocking(39.6, -77.5)
        assert md_ and md_["sources"] == ["Maryland DNR trout stocking"], "a Virginia outage stopped Maryland's stocking"
        collect.get_text = lambda u, *a, **k: (_ for _ in ()).throw(OSError("md down"))
        try:
            collect.fetch_stocking(39.6, -77.5)
            raise AssertionError("every state down was stored as 'no stocking'")
        except RuntimeError:
            pass
    finally:
        collect.fetch_stocking_va, collect.get_text = va0_, gt_
    assert len(collect.stock_merge({"source": "NH Fish and Game fish stocking records", "sources": ["NH Fish and Game fish stocking records"], "rows": nw_["rows"]},
                                   {"source": "NH Fish and Game fish stocking records", "rows": old_["rows"]})["rows"]) == 2, "merge by name failed for an older record without a sources list"
    vr_, gt_ = list(collect._VA_ROWS), collect.get_text
    try:
        collect._VA_ROWS.clear()
        calls_ = []
        collect.get_text = lambda u, *a, **k: calls_.append(u) or ("<table></table>" if "dwr.virginia.gov/fishing" in u else json.dumps({"features": []}))
        try:
            collect.fetch_stocking_va(37.3, -79.5, 35)
            raise AssertionError("Virginia: an empty parse passed silently")
        except RuntimeError:
            pass
        try:  # bug review 2026-11-14: the next gauge raises at once (its cache is kept), never downloads again, never reads as 'no stocking'
            collect.fetch_stocking_va(37.3, -79.5, 35)
            raise AssertionError("Virginia: the next gauge after a failed load read as no stocking")
        except RuntimeError:
            pass
        assert sum("dwr.virginia.gov/fishing" in c for c in calls_) == 1 and not collect._VA_ROWS, "Virginia: an empty parse re-downloaded at the next gauge, or left a placeholder"
        collect._LOAD_FAILED.clear()
        calls_.clear()
        def down_(u, *a, **k):  # a network error, not a parse: the same once-only rule
            calls_.append(u)
            raise OSError("timed out")
        collect.get_text = down_
        for _ in range(3):
            try:
                collect.fetch_stocking_va(37.3, -79.5, 35)
            except (RuntimeError, OSError):
                pass
        assert len(calls_) == 1, "Virginia: a network error re-downloaded the schedule at every gauge (%d calls)" % len(calls_)
    finally:
        collect._VA_ROWS[:], collect.get_text = vr_, gt_
        collect._LOAD_FAILED.clear()
    s0_, r0_ = dict(collect._MI_SEC), list(collect._MI_ROWS)
    try:  # Michigan: a PLSS failure half way leaves neither rows nor points
        collect._MI_ROWS.clear(); collect._MI_SEC.clear()
        def mil_(today):
            collect._MI_ROWS.append(("MI1", "Au Sable River", "Brown Trout", 100, "2026-10-01"))
            raise OSError("PLSS down")
        ml0_, collect.mi_load = collect.mi_load, mil_
        try:
            collect.fetch_stocking_mi(44.6, -84.1, 35)
        except OSError:
            pass
        assert not collect._MI_ROWS and not collect._MI_SEC and "mi" in collect._LOAD_FAILED, "Michigan: a half-finished load was kept as complete"
    finally:
        collect.mi_load = ml0_
        collect._MI_ROWS[:], collect._MI_SEC = r0_, collect._MI_SEC
        collect._MI_SEC.clear(); collect._MI_SEC.update(s0_)
        collect._LOAD_FAILED.clear()
    # Michigan stocking: DNR table rows placed by town/range/section through BLM PLSS; future dates, rows with no section and a section returned twice are left out
    assert collect.mi_secid("29N", "04W", "11") == "MI190290N0040W0SN110" and collect.mi_secid("2S", "12E", "1") == "MI190020S0120E0SN010", "Michigan section id wrong"
    assert collect.mi_secid(None, "04W", "11") is None and collect.mi_secid("29X", "04W", "11") is None, "Michigan: a bad town/range parsed"
    mr_, ms_, hj_, gt_ = list(collect._MI_ROWS), dict(collect._MI_SEC), collect.http_json, collect.get_text
    try:
        collect._MI_ROWS.clear(); collect._MI_SEC.clear()
        ms = lambda d: (datetime.date.today() + datetime.timedelta(days=d) - datetime.date(1970, 1, 1)).days * 86400000 + 13 * 3600000
        rows_ = [{"Water_Body_Name": "Boardman River", "SPEC_COMM_Alt": "Coho salmon   ", "Number_Fish_Stocked": 500, "stocking_date": ms(-10), "town": "27N", "range": "11W", "sec": "03"},
                 {"Water_Body_Name": "Boardman River", "SPEC_COMM_Alt": "Brown trout", "Number_Fish_Stocked": 900, "stocking_date": ms(5), "town": "27N", "range": "11W", "sec": "03"},
                 {"Water_Body_Name": "Lake Michigan", "SPEC_COMM_Alt": "Lake trout", "Number_Fish_Stocked": 9000, "stocking_date": ms(-20), "town": None, "range": None, "sec": None},
                 {"Water_Body_Name": "Twin Lake", "SPEC_COMM_Alt": "Walleye", "Number_Fish_Stocked": 70, "stocking_date": ms(-30), "town": "27N", "range": "11W", "sec": "04"}]
        collect.http_json = lambda u, *a, **k: {"features": [{"attributes": r} for r in rows_]}
        sq = lambda k, x, y: {"attributes": {"FRSTDIVID": k}, "geometry": {"rings": [[[x, y], [x + 0.02, y], [x + 0.02, y + 0.014], [x, y + 0.014], [x, y]]]}}
        calls_ = []
        collect.get_text = lambda u, *a, **k: calls_.append(u) or json.dumps({"features": [sq("MI190270N0110W0SN030", -85.63, 44.75), sq("MI190270N0110W0SN040", -85.66, 44.75), sq("MI190270N0110W0SN040", -85.0, 44.0)]})
        got_ = collect.fetch_stocking_mi(44.757, -85.62, 35)
        assert [(r["water"], r["species"], r["num"], r["size"]) for r in got_] == [("Boardman River", "Coho salmon", 500, None)] and got_[0]["mi"] < 1, "Michigan: future, no-section or twice-returned section rows kept: %r" % got_
        assert collect.fetch_stocking_mi(30.0, -90.0, 35) == [] and len(calls_) == 1, "Michigan: far gauge got rows or sections re-downloaded"
        collect._MI_ROWS.clear(); collect._MI_SEC.clear()
        collect.http_json = lambda u, *a, **k: {"features": []}
        try:
            collect.fetch_stocking_mi(44.757, -85.62, 35)
            raise AssertionError("Michigan: an empty table passed silently")
        except RuntimeError:
            pass
        n_ = len(calls_)
        try:
            collect.fetch_stocking_mi(44.757, -85.62, 35)
            raise AssertionError("Michigan: the next gauge after a failed load read as no stocking")
        except RuntimeError:
            pass
        assert len(calls_) == n_, "Michigan: an empty table re-downloaded at the next gauge"
    finally:
        collect._MI_ROWS[:], collect.http_json, collect.get_text = mr_, hj_, gt_
        collect._LOAD_FAILED.clear()
        collect._MI_SEC.clear(); collect._MI_SEC.update(ms_)
    # Iowa community trout: past dates only, postponed and future dropped, ambiguous or missing names left out, format change raises once
    td = datetime.date.today()
    p1, p2, fut = (td - datetime.timedelta(days=20)).strftime("%m/%d/%y"), (td - datetime.timedelta(days=200)).strftime("%m/%d/%Y"), (td + datetime.timedelta(days=5)).strftime("%m/%d/%Y")
    page = ("<table><tr><th>Waterbody</th><th>Location</th><th>Fall</th><th>Spring</th></tr>"
            "<tr><td>Ada Hayden Heritage Park Lake</td><td>Ames</td><td>%s - Noon</td><td>%s - 10 a.m.</td></tr>"
            "<tr><td>Discovery Park Pond</td><td>Muscatine</td><td>%s - 10 a.m. - postponed to Nov. 20 due to warm water temperatures</td><td></td></tr>"
            "<tr><td>Blue Pit</td><td>Mason City</td><td>%s - 11 a.m.</td><td></td></tr>"
            "<tr><td>Twin Pond</td><td>X</td><td>%s - Noon</td><td></td></tr>"
            "<tr><td>Stolley Pond</td><td>Spencer</td><td>%s - Noon</td><td></td></tr></table>") % (p1, p2, p1, fut, p1, p1)
    atlas = {"features": [{"attributes": {"lakeCode": c, "lakeName": n}, "geometry": {"x": x, "y": y}} for c, n, x, y in (
        ("AHL85", "Ada Hayden Heritage Park Lake", -93.6264, 42.0652), ("DPP70", "Discovery Park Pond", -91.05, 41.42), ("BLP17", "Blue Pit", -93.2, 43.15),
        ("TW1", "Twin Pond", -93.6, 42.0), ("TW2", "Twin Pond", -93.5, 42.1))]}
    old = collect.get_text
    collect.get_text = lambda u, *a, **k: page if "iowadnr.gov/things-do" in u else json.dumps(atlas)
    try:
        collect._IA.clear()
        r = collect.fetch_stocking_ia(42.0258, -93.6146, 35)
        assert sorted(x["date"] for x in r) == sorted([(td - datetime.timedelta(days=20)).isoformat(), (td - datetime.timedelta(days=200)).isoformat()]), r
        assert all(x["water"] == "Ada Hayden Heritage Park Lake (Ames)" and x["species"] == "Trout" and x["num"] is None and x["mi"] == 2.8 for x in r), r
        assert collect.fetch_stocking_ia(41.42, -91.05, 35) == []  # postponed Muscatine release is not shown
        collect._IA.clear()
        collect.get_text = lambda u, *a, **k: "<html>new layout</html>" if "iowadnr.gov/things-do" in u else json.dumps(atlas)
        try:
            collect.fetch_stocking_ia(42.0, -93.6, 35)
            assert False, "format change must raise"
        except RuntimeError:
            pass
        collect.get_text = lambda u, *a, **k: 1 / 0  # no re-download after the failure: a download here would raise ZeroDivisionError
        try:
            collect.fetch_stocking_ia(42.0, -93.6, 35)
            assert False, "Iowa: the next gauge after a failed load read as no stocking"
        except RuntimeError:
            pass
    finally:
        collect.get_text = old
        collect._IA.clear()
        collect._LOAD_FAILED.clear()
    # NM: weekly PDF parsed with stdlib only; species from section headers (carried over a page break); future, TOTAL rows dropped; exact name join
    import zlib as zl_
    def pg_(items):
        return zl_.compress("".join("/F1 %s Tf\nBT\n%s %s Td\n(%s) Tj\nET\n" % i for i in items).encode("latin-1"))
    fut_ = (datetime.date.today() + datetime.timedelta(days=3)).strftime("%m/%d/%Y")
    p1_ = pg_([(11, 25, 667, "Rio Grande Cutthroat Trout"), (8, 30, 642, "Water Name"), (8, 30, 617, "SAN ANTONIO RIVER"), (8, 150, 617, "SEVEN SPRINGS TROUT HATCHERY"),
               (8, 364, 617, "6.1"), (8, 394, 617, "160.00"), (8, 435, 617, "2,016"), (8, 471, 617, "10/20/2026"), (8, 30, 592, "TOTAL"), (8, 394, 592, "160.00"),
               (11, 25, 527, "Triploid Rainbow Trout"), (8, 30, 502, "FENTON LAKE"), (8, 404, 502, "11.2"), (8, 428, 502, "1,000.00"), (8, 473, 502, "2213"), (8, 491, 502, "10/19/2026"),
               (8, 30, 477, "PINE POND"), (8, 404, 477, "10.0"), (8, 473, 477, "50"), (8, 491, 477, fut_)])
    p2_ = pg_([(8, 30, 757, "Water Name"), (8, 30, 732, "CLEAR CREEK"), (8, 473, 732, "75"), (8, 491, 732, "10/21/2026"),
               (8, 30, 707, "CONSERVANCY PARK LAKE \\(aka Tingley Beach"), (8, 473, 707, "90"), (8, 491, 707, "10/21/2026")])
    pdf_ = b"%PDF-1.7\r\n1 0 obj<<>>stream\r\n" + p1_ + b"\r\nendstream\r\n2 0 obj<<>>stream\r\n" + p2_ + b"\r\nendstream\r\n"
    got_ = collect.nm_pdf(pdf_, datetime.date.today())
    assert got_[:2] == [("SAN ANTONIO RIVER", "Rio Grande Cutthroat Trout", 2016, 6.1, "2026-10-20"), ("FENTON LAKE", "Triploid Rainbow Trout", 2213, 11.2, "2026-10-19")], "NM: species, number or length misread: %r" % got_
    assert ("CLEAR CREEK", "Triploid Rainbow Trout", 75, None, "2026-10-21") in got_ and not any(w in ("TOTAL", "PINE POND") for w, *_ in got_), "NM: a page-2 row lost its species, or a TOTAL or future row was kept: %r" % got_
    assert ("CONSERVANCY PARK LAKE (AKA TINGLEY BEACH", "Triploid Rainbow Trout", 90, None, "2026-10-21") in got_, "NM: an escaped bracket misread"
    nr_, np_, gt_, hr_ = list(collect._NM_ROWS), dict(collect._NM_PTS), collect.get_text, collect.http_raw
    try:
        collect._NM_ROWS.clear(); collect._NM_PTS.clear()
        lay_ = {"features": [{"attributes": {"Waterbody_Name": "Fenton Lake", "FIMS_Code": "0712"}, "geometry": {"x": -106.73, "y": 35.88}},
                             {"attributes": {"Waterbody_Name": "Fenton Lake", "FIMS_Code": "712"}, "geometry": {"x": -106.70, "y": 35.86}},
                             {"attributes": {"Waterbody_Name": "Clear Creek", "FIMS_Code": "1209"}, "geometry": {"x": -106.6, "y": 35.8}},
                             {"attributes": {"Waterbody_Name": "Clear Creek", "FIMS_Code": "722"}, "geometry": {"x": -105.0, "y": 36.0}},
                             {"attributes": {"Waterbody_Name": "San Antonio River", "FIMS_Code": " "}, "geometry": {"x": -106.6, "y": 35.9}},
                             {"attributes": {"Waterbody_Name": "San Antonio River", "FIMS_Code": None}, "geometry": {"x": -106.5, "y": 35.9}}]}
        calls_ = []
        collect.get_text = lambda u, *a, **k: calls_.append(u) or ('<a href="https://wildlife.dgf.nm.gov/download/stocking-report-11-13-26/?wpdmdl=57400&refresh=x">' if "weekly-report" in u else json.dumps(lay_))
        collect.http_raw = lambda u, *a, **k: calls_.append(u) or pdf_
        r_ = collect.fetch_stocking_nm(35.85, -106.72, 35)
        assert [(x["water"], x["num"], x["mi"], x["species"], x["size"]) for x in r_] == [("Fenton Lake", 2213, 1.3, "Triploid Rainbow Trout", 11.2)], \
            "NM: one water (two access points, one FIMS code) must join; a name on two codes or two blank codes must not: %r" % r_
        assert collect.fetch_stocking_nm(35.85, -106.72, 35) == r_ and len(calls_) == 3, "NM: report page, PDFs or layer re-downloaded at the next gauge"
        assert collect.fetch_stocking_nm(32.3, -106.7, 35) == [], "NM: a gauge with no stocked water nearby must get nothing"
        collect._NM_ROWS.clear(); calls_.clear()
        collect.http_raw = lambda u, *a, **k: calls_.append(u) or b"%PDF-1.7 no streams"
        try:
            collect.fetch_stocking_nm(35.85, -106.72, 35)
            raise AssertionError("NM: an empty parse passed silently")
        except RuntimeError:
            pass
        try:
            collect.fetch_stocking_nm(35.85, -106.72, 35)
            raise AssertionError("NM: the next gauge after a failed load read as no stocking")
        except RuntimeError:
            pass
        assert len(calls_) == 2 and not collect._NM_ROWS, "NM: an empty parse re-downloaded at the next gauge, or left rows"
        collect._LOAD_FAILED.clear(); calls_.clear()
        n2_ = [0]
        def half_(u, *a, **k):  # the second week's PDF fails: no week of this run is kept (all or nothing)
            n2_[0] += 1
            if n2_[0] == 2:
                raise OSError("PDF timed out")
            return pdf_
        collect.get_text = lambda u, *a, **k: '<a href="https://wildlife.dgf.nm.gov/download/stocking-report-11-13-26/?wpdmdl=1"><a href="https://wildlife.dgf.nm.gov/download/stocking-report-11-06-26/?wpdmdl=2">' if "weekly-report" in u else json.dumps(lay_)
        collect.http_raw = half_
        try:
            collect.fetch_stocking_nm(35.85, -106.72, 35)
        except OSError:
            pass
        assert not collect._NM_ROWS, "NM: a half-read set of weekly reports was kept as the whole record"
    finally:
        collect._NM_ROWS[:], collect.get_text, collect.http_raw = nr_, gt_, hr_
        collect._LOAD_FAILED.clear()
        collect._NM_PTS.clear(); collect._NM_PTS.update(np_)
    # review shots 2026-11-13: recreation sites on a phone: 3 columns (phone under the site), 3 nearest shown, the rest folded
    sites_ = [{"name": "Site %d Campground" % i, "mi": 1.0 + i, "fee": "", "url": "https://www.recreation.gov/x%d" % i, "phone": "406-522-252%d" % i, "type": "Campground", "activities": ["Fishing"], "org": "USFS", "reservable": True} for i in range(6)]
    rb_ = blocks3.b_recreation({"zone": datetime.timezone.utc, "rec": {"ridb": {"sites": sites_, "radius_mi": 15, "fetched_at": "2026-11-13T00:00:00+00:00"}}})
    if rb_:
        vis_ = rb_["body"].split("All 6 sites")[0]
        assert "Phone" not in re.findall(r"<th[^>]*>([^<]*)</th>", rb_["body"]) and vis_.count("Phone: (") == 3 and "All 6 sites" in rb_["body"], "recreation: phone column back, or more than 3 sites before the fold"
    # owner 2026-11-13 ('black screen on my phone'): pages open light (white cards) whatever the phone's dark-mode setting; dark only by the button
    from lib import page as pgm_
    assert "prefers-color-scheme" not in pgm_.THEME_JS and "'dark'" in pgm_.THEME_JS, "theme follows the phone's dark mode again"
    for f_ in ("page.py", "directory.py"):
        t_ = open(os.path.join(ROOT, "lib", f_), encoding="utf-8").read()
        assert '<html lang="en"><head>' not in t_, "%s: a page template opens without data-theme=light (dark until the script runs)" % f_
    # page order debate 2026-11-13: decisions before history. Snowpack in the outlook, key facts with past years, public land in Getting on the water,
    # coast tide table before the level chart before surf, red tide and king tides; recreation, public land and station air never in the side column
    pg_ = open(os.path.join(ROOT, "lib", "page.py"), encoding="utf-8").read()
    at_ = lambda s_: pg_.index(s_)
    us_ = pg_[pg_.index('if tab == "dashboard":  # one page per gauge'):]  # owner 2026-11-14: the reader is on the water to fish, paddle, swim or surf; water and weather first, flood last
    on_ = lambda *xs: all(us_.index(a) < us_.index(b) for a, b in zip(xs, xs[1:]))
    assert on_('"SEC:What the water is like now"', '"SEC:Weather at the river"', '"SEC:Level and flow"', '"SEC:Getting on the water"', '"SEC:River forecast"', '"SEC:Rain and longer outlook"', '"SEC:How today compares with past years"', '"FOLD:Flood record and history"'), "page order: water, weather, level, access, forecast, outlook, past years, flood fold"
    assert on_('"SEC:Rain and longer outlook"', "b_snotel(G)", '"SEC:How today compares with past years"', "b3.b_key_facts(G), b3.b_month_chart") and on_('"SEC:Getting on the water"', "b3.b_recreation(G), b_land(G)", '"SEC:River forecast"'), "page order: snowpack, public land or key facts moved"
    w_ = pg_[pg_.index('G.get("feed"):  # a gauge outside the US'):pg_.index('if tab == "dashboard":  # one page per gauge')]
    assert w_.index('"SEC:Level and flow"') < w_.index('"SEC:Weather at the river"') < w_.index('"SEC:Getting on the water"') < w_.index('"SEC:Records at this gauge"') < w_.index("b3.b_key_facts(G)"), "world page order: records came back above the water"
    assert at_("[b3.b_tides(G), sc, b3.b_surf(G), b3.b_redtide(G), b3.b_kingtide(G)") > 0, "page order: coast lead changed"
    # owner 2026-11-14: NWS flood statements sat above the weather and the water on a calm day; they go to the flood fold unless near, alerted, forecast or unknown
    from lib import forecast as fo_
    now_ = datetime.datetime(2026, 11, 14, 20, tzinfo=datetime.timezone.utc)
    imp_ = lambda **k: dict({"rec": {"nwps": {"impacts": [{"stage": 8.0, "statement": "Water reaches the low end of the riverside park trail near the bridge."}], "stage_units": "ft"}},
                              "now": now_, "age_min": 20, "lv": 1200.0, "sg": [], "fl": [], "alerts": [], "site": "x"}, **k)
    orig_ = fo_.impact_cur, fo_.live_alerts
    try:
        fo_.live_alerts = lambda G: G.get("alerts")
        fo_.impact_cur = lambda G, gap: G.get("_cur")
        assert not fo_.impacts_near(imp_(_cur=3.6)), "calm: 3.6 ft against an 8 ft impact kept the statements high"
        assert fo_.impacts_near(imp_(_cur=7.5)), "near: 7.5 ft against 8 ft moved the statements down"
        assert fo_.impacts_near(imp_(_cur=None)), "unknown reading treated as calm"
        assert fo_.impacts_near(imp_(_cur=3.6, age_min=999)), "an old reading treated as calm"
        assert fo_.impacts_near(imp_(_cur=3.6, alerts=[{"event": "Flood Watch"}])), "a live alert moved the statements down"
        assert fo_.impacts_near(imp_(_cur=3.6, alerts=None)), "alert feed down (unknown) treated as calm"
        G_ = imp_(_cur=0.2); G_["rec"]["nwps"]["impacts"][0]["stage"] = 1.0
        assert fo_.impacts_near(G_), "small creek: 0.2 ft against a 1 ft impact counted as calm"
        fc_ = {"primary_units": "ft", "points": [{"t": "2026-11-15T12:00:00Z", "primary": 8.4}]}
        G_ = imp_(_cur=3.6); G_["rec"]["nwps"]["forecast"] = fc_
        assert fo_.impacts_near(G_), "a forecast reaching the impact moved the statements down"
        fc_["points"][0]["t"] = "2026-11-13T12:00:00Z"
        assert not fo_.impacts_near(G_), "a past forecast point kept a calm day high"
    finally:
        fo_.impact_cur, fo_.live_alerts = orig_
    # owner 2026-11-14 "25 a day": tide-table coasts failed info gain for want of a tide chart; NOAA predictions drawn, our curve said so
    from lib import blocks3 as b3t_
    t0_ = now_
    hl_ = [(t0_ + datetime.timedelta(hours=h), v) for h, v in ((-2, 0.5), (4, 5.0), (10, 0.8), (16, 4.6), (22, 0.4), (28, 5.1), (34, 0.6), (40, 4.8), (46, 0.5), (52, 5.0))]
    cv_ = b3t_.tide_curve(hl_, t0_, t0_ + datetime.timedelta(hours=48))
    assert cv_ and all(0.4 <= v <= 5.1 for _, v in cv_) and abs(dict(cv_)[t0_ + datetime.timedelta(hours=4)] - 5.0) < 1e-9, "tide curve leaves NOAA's highs and lows or misses a high"
    assert b3t_.tide_curve(hl_[:1], t0_, t0_ + datetime.timedelta(hours=48)) == [], "one tide point drew a curve"
    Gt_ = {"tables": True, "now": now_, "zone": zoneinfo.ZoneInfo("America/New_York"), "rec": {"coops": {"pred": [], "hilo": [[t.isoformat(), v, "H" if v > 2 else "L"] for t, v in hl_]}}}
    ch_ = b3t_._tide_chart(Gt_)
    assert "NOAA predicted tide" in ch_ and "our calculation" in ch_ and "<svg" in ch_, "tide-table coast: no chart, or our curve not said to be ours"
    Gt_["rec"]["coops"]["pred"] = [[(t0_ + datetime.timedelta(minutes=6 * i)).isoformat(), 2.0] for i in range(280)]
    assert "next 28 hours" in b3t_._tide_chart(Gt_), "a 28 h NOAA file labelled as another span"
    assert "6-minute tide predictions" in b3t_._tide_chart(Gt_) and "our calculation" not in b3t_._tide_chart(Gt_), "NOAA's own curve credited to us"
    assert b3t_._tide_chart(dict(Gt_, tables=False)) == "", "a coast with a live level got a second tide chart"
    # AdSense review 2026-11-15: a column that is Unknown on every row is said once, not drawn as a wall of Unknown
    from lib.core import table as tbl_, tr as tr_
    t_ = tbl_(["Time", "Compared", "Height"], "".join(tr_([a, "Unknown", b]) for a, b in (("1", "4.1 ft"), ("2", "4.3 ft"))))
    assert "<th scope=\"col\">Compared" not in t_ and "Compared: Unknown for every row" in t_ and t_.count("<td>") == 4, "an all-Unknown column was drawn, or its note lost"
    t2_ = tbl_(["Time", "Compared"], tr_(["1", "Unknown"]) + tr_(["2", "3 ft"]))
    assert "Compared</th>" in t2_ and "for every row" not in t2_, "a column with one real value was dropped"
    assert "for every row" not in tbl_(["Time", "Compared"], tr_(["1", "Unknown"])), "a one-row table lost its only Unknown column (one row says it plainly)"
    from lib.core import credit_once as co1_
    c_ = co1_('<p class="src">Source: a. Credit: Data: U.S. Geological Survey. Credit: NWS x.</p><p class="src">Source: b. Credit: NWS x.</p><p class="src">Source: c. Credit: Data: U.S. Geological Survey.</p>')
    assert c_.count("Credit: NWS x.") == 1 and c_.count("U.S. Geological Survey.") == 1 and c_.count("Source:") == 3, "a source credit repeated on one page, or a Source line was lost"
    # owner 2026-11-15: the embed panel on pages outside the US too, with the agency credit its licence asks for
    wh_ = '<main id="main"><h1>Rhine at Kaub water level today</h1><p class="sub">Gauge KAUB</p><p class="answer">Low</p><div class="hero hero2"><div class="tile">60 cm</div></div><section>x</section></main>'
    we_ = world.embed_page("/rhine/kaub/", wh_, "pegelonline")
    assert we_ and "60 cm" in we_ and "<section>" not in we_ and "noindex" in we_ and "/rhine/kaub/" in we_ and (core_mod_credit := __import__("lib.core", fromlist=["SOURCES"]).SOURCES["pegelonline"]["credit"]) and core_mod_credit.split(":")[0] in we_, "world embed: tiles missing, the full page leaked in, indexable, or the agency credit lost"
    assert world.embed_page("/x/", "<main>no hero</main>", "ea") is None, "a world page with no tiles produced an empty embed"
    assert "Copy code" in world.embed_fold("/rhine/kaub/", "Rhine at Kaub") and "/embed/rhine/kaub/" in world.embed_fold("/rhine/kaub/", "Rhine at Kaub"), "world page lost the embed fold"
    # fix list 2026-11-15: NWS long-range outlook -999 (no chance for a category) showed as '-99900%' and held three pages
    assert b3t_.lro_ok(0.25) and b3t_.lro_ok("<0.05") and b3t_.lro_ok(0) and not b3t_.lro_ok(-999) and not b3t_.lro_ok("-999") and not b3t_.lro_ok(None) and not b3t_.lro_ok(1.5) and not b3t_.lro_ok(True), "flood outlook: a fill value or a non-chance was shown as a chance"
    # owner 2026-11-14: a flood alert reads bold red and links to the official NWS page so a reader can verify it
    from lib import ui as ui_, core as co_
    u_ = co_.nws_url({"lat": 37.2753, "lon": -107.8801})
    assert u_ == "https://forecast.weather.gov/MapClick.php?lat=37.2753&lon=-107.8801" and co_.nws_url({"lat": None, "lon": 1.0}) is None, "official NWS link wrong, or built without a position"
    bn_ = ui_.banner(1, "Flood Warning", None, u_, True)
    assert 'class="abanner fl"' in bn_ and 'href="%s"' % u_ in bn_ and "Verify on weather.gov" in bn_, "flood banner not red or not linked to weather.gov"
    assert "class=\"abanner\"" in ui_.banner(1, "Wind Advisory", None, None, False) and "href=\"#alerts\"" in ui_.banner(1, "x") and "Verify on" not in ui_.banner(1, "x"), "a non-flood banner turned red, or no position lost the fallback link"
    Ga_ = {"rec": {"nws": {"fetched_at": "2026-11-14T19:50:00Z", "alerts": [{"event": "Flood Warning", "severity": "Severe", "areaDesc": "La Plata", "headline": "Flood Warning issued", "ends": "2026-11-15T20:00:00Z"}]}},
           "now": now_, "zone": zoneinfo.ZoneInfo("America/Denver"), "lat": 37.2753, "lon": -107.8801, "site": "x"}
    ab_ = fo_.b_alerts(Ga_)["body"]
    assert 'class="alert sev-severe fl"' in ab_ and u_ in ab_, "flood alert card not red, or no official link to verify"
    Ga_["rec"]["nws"]["static"] = {"marine": "AMZ452"}
    assert "shmrn.php?mz=amz452" in fo_.b_alerts(Ga_)["body"], "coast: marine-zone alerts have no official page to verify on"
    assert co_.flood_red("Flood Warning") and co_.flood_red("Flash Flood Warning") and co_.flood_red("Coastal Flood Warning") and not co_.flood_red("Flood Advisory") and not co_.flood_red("Flood Watch") and not co_.flood_red("Coastal Flood Statement"), "red set on the wrong flood alerts"
    assert pg_.count("/%s/i.test(p.event||'')" % co_.FLOOD_RED) == 2, "page script and build disagree on which flood alerts are red"
    Ga_["rec"]["nws"]["alerts"][0]["event"] = "Flood Advisory"
    assert " fl\"" not in fo_.b_alerts(Ga_)["body"], "a flood advisory turned red"
    Ga_["rec"]["nws"]["alerts"][0]["event"] = "Flood Warning"
    css_ = open(os.path.join(ROOT, "templates", "site.css"), encoding="utf-8").read()
    assert ".abanner.fl b" in css_ and ".alert.fl>b:first-child" in css_ and "#b3261e" in css_, "flood alert red style gone"
    assert us_.index("b3.b_dam_facts(G)") > us_.index('"FOLD:Watershed, water quality and land"'), "dam facts (history) back above the water and weather"
    assert on_('"SEC:Level and flow"', "imp if near else None", '"SEC:Getting on the water"', '"FOLD:Flood record and history", None if near else imp'), "page order: calm-day impacts placement changed"
    side_ = re.search(r"SIDE = (\{[^}]*\})", pg_).group(1)
    assert not any(x in side_ for x in ('"recreation_sites"', '"public_land"', '"air_obs"')), "page order: a section went back to the side column (bottom of a phone)"
    # 2026-11-13: a low USGS quota skipped every weekly source, NOAA king tides included, so every coast showed Unknown
    from lib import cadence as cad_
    assert "key not in COAST_KEYS and USGS_OUT[0]" in open(os.path.join(ROOT, "collect.py"), encoding="utf-8").read() and not (cad_.WEEKLY & collect.COAST_KEYS) - {"floodtide"}, "a non-USGS weekly source waits on the USGS quota again, or a new place source joined WEEKLY unchecked"
    # 2026-11-13: the fish source line said 'licensed' (check.py BANNED) and the cloud refresh stopped; every new block's text now meets the banned list here first
    import check as ck_
    outs_ = [fb_(dict(fi_, fetched_at="2026-11-13T00:00:00+00:00")), sf_(sr_), rt_(rd_), kt_(base_), mf_(mp_), sk_(None, "Swift River")]
    for o_ in outs_:
        for pat_ in ck_.BANNED:
            assert not re.search(pat_, o_["body"] + " " + o_["source"]), "banned text in block %s: %s" % (o_["id"], pat_)
    # PLAN 39 (2026-11-13): a comment placed after the format string swallowed its arguments, so the note printed a literal %s
    from lib.hero import nws_point_note as npn_
    n_ = npn_({"rec": {"nwps": {"name": "Ohio River at McAlpine Lower", "impacts": []}}, "place": "Louisville", "river": "Ohio River", "sg": [], "lv": None})
    assert "%s" not in n_ and "McAlpine Lower" in n_ and "nearby place" not in n_, "NWS point note: %r" % n_
    from lib.page import flood_stage_txt as fst_
    assert fst_({"categories": {"minor": 30.0}}) == "flood stage 30 ft" and fst_({"categories": {"minor": -9999}}) == "", "description flood stage"
    # PLAN 39 (Albuquerque): a same-river neighbour without a page is named, unlinked; a built one keeps its link
    import datetime as dt_
    from lib.page import b_related as brl_
    t_ = dt_.datetime(2026, 11, 13, 11, tzinfo=dt_.timezone.utc)
    Gr_ = {"rec": {"related": {"items": [{"site": "A", "relation": "upstream", "flow": 100.0, "time": "2026-11-13T10:00:00+00:00"}, {"site": "B", "relation": "downstream", "flow": 90.0, "time": "2026-11-13T10:00:00+00:00"}]}},
           "river": "Rio Grande", "now": t_, "lat": 35.0, "lon": -106.6, "zone": __import__("zoneinfo").ZoneInfo("America/Denver"), "lake": True, "sg": [(t_, 5.0, "ft")], "obs": "Nov 13"}
    br_ = brl_(Gr_, {"A": {"river": "Rio Grande", "place": "San Felipe", "water_url": "/river/a/", "_built": False}, "B": {"river": "Rio Grande", "place": "Isleta", "water_url": "/river/b/", "_built": True}})
    assert br_ and "San Felipe" in br_["body"] and "/river/a/" not in br_["body"] and "/river/b/" in br_["body"] and br_["heading"] == "Upstream and downstream gauges", "related gauges: unbuilt neighbour"
    assert brl_(Gr_, {}) is None, "related gauges: no known neighbour must show no block"
    pr_ = {"A": {"river": "Rio Grande", "place": "San Felipe", "water_url": "/river/a/", "_built": False}}
    assert brl_(dict(Gr_, lt=t_), pr_)["tag"] == "live" and brl_(dict(Gr_, lt=t_ - dt_.timedelta(hours=26)), pr_)["tag"] == "agency", "related gauges: this gauge's 26 h old reading shown as live (break_blocks stale26h)"
    # fresh review 2026-11-14: an unbuilt neighbour's reading has passed no page gate
    nb_ = lambda **kw: dict({"site": "A", "relation": "upstream", "flow": 100.0, "time": "2026-11-13T10:00:00+00:00", "ll": (35.3, -106.5)}, **kw)
    rb_ = lambda it, nm="San Felipe": brl_(dict(Gr_, lt=t_, rec={"related": {"items": [it]}}), {"A": {"river": "Rio Grande", "place": nm, "water_url": "/river/a/", "_built": False}})
    assert "mi away" in rb_(nb_())["body"], "related gauges: an unbuilt neighbour lost its distance"
    assert rb_(nb_(time="2026-11-13T15:00:00+00:00")) is None and rb_(nb_(time="2026-10-01T10:00:00+00:00")) is None and rb_(nb_(flow=-999999.0)) is None and rb_(nb_(), "abv 08313000") is None, "related gauges: a future time, a month-old reading, the -999999 fill or a gauge-number name was shown"
    assert brl_(dict(Gr_, lt=t_ - dt_.timedelta(hours=5)), pr_)["tag"] == "agency", "related gauges: this gauge's 5 h old reading kept the live badge the rest of the page dropped"
    from lib.directory import world_status as ws_
    ts_ = "2026-11-13T10:30:00Z"
    assert ws_([{"cm": 10, "then": None, "time": ts_}, {"cm": 10, "then": 5, "time": ts_}], t_) == "Of 2 gauges reporting now: 1 higher than 24 hours earlier, 0 lower, 1 with no reading 24 hours earlier.", "world status: counts do not add up"
    assert "Our label: 1 High" in ws_([{"cm": 10, "then": 5, "time": ts_, "state": "high"}], t_, ours=True) and ws_([{"cm": 10, "then": 5, "time": "2026-11-13T13:00:00Z"}], t_) == "", "world status: Canada's own calculation called the agency's, or a future time counted as reporting"
    # 2026-11-14: species names in <i> are names, not typos; doubled words elsewhere still fail
    q_ = '<section class="card blk" id="wpc_outlooks"><p>Flooding on on ramp to north bound 101.</p></section>'
    assert not [b for b in check_.check_html(pg(q_), "x") if "doubled" in b] and [b for b in check_.check_html(pg("lanes on on the bridge"), "x") if "doubled" in b], "quoted NWS storm report held a page, or our own 'on on' passed (Russian River 2026-11-15)"
    assert not [b for b in check_.check_html(pg("Atlantic silverside | <i>Menidia menidia</i>"), "x") if "doubled" in b] and [b for b in check_.check_html(pg("the the river"), "x") if "doubled" in b], "doubled word: a scientific name failed or a typo passed"
    # PLAN 39g: the world hub's plain sentence counts only live rows; tide hubs and dead feeds say nothing
    from lib.directory import world_status as ws_
    ts_ = "2026-11-13T10:30:00Z"
    wr_ = [{"cm": 266, "then": 255, "time": ts_, "state": "unknown"}, {"cm": 216, "then": 205, "time": ts_, "state": "normal"}, {"cm": 303, "then": 321, "time": ts_, "state": "normal"},
           {"cm": 259, "then": 258, "time": ts_}, {"cm": 100, "then": 50, "time": "2026-11-10T10:00:00Z", "state": "high"}]
    assert ws_(wr_, t_) == "Of 4 gauges reporting now: 2 higher than 24 hours earlier, 1 lower, 1 about the same. Agency label: 2 Normal; 2 without one.", ws_(wr_, t_)
    assert ws_(wr_, t_, tide=True) == "" and ws_([{"cm": None, "time": ts_}], t_) == "" and ws_([], t_) == "", "world status: tide or no live gauge must say nothing"
    assert ws_([{"cm": 1.50, "then": 1.49, "time": ts_, "unit": "m"}], t_) == "Of 1 gauge reporting now: 0 higher than 24 hours earlier, 0 lower, 1 about the same.", "world status: metres tolerance"
    from lib.hero import impact_flow as if_
    g_ = lambda cats, sg: {"rec": {"nwps": {"categories": cats, "impacts": [{"stage": 25000.0}]}}, "sg": sg}
    assert if_(g_({}, [["t", 3.2, {}]])) and not if_({"rec": {"nwps": {"categories": {}, "impacts": [{"stage": 12.0}]}}, "sg": [["t", 3.2, {}]]}) and if_(g_({"minor": 10.0}, [])) and not if_(g_({}, [])) and not if_({"rec": {"nwps": {"categories": {}, "impacts": [{"stage": 6.0}]}}, "sg": [["t", 0.4, {}]]}), "impact_flow: cfs impacts at a point with no flood stages read as feet (fix list 2026-11-16 Cowlitz)"
    from lib import world as wl_
    h_ = '<main><a class="abanner" href="https://forecast.weather.gov/MapClick.php?lat=50.0&lon=7.7"><b>1 alert</b><em>Verify on weather.gov</em></a><section id="alerts"><p>Frost</p><p><a href="https://forecast.weather.gov/MapClick.php?lat=50.0&lon=7.7">Check these alerts on the official NWS page for this location (weather.gov)</a></p></section></main>'
    o_ = wl_.localize(h_, __import__("collections").defaultdict(str, wl_.FEEDS["pegelonline"], station="Kaub"), "Rhine", "Kaub", "/rhine/")
    assert "weather.gov" not in o_ and 'href="#alerts"' in o_, "world page kept the US NWS alert link (fix list 2026-11-16: 44 world pages held)"
    from lib import page as pe_
    sn_ = pe_.embed_snippet("/lake/a/", "A water level")
    assert 'style="border:0' in sn_ and 'height="640"' in sn_ and "<script" not in sn_ and "Live data from" in sn_, "embed: the snippet needs a script, a frame border or lost its credit line (WordPress strips scripts, 2026-11-18)"
    ol_ = pe_.oembed_link("/lake/a/", "A water level")
    assert 'type="application/json+oembed"' in ol_ and "oembed?url=https%3A%2F%2Friverwaterlevels.com%2Flake%2Fa%2F&amp;format=json" in ol_, "embed: the oEmbed discovery line is missing or malformed"
    fo_ = pe_.embed_fold_html(sn_)
    assert 'id="embed"' in fo_ and 'data-src="https://riverwaterlevels.com/embed/lake/a/"' in fo_ and 'data-c="https://riverwaterlevels.com/lake/a/"' in fo_ and fo_.index("Copy link") < fo_.index("Copy code") and "Live data from" in fo_, "embed: the pop-up lost the page link (first), the code or its credit line, or the lazy preview"
    h_ = '<main><h1>X</h1><div class="hero"><div class="tile">1</div></div><p>rest</p></main>'
    assert world.after_hero(h_, "[A]") == '<main><h1>X</h1><div class="hero"><div class="tile">1</div></div>[A]<p>rest</p></main>', "embed: the share button is not right under the readings"
    real_hero_ = pe_.hero
    try:
        pe_.hero = lambda G, pages=None: '<div class="hero"><div class="tile flow">1</div></div>'
        up_ = pe_.embed_page({"row": {"dashboard_url": "/river/a/b/"}, "river": "A River", "place": "B", "st": "TX", "site": "01234567", "obs": "Nov 18, 2:45 PM CST"}, [])
    finally:
        pe_.hero = real_hero_
    assert up_.startswith("<!doctype html>") and "rwlH" in up_ and up_.rstrip().endswith("</html>"), "embed: the US panel did not build (2026-11-18 release stopped on a format error)"
    pg_html_ = '<main><h1>K</h1><p class="sub">WSV gauge &middot; <span class="emb-bar"><button class="emb-open">Add this live level to your website</button></span></p><div class="hero"><div>2 m</div></div></main>'
    ep2_ = world.embed_page("/rhine/kaub/", pg_html_, "pegelonline")
    assert "Add this live level" not in ep2_ and "WSV gauge" in ep2_, "embed: the share button was copied into the panel other sites show"
    from lib import blocks3 as b3f_
    rf_ = os.path.join(ROOT, "data", "affiliate-ref.txt")
    old_ = open(rf_, encoding="utf-8").read() if os.path.exists(rf_) else ""
    try:
        open(rf_, "w", encoding="utf-8").write(""); b3f_._AFF.clear()
        assert b3f_.fishing_trips({"row": {"dashboard_url": "/lake/lake-conroe/"}, "river": "Lake Conroe"}) == "", "affiliate: a line showed before the owner's affiliate reference exists"
        open(rf_, "w", encoding="utf-8").write("a_aid=T"); b3f_._AFF.clear()
        fl_ = b3f_.fishing_trips({"row": {"dashboard_url": "/lake/lake-conroe/"}, "river": "Lake Conroe"})
        assert 'rel="sponsored' in fl_ and "a_aid=T" in fl_ and "commission" in fl_, "affiliate: the link lost its sponsored label, reference or disclosure"
        assert b3f_.fishing_trips({"row": {"dashboard_url": "/lake/unlisted/"}, "river": "X"}) == "", "affiliate: a water without checked trips got a link"
    finally:
        open(rf_, "w", encoding="utf-8").write(old_); b3f_._AFF.clear()
    from lib import blocks3 as b3w_
    wb_ = b3w_.b_webcams({"row": {"dashboard_url": "/lake/lake-conroe/"}})
    assert wb_ and wb_["tag"] == "ext" and 'href="https://lakeconroe.com/' in wb_["body"] and "<img" not in wb_["body"] and b3w_.b_webcams({"row": {"dashboard_url": "/lake/none/"}}) is None, "webcams: the hand-checked link is missing, an image was copied, or an unlisted water got a block"
    assert wb_["body"].count("<iframe") == 1 and 'src="https://lakeconroe.com/live-ez-video-embed/"' in wb_["body"] and 'href="https://ezboat.com"' in wb_["body"] and "ABC 13" in wb_["body"] and "abc" not in wb_["body"].split("<iframe")[1].split("</iframe>")[0].lower(), "webcams: the E-Z embed is missing, credits the wrong party, or something besides the operator's own embed was framed"
    _w = os.path.join(ROOT, "data", "webcams.csv"); _old = open(_w, encoding="utf-8").read()
    try:  # an embed row with the wrong business, link or host must never become an iframe
        open(_w, "w", encoding="utf-8").write(_old.replace("E-Z Boat Storage,2026-11-22", "Other Business,2026-11-22"))
        assert "<iframe" not in b3w_.b_webcams({"row": {"dashboard_url": "/lake/lake-conroe/"}})["body"], "webcams: a changed credit link still framed the camera"
        open(_w, "w", encoding="utf-8").write(_old.replace("https://lakeconroe.com/live-ez", "https://evil.example/live-ez"))
        assert "<iframe" not in b3w_.b_webcams({"row": {"dashboard_url": "/lake/lake-conroe/"}})["body"], "webcams: another host got framed"
    finally:
        open(_w, "w", encoding="utf-8").write(_old)
    from lib import directory as dr_  # /map/ (owner 2026-11-24): a dot only for a built gauge inside the picture, every state and world water in the lists, no page when nothing is built
    _mb = [{"site": "1", "state": "TX", "river": "Test River", "place": "Town", "water_url": "/river/test-river-tx/town/", "drainage_sqmi": "10"},
           {"site": "2", "state": "AK", "river": "Far River", "place": "North", "water_url": "/river/far-river-ak/north/", "drainage_sqmi": "5"}]
    _mg = {"1": {"lat": 30.0, "lon": -98.0, "p": 50.0}, "2": {"lat": 61.0, "lon": -150.0, "p": None}}
    _mp = dr_.map_page(_mb, _mg, [["Rhine at X", "/world/x/", 50.0, 8.0, "Germany Europe"]])
    assert _mp and _mp.count('class="dot ') == 1 and 'href="/river/test-river-tx/town/"' in _mp and "far-river-ak" not in _mp, "map: a dot is missing, or a gauge outside the lower-48 picture got one"
    assert 'href="/rivers/ak/"' in _mp and 'href="/rivers/tx/"' in _mp and '<h3>Germany</h3>' in _mp and 'href="/world/x/"' in _mp, "map: a state list or a world water is missing from the lists"
    assert _mp.count("<div") == _mp.count("</div>") and 'min-width:900px' in _mp and 'overflow-x:auto' in _mp, "map: the sideways-scroll wrapper is unbalanced or missing (dots overlap on a phone without it)"
    assert 'class="prose" style="max-width:none"' in _mp, "map: the 720 px reading column clips the 900 px picture on a laptop"
    _mg_off = {"1": {"lat": 30.0, "lon": -98.0, "p": 95.0, "offline": True}, "2": _mg["2"]}
    assert 'class="dot d-na"' in dr_.map_page(_mb, _mg_off, []) and 'class="dot w5"' not in dr_.map_page(_mb, _mg_off, []), "map: a gauge that stopped reporting kept a confident colour"
    _mg_lake = {"1": {"lat": 30.0, "lon": -98.0, "p": 95.0, "lake": "62614"}, "2": _mg["2"]}
    assert "water level compared with past years" in dr_.map_page(_mb, _mg_lake, [], ["TX"]).replace('title=""', "") or "water level compared" in dr_.map_page(_mb, _mg_lake, []), "map: a lake dot says flow"
    assert _mp.index('class="keyrow"') < _mp.index('class="gmap"') and 'white-space:nowrap' in dr_.EXTRA_CSS and '<span class="kk"><b class="d-na"></b>no</span>' in _mp, "map: the color key must come before the picture, and the long grey label must be able to wrap (a nowrap line pushes a phone sideways)"
    assert dr_.map_page([], {}, []) is None, "map: a page with no gauges must not be built"
    _mp2 = dr_.map_page(_mb, _mg, [], ["TX"])
    assert 'href="/rivers/ak/"' not in _mp2 and 'href="/rivers/tx/"' in _mp2 and " title=" not in _mp2.split('class="gmap"')[1].split("</div>")[0], "map: a state without a list page got a link (broken link refuses the deploy), or a dot kept its tooltip (330 bytes each)"
    from lib import common as cm_, page as pg_  # Adsterra banner (owner 2026-11-24): one slot, display only, off the legal pages, off the 404, off with a bad key
    _sl = cm_.ad_slot()
    assert _sl.count('id="adsl"') == 1 and "IntersectionObserver" in _sl and "Europe/" in _sl and "popunder" not in _sl.lower() and "window.open" not in _sl, "adsterra: slot missing, not lazy, loads for Europe, or carries popunder code"
    assert pg_.footer().startswith('<aside id="adsl"') and 'id="adsl"' not in pg_.footer(ads=False), "adsterra: footer slot missing, or still present where ads are off (legal pages, 404)"
    import check as ck_
    assert any("legal" in x for x in ck_.ad_gaps("terms/index.html", _sl)) and not ck_.ad_gaps("river/x/y/index.html", _sl), "adsterra: the gate misses a slot on a legal page, or flags a normal page"
    assert any("pop-under" in x for x in ck_.ad_gaps("river/x/y/index.html", _sl + "<script>window.open('x')</script>")), "adsterra: the gate misses pop-under code"
    _old_dir = cm_.DATA
    try:
        cm_.DATA = os.path.join(ROOT, "tools", "no-such-dir")
        cm_.ad_slot.cache_clear()
        assert cm_.ad_slot() == "", "adsterra: a missing config must turn the slot off"
    finally:
        cm_.DATA = _old_dir
        cm_.ad_slot.cache_clear()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    es_edges()
    from clean_names import street as st_
    assert st_("14th Saint At Columbus") == "14th Street At Columbus" and st_("Ks-mo Saint Line") == "Ks-mo State Line", "names: 'St' after a street name still reads Saint (fix list 2026-11-19)"
    assert st_("Near Saint Xavier") == "Near Saint Xavier" and st_("Macklind Avenue Saint Louis") == "Macklind Avenue Saint Louis" and st_("Saint Johns") == "Saint Johns", "names: a real Saint place became Street"
    import csv as csv_
    bad_ = [r["site"] for r in csv_.DictReader(open(os.path.join(ROOT, "data", "waves.csv"), encoding="utf-8")) if r["status"] != "live" and st_(r["place"]) != r["place"]]
    assert not bad_, "names: queued gauges still say Saint for Street: %s" % bad_[:5]
    print("selftest OK")
