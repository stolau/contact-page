"""The admin strip (LLM-COP-55) — app/templates/_admin_nav.html, against the
real routes, the real templates and the app's real DB file.

Kind: integration. A signed-in test client GETs each admin screen and the
served document is read; nothing is rendered by hand.

Spec addresses: cp-admin-inbox-topbar admin-nav.AC1-AC2, nav-paneeli,
nav-sivu, nav-osiot, nav-viestit (AC2 and AC3), sign-out.AC2, as used by
cp-admin-inbox; and the admin-nav region LLM-COP-55 adds to cp-main-edit,
cp-main-edit-sections and cp-main-direct-edit (filed as a spec delta). The
specs state no testid, so the strip is reached by its own element,
<nav class="admin-nav">, never by a selector invented from a region id.

Sign-out itself, the autosave wait, the CSP and the narrow widths need a
browser: tests/browser/test_browser_admin_nav.py.
"""

import json
import re
from html.parser import HTMLParser

import pytest

from app import db as database
from app import messages
from tests.conftest import edit_published_payload

LABELS = ["Paneeli", "Sivu", "Osiot", "Viestit"]
HREFS = {
    "Paneeli": "/muokkaa",
    "Sivu": "/muokkaa/sivu",
    "Osiot": "/muokkaa/osiot",
    "Viestit": "/yllapito/viestit",
}
SIGN_OUT_FORM = '<form method="post" action="/yllapito/kirjaudu-ulos"'

# (case id, url, the strip item that names this screen, setup)
SCREENS = [
    ("muokkaa", "/muokkaa", "Paneeli", None),
    ("osiot", "/muokkaa/osiot", "Osiot", None),
    ("sivu-v1", "/muokkaa/sivu", "Sivu", "v1"),
    ("sivu-v2", "/muokkaa/sivu", "Sivu", "v2"),
    ("viestit-empty", "/yllapito/viestit", "Viestit", None),
    ("viestit-messages", "/yllapito/viestit", "Viestit", "messages"),
]


def draft_style(app, style):
    """The hero's DRAFT style only — what /muokkaa/sivu reads to pick its
    skin. The published column is left alone, so `/` stays V1."""
    conn = database.connect(app.config["DATABASE"])
    try:
        row = conn.execute(
            "SELECT id, draft FROM sections WHERE kind = 'hero'"
        ).fetchone()
        payload = json.loads(row["draft"])
        payload["style"] = style
        conn.execute(
            "UPDATE sections SET draft = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), row["id"]),
        )
        conn.commit()
    finally:
        conn.close()


def store_message(app):
    conn = database.connect(app.config["DATABASE"])
    try:
        messages._store(conn, {
            "name": "Maria Koskinen",
            "message": "Kuusivuotias poikani ei sano R-äännettä.",
            "email": "maria@esimerkki.fi",
            "phone": "040 123 4567",
        })
    finally:
        conn.close()


class StripParser(HTMLParser):
    """Collects every <nav class="admin-nav">, and inside it each
    .admin-nav-item as (text, attrs)."""

    def __init__(self):
        super().__init__()
        self.navs = 0
        self.depth = 0
        self.items = []
        self._item = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "nav" and "admin-nav" in classes:
            self.navs += 1
            self.depth = 1
            return
        if self.depth and tag == "nav":
            self.depth += 1
        if self.depth and tag == "a" and "admin-nav-item" in classes:
            self._item = ["", attrs]

    def handle_endtag(self, tag):
        if self.depth and tag == "nav":
            self.depth -= 1
        if self._item is not None and tag == "a":
            self.items.append((self._item[0].strip(), self._item[1]))
            self._item = None

    def handle_data(self, data):
        if self._item is not None:
            self._item[0] += data


def strip_of(html):
    parser = StripParser()
    parser.feed(html)
    return parser


def nav_block(html):
    match = re.search(r'<nav class="admin-nav".*?</nav>', html, re.DOTALL)
    assert match is not None
    return match.group(0)


@pytest.fixture(params=SCREENS, ids=[s[0] for s in SCREENS])
def screen(request, app, logged_in_admin):
    case, url, current, setup = request.param
    if setup in ("v1", "v2"):
        draft_style(app, setup)
    if setup == "messages":
        store_message(app)
    response = logged_in_admin.get(url)
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    # The setup really took: the skin the case names is the one served, and
    # the inbox really lists a message (or really is empty).
    if setup == "v2":
        assert "style-v2.css" in html
    if setup == "v1":
        assert "direct-chrome" in html and "style-v2.css" not in html
    if case == "viestit-messages":
        assert "maria@esimerkki.fi" in html
    if case == "viestit-empty":
        assert "Ei viestejä." in html
    return url, current, html


def test_every_admin_screen_carries_the_strip(screen):
    # cp-admin-inbox-topbar admin-nav.AC1-AC2, nav-*.AC2, sign-out.AC2.
    url, current, html = screen
    parser = strip_of(html)
    assert parser.navs == 1, url
    assert [text for text, _ in parser.items] == LABELS, url

    # A link to each of the other three screens, by its own route.
    for text, attrs in parser.items:
        if text != current:
            assert attrs.get("href") == HREFS[text], (url, text)

    block = nav_block(html)
    assert SIGN_OUT_FORM in block, url
    assert "Kirjaudu ulos" in block, url


def test_the_current_screen_is_marked_and_not_a_link(screen):
    # cp-admin-inbox-topbar nav-viestit.AC3, and its twin on every screen.
    url, current, html = screen
    marked = [
        (text, attrs)
        for text, attrs in strip_of(html).items
        if attrs.get("aria-current") == "page"
    ]
    assert len(marked) == 1, url
    text, attrs = marked[0]
    assert text == current, url
    assert "href" not in attrs, url


@pytest.mark.parametrize("style", ["v1", "v2"])
@pytest.mark.parametrize("who,url", [
    ("anonymous", "/"),
    ("admin", "/"),
    ("admin", "/muokkaa/esikatselu"),
])
def test_the_strip_never_reaches_the_public_page_or_the_preview(
    app, client, logged_in_admin, style, who, url
):
    # Both columns, so `/` (published) and the preview (draft) both render
    # the skin under test.
    edit_published_payload(app, "hero", lambda p: p.__setitem__("style", style))
    browser = logged_in_admin if who == "admin" else client
    html = browser.get(url).get_data(as_text=True)
    if style == "v2":
        assert "style-v2.css" in html
    else:
        assert "style-v2.css" not in html
    # The page really rendered: both skins draw a .site-header.
    assert "site-header" in html
    assert "admin-nav" not in html
    assert "kirjaudu-ulos" not in html
