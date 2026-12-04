#!/usr/bin/env python3
"""Static site generator for the portfolio.

Reads data/site.json + data/projects.json + data/policies.json (whose bodies
live in data/policies/*.md), writes index.html (contact lives in its #contact
section), contact.html (a redirect stub for the old URL), projects/<slug>.html,
privacy/<slug>.html, 404.html, sitemap.xml and robots.txt.

No third-party dependencies. Run:  python3 build.py
"""

import datetime
import html
import json
import pathlib
import re
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / "data"
PROJECT_DIR = ROOT / "projects"
PRIVACY_DIR = ROOT / "privacy"
POLICY_DIR = DATA / "policies"

SITE = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
PROJECTS = json.loads((DATA / "projects.json").read_text(encoding="utf-8"))
POLICIES = json.loads((DATA / "policies.json").read_text(encoding="utf-8"))
POLICY_BY_PROJECT = {p["project"]: p for p in POLICIES if p.get("project")}

# Written by fetch_contributions.py. Optional: without it the home page simply
# drops the GitHub activity section instead of failing the build.
CONTRIB_PATH = DATA / "contributions.json"
CONTRIB = (
    json.loads(CONTRIB_PATH.read_text(encoding="utf-8"))
    if CONTRIB_PATH.exists()
    else None
)

# A hand-refreshed snapshot of the Upwork profile's completed jobs. Optional in
# the same way contributions.json is: without it the home page drops the client
# reviews section rather than failing the build.
TESTIMONIALS_PATH = DATA / "testimonials.json"
TESTIMONIALS = (
    json.loads(TESTIMONIALS_PATH.read_text(encoding="utf-8"))
    if TESTIMONIALS_PATH.exists()
    else None
)

# Work that never shipped as an App Store app of its own, such as an SDK inside
# other companies' apps. Optional: without the file the home page drops the
# section. Each slug owns only projects/<slug>.html -- no icon, screenshots or
# collage -- so fetch_screenshots.py never sees these.
CASE_STUDIES_PATH = DATA / "case_studies.json"
CASE_STUDIES = (
    json.loads(CASE_STUDIES_PATH.read_text(encoding="utf-8"))
    if CASE_STUDIES_PATH.exists()
    else []
)

# Recommendations copied by hand from the LinkedIn profile. LinkedIn serves
# signed-out clients an auth wall, so there is nothing to scrape. Optional like
# the files above: without it the home page drops the section.
LINKEDIN_PATH = DATA / "linkedin.json"
LINKEDIN = (
    json.loads(LINKEDIN_PATH.read_text(encoding="utf-8"))
    if LINKEDIN_PATH.exists()
    else None
)

BASE_URL = SITE["baseUrl"].rstrip("/")

# Cookieless page-view and event counting. Optional: drop the key from
# site.json and every page builds without the script.
GOATCOUNTER = SITE.get("goatcounter")
BUILD_DATE = datetime.date.today().isoformat()


