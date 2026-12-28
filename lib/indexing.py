"""Which pages may be indexed: the per-batch kill switch. One file decides: data/index-allow.json = {"open": false, "site_pages": false, "allow": []}.
- open false (the pre-launch hold): the production hosts send X-Robots-Tag: noindex for every page (templates/_headers) and every page also carries <meta name="robots" content="noindex,follow">.
- open true: the header rule for the production hosts is removed. A page is indexable only when it is allowed: gauge pages (and their Forecast page) only if the gauge URL is in "allow";
  every other page (home, state, river hubs, trust pages, status) only if "site_pages" is true. Every other page keeps <meta name="robots" content="noindex,follow"> and is left out of sitemap.xml.
- data/google-hide.txt (owner 2026-12-28): one URL a line, a page with no search click and at most one visit. It stays online, in the sitemap and on Bing, and carries a noindex for Google only. Delete the line to undo.
- To pull a batch back: remove its URLs from "allow" (or set open false) and deploy; the next 30-minute refresh serves noindex for them. Search engines drop a page only after they recrawl it, so this is fast to apply and slow to take effect: release small batches."""
import json, os, re

GAUGE = re.compile(r"^/(?:river/[^/]+/[^/]+|lake/[^/]+|coast/[^/]+)/(forecast/)?$")  # lakes enter Google only through open_wave too (review 2026-11-06)
DEFAULT = {"open": False, "site_pages": False, "allow": []}


def load(root):
    p = os.path.join(root, "data", "index-allow.json")
    cfg = dict(DEFAULT)
    if os.path.exists(p):
        cfg.update(json.load(open(p, encoding="utf-8")))
    cfg["allow"] = set(cfg.get("allow") or [])
    cfg["pulled"] = set(cfg.get("pulled") or [])  # any page pulled by hand (open_wave --pull): world pages are site pages, so the allow list alone could not pull one
    try:
        with open(os.path.join(root, "data", "google-hide.txt"), encoding="utf-8") as f:
            cfg["google_hide"] = {l.strip() for l in f if l.strip()}
    except OSError:
        cfg["google_hide"] = set()
    try:  # owner 2026-11-09 "pages that slip through gates": a world feed listed in data/world-pages.json with "hold" stays noindex (and off the sitemap), hub and pages, until its phone review passes
        cfg["held"] = tuple("/%s/" % w["slug"] for w in json.load(open(os.path.join(root, "data", "world-pages.json"), encoding="utf-8")) if w.get("hold"))
    except (OSError, ValueError, KeyError, TypeError):
        cfg["held"] = ()
    if os.environ.get("RWL_NOINDEX"):  # preview builds (preview.yml): every page noindex
        cfg["open"] = False
    return cfg


def indexable(url, cfg):
    if not cfg["open"] or (url.startswith("/embed/") and url != "/embed/") or url == "/status/":  # embed panels are framed copies of the gauge page; /status/ is an operations page
        return False
    if url in cfg.get("pulled", ()):
        return False
    if url.startswith(tuple(cfg.get("held") or ())):
        return False
    if GAUGE.match(url):
        return url.replace("forecast/", "") in cfg["allow"]
    gate = "/es/" if url.startswith("/es/") else url if url == "/map/" else None  # the Spain pages are one template: one "/es/" entry opens the hub and all of them
    if gate:  # a new template: noindex until its phone shots were read and it is listed in data/reviewed.json "passed" (CLAUDE.md Reviews)
        try:
            ok = gate in json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "reviewed.json"), encoding="utf-8")).get("passed", [])
        except (OSError, ValueError):
            ok = False
        return bool(cfg["site_pages"]) and ok
    return bool(cfg["site_pages"])


def robots_meta(url, cfg):
    if not indexable(url, cfg):
        return '<meta name="robots" content="noindex,follow">'
    return '<meta name="googlebot" content="noindex,follow">' if url.replace("forecast/", "") in cfg.get("google_hide", ()) else ""


def tag_in(html):
    """The index tag a built page carries in its <head>, or ""."""
    m = re.search(r'<meta name="(?:robots|googlebot)" content="noindex,follow">', html.split("</head>")[0])
    return m.group(0) if m else ""


def sitemap_ok(url, cfg):
    """In hold mode the sitemap lists every page (nothing is indexable anyway, and it keeps the structure testable); in open mode only indexable pages."""
    return True if not cfg["open"] else indexable(url, cfg)


def headers(template_text, cfg):
    """templates/_headers with the production noindex rules removed when the site is open (the workers.dev address always stays noindex)."""
    if not cfg["open"]:
        return template_text
    out, skip = [], False
    for line in template_text.splitlines():
        if re.match(r"https://(www\.)?riverwaterlevels\.com/\*", line):
            skip = True
            continue
        if skip and line.startswith((" ", "\t")) and "X-Robots-Tag" in line:
            skip = False
            continue
        skip = False
        out.append(line)
    return "\n".join(out) + "\n"


def stuck_line(o):
    """The watchdog's alarm text for data/open-wave-last.json: live pages held out of Google for a fixable reason, else None."""
    return "%d live page(s) never opened to Google: %s" % (len(o["stuck"]), "; ".join(o["stuck"][:3])) if (o or {}).get("stuck") else None