def image_size(path):
    """Read (width, height) from a PNG or JPEG file without decoding pixels."""
    with open(path, "rb") as handle:
        blob = handle.read()

    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", blob[16:24])

    # JPEG: walk the marker segments until a start-of-frame carries the size.
    pos = 2
    while pos < len(blob):
        if blob[pos] != 0xFF:
            pos += 1
            continue
        marker = blob[pos + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        length = struct.unpack(">H", blob[pos + 2:pos + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", blob[pos + 5:pos + 9])
            return width, height
        pos += 2 + length
    raise ValueError("no size found in %s" % path)


def e(value):
    """Escape a value for HTML text/attribute context."""
    return html.escape(str(value), quote=True)


# --------------------------------------------------------------------------
# inline icons
# --------------------------------------------------------------------------

ICONS = {
    "appstore": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M16.36 12.9c-.02-2.3 1.88-3.4 1.96-3.45-1.07-1.56-2.73-1.78-3.32-1.8-1.41-.14-2.76.83-3.48.83-.72 0-1.83-.81-3.01-.79-1.55.02-2.98.9-3.78 2.29-1.61 2.79-.41 6.92 1.16 9.18.77 1.11 1.68 2.35 2.88 2.31 1.16-.05 1.6-.75 3-.75s1.79.75 3.01.72c1.24-.02 2.03-1.13 2.79-2.24.88-1.28 1.24-2.53 1.26-2.6-.03-.01-2.42-.93-2.44-3.7zM14.1 5.2c.64-.78 1.07-1.86.95-2.94-.92.04-2.03.61-2.69 1.38-.59.69-1.11 1.79-.97 2.84 1.03.08 2.07-.52 2.71-1.28z"/></svg>',
    "download": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
    "mail": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/></svg>',
    "linkedin": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M4.98 3.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 0 1 0-5zM3 9h4v12H3zM9 9h3.8v1.7h.05c.53-1 1.83-2.05 3.77-2.05 4.03 0 4.78 2.65 4.78 6.1V21h-4v-5.4c0-1.29-.02-2.95-1.8-2.95-1.8 0-2.07 1.4-2.07 2.85V21H9z"/></svg>',
    "github": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 .5C5.37.5 0 5.87 0 12.5c0 5.3 3.44 9.8 8.2 11.39.6.11.82-.26.82-.58v-2.2c-3.34.72-4.04-1.42-4.04-1.42-.55-1.4-1.34-1.77-1.34-1.77-1.09-.75.08-.73.08-.73 1.2.09 1.84 1.24 1.84 1.24 1.07 1.84 2.8 1.31 3.49 1 .1-.78.42-1.31.76-1.61-2.67-.3-5.47-1.34-5.47-5.96 0-1.32.47-2.39 1.24-3.23-.13-.3-.54-1.52.11-3.18 0 0 1.01-.32 3.3 1.23a11.5 11.5 0 0 1 6.01 0c2.29-1.55 3.3-1.23 3.3-1.23.65 1.66.24 2.88.12 3.18.77.84 1.23 1.91 1.23 3.23 0 4.63-2.8 5.65-5.48 5.95.43.37.81 1.1.81 2.22v3.29c0 .32.22.7.83.58A12.01 12.01 0 0 0 24 12.5C24 5.87 18.63.5 12 .5z"/></svg>',
    "upwork": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M18.56 5.9c-1.9 0-3.4 1.24-4 3.23-.93-1.4-1.63-3.1-2.04-4.53H9.47v5.5c0 1.09-.88 1.98-1.97 1.98a1.98 1.98 0 0 1-1.98-1.98V4.6H2.47v5.5A5 5 0 0 0 7.5 15.1a5 5 0 0 0 5-5.01v-.92c.4.83.9 1.7 1.5 2.47l-1.28 6.02h3.1l.92-4.36c.81.52 1.74.83 2.82.83 2.3 0 4.18-1.88 4.18-4.2 0-2.3-1.88-4.03-4.18-4.03zm0 5.68c-.87 0-1.74-.37-2.44-.97l.21-.85v-.02c.15-.9.65-2.4 2.23-2.4 1.18 0 2.14.96 2.14 2.14 0 1.16-.96 2.1-2.14 2.1z"/></svg>',
    "phone": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.4 2.1L8.1 9.9a16 16 0 0 0 6 6l1.4-1.3a2 2 0 0 1 2.1-.5c.9.4 1.8.6 2.7.8a2 2 0 0 1 1.7 2z"/></svg>',
    "whatsapp": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12.04 2C6.6 2 2.2 6.4 2.2 11.84c0 1.74.46 3.44 1.32 4.94L2 22l5.36-1.4a9.8 9.8 0 0 0 4.68 1.2h.01c5.43 0 9.84-4.4 9.84-9.84 0-2.63-1.02-5.1-2.88-6.96A9.78 9.78 0 0 0 12.04 2zm0 17.98h-.01a8.2 8.2 0 0 1-4.16-1.14l-.3-.18-3.1.81.83-3.02-.2-.31a8.13 8.13 0 0 1-1.25-4.3c0-4.51 3.68-8.18 8.2-8.18 2.19 0 4.24.85 5.79 2.4a8.13 8.13 0 0 1 2.4 5.79c0 4.52-3.68 8.13-8.2 8.13zm4.5-6.09c-.25-.13-1.46-.72-1.68-.8-.23-.08-.39-.13-.55.12-.17.25-.64.8-.78.97-.14.16-.29.18-.53.06-.25-.12-1.04-.38-1.98-1.22-.73-.65-1.23-1.46-1.37-1.7-.14-.25-.02-.38.11-.5.11-.11.25-.29.37-.44.13-.14.17-.25.25-.41.09-.17.04-.31-.02-.44-.06-.12-.55-1.34-.76-1.83-.2-.48-.4-.42-.55-.42h-.47c-.16 0-.42.06-.64.31-.22.25-.84.82-.84 2s.86 2.32.98 2.48c.12.17 1.7 2.6 4.12 3.64.58.25 1.03.4 1.38.51.58.19 1.1.16 1.52.1.46-.07 1.46-.6 1.66-1.18.21-.58.21-1.07.15-1.18-.06-.1-.22-.16-.47-.29z"/></svg>',
    "telegram": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M21.9 4.3 18.7 19.4c-.24 1.07-.88 1.33-1.78.83l-4.92-3.63-2.37 2.29c-.26.26-.48.48-.99.48l.36-5.02L18.1 6.2c.4-.35-.08-.55-.62-.2L6.2 13.14 1.35 11.6c-1.06-.33-1.08-1.06.22-1.57L20.53 2.7c.88-.33 1.65.2 1.37 1.6z"/></svg>',
    "logo": '<svg class="nav__logo" viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M16.36 12.9c-.02-2.3 1.88-3.4 1.96-3.45-1.07-1.56-2.73-1.78-3.32-1.8-1.41-.14-2.76.83-3.48.83-.72 0-1.83-.81-3.01-.79-1.55.02-2.98.9-3.78 2.29-1.61 2.79-.41 6.92 1.16 9.18.77 1.11 1.68 2.35 2.88 2.31 1.16-.05 1.6-.75 3-.75s1.79.75 3.01.72c1.24-.02 2.03-1.13 2.79-2.24.88-1.28 1.24-2.53 1.26-2.6-.03-.01-2.42-.93-2.44-3.7zM14.1 5.2c.64-.78 1.07-1.86.95-2.94-.92.04-2.03.61-2.69 1.38-.59.69-1.11 1.79-.97 2.84 1.03.08 2.07-.52 2.71-1.28z"/></svg>',
    "chevron-left": '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 4-8 8 8 8"/></svg>',
    "chevron-right": '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 4 8 8-8 8"/></svg>',
    "close": '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    "arrow-left": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5"/><path d="m12 19-7-7 7-7"/></svg>',
    "sun": '<svg class="icon-sun" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    "moon": '<svg class="icon-moon" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
    "star": '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="m12 2 3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14l-5-4.87 6.91-1.01L12 2z"/></svg>',
}


# --------------------------------------------------------------------------
# shared chrome
# --------------------------------------------------------------------------

NAV = [
    ("index.html", "Home", False),
    ("index.html#work", "Work", False),
]
# only worth a nav slot when data/testimonials.json actually put the section on
# the page — otherwise the link would point at an anchor that is not there
if TESTIMONIALS and TESTIMONIALS.get("reviews"):
    NAV.append(("index.html#reviews", "Reviews", True))
NAV += [
    ("index.html#experience", "Experience", True),
    ("index.html#contact", "Contact", False),
]


def link(prefix, href):
    """Resolve a nav href, keeping the home page on its canonical directory URL."""
    if href == "index.html":
        return prefix or "./"
    if href.startswith("index.html#"):
        return (prefix or "./") + "#" + href.split("#", 1)[1]
    return prefix + href


def head(title, description, prefix, canonical, og_image="assets/img/profile.jpg",
         og_image_size=(900, 900), og_image_alt=None, og_type="website",
         twitter_card="summary", noindex=False, preload=None):
    """Render <head> plus the opening body tags.

    `canonical` is the path under BASE_URL; pass "" for the home page so the
    site resolves on a single canonical URL instead of both / and /index.html.
    """
    canonical_url = BASE_URL + "/" + canonical
    robots = (
        "noindex, nofollow" if noindex else
        "index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"
    )
    alt = og_image_alt or title
    preload_tag = ""
    if preload:
        preload_tag = f'\n<link rel="preload" as="image" href="{prefix}{preload}" fetchpriority="high">'
    analytics_tag = ""
    if GOATCOUNTER:
        analytics_tag = (
            '\n<script data-goatcounter="%s" async src="https://gc.zgo.at/count.js"></script>'
            % e(GOATCOUNTER)
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(SITE['name'])}">
<meta name="robots" content="{robots}">
<meta name="color-scheme" content="dark light">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#08080a">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#fbfbfd">
<link rel="canonical" href="{e(canonical_url)}">
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="{e(SITE['name'])}">
<meta property="og:locale" content="en_US">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(canonical_url)}">
<meta property="og:image" content="{e(BASE_URL)}/{e(og_image)}">
<meta property="og:image:width" content="{og_image_size[0]}">
<meta property="og:image:height" content="{og_image_size[1]}">
<meta property="og:image:alt" content="{e(alt)}">
<meta name="twitter:card" content="{twitter_card}">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(description)}">
<meta name="twitter:image" content="{e(BASE_URL)}/{e(og_image)}">
<meta name="twitter:image:alt" content="{e(alt)}">
<link rel="icon" href="{prefix}assets/img/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{prefix}assets/img/profile-sm.jpg">
<link rel="stylesheet" href="{prefix}assets/css/style.css">{preload_tag}{analytics_tag}
<script>
  (function () {{
    document.documentElement.classList.add("js");
    try {{
      var t = localStorage.getItem("theme");
      if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
    }} catch (e) {{}}
  }})();
</script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
"""


def header(prefix, current):
    first_name, _, last_name = SITE["name"].partition(" ")
    links = []
    for href, label, optional in NAV:
        target = link(prefix, href)
        aria = ' aria-current="page"' if href == current else ""
        klass = ' class="is-optional"' if optional else ""
        links.append(f'<a href="{target}"{aria}{klass}>{e(label)}</a>')

    return f"""<header class="site-header">
  <div class="wrap">
    <nav class="nav" aria-label="Main">
      <a class="nav__brand" href="{link(prefix, "index.html")}">
        {ICONS['logo']}
        <span class="nav__name">{e(first_name)}<span class="nav__surname"> {e(last_name)}</span></span>
      </a>
      <div class="nav__links">
        {''.join(links)}
        <a href="{prefix}{e(SITE['links']['cv'])}" class="is-optional" download>CV</a>
      </div>
      <button class="theme-toggle" type="button" aria-label="Toggle colour theme">
        {ICONS['sun']}{ICONS['moon']}
      </button>
    </nav>
  </div>
</header>
"""


def footer(prefix, fab=True):
    links = SITE["links"]
    fab_html = ""
    if fab:
        fab_html = (
            f'<a class="fab" href="{link(prefix, "index.html#contact")}" aria-label="Get in touch">'
            f"{ICONS['mail']}<span>Get in touch</span></a>\n"
        )
    return fab_html + f"""<footer class="site-footer">
  <div class="wrap">
    <span>&copy; 2026 {e(SITE['name'])}. Built as static HTML, hosted on GitHub Pages.</span>
    <span class="footer-links">
      <a href="mailto:{e(SITE['email'])}">Email</a>
      <a href="tel:{e(SITE['phone'])}">{e(SITE["phoneDisplay"])}</a>
      <a href="{e(links['linkedin'])}" rel="noopener" target="_blank">LinkedIn</a>
      <a href="{e(links['github'])}" rel="noopener" target="_blank">GitHub</a>
      <a href="{e(links['upwork'])}" rel="noopener" target="_blank">Upwork</a>
      <a href="{prefix}privacy/">Privacy</a>
      <a href="{prefix}{e(links['cv'])}" download>CV</a>
    </span>
  </div>
</footer>
<script src="{prefix}assets/js/main.js" defer></script>
</body>
</html>
"""


def ld(payload):
    """Wrap a JSON-LD payload in its script tag."""
    return '<script type="application/ld+json">%s</script>' % json.dumps(payload)


PERSON_REF = {"@type": "Person", "name": SITE["name"], "@id": BASE_URL + "/#person"}


def person_schema():
    person = {
        "@context": "https://schema.org",
        "@type": "Person",
        "@id": BASE_URL + "/#person",
        "name": SITE["name"],
        "jobTitle": SITE["role"],
        "description": SITE["tagline"],
        "email": "mailto:" + SITE["email"],
        "telephone": SITE["phone"],
        "url": BASE_URL + "/",
        "image": BASE_URL + "/assets/img/profile.jpg",
        "sameAs": [SITE["links"]["linkedin"], SITE["links"]["github"], SITE["links"]["upwork"]],
        "knowsAbout": [
            "Mobile app development", "iOS development", "Swift", "Objective-C", "SwiftUI", "UIKit", "Combine",
            "The Composable Architecture", "HealthKit", "watchOS", "App Store release",
        ],
        "alumniOf": [
            {"@type": "CollegeOrUniversity", "name": school["school"]}
            for school in SITE["education"]
        ],
        "worksFor": {"@type": "Organization", "name": SITE["experience"][0]["company"]},
    }
    website = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "@id": BASE_URL + "/#website",
        "url": BASE_URL + "/",
        "name": SITE["name"],
        "description": SITE["tagline"],
        "inLanguage": "en",
        "publisher": {"@id": BASE_URL + "/#person"},
    }
    portfolio = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "iOS apps by " + SITE["name"],
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": index + 1,
                "url": f"{BASE_URL}/projects/{project['slug']}.html",
                "name": project["name"],
            }
            for index, project in enumerate(PROJECTS)
        ],
    }
    return ld(person) + ld(website) + ld(portfolio)


# --------------------------------------------------------------------------
# fragments
# --------------------------------------------------------------------------

def has_rating(project):
    """Whether the App Store has scored this app yet.

    A just-released app sits at zero ratings, and everything rating-shaped is
    dropped for it rather than printed: "★ 0 (0)" reads as a bad score, and an
    aggregateRating with ratingCount 0 is invalid structured data.
    """
    return bool(project["rating"]) and project["ratingCount"] not in ("", "0")


def showcase_item(project, prefix):
    """One app in the home page's work showcase: a phone and a store tile.

    The phone plays the app's own App Store screenshots. Only the first one is
    a real src. The rest wait in data-src until main.js starts the carousel, so
    the home page does not fetch about 80 screenshots up front. Without JS the
    phone shows that first screen and nothing else. Every phone is the same
    size: older 16:9 captures fill the taller screen and lose a little at the
    sides rather than making a shorter phone.

    The phone and the tile both link to the project page. The phone's link is
    hidden from assistive tech and from tab order, so a keyboard user meets
    each app once, on the tile.
    """
    slug = e(project["slug"])
    name = e(project["name"])
    href = "%sprojects/%s.html" % (prefix, slug)
    shots = screenshots(project["slug"])

    screens = ""
    if shots:
        for number, shot in enumerate(shots):
            w, h = image_size(shot)
            src = "%sassets/img/shots/%s/%s" % (prefix, slug, e(shot.name))
            if number == 0:
                screens += (
                    '<img src="%s" alt="%s screenshot" width="%d" height="%d"'
                    ' loading="lazy" decoding="async">' % (src, name, w, h)
                )
            else:
                screens += (
                    '<img data-src="%s" alt="" width="%d" height="%d"'
                    ' loading="lazy" decoding="async">' % (src, w, h)
                )
    else:
        screens = (
            '<img src="%sassets/img/icons/%s.jpg" alt="%s app icon"'
            ' width="512" height="512" loading="lazy" decoding="async">'
            % (prefix, slug, name)
        )

    dots = ""
    if len(shots) > 1:
        dots = '<span class="device__dots" aria-hidden="true">%s</span>' % (
            "<span></span>" * len(shots))

    badge = ""
    if project["ownership"] == "own":
        badge = '<span class="badge">My app</span>'
    meta = [e(project["genre"].split(" · ")[0])]
    if has_rating(project):
        meta.append("★ %s" % e(project["rating"]))
    else:
        meta.append("New · %s" % e(project["released"]))
    meta_html = ""
    for item in meta:
        meta_html += "<span>%s</span>" % item

    return """<li class="showcase__item" data-ownership="%(own)s" style="--tint:%(tint)s">
  <span class="showcase__glow" aria-hidden="true"></span>
  <a class="device" href="%(href)s" tabindex="-1" aria-hidden="true">
    <span class="device__bezel"><span class="device__screen"><span class="device__track">%(screens)s</span></span></span>
    <span class="device__island"></span>
%(dots)s
  </a>
  <span class="showcase__floor" aria-hidden="true"></span>
  <a class="tile" href="%(href)s">
    <img class="tile__icon" src="%(prefix)sassets/img/icons/%(slug)s.jpg" alt="" width="64" height="64" loading="lazy">
    <span class="tile__body">
      <span class="tile__name">%(name)s%(badge)s</span>
      <span class="tile__tag">%(tagline)s</span>
      <span class="tile__meta">%(meta)s</span>
    </span>
  </a>
</li>""" % {
        "own": e(project["ownership"]),
        "tint": e(project.get("tint", "var(--accent)")),
        "href": href,
        "screens": screens,
        "dots": dots,
        "prefix": prefix,
        "slug": slug,
        "name": name,
        "badge": badge,
        "tagline": e(project["tagline"]),
        "meta": meta_html,
    }


def work_filter():
    """Filter pills for the showcase, with a count on each.

    Rendered hidden: main.js reveals them, since without JS they could not
    filter anything. A pill appears only when both kinds of app exist.
    """
    groups = [("all", "All", len(PROJECTS))]
    for key, label in (("client", "Client work"), ("own", "My apps")):
        count = sum(1 for p in PROJECTS if p["ownership"] == key)
        if count:
            groups.append((key, label, count))
    if len(groups) < 3:
        return ""
    buttons = ""
    for key, label, count in groups:
        buttons += (
            '<button type="button" class="work-filter__btn" data-filter="%s"'
            ' aria-pressed="%s">%s<span>%d</span></button>'
            % (key, "true" if key == "all" else "false", e(label), count)
        )
    return ('<div class="work-filter" role="group" aria-label="Filter apps"'
            ' hidden>%s</div>' % buttons)


def facts_html(pairs):
    """The open row of label/value facts at the top of a project page."""
    html = ""
    for label, value in pairs:
        html += (
            '<div class="fact"><div class="fact__label">%s</div>'
            '<div class="fact__value">%s</div></div>' % (e(label), e(value))
        )
    return html


def screen_share_art():
    """An agent's laptop and a customer's phone sharing one screen.

    Original line art, drawn rather than borrowed, so a case study needs no
    product screenshots or logos. Colours come from classes in style.css that
    read the theme tokens, so it follows light and dark like everything else.
    The laptop shows the agent's console beside a mirror of the phone, and the
    agent's pointer and annotation appear on both.
    """
    return (
        '<svg class="screen-art" viewBox="0 0 360 230" width="360" height="230"'
        ' aria-hidden="true" focusable="false">'
        # laptop
        '<rect class="scr ln" x="14" y="20" width="200" height="130" rx="10"/>'
        '<rect class="scr ln" x="4" y="150" width="220" height="9" rx="4.5"/>'
        '<rect class="ui" x="28" y="36" width="60" height="8" rx="4"/>'
        '<rect class="ui" x="28" y="56" width="92" height="8" rx="4"/>'
        '<rect class="ui" x="28" y="72" width="76" height="8" rx="4"/>'
        '<rect class="ui" x="28" y="88" width="88" height="8" rx="4"/>'
        '<circle class="ui" cx="38" cy="122" r="10"/>'
        '<rect class="ui" x="54" y="118" width="56" height="8" rx="4"/>'
        # the customer's screen, mirrored on the agent's laptop
        '<rect class="ln" x="136" y="30" width="62" height="110" rx="10"/>'
        '<rect class="ui" x="144" y="42" width="46" height="24" rx="4"/>'
        '<rect class="ui" x="144" y="74" width="34" height="6" rx="3"/>'
        '<rect class="ui" x="144" y="86" width="42" height="6" rx="3"/>'
        '<rect class="ui" x="144" y="98" width="28" height="6" rx="3"/>'
        '<rect class="ui" x="144" y="118" width="46" height="11" rx="5.5"/>'
        '<ellipse class="acc" cx="167" cy="123.5" rx="29" ry="10" transform="rotate(-4 167 123.5)"/>'
        # the live connection
        '<path class="acc live" d="M214 96 C 238 96, 240 122, 262 122"/>'
        '<circle class="acc-fill" cx="238" cy="109" r="3"/>'
        # phone
        '<rect class="scr ln" x="262" y="34" width="92" height="184" rx="18"/>'
        '<rect class="ui" x="290" y="43" width="36" height="7" rx="3.5"/>'
        '<rect class="ui" x="274" y="62" width="68" height="38" rx="7"/>'
        '<rect class="ui" x="274" y="110" width="52" height="8" rx="4"/>'
        '<rect class="ui" x="274" y="126" width="64" height="8" rx="4"/>'
        '<rect class="ui" x="274" y="142" width="44" height="8" rx="4"/>'
        '<rect class="ui" x="274" y="184" width="68" height="18" rx="9"/>'
        '<ellipse class="acc" cx="308" cy="193" rx="44" ry="15" transform="rotate(-4 308 193)"/>'
        '<path class="acc-fill" d="M334 160 v19 l5 -5 l4.5 8.5 l3.2 -1.6 l-4.5 -8.3 h7 z"/>'
        '</svg>'
    )


def case_study_card(study, prefix):
    """The home page card for one case study: text beside the line art."""
    chips = ""
    for item in study["tech"][:4]:
        chips += '<span class="chip">%s</span>' % e(item)
    return (
        '<a class="platform-card reveal" href="%sprojects/%s.html">'
        '<span class="platform-card__body">'
        '<span class="platform-card__kicker">%s</span>'
        '<span class="platform-card__name">%s</span>'
        '<span class="platform-card__tag">%s</span>'
        '<span class="chips">%s</span>'
        '<span class="platform-card__more">Read the case study &rarr;</span>'
        '</span>'
        '<span class="platform-card__art">%s</span>'
        '</a>'
        % (prefix, e(study["slug"]), e(study["lineage"]), e(study["name"]),
           e(study["tagline"]), chips, screen_share_art())
    )


def platform_section():
    """Work that lives inside other companies' apps rather than in the store."""
    if not CASE_STUDIES:
        return ""
    cards = ""
    for study in CASE_STUDIES:
        cards += case_study_card(study, "")
    return """
  <section class="section" id="platform">
    <div class="wrap">
      <p class="eyebrow">Platform &amp; SDK work</p>
      <h2>Behind other companies' apps</h2>
      <p class="lead" style="margin-bottom:32px">
        Not everything I build ships as an app of its own. Some of it is the SDK inside other companies' apps.
      </p>
      %s
    </div>
  </section>""" % cards


def screenshots(slug):
    """Individual App Store screenshots for a project, in store order.

    Populated by fetch_screenshots.py; empty until that has been run, in which
    case the project page falls back to the single wide collage.
    """
    folder = ROOT / "assets" / "img" / "shots" / slug
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.jpg"))


def preview_video(slug):
    """The App Preview video and its poster frame, or None when there is none.

    fetch_screenshots.py writes both; a video without its poster is treated as
    absent, since the poster is what gives the <video> its size before load.
    """
    video = ROOT / "assets" / "video" / ("%s.mp4" % slug)
    poster = video.with_suffix(".jpg")
    if video.is_file() and poster.is_file():
        return video, poster
    return None


def gallery(prefix, project, shots):
    """A horizontally scrollable strip of one <img> per screenshot.

    Each thumbnail is a button that opens the lightbox <dialog> that follows the
    strip, so a screenshot can be inspected at close to its native size. An App
    Preview video, when the app has one, leads the strip as the App Store does;
    it plays in place and is not part of the lightbox.
    """
    slug = project["slug"]
    name = project["name"]
    total = len(shots)

    items = ""
    preview = preview_video(slug)
    if preview:
        video, poster = preview
        # The poster's dimensions, not the stream's: the poster is fetched at
        # the screenshots' width, so the video card lines up with its neighbours.
        width, height = image_size(poster)
        # preload="none": nothing beyond the poster is fetched until a visitor
        # presses play.
        items += (
            '<li class="gallery__item gallery__item--video">'
            '<video class="gallery__video" src="%sassets/video/%s"'
            ' poster="%sassets/video/%s" width="%d" height="%d"'
            ' controls muted playsinline preload="none"'
            ' aria-label="%s App Preview video"></video></li>'
            % (
                prefix, e(video.name), prefix, e(poster.name), width, height,
                e(name),
            )
        )

    for number, path in enumerate(shots, start=1):
        width, height = image_size(path)
        items += (
            '<li class="gallery__item">'
            '<button class="gallery__zoom" type="button" data-gallery-open="%d"'
            ' aria-label="View %s screenshot %d of %d larger">'
            '<img src="%sassets/img/shots/%s/%s" alt="%s screenshot %d of %d"'
            ' width="%d" height="%d" loading="lazy" decoding="async">'
            '</button></li>'
            % (
                number - 1, e(name), number, total,
                prefix, e(slug), e(path.name), e(name), number, total,
                width, height,
            )
        )

    # The arrows ship hidden and main.js reveals them, so a no-JS visitor gets a
    # plain scroller rather than two dead controls.
    strip = (
        '<div class="gallery__strip reveal">'
        '<button class="gallery__nav gallery__nav--prev" type="button" hidden'
        ' data-gallery-step="-1" aria-label="Scroll to the first screenshot">%s</button>'
        '<div class="gallery__viewport" role="region" tabindex="0"'
        ' aria-label="%s screenshots, scroll horizontally">'
        '<ul class="gallery__track">%s</ul>'
        '</div>'
        '<button class="gallery__nav gallery__nav--next" type="button" hidden'
        ' data-gallery-step="1" aria-label="Scroll to the last screenshot">%s</button>'
        '</div>'
        % (ICONS["chevron-left"], e(name), items, ICONS["chevron-right"])
    )

    # The <img> is created by main.js from the thumbnail that was clicked, which
    # is also where its width/height come from -- an empty <img> in the output
    # would be a dimensionless image on every project page.
    lightbox = (
        '<dialog class="lightbox" data-gallery-lightbox tabindex="-1"'
        ' aria-label="%s screenshots, larger view">'
        '<button class="lightbox__close" type="button" data-lightbox-close'
        ' aria-label="Close the larger view">%s</button>'
        '<div class="lightbox__stage">'
        '<button class="lightbox__nav lightbox__nav--prev" type="button"'
        ' data-lightbox-step="-1" aria-label="Previous screenshot">%s</button>'
        '<figure class="lightbox__figure" data-lightbox-figure></figure>'
        '<button class="lightbox__nav lightbox__nav--next" type="button"'
        ' data-lightbox-step="1" aria-label="Next screenshot">%s</button>'
        '</div>'
        '<p class="lightbox__count" data-lightbox-count aria-live="polite"></p>'
        '</dialog>'
        % (
            e(name), ICONS["close"],
            ICONS["chevron-left"], ICONS["chevron-right"],
        )
    )

    # The lightbox sits outside .reveal: a modal dialog is painted in the top
    # layer, and an ancestor mid-transition opacity would still fade it.
    return '<div class="gallery" data-gallery>%s%s</div>' % (strip, lightbox)


MONTHS = ("January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December")
WEEKDAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday")
# GitHub labels only every other row, so the seven-tall column stays readable.
WEEKDAY_LABELS = {1: "Mon", 3: "Wed", 5: "Fri"}


def long_date(iso):
    """2026-04-02 -> April 2, 2026."""
    year, month, day = (int(part) for part in iso.split("-"))
    return "%s %d, %d" % (MONTHS[month - 1], day, year)


def short_date(iso):
    """2026-04-02 -> Apr 2, 2026."""
    year, month, day = (int(part) for part in iso.split("-"))
    return "%s %d, %d" % (MONTHS[month - 1][:3], day, year)


def contribution_calendar():
    """The GitHub contribution heatmap, rendered from data/contributions.json.

    A CSS grid rather than GitHub's table: one column per week, seven rows,
    filled column-major so the cells land the same way the data is stored.
    Empty leading and trailing slots keep the last week aligned. The grid is
    aria-hidden and the wrapper carries a single label -- 371 announced cells
    is noise, and the heading already states the total.
    """
    if not CONTRIB:
        return ""

    weeks = CONTRIB["weeks"]

    # A month that only reaches into one or two columns at either end of the
    # range has no room for its name, which would run into the next one
    # ("NovDecember"). It keeps its columns but loses the label.
    months = ""
    for month in CONTRIB["months"]:
        label = month["label"] if month["weeks"] >= 3 else ""
        months += '<span style="grid-column:span %d">%s</span>' % (
            month["weeks"], e(label),
        )

    weekdays = ""
    for row in range(7):
        label = WEEKDAY_LABELS.get(row, "")
        weekdays += '<span>%s</span>' % e(label)

    cells = ""
    for week in weeks:
        for day in week:
            if day is None:
                cells += '<span class="calendar__day calendar__day--void"></span>'
                continue
            count = day["count"]
            cells += (
                '<span class="calendar__day" data-level="%d" title="%s on %s"></span>'
                % (
                    day["level"],
                    "1 contribution" if count == 1 else "%d contributions" % count,
                    e(long_date(day["date"])),
                )
            )

    label = "GitHub contribution graph: %s contributions from %s to %s" % (
        "{:,}".format(CONTRIB["total"]),
        short_date(CONTRIB["from"]),
        short_date(CONTRIB["to"]),
    )

    columns = "grid-template-columns:repeat(%d,minmax(0,1fr))" % len(weeks)
    return """<div class="calendar" role="img" aria-label="%s">
  <div class="calendar__scroll" tabindex="0">
    <div class="calendar__grid" aria-hidden="true">
      <div class="calendar__months" style="%s">%s</div>
      <div class="calendar__weekdays">%s</div>
      <div class="calendar__days" style="%s">%s</div>
    </div>
  </div>
</div>""" % (e(label), columns, months, weekdays, columns, cells)


# --------------------------------------------------------------------------
# pages
# --------------------------------------------------------------------------

def contact_links(prefix=""):
    """The 'Elsewhere' list of direct contact channels."""
    links = SITE["links"]
    rows = [
        (ICONS["mail"], "Email", SITE["email"], f"mailto:{SITE['email']}", False),
        (ICONS["phone"], "Phone", SITE["phoneDisplay"], f"tel:{SITE['phone']}", False),
        (ICONS["whatsapp"], "WhatsApp", SITE["phoneDisplay"], links["whatsapp"], True),
        (ICONS["telegram"], "Telegram", SITE["phoneDisplay"], links["telegram"], True),
        (ICONS["linkedin"], "LinkedIn", "in/anatoli-petrosyants", links["linkedin"], True),
        (ICONS["upwork"], "Upwork", "Hire me for contract work", links["upwork"], True),
        (ICONS["github"], "GitHub", "Anatoli-Petrosyants", links["github"], True),
        (ICONS["download"], "Curriculum vitae", "PDF, one page",
         prefix + links["cv"], False),
    ]
    out = []
    for icon, label, value, href, external in rows:
        target = ' rel="noopener" target="_blank"' if external else ""
        out.append(
            '<a class="contact-link" href="%s"%s>%s'
            '<span><strong>%s</strong><small>%s</small></span></a>'
            % (e(href), target, icon, e(label), e(value))
        )
    return "".join(out)


def stars(rating):
    """Five stars with a clipped gold overlay, so 4.85 renders as 97% filled."""
    value = max(0.0, min(5.0, float(rating)))
    row = ICONS["star"] * 5
    return (
        '<span class="stars" role="img" aria-label="Rated %s out of 5 stars">'
        '<span class="stars__track" aria-hidden="true">%s</span>'
        '<span class="stars__fill" style="width:%.2f%%" aria-hidden="true">%s</span>'
        "</span>" % (("%g" % value), row, value / 5 * 100, row)
    )


def testimonials_section():
    """Client reviews from the Upwork profile. Empty string when there is no
    data file, which is what keeps the section optional."""
    if not TESTIMONIALS or not TESTIMONIALS.get("reviews"):
        return ""

    reviews = TESTIMONIALS["reviews"]
    visible = TESTIMONIALS.get("visible", 6)

    cards = []
    for review in reviews:
        meta = []
        if review.get("period"):
            meta.append('<span>%s</span>' % e(review["period"]))
        if review.get("budget"):
            meta.append('<span>%s</span>' % e(review["budget"]))

        # a review without a recorded rating simply drops the stars rather than
        # implying one that was never captured
        head = ""
        if review.get("rating") is not None:
            head = (
                '<div class="quote__head">%s<span class="quote__score">%s</span></div>'
                % (stars(review["rating"]), e("%.2f" % float(review["rating"])))
            )

        cards.append(
            '<article class="quote">%s'
            '<h3 class="quote__title">%s</h3>'
            '<blockquote class="quote__text">%s</blockquote>'
            "%s</article>"
            % (
                head,
                e(review["title"]),
                e(review["text"]),
                '<div class="quote__meta">%s</div>' % "".join(meta) if meta else "",
            )
        )

    head_cards = "".join(cards[:visible])
    rest = ""
    if len(cards) > visible:
        rest = (
            '<details class="quotes__more">'
            "<summary>Show all %d reviews</summary>"
            '<div class="quotes">%s</div>'
            "</details>" % (len(cards), "".join(cards[visible:]))
        )

    # the profile carries more reviews than the page quotes, so the count comes
    # from the data file and only falls back to the number actually rendered
    facts = ["%s client reviews" % e(str(TESTIMONIALS.get("totalReviews") or len(reviews)))]
    if TESTIMONIALS.get("totalJobs"):
        facts.append("%s completed jobs" % e(str(TESTIMONIALS["totalJobs"])))
    if TESTIMONIALS.get("jobSuccess"):
        facts.append("%s job success" % e(TESTIMONIALS["jobSuccess"]))
    if TESTIMONIALS.get("totalHours"):
        facts.append("%s hours worked" % e(TESTIMONIALS["totalHours"]))

    # the headline score is shown only when there are ratings to average
    rated = [float(r["rating"]) for r in reviews if r.get("rating") is not None]
    average = TESTIMONIALS.get("averageRating")
    if average is None and rated:
        average = sum(rated) / len(rated)
    score = ""
    if average is not None:
        score = (
            '<div class="reviews-summary__score">%s<strong>%s</strong></div>'
            % (stars(average), e("%.2f" % float(average)))
        )

    source = TESTIMONIALS.get("profileUrl") or SITE["links"]["upwork"]

    return """
  <section class="section" id="reviews">
    <div class="wrap">
      <p class="eyebrow">Client reviews</p>
      <h2>What clients say</h2>
      <div class="reviews-summary">
        %s
        <p class="muted">%s on <a href="%s" rel="noopener" target="_blank">Upwork</a></p>
      </div>
      <div class="quotes reveal">%s</div>
      %s
    </div>
  </section>
""" % (
        score,
        " · ".join(facts),
        e(source),
        head_cards,
        rest,
    )


def initials(name):
    """Two-letter monogram for the recommendation avatar."""
    parts = [w for w in name.split() if w[:1].isalpha()]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][0].upper()
    return (parts[0][0] + parts[-1][0]).upper()


def linkedin_section():
    """Recommendations from the LinkedIn profile. Empty string when there is no
    data file, which keeps the section optional."""
    if not LINKEDIN or not LINKEDIN.get("recommendations"):
        return ""

    items = LINKEDIN["recommendations"]
    visible = LINKEDIN.get("visible", 4)

    cards = []
    for rec in items:
        meta = []
        if rec.get("relationship"):
            meta.append("<span>%s</span>" % e(rec["relationship"]))
        if rec.get("date"):
            meta.append("<span>%s</span>" % e(rec["date"]))

        who = e(rec["name"])
        if rec.get("profileUrl"):
            who = '<a href="%s" rel="noopener" target="_blank">%s</a>' % (
                e(rec["profileUrl"]), who)
        headline = ""
        if rec.get("headline"):
            headline = '<span class="rec__headline">%s</span>' % e(rec["headline"])

        cards.append(
            '<article class="quote rec">'
            '<div class="rec__person">'
            '<span class="rec__avatar" aria-hidden="true">%s</span>'
            '<span class="rec__who"><strong class="rec__name">%s</strong>%s</span>'
            "</div>"
            '<blockquote class="quote__text">%s</blockquote>'
            "%s</article>"
            % (
                e(initials(rec["name"])),
                who,
                headline,
                e(rec["text"]),
                '<div class="quote__meta">%s</div>' % "".join(meta) if meta else "",
            )
        )

    head_cards = "".join(cards[:visible])
    rest = ""
    if len(cards) > visible:
        rest = (
            '<details class="quotes__more">'
            "<summary>Show all %d recommendations</summary>"
            '<div class="quotes quotes--recs">%s</div>'
            "</details>" % (len(cards), "".join(cards[visible:]))
        )

    source = LINKEDIN.get("profileUrl") or SITE["links"]["linkedin"]
    total = LINKEDIN.get("totalRecommendations") or len(items)

    return """
  <section class="section" id="recommendations">
    <div class="wrap">
      <p class="eyebrow">Recommendations</p>
      <h2>What colleagues say</h2>
      <div class="reviews-summary">
        <span class="rec__badge">%s</span>
        <p class="muted">%s recommendations on <a href="%s" rel="noopener" target="_blank">LinkedIn</a></p>
      </div>
      <div class="quotes quotes--recs reveal">%s</div>
      %s
    </div>
  </section>
""" % (
        ICONS["linkedin"],
        e(str(total)),
        e(source),
        head_cards,
        rest,
    )


def build_index():
    stats = "".join(
        f'<div class="stat"><div class="stat__value">{e(s["value"])}</div>'
        f'<div class="stat__label">{e(s["label"])}</div></div>'
        for s in SITE["stats"]
    )

    cards = "\n".join(showcase_item(p, "") for p in PROJECTS)

    jobs = []
    for job in SITE["experience"]:
        points = "".join(f"<li>{e(p)}</li>" for p in job["points"])
        link = ""
        if job.get("project"):
            link = (f' · <a href="projects/{e(job["project"])}.html">view the app</a>')
        if job.get("caseStudy"):
            link += ' · <a href="projects/%s.html">read the case study</a>' % e(job["caseStudy"])
        jobs.append(f"""<article class="job">
  <div class="job__period">{e(job['period'])}</div>
  <div>
    <h3 class="job__title">{e(job['title'])}</h3>
    <p class="job__company">{e(job['company'])}{link}</p>
    <ul>{points}</ul>
  </div>
</article>""")

    skill_rows = []
    for label, values in SITE["skills"].items():
        chips = "".join('<span class="chip">%s</span>' % e(v) for v in values)
        skill_rows.append(
            '<div class="skill-row"><div class="skill-row__label">%s</div>'
            '<div class="chips">%s</div></div>' % (e(label), chips)
        )
    skills = "".join(skill_rows)

    education = "".join(
        f'<div class="card"><h3>{e(ed["school"])}</h3>'
        f'<p class="muted">{e(ed["degree"])}</p>'
        f'<p class="muted" style="font-size:.88rem">{e(ed["period"])}</p></div>'
        for ed in SITE["education"]
    )

    activity = ""
    if CONTRIB:
        activity = f"""
        <div class="snapshot__graph">
          <div class="snapshot__head">
            <h2>{'{:,}'.format(CONTRIB['total'])} contributions in the last year</h2>
            <p class="muted">
              <a href="{e(SITE['links']['github'])}" rel="noopener" target="_blank">@{e(CONTRIB['user'])}</a>
            </p>
          </div>
          {contribution_calendar()}
        </div>"""

    body = f"""{header('', 'index.html')}
<main id="main">

  <section class="hero">
    <div class="wrap hero__grid">
      <div>
        <p class="hero__role">{e(SITE['role'])}</p>
        <h1>Apps that feel<br>native, because<br>they are.</h1>
        <p class="lead">{e(SITE['tagline'])}</p>
        <div class="hero__actions">
          <a class="btn btn--primary" href="#work">See the work</a>
          <a class="btn btn--ghost" href="{e(SITE['links']['cv'])}" download>{ICONS['download']}Download CV</a>
        </div>
      </div>
      <img class="hero__photo" src="assets/img/profile.jpg"
           alt="Portrait of {e(SITE['name'])}, {e(SITE['role'])}"
           width="900" height="900" fetchpriority="high" decoding="async">
    </div>
  </section>

  <section class="wrap" id="activity" style="padding-bottom:clamp(28px,4vw,48px)">
    <div class="snapshot reveal">
      <div class="stats">{stats}</div>{activity}
    </div>
  </section>

  <section class="section" id="work">
    <div class="wrap">
      <p class="eyebrow">Selected work</p>
      <h2>Shipped to the App Store</h2>
      <p class="lead" style="margin-bottom:28px">
        Apps I built or led, from fitness and social/dating platforms used by millions to tools I designed and shipped on my own.
      </p>
      {work_filter()}
      <ul class="showcase reveal">
{cards}
      </ul>
    </div>
  </section>
{platform_section()}{testimonials_section()}{linkedin_section()}
  <section class="section" id="skills">
    <div class="wrap">
      <p class="eyebrow">Toolkit</p>
      <h2>What I work with</h2>
      <div style="margin-top:28px">{skills}</div>
    </div>
  </section>

  <section class="section" id="experience">
    <div class="wrap">
      <p class="eyebrow">Experience</p>
      <h2>Fourteen years of mobile</h2>
      <div class="timeline" style="margin-top:32px">
        {''.join(jobs)}
      </div>
    </div>
  </section>

  <section class="section" id="about">
    <div class="wrap">
      <p class="eyebrow">Education</p>
      <h2>Beyond the day job</h2>
      <div class="cards" style="margin-top:28px">
        {education}
        <div class="card">
          <h3>Off the keyboard</h3>
          <p class="muted">{e(SITE['hobbies'])}</p>
        </div>
        <div class="card">
          <h3>Languages</h3>
          <p class="muted">{e(SITE['languages'])}</p>
        </div>
      </div>
    </div>
  </section>

  <section class="section" id="contact">
    <div class="wrap">
      <p class="eyebrow">Open to work</p>
      <h2>Let's build something great.</h2>
      <p class="lead" style="margin-bottom:44px">
        Available for mobile contract and full-time roles. The fastest way to reach me is email.
      </p>

      <div class="contact-grid">
        <form data-mailto-form="{e(SITE['email'])}" novalidate>
          <div class="field">
            <label for="name">Your name</label>
            <input id="name" name="name" type="text" autocomplete="name" required>
            <span class="error" aria-live="polite"></span>
          </div>
          <div class="field">
            <label for="message">Message</label>
            <textarea id="message" name="message" rows="7" required></textarea>
            <span class="error" aria-live="polite"></span>
          </div>
          <button class="btn btn--primary" type="submit">{ICONS['mail']}Open email draft</button>
          <p class="form-note" data-form-status aria-live="polite">
            No mail app? Write to <a href="mailto:{e(SITE['email'])}">{e(SITE['email'])}</a> directly.
          </p>
        </form>

        <div>
          <p class="eyebrow">Elsewhere</p>
          <div class="contact-links">{contact_links()}</div>
        </div>
      </div>
    </div>
  </section>

</main>
{person_schema()}
{footer('')}"""

    page = head(
        f"{SITE['name']} · {SITE['role']} · Swift & SwiftUI",
        SITE["tagline"] + f" {len(PROJECTS)} App Store apps, 30+ shipped in total.",
        "",
        "",
        og_image_alt=f"Portrait of {SITE['name']}",
        og_type="profile",
        preload="assets/img/profile.jpg",
    ) + body
    (ROOT / "index.html").write_text(page, encoding="utf-8")


def build_project(index, project):
    prefix = "../"
    slug = project["slug"]

    facts = [
        ("Role", project["role"]),
        ("Category", project["genre"]),
        ("On the store since", project["released"]),
        ("Published by", project["seller"]),
    ]
    if has_rating(project):
        facts.insert(2, ("App Store rating",
                         f"★ {project['rating']} · {project['ratingCount']} ratings"))
    if project.get("period"):
        facts.insert(1, ("Worked on", project["period"]))

    facts_row = facts_html(facts)

    about = "".join(f"<p>{e(p)}</p>" for p in project["about"])
    contributions = "".join(f"<li>{e(c)}</li>" for c in project["contributions"])
    tech = "".join(f'<span class="chip">{e(t)}</span>' for t in project["tech"])
    badge = '<span class="badge">My app</span>' if project["ownership"] == "own" else \
            '<span class="badge badge--neutral">Client work</span>'

    policy = POLICY_BY_PROJECT.get(slug)
    privacy_link = ""
    if policy:
        privacy_link = (
            '<a class="btn btn--ghost" href="%sprivacy/%s.html">Privacy policy</a>'
            % (prefix, e(policy["slug"]))
        )

    prev_project = PROJECTS[index - 1]
    next_project = PROJECTS[(index + 1) % len(PROJECTS)]

    page_url = f"{BASE_URL}/projects/{slug}.html"
    shot_width, shot_height = image_size(ROOT / "assets" / "img" / "apps" / f"{slug}.jpg")

    shots = screenshots(slug)
    if shots:
        media = ('<p class="eyebrow">Screens</p>' + gallery(prefix, project, shots))
        shot_urls = [f"{BASE_URL}/assets/img/shots/{slug}/{path.name}" for path in shots]
    else:
        media = (
            f'<img class="shot reveal" src="{prefix}assets/img/apps/{e(slug)}.jpg"'
            f' alt="Screenshots of the {e(project["name"])} iOS app"'
            f' width="{shot_width}" height="{shot_height}" loading="lazy" decoding="async">'
        )
        shot_urls = [f"{BASE_URL}/assets/img/apps/{slug}.jpg"]

    app_schema = {
        "@context": "https://schema.org",
        "@type": "SoftwareApplication",
        "name": project["name"],
        "description": project["tagline"],
        "operatingSystem": "iOS",
        "applicationCategory": "MobileApplication",
        "applicationSubCategory": project["genre"],
        "url": project["appStoreUrl"],
        "image": f"{BASE_URL}/assets/img/icons/{slug}.jpg",
        "screenshot": shot_urls,
        "datePublished": project["released"],
        "publisher": {"@type": "Organization", "name": project["seller"]},
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
    }
    if has_rating(project):
        app_schema["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": project["rating"],
            "ratingCount": project["ratingCount"].replace(",", ""),
            "bestRating": "5",
            "worstRating": "1",
        }
    if project["ownership"] == "own":
        app_schema["author"] = PERSON_REF
    else:
        app_schema["contributor"] = PERSON_REF

    breadcrumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": BASE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": "Work", "item": BASE_URL + "/#work"},
            {"@type": "ListItem", "position": 3, "name": project["name"], "item": page_url},
        ],
    }
    schema = ld(app_schema) + ld(breadcrumbs)

    body = f"""{header(prefix, '')}
<main id="main">
  <section class="section" style="padding-bottom:0">
    <div class="wrap">
      <a class="back-link" href="{prefix}index.html#work">{ICONS['arrow-left']}All work</a>

      <div class="project-hero">
        <img class="project-hero__icon" src="{prefix}assets/img/icons/{e(slug)}.jpg"
             alt="{e(project['name'])} app icon" width="96" height="96">
        <div class="project-hero__body">
          <p class="eyebrow" style="margin-bottom:10px">{badge}</p>
          <h1>{e(project['name'])}</h1>
          <p class="lead">{e(project['tagline'])}</p>
          <div class="hero__actions">
            <a class="btn btn--primary" href="{e(project['appStoreUrl'])}" rel="noopener" target="_blank">
              {ICONS['appstore']}View on the App Store
            </a>
            {privacy_link}
          </div>
        </div>
      </div>

      <div class="facts reveal">{facts_row}</div>
    </div>
  </section>

  <section class="section">
    <div class="wrap">{media}</div>
  </section>

  <section class="section">
    <div class="wrap" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:48px">
      <div>
        <p class="eyebrow">About the app</p>
        <div class="prose">{about}</div>
      </div>
      <div>
        <p class="eyebrow">What I did</p>
        <ul class="bullets">{contributions}</ul>
        <p class="eyebrow" style="margin-top:32px">Tech</p>
        <div class="chips">{tech}</div>
      </div>
    </div>
  </section>

  <section class="wrap" style="padding-bottom:64px">
    <div class="project-nav">
      <a href="{e(prev_project['slug'])}.html">&larr; {e(prev_project['name'])}</a>
      <a href="{e(next_project['slug'])}.html">{e(next_project['name'])} &rarr;</a>
    </div>
  </section>
</main>
{schema}
{footer(prefix)}"""

    standing = (f"rated {project['rating']} on the App Store"
                if has_rating(project)
                else f"on the App Store since {project['released']}")

    page = head(
        f"{project['name']} · iOS app by {SITE['name']}",
        f"{project['tagline']} {project['role']} on {project['name']}, "
        f"{standing}.",
        prefix,
        f"projects/{slug}.html",
        og_image=f"assets/img/apps/{slug}.jpg",
        og_image_size=(shot_width, shot_height),
        og_image_alt=f"Screenshots of the {project['name']} iOS app",
        twitter_card="summary_large_image",
    ) + body

    PROJECT_DIR.mkdir(exist_ok=True)
    (PROJECT_DIR / f"{slug}.html").write_text(page, encoding="utf-8")


def build_case_study(study):
    """A case-study page for work with no App Store listing of its own.

    The same chrome and building blocks as a project page -- back link, open
    facts row, prose, bullets, chips -- with the line art where the app icon
    would be, no store button, and a list of sources for the dated facts.
    """
    prefix = "../"
    slug = study["slug"]
    page_url = "%s/projects/%s.html" % (BASE_URL, slug)

    story = ""
    for paragraph in study["story"]:
        story += "<p>%s</p>" % e(paragraph)
    contributions = ""
    for item in study["contributions"]:
        contributions += "<li>%s</li>" % e(item)
    tech = ""
    for item in study["tech"]:
        tech += '<span class="chip">%s</span>' % e(item)
    sources = ""
    for source in study.get("sources", []):
        sources += '<li><a href="%s" rel="noopener" target="_blank">%s</a></li>' % (
            e(source["url"]), e(source["label"]))
    sources_html = ""
    if sources:
        sources_html = (
            '<div class="case-sources"><p class="eyebrow">Sources</p>'
            '<ul>%s</ul></div>' % sources
        )

    article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": "%s case study" % study["name"],
        "description": study["description"],
        "url": page_url,
        "mainEntityOfPage": page_url,
        "image": BASE_URL + "/assets/img/profile.jpg",
        "author": PERSON_REF,
        "about": {
            "@type": "SoftwareApplication",
            "name": study["name"],
            "applicationCategory": "BusinessApplication",
            "publisher": {"@type": "Organization", "name": "Oracle"},
        },
    }
    breadcrumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": BASE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": "Platform & SDK work",
             "item": BASE_URL + "/#platform"},
            {"@type": "ListItem", "position": 3, "name": study["name"], "item": page_url},
        ],
    }

    body = """%(header)s
<main id="main">
  <section class="section" style="padding-bottom:0">
    <div class="wrap">
      <a class="back-link" href="%(prefix)sindex.html#platform">%(arrow)sPlatform &amp; SDK work</a>

      <div class="project-hero case-hero">
        <div class="project-hero__body">
          <p class="eyebrow" style="margin-bottom:10px"><span class="badge badge--neutral">%(kicker)s</span></p>
          <h1>%(name)s</h1>
          <p class="lead">%(tagline)s</p>
          <p class="case-hero__lineage">%(lineage)s</p>
        </div>
        <div class="case-hero__art">%(art)s</div>
      </div>

      <div class="facts reveal">%(facts)s</div>
    </div>
  </section>

  <section class="section">
    <div class="wrap" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:48px">
      <div>
        <p class="eyebrow">The story</p>
        <div class="prose">%(story)s</div>
      </div>
      <div>
        <p class="eyebrow">What I did</p>
        <ul class="bullets">%(contributions)s</ul>
        <p class="eyebrow" style="margin-top:32px">Tech</p>
        <div class="chips">%(tech)s</div>
      </div>
    </div>
  </section>

  <section class="wrap" style="padding-bottom:64px">
    %(sources)s
    <div class="project-nav">
      <a href="%(prefix)sindex.html#work">&larr; App Store work</a>
      <a href="%(prefix)sindex.html#experience">Experience &rarr;</a>
    </div>
  </section>
</main>
%(schema)s
%(footer)s""" % {
        "header": header(prefix, ""),
        "prefix": prefix,
        "arrow": ICONS["arrow-left"],
        "kicker": e(study["kicker"]),
        "name": e(study["name"]),
        "tagline": e(study["tagline"]),
        "lineage": e(study["lineage"]),
        "art": screen_share_art(),
        "facts": facts_html(study["facts"]),
        "story": story,
        "contributions": contributions,
        "tech": tech,
        "sources": sources_html,
        "schema": ld(article) + ld(breadcrumbs),
        "footer": footer(prefix),
    }

    page = head(
        "%s case study · %s" % (study["name"], SITE["name"]),
        study["description"],
        prefix,
        "projects/%s.html" % slug,
        og_image_alt="Portrait of %s" % SITE["name"],
        og_type="article",
    ) + body

    PROJECT_DIR.mkdir(exist_ok=True)
    (PROJECT_DIR / ("%s.html" % slug)).write_text(page, encoding="utf-8")


# --------------------------------------------------------------------------
# privacy policies
# --------------------------------------------------------------------------

INLINE_RE = re.compile(
    r"\[(?P<label>[^\]]+)\]\((?P<href>[^)\s]+)\)"   # [label](url)
    r"|\*\*(?P<strong>[^*]+)\*\*"                     # **bold**
    r"|\*(?P<em>[^*]+)\*"                              # *italic*
    r"|(?P<mail>[\w.+-]+@[\w-]+\.[\w.-]*\w)"          # bare email address
)


def inline(text):
    """Escape one line of markdown, then expand its inline markup to HTML.

    Escaping happens per fragment, before any tag is emitted, so a policy that
    ever contains a literal < or & still lands in the page as text.
    """
    out = []
    pos = 0
    for match in INLINE_RE.finditer(text):
        out.append(e(text[pos:match.start()]))
        pos = match.end()
        if match.group("label") is not None:
            out.append('<a href="%s" rel="noopener" target="_blank">%s</a>'
                       % (e(match.group("href")), e(match.group("label"))))
        elif match.group("strong") is not None:
            out.append("<strong>%s</strong>" % e(match.group("strong")))
        elif match.group("em") is not None:
            out.append("<em>%s</em>" % e(match.group("em")))
        else:
            address = e(match.group("mail"))
            out.append('<a href="mailto:%s">%s</a>' % (address, address))
    out.append(e(text[pos:]))
    return "".join(out)


BULLET_RE = re.compile(r"^(?P<indent>\s*)[-*]\s+(?P<body>.*)$")
HEADING_RE = re.compile(r"^(?P<hashes>#{1,6})\s+(?P<body>.*)$")


def render_list(items, start):
    """Serialize a run of (depth, html) bullets into nested <ul>, from `start`."""
    depth = items[start][0]
    out = ['<ul class="policy__list">']
    index = start
    while index < len(items) and items[index][0] >= depth:
        if items[index][0] > depth:
            break
        out.append("<li>" + items[index][1])
        index += 1
        if index < len(items) and items[index][0] > depth:
            nested, index = render_list(items, index)
            out.append(nested)
        out.append("</li>")
    out.append("</ul>")
    return "".join(out), index


def render_markdown(text):
    """Render the markdown subset the policy files use.

    Handles ## headings, --- rules, - bullets (nested by two-space indent) and
    paragraphs, plus the inline markup above. That is everything in
    data/policies/*.md; anything richer needs a branch here, not a dependency.
    The document's own `# Heading` is dropped: the page hero owns the <h1> and
    already says the page is a privacy policy.
    """
    out = []
    pending = []

    def flush():
        if not pending:
            return
        index = 0
        while index < len(pending):
            fragment, index = render_list(pending, index)
            out.append(fragment)
        del pending[:]

    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        stripped = line.strip()

        if not stripped:
            continue

        bullet = BULLET_RE.match(line)
        if bullet:
            pending.append((len(bullet.group("indent")) // 2, inline(bullet.group("body"))))
            continue

        flush()

        if set(stripped) <= set("-*_") and len(stripped) >= 3:
            out.append("<hr>")
            continue

        heading = HEADING_RE.match(stripped)
        if heading:
            level = len(heading.group("hashes"))
            if level == 1:
                # the page hero already carries the <h1> and says "Privacy",
                # so the document's own "# Privacy Policy" would only repeat it
                continue
            out.append("<h%d>%s</h%d>" % (level, inline(heading.group("body")), level))
            continue

        out.append("<p>%s</p>" % inline(stripped))

    flush()
    return "".join(out)


def build_privacy(policy):
    prefix = "../"
    slug = policy["slug"]
    app = policy["app"]
    project = next((p for p in PROJECTS if p["slug"] == policy.get("project")), None)

    body_html = render_markdown((POLICY_DIR / policy["source"]).read_text(encoding="utf-8"))

    actions = []
    if project:
        actions.append(
            '<a class="btn btn--ghost" href="%sprojects/%s.html">%sBack to %s</a>'
            % (prefix, e(project["slug"]), ICONS["arrow-left"], e(project["name"]))
        )
        actions.append(
            '<a class="btn btn--ghost" href="%s" rel="noopener" target="_blank">%sView on the App Store</a>'
            % (e(project["appStoreUrl"]), ICONS["appstore"])
        )
    actions.append(
        '<a class="btn btn--ghost" href="mailto:%s">%sContact</a>'
        % (e(SITE["email"]), ICONS["mail"])
    )

    og_image = "assets/img/profile.jpg"
    og_size = (900, 900)
    card = "summary"
    if project:
        og_image = "assets/img/apps/%s.jpg" % project["slug"]
        og_size = image_size(ROOT / "assets" / "img" / "apps" / (project["slug"] + ".jpg"))
        card = "summary_large_image"

    schema = ld({
        "@context": "https://schema.org",
        "@type": "WebPage",
        "name": app + " privacy policy",
        "url": "%s/privacy/%s.html" % (BASE_URL, slug),
        "dateModified": policy["updated"],
        "inLanguage": "en",
        "publisher": PERSON_REF,
        "about": {"@type": "SoftwareApplication", "name": app, "operatingSystem": "iOS"},
    })

    breadcrumbs = [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": BASE_URL + "/"},
    ]
    if project:
        breadcrumbs.append({
            "@type": "ListItem", "position": 2, "name": project["name"],
            "item": "%s/projects/%s.html" % (BASE_URL, project["slug"]),
        })
    breadcrumbs.append({
        "@type": "ListItem", "position": len(breadcrumbs) + 1, "name": "Privacy policy",
        "item": "%s/privacy/%s.html" % (BASE_URL, slug),
    })
    schema += ld({
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": breadcrumbs,
    })

    page_body = """%s
<main id="main">
  <section class="section" style="padding-bottom:0">
    <div class="wrap">
      <a class="back-link" href="%sindex.html#work">%sAll work</a>

      <p class="eyebrow" style="margin-bottom:10px">Privacy</p>
      <h1>%s</h1>
      <p class="lead">How the app handles your data. Last updated %s.</p>
      <div class="hero__actions">%s</div>
    </div>
  </section>

  <section class="section">
    <div class="wrap">
      <article class="policy">%s</article>
    </div>
  </section>
</main>
%s
%s""" % (
        header(prefix, ""),
        prefix,
        ICONS["arrow-left"],
        e(app),
        e(policy["updated"]),
        "".join(actions),
        body_html,
        schema,
        footer(prefix),
    )

    page = head(
        "%s privacy policy · %s" % (app, SITE["name"]),
        "Privacy policy for the %s iOS app: what it collects, where the data is "
        "stored and who it is shared with." % app,
        prefix,
        "privacy/%s.html" % slug,
        og_image=og_image,
        og_image_size=og_size,
        og_image_alt="%s privacy policy" % app,
        og_type="article",
        twitter_card=card,
    ) + page_body

    PRIVACY_DIR.mkdir(exist_ok=True)
    (PRIVACY_DIR / (slug + ".html")).write_text(page, encoding="utf-8")


def build_privacy_index():
    """A hub for /privacy/, so every policy is reachable by a crawler.

    Savedock has no project page, so without this its policy would sit in the
    sitemap with nothing linking to it.
    """
    prefix = "../"
    rows = []
    for policy in POLICIES:
        project = next((p for p in PROJECTS if p["slug"] == policy.get("project")), None)
        icon = ""
        if project:
            icon = (
                '<img class="app-card__icon" src="%sassets/img/icons/%s.jpg" '
                'alt="%s app icon" width="60" height="60" loading="lazy">'
                % (prefix, e(project["slug"]), e(project["name"]))
            )
        rows.append(
            '<a class="app-card" href="%s.html">%s<span class="app-card__body">'
            '<span class="app-card__name">%s</span>'
            '<span class="app-card__tag">Privacy policy</span>'
            '<span class="app-card__meta"><span>Updated %s</span></span>'
            "</span></a>"
            % (e(policy["slug"]), icon, e(policy["app"]), e(policy["updated"]))
        )

    body = """%s
<main id="main">
  <section class="section">
    <div class="wrap">
      <a class="back-link" href="%sindex.html#work">%sAll work</a>

      <p class="eyebrow" style="margin-bottom:10px">Privacy</p>
      <h1>App privacy policies</h1>
      <p class="lead" style="margin-top:16px">
        One policy per app I publish, covering what it collects, where that data
        lives and who it is shared with.
      </p>

      <div class="app-grid" style="margin-top:40px">%s</div>
    </div>
  </section>
</main>
%s""" % (header(prefix, ""), prefix, ICONS["arrow-left"], "".join(rows), footer(prefix))

    page = head(
        "App privacy policies · %s" % SITE["name"],
        "Privacy policies for the iOS apps published by %s." % SITE["name"],
        prefix,
        "privacy/",
    ) + body

    PRIVACY_DIR.mkdir(exist_ok=True)
    (PRIVACY_DIR / "index.html").write_text(page, encoding="utf-8")


def build_contact_redirect():
    """Keep the old /contact.html URL alive; the form now lives at /#contact."""
    target = BASE_URL + "/#contact"
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contact · {e(SITE['name'])}</title>
<meta name="robots" content="noindex, follow">
<link rel="canonical" href="{e(BASE_URL)}/">
<meta http-equiv="refresh" content="0; url={e(target)}">
<script>location.replace({json.dumps(target)});</script>
</head>
<body>
<p>The contact section moved. <a href="{e(target)}">Continue to {e(target)}</a>.</p>
</body>
</html>
"""
    (ROOT / "contact.html").write_text(page, encoding="utf-8")


def build_404():
    body = f"""{header('', '')}
<main id="main">
  <section class="section" style="text-align:center">
    <div class="wrap">
      <p class="eyebrow">404</p>
      <h2>This page does not exist.</h2>
      <p class="lead" style="margin:16px auto 32px">
        The link is broken or the page moved. The work is all one click away.
      </p>
      <a class="btn btn--primary" href="{e(BASE_URL)}/">Back to home</a>
    </div>
  </section>
</main>
{footer('')}"""
    page = head(f"Page not found · {SITE['name']}", "Page not found.", "", "404.html",
                noindex=True) + body
    (ROOT / "404.html").write_text(page, encoding="utf-8")


def build_sitemap():
    urls = [("", "1.0", "monthly")]
    urls += [(f"projects/{p['slug']}.html", "0.8", "monthly") for p in PROJECTS]
    urls += [("projects/%s.html" % c["slug"], "0.7", "yearly") for c in CASE_STUDIES]
    urls += [("privacy/", "0.4", "yearly")]
    urls += [(f"privacy/{p['slug']}.html", "0.4", "yearly") for p in POLICIES]

    entries = "".join(
        "  <url>\n"
        f"    <loc>{BASE_URL}/{path}</loc>\n"
        f"    <lastmod>{BUILD_DATE}</lastmod>\n"
        f"    <changefreq>{freq}</changefreq>\n"
        f"    <priority>{priority}</priority>\n"
        "  </url>\n"
        for path, priority, freq in urls
    )
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}</urlset>\n",
        encoding="utf-8",
    )
    (ROOT / "robots.txt").write_text(
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /404.html\n"
        "\n"
        f"Sitemap: {BASE_URL}/sitemap.xml\n",
        encoding="utf-8",
    )


def build_cname():
    """GitHub Pages reads the custom domain from this file."""
    host = BASE_URL.split("://", 1)[1].rstrip("/")
    (ROOT / "CNAME").write_text(host + "\n", encoding="utf-8")


def main():
    build_index()
    build_contact_redirect()
    for index, project in enumerate(PROJECTS):
        build_project(index, project)
    for study in CASE_STUDIES:
        build_case_study(study)
    for policy in POLICIES:
        build_privacy(policy)
    build_privacy_index()
    build_404()
    build_sitemap()
    build_cname()
    print(f"built: index.html, contact.html (redirect), 404.html, {len(PROJECTS)} project pages, "
          f"{len(CASE_STUDIES)} case study page(s), "
          f"{len(POLICIES)} privacy pages + hub, sitemap.xml, robots.txt, CNAME")


if __name__ == "__main__":
    sys.exit(main())
