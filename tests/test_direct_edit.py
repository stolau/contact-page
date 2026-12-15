"""Direct edit mode (LLM-COP-6) — GET /muokkaa/sivu, against the real
route, the real template and the app's real DB file.

Governing spec cp-main-direct-edit. One test (or one parametrized case)
per addressed contains-text criterion, each citing its spec address. The
spec states no testids, so nothing here invents a data-testid selector
from a region id — assertions are byte-exact substrings of the one served
document, scoped to the implementation's own element wherever a
document-wide substring could not fail.

Two criteria carry a `when` clause that only a browser can produce
(otsikko-tag's OTSIKKO and direct-counter's "14 / 60"): pytest's purchase
on them is the JSON bootstrap those strings are computed from, asserted
as such below and named as browser-only rather than claimed as covered.

No fixture here plants anything to make a test pass: the two identity
fixtures differ only in the account name, and the pair is what proves the
top bar reads the account row rather than page copy.
"""

import copy
import json
import re
from urllib.parse import urlparse

import pytest

from app import db as database
from app.fields import FIELDS
from app.seed import SEED_SECTIONS
from tests.conftest import (
    ADMIN_PASSWORD,
    create_admin,
    element_text,
    login,
    set_section_state,
)

SEED_BY_KIND = dict(SEED_SECTIONS)
JSON_ACCEPT = {"Accept": "application/json"}
DIRECT_URL = "/muokkaa/sivu"

# The pair below is the whole point of the two identity fixtures: one account
# is named EXACTLY like the page's own h1, the other is a login handle that is
# not. Only the pair can prove the top bar reads the account row rather than
# page copy — with two arbitrary names, a document-wide check could not fail.
#
# Before LLM-COP-10 both were the mockup persona's name and login handle.
# PAGE_NAME_OWNER is now derived from the seeded title so the property is
# preserved BY CONSTRUCTION rather than by two literals that happen to match.
PAGE_NAME_OWNER = SEED_BY_KIND["hero"]["title"]
HANDLE_OWNER = "yllapitaja"


# --- fixtures, all local to this file ---------------------------------------


@pytest.fixture
def direct_admin(app):
    """Signed in as an account named exactly like the page's own h1."""
    create_admin(app, username=PAGE_NAME_OWNER, password=ADMIN_PASSWORD)
    client = app.test_client()
    response = login(client, username=PAGE_NAME_OWNER, password=ADMIN_PASSWORD)
    assert response.status_code == 302
    return client


@pytest.fixture
def handle_admin(app):
    """Signed in as a login handle that is *not* the hero heading on the
    same page — the other half of the identity pair."""
    create_admin(app, username=HANDLE_OWNER, password=ADMIN_PASSWORD)
    client = app.test_client()
    response = login(client, username=HANDLE_OWNER, password=ADMIN_PASSWORD)
    assert response.status_code == 302
    return client


@pytest.fixture
def direct_html(direct_admin):
    response = direct_admin.get(DIRECT_URL)
    assert response.status_code == 200
    return response.get_data(as_text=True)


# --- helpers ----------------------------------------------------------------


def bootstrap_json(html, element_id):
    """The JSON bootstrap parsed out of the served document exactly where
    the controller reads it. Jinja's tojson escapes '<' as \\u003c, so a raw
    substring check over the markup would wrongly fail — parse, as
    tests/test_edit.py already does for the side panel's own bootstrap."""
    marker = f'<script id="{element_id}" type="application/json">'
    start = html.index(marker) + len(marker)
    return json.loads(html[start : html.index("</script>", start)])


def chrome_markup(html):
    """The served document with the JSON bootstrap cut out.

    The bootstrap carries FIELD_LABELS and SECTION_NAMES, so a plain
    document-wide substring check for "Tietoa minusta" or "Linkki" passes
    from the JSON blob alone — it stays green even when the rendered
    element is deleted (observed: deleting the section-name strip did not
    fail the check). Every contains-text criterion below is asserted
    against the *rendered* chrome, which is what the spec addresses."""
    marker = '<script id="direct-bootstrap" type="application/json">'
    start = html.index(marker)
    end = html.index("</script>", start) + len("</script>")
    return html[:start] + html[end:]


def hero_section_markup(html):
    """The <section id="hero">…</section> slice, whole and byte-exact."""
    start = html.index('<section id="hero"')
    end = html.index("</section>", start) + len("</section>")
    return html[start:end]


def section_ids(html):
    """kind -> section id, read from the document's own bootstrap."""
    sections = bootstrap_json(html, "direct-bootstrap")["sections"]
    return {section["kind"]: section["id"] for section in sections}


def stored_row(app, kind):
    conn = database.connect(app.config["DATABASE"])
    try:
        return conn.execute(
            "SELECT id, draft, published FROM sections WHERE kind = ?", (kind,)
        ).fetchone()
    finally:
        conn.close()


# --- the admin gate (plan step 6) -------------------------------------------


def test_anonymous_browser_request_is_redirected_to_the_login_dialog(client):
    response = client.get(DIRECT_URL)
    assert response.status_code == 302
    assert urlparse(response.headers["Location"]).path == "/yllapito"


def test_anonymous_json_request_is_answered_401(client):
    response = client.get(DIRECT_URL, headers=JSON_ACCEPT)
    assert response.status_code == 401
    assert response.get_json() == {"error": "unauthorized"}


def test_signed_in_admin_gets_the_page(direct_admin):
    response = direct_admin.get(DIRECT_URL)
    assert response.status_code == 200


# --- Decision A: the top-bar identity is the account, not page copy ---------


def test_direct_topbar_shows_the_account_name(direct_html):
    # cp-main-direct-edit.direct-topbar.direct-breadcrumb — scoped to the
    # top bar, because this fixture's account name is also the hero heading,
    # so a document-wide check could not fail.
    topbar = element_text(direct_html, "header", cls="direct-topbar")
    assert topbar is not None
    assert PAGE_NAME_OWNER in topbar
    assert "ylläpitäjä" in topbar


def test_direct_topbar_name_follows_the_account_not_the_page(handle_admin):
    # The other half of the pair: with the account named by a handle, the bar
    # must read the handle and must NOT read the hero heading — which the very
    # same document still renders.
    html = handle_admin.get(DIRECT_URL).get_data(as_text=True)

    topbar = element_text(html, "header", cls="direct-topbar")
    assert topbar is not None
    assert HANDLE_OWNER in topbar
    assert "ylläpitäjä" in topbar
    assert PAGE_NAME_OWNER not in topbar

    breadcrumb = element_text(html, "span", cls="direct-breadcrumb")
    assert breadcrumb == f"{HANDLE_OWNER} · ylläpitäjä"

    # …while the page copy on the same page does say it. Without this the
    # assertion above would pass on a page that renders no heading at all.
    heading = element_text(html, "h1")
    assert heading == PAGE_NAME_OWNER


# --- the server-rendered chrome, byte-exact (Decision C) --------------------

# Strings that exist only as edit chrome. Every one of them is asserted
# present in /muokkaa/sivu below and absent from / and /muokkaa/esikatselu
# in the leak test, so neither assertion is vacuous.
CHROME_CRITERIA = [
    ("cp-main-direct-edit.direct-topbar.direct-mode", "Muokkaustila"),
    ("cp-main-direct-edit.direct-topbar.direct-breadcrumb", "ylläpitäjä"),
    ("cp-main-direct-edit.direct-topbar.direct-esikatsele", "Esikatsele"),
    ("cp-main-direct-edit.direct-topbar.direct-poistu", "Poistu"),
    ("cp-main-direct-edit.direct-canvas.direct-portrait", "Vaihda kuva"),
    ("cp-main-direct-edit.direct-canvas.format-toolbar", "Linkki"),
    ("cp-main-direct-edit.direct-canvas.format-toolbar", "Lista"),
    ("cp-main-direct-edit.direct-canvas.format-toolbar", "Kumoa"),
    ("cp-main-direct-edit.direct-canvas.direct-title.direct-counter", "merkkiä"),
    ("cp-main-direct-edit.tietoa-band.tietoa-heading", "Tietoa minusta"),
    ("cp-main-direct-edit.tietoa-band.edit-hint", "Klikkaa tekstiä muokataksesi"),
    ("cp-main-direct-edit.publish-bar.changes-badge", "muutosta"),
    ("cp-main-direct-edit.publish-bar.autosave-note", "Tallentamattomia muutoksia"),
    ("cp-main-direct-edit.publish-bar.autosave-note", "viimeksi tallennettu"),
    ("cp-main-direct-edit.publish-bar.hylkaa-button", "Hylkää"),
    ("cp-main-direct-edit.publish-bar.tallenna-luonnos-button", "Tallenna luonnos"),
    ("cp-main-direct-edit.publish-bar.julkaise-muutokset-button",
     "Julkaise muutokset"),
]

CHROME_ONLY_STRINGS = sorted({text for _address, text in CHROME_CRITERIA})


@pytest.mark.parametrize(
    "address,expected",
    [pytest.param(a, e, id=f"{a}:{e}") for a, e in CHROME_CRITERIA],
)
def test_direct_chrome_contains_text(direct_html, address, expected):
    rendered = chrome_markup(direct_html)
    assert expected in rendered, (
        f"{address}: {expected!r} not in the rendered {DIRECT_URL} chrome"
    )


def test_tietoa_band_heading_is_a_rendered_element_not_only_bootstrap_data(
    direct_html,
):
    # cp-main-direct-edit.tietoa-band.tietoa-heading — "Tietoa minusta" is
    # SECTION_NAMES["tietoa"], which also rides in the JSON bootstrap, so
    # this pins the *element*. page.html must not be restructured, so the
    # six names ship in a hidden strip and direct-edit.js moves each into
    # its band; that placement is a browser claim, not proven here.
    strip = element_text(direct_html, "div", cls="direct-section-names")
    assert strip is not None
    assert "Tietoa minusta" in strip
    # The name follows the section's handle (LLM-COP-127) inside its chip.
    assert re.search(
        r'<span data-kind="tietoa"><button type="button" '
        r'class="direct-section-handle"[^>]*></button>Tietoa minusta</span>',
        direct_html,
    )


def test_format_toolbar_strings_are_rendered_inside_the_toolbar(direct_html):
    # cp-main-direct-edit.direct-canvas.format-toolbar — the three asserted
    # strings belong to one element, not merely to the document. The
    # criterion's `when` (a text field is being edited) is browser-only:
    # the toolbar ships `hidden` and direct-edit.js unhides it on focus.
    toolbar = element_text(direct_html, "div", cls="direct-toolbar")
    assert toolbar is not None
    for expected in ("Linkki", "Lista", "Kumoa"):
        assert expected in toolbar
    assert 'class="direct-toolbar" role="toolbar"' in direct_html
    assert "Lista</button>" in direct_html


def test_publish_bar_strings_are_rendered_inside_the_publish_bar(direct_html):
    # cp-main-direct-edit.publish-bar.* — scoped to the bar element.
    bar = element_text(direct_html, "footer", cls="direct-publishbar")
    assert bar is not None
    for expected in (
        "muutosta",
        "Tallentamattomia muutoksia",
        "viimeksi tallennettu",
        "Hylkää",
        "Tallenna luonnos",
        "Julkaise muutokset",
    ):
        assert expected in bar


# --- the page copy the spec addresses, each scoped to its own element -------


@pytest.mark.parametrize(
    "address,expected",
    [
        pytest.param(
            "cp-main-direct-edit.direct-canvas.direct-kicker", text,
            id=f"cp-main-direct-edit.direct-canvas.direct-kicker:{index}",
        )
        for index, text in enumerate(
            SEED_BY_KIND["hero"]["kicker"].split(" · ")
        )
    ],
)
def test_direct_kicker(direct_html, address, expected):
    # The criterion is that each stored kicker part renders in the kicker
    # element, not that the parts are any particular words.
    kicker = element_text(direct_html, "p", cls="kicker")
    assert kicker is not None
    assert expected in kicker, f"{address}: {expected!r} not in the kicker"


def test_direct_title(direct_html):
    # cp-main-direct-edit.direct-canvas.direct-title — the hero heading,
    # scoped to the h1 because the stored title can also appear elsewhere.
    assert element_text(direct_html, "h1") == SEED_BY_KIND["hero"]["title"]


def test_direct_portrait(direct_html):
    # cp-main-direct-edit.direct-canvas.direct-portrait — "browse files" is
    # the portrait slot's own copy; "Vaihda kuva" is the Rule D pill, which
    # ships disabled, so this proves presence and nothing more.
    portrait = element_text(direct_html, "div", cls="portrait")
    assert portrait is not None
    assert "browse files" in portrait

    pill = element_text(direct_html, "button", cls="direct-portrait-pill")
    assert pill == "Vaihda kuva"
    assert 'class="button secondary direct-portrait-pill" disabled' in direct_html


@pytest.mark.parametrize(
    "address,expected",
    [
        pytest.param(
            "cp-main-direct-edit.direct-canvas.direct-ingress", text,
            id=f"cp-main-direct-edit.direct-canvas.direct-ingress:{index}",
        )
        for index, text in enumerate(
            SEED_BY_KIND["hero"]["subtitle"].split(" · ")
        )
    ],
)
def test_direct_ingress_subtitle_half(direct_html, address, expected):
    # The direct-ingress region's rect spans the subtitle line as well as
    # the intro; these strings are the parts of the stored hero subtitle.
    subtitle = element_text(direct_html, "p", cls="subtitle")
    assert subtitle is not None
    assert expected in subtitle, f"{address}: {expected!r} not in the subtitle"


# The spec's third direct-ingress string used to be asserted here as a strict
# xfail, on the grounds that no seeded value contained it byte-exact. LLM-COP-10
# DELETED it rather than re-wording the reason: the criterion pins a sentence of
# the mockup persona's copy, and against a neutral seed it can never fail, so a
# strict xfail there carries no information at all. It is reported in the spec
# delta as a criterion to demote to a note, which is where it belongs.


def test_direct_ingress_mobile_is_rendered_and_bound(direct_html):
    # What is actually true, and the only pytest-side purchase on the
    # ingress_mobile binding (its element is display:none above 720px, so
    # its dashed outline is a narrow-viewport browser check).
    seeded = SEED_BY_KIND["hero"]["ingress_mobile"]
    assert seeded.strip()
    mobile = element_text(direct_html, "p", cls="phone-only")
    assert mobile is not None
    assert seeded in mobile
    hero_id = section_ids(direct_html)["hero"]
    assert (
        f'data-section="{hero_id}" data-field="ingress_mobile"' in direct_html
    )


# --- Decision D: the two spec-addressed CTA-shaped fields, SCOPED -----------
#
# "Ota yhteyttä" is hard-coded in the header at page.html, so a
# whole-document contains-text for it cannot fail. element_text matches a
# class *token*, so cls="cta-contact" skips the header button, whose classes
# are "button primary header-contact desktop-only".
#
# It does NOT scope to the hero on its own, though. Since USR-COP-1 the
# contact card's button carries .cta-contact too, so there are TWO of them and
# element_text returns the FIRST — the hero's, by document order alone. That
# dependence is asserted below rather than relied on silently: the count pins
# how many exist and the EXACT-TAG assertion pins which one was matched, so a
# reordering of the two sections goes red here instead of quietly measuring
# the wrong button.
#
# It used to be the text that pinned which one was matched, and USR-COP-4
# took that away: the card's send_label now defaults to "Ota yhteyttä" too,
# so on the seeded page BOTH .cta-contact buttons carry those words and the
# contains-text below no longer distinguishes them. It is kept because it
# still catches a hero button rendering the wrong field's value, but the
# discriminating work has moved to the tag assertion under it, which names
# data-section and data-field. That is a real loss of power, recorded here
# rather than left for someone to rediscover: if the tag assertion is ever
# weakened, this test stops scoping to the hero at all.


def cta_contact_count(html):
    """How many class attributes in `html` carry the cta-contact token.

    Local on purpose: tests/test_messages.py has a class_count of its own and
    this module imports nothing from it — one test module reaching into
    another for a helper is a dependency neither file declares.
    """
    return len(re.findall(r'class="[^"]*\bcta-contact\b[^"]*"', html))


def test_direct_cta_contact_is_the_hero_button_and_is_bound(direct_html):
    # cp-main-direct-edit.direct-canvas.direct-cta-contact
    assert cta_contact_count(direct_html) == 2, (
        "expected exactly two .cta-contact buttons — the hero's and the"
        " contact card's; element_text's first-match below is only the hero's"
        " while that is true"
    )
    cta = element_text(direct_html, "button", cls="cta-contact")
    assert cta is not None, "no button.cta-contact in the hero"
    assert "Ota yhteyttä" in cta

    hero_id = section_ids(direct_html)["hero"]
    assert (
        '<button type="button" class="button primary cta-contact"'
        f' data-section="{hero_id}" data-field="contact_label">' in direct_html
    )

    # The header button carries the same words and must NOT be bound —
    # otherwise the scoping above would be decorative.
    header = element_text(direct_html, "button", cls="header-contact")
    assert header is not None
    assert "Ota yhteyttä" in header
    assert (
        '<button type="button" class="button primary header-contact'
        ' desktop-only">' in direct_html
    )


def test_direct_cta_services_is_the_hero_link_and_is_bound(direct_html):
    # cp-main-direct-edit.direct-canvas.direct-cta-services — its spec note
    # says "its label is editable here", so presence is asserted on the
    # element and the binding attribute is asserted on its markup. That the
    # label is *editable* is a browser claim (contenteditable is set by JS).
    cta = element_text(direct_html, "a", cls="cta-services")
    assert cta is not None, "no a.cta-services in the hero"
    assert "Lue palveluista" in cta

    hero_id = section_ids(direct_html)["hero"]
    assert (
        '<a class="button secondary cta-services" href="#palvelut"'
        f' data-section="{hero_id}" data-field="services_label">' in direct_html
    )


# --- the binding table: every scalar field is bound or excluded with a reason


# The exclusion table, with the reason each field is not bound in place.
# A scalar field that is neither here nor in the document fails the test
# below, so a field added to app/fields.py cannot go silently unbound.
EXCLUDED_SCALARS = {
    ("hero", "portrait"): (
        "not text — it names an image slot. Uploading one now exists"
        " (LLM-COP-21: Vaihda/Poista in the side panel), but editing an"
        " image slot in place is still out of scope, so the direct-edit"
        " affordance stays the disabled 'Vaihda kuva' pill (Rule D). It has"
        " no FIELD_LABELS entry either, so it is not a form field anywhere."
        " WHICH PICTURE THAT PILL SITS OVER IS SKIN-DEPENDENT SINCE"
        " LLM-COP-28, and saying so is the honest version of this row."
        " direct-edit.js anchors the pill on query('.portrait') —"
        " querySelector, the FIRST match in the document. On V1 that is the"
        " hero card's portrait, which is this field. On V2 this field is"
        " drawn nowhere at all: every band now stores and draws its own"
        " picture, so the first .portrait on that page belongs to whichever"
        " band renders one first — tietoa in the shipped order, and its"
        " tietoa.image. The pill therefore names THIS field on V1 and a"
        " section's own image on V2. It stays one pill either way (asserted"
        " below), and the field stays stored, still uploadable and still"
        " clearable from the panel's Muotokuva row on both skins, which is"
        " what keeps a stored digest revocable."
    ),
    ("yhteydenotto", "name_label"): (
        "rendered since USR-COP-1 inside div.contact-dialog, which ships"
        " hidden: there is no element on the page an owner could click to"
        " edit it. Still editable in the side panel (Nimikentän otsikko)."
    ),
    ("yhteydenotto", "email_label"): (
        "same inside-the-hidden-dialog shape, and doubly unbindable: it is"
        " rendered as the email input's placeholder and aria-label, not a"
        " text node, so there is nothing for direct-edit.js to make"
        " contenteditable — verbatim the reason hero.portrait_alt carries"
        " below. Still editable in the side panel (Sähköpostikentän otsikko)."
    ),
    ("yhteydenotto", "message_label"): (
        "same inside-the-hidden-dialog shape. Still editable in the side"
        " panel (Viestikentän otsikko)."
    ),
    ("yhteydenotto", "thanks"): (
        "rendered into p.cd-thanks inside the same closed dialog, and hidden"
        " within it until a message has actually been stored. There is no"
        " element on the page an owner could click to edit it, so it stays"
        " unbound. Still editable in the side panel (Kiitosviesti)."
    ),
    # The three site-chrome fields (LLM-COP-10). All three render OUTSIDE any
    # section block, so none of them carries a data-section id; binding them
    # means restructuring the public template's header and footer, which this
    # artifact is explicitly not allowed to do. All three are editable in the
    # side panel, which is what closes LLM-COP-7's deferral.
    ("hero", "brand"): (
        "rendered in <header class=\"site-header\">, outside every section"
        " block, so it carries no data-section id. Still editable in the side"
        " panel (Sivuston nimi)."
    ),
    ("hero", "page_title"): (
        "rendered in <head><title>; there is no visible element to bind."
        " Still editable in the side panel (Selaimen otsikko)."
    ),
    ("hero", "footer"): (
        "rendered in <footer class=\"site-footer\">, the same outside-any-"
        "section shape as brand. Still editable in the side panel"
        " (Alatunniste)."
    ),
    ("hero", "style"): (
        "not content — it names which public template renders the page"
        " (LLM-COP-22), so there is no element on either public page to bind"
        " it to. It is not a form field either: no FIELD_LABELS entry, so the"
        " schema-driven panel form never draws it, the same shape as"
        " hero.portrait. Its editor is the panel's Ulkoasu tab."
    ),
    ("hero", "portrait_alt"): (
        "rendered as the portrait <img>'s alt attribute, not a text node, so"
        " there is nothing for direct-edit.js to make contenteditable."
        " Editable in the side panel (Muotokuvan tekstivastine) — which is"
        " why, unlike hero.portrait and hero.style, it DOES carry a"
        " FIELD_LABELS entry: the generated form is its only editor."
        " THAT <img> IS V1'S HERO CARD ALONE SINCE LLM-COP-28. V2 used to"
        " draw this alt text on the tietoa band's circle, because the"
        " template hoisted hero.portrait across the section boundary; that"
        " hoist is gone and the band pairs tietoa.image with"
        " tietoa.image_alt. So on V2 this string reaches no attribute and no"
        " text node, which is a second, independent reason it cannot be"
        " bound — and the reason it must not be: an alt attribute on one"
        " skin and nothing on the other is not something direct-edit.js"
        " could round-trip. It stays stored and stays editable in the panel"
        " on both skins, so an owner who switches to V1 finds their"
        " description already written."
    ),
    # LLM-COP-30's pair, and each takes the shape of the one above it for the
    # same reason rather than a new one.
    ("hero", "background"): (
        "not text — it names an image slot, the same Rule D shape as"
        " hero.portrait. Binding it would also mean anchoring the disabled"
        " 'Vaihda kuva' pill on the full-bleed hero photograph, and"
        " direct-edit.js anchors that pill on .portrait and nowhere else."
        " No FIELD_LABELS entry either, so it is not a form field anywhere:"
        " its editor is the panel's Taustakuva row."
    ),
    ("hero", "background_alt"): (
        "rendered as the hero photograph <img>'s alt attribute, not a text"
        " node, so there is nothing for direct-edit.js to make"
        " contenteditable. Verbatim the reason portrait_alt carries above,"
        " and the reason it carries a FIELD_LABELS entry too: the generated"
        " form (Taustakuvan tekstivastine) is its only editor."
    ),
    # USR-COP-2's pair, and both take hero.style's shape rather than a new
    # one: they name how the page is painted, not anything on it.
    ("hero", "color_main"): (
        "not content — it names the colour the site's header is painted"
        " (USR-COP-2), so there is no element on either public page whose"
        " TEXT it is. It renders as a :root declaration inside a <style>"
        " block in <head>, which direct-edit.js has nothing to bind to. It"
        " is not a form field either: no FIELD_LABELS entry, so the"
        " schema-driven panel form never draws it — deliberately, because a"
        " text input would let an owner type a value the whitelist has to"
        " reject. Its editor is the Ulkoasu tab's <input type=\"color\">."
    ),
    ("hero", "color_accent"): (
        "verbatim the reason color_main carries above, for the other role:"
        " it paints the buttons and the accent text rather than being any"
        " element's content. Same <style>-block rendering, same absent"
        " FIELD_LABELS entry, same Ulkoasu-tab colour input."
    ),
    # USR-COP-4's pair. The first takes hero.background_alt's shape
    # (excluded, labelled, the panel's generated form is its only editor);
    # the second takes hero.style's (excluded, unlabelled, a bespoke
    # control). Both are genuinely different from every entry above, which
    # is why each gets its reasoning written out rather than a cross
    # reference.
    ("yhteydenotto", "notice_text"): (
        "the paragraph that shows it renders contact_notice(payload)"
        " (app/notice.py), a RESOLVED value, and is not emitted at all when"
        " notice_on is off — so there is no element on either public page"
        " whose TEXT this field is. Binding it would break direct-edit.js's"
        " read/write identity: bindPlain's commit() writes"
        " element.textContent straight into the payload and field.read"
        " returns the same, so with the notice off the element would show"
        " \"\" while the field held the owner's sentence, and one keystroke"
        " or one undo would write the empty value over it — destroying"
        " exactly what \"switched off without losing its text\" exists to"
        " protect. The alternative of always emitting the element, hidden"
        " when off, and binding it was considered and rejected on its own"
        " ground: hidden still ships a withdrawn notice into the served"
        " document, where view-source shows it and search engines index it."
        " Its editor is the panel's generated form (Ilmoitusteksti)."
    ),
    ("yhteydenotto", "notice_on"): (
        "not content — it names whether the notice is shown at all, so"
        " there is no element whose text it is. No FIELD_LABELS entry"
        " either, and deliberately: the schema-driven form would draw a"
        " text box an owner could type \"kyllä\" into, which app/notice.py"
        " would then have to read as off. Its editor is the panel's"
        " Ilmoitus row (Näytä ilmoitus), a checkbox that can emit nothing"
        " but \"on\" or \"\"."
    ),
    # LLM-COP-69's contact-form switch, notice_on's shape.
    ("yhteydenotto", "form_off"): (
        "not content — it names whether the visitor message form is on at"
        " all, so there is no element whose text it is. No FIELD_LABELS"
        " entry either: the schema-driven form would draw a text box whose"
        " every value but exactly \"off\" app/notice.py reads as on."
    ),
    # LLM-COP-28's twelve: image, image_alt and image_shape on each of the
    # four editorial kinds. Twelve rows and twelve reasons, no cross
    # references — the standard USR-COP-4's pair set directly above. They
    # divide into three shapes (a slot, an alt attribute, a crop) but the
    # BAND each one belongs to is different in every case, and what a band
    # draws is exactly what decides whether a field could be bound at all,
    # so each row says what its own band does with its own value.
    #
    # All twelve share one fact worth stating once, because it is the
    # artifact's central decision rather than any single row's reason: V1
    # renders NONE of them. page.html has no editorial-band picture design
    # and this change invented none, so nothing was added to either public
    # template — which is what keeps the V1/V2 binding fence
    # (tests/test_page_v2.py) satisfied by construction in every data state
    # rather than only the seeded one. Measured, not assumed:
    # `grep -c 'data-field=' app/templates/page.html app/templates/page_v2.html`
    # returns the same two numbers before and after this change.
    ("tietoa", "image"): (
        "not text — it names an image slot. It is the picture the V2"
        " portrait band draws in its circle, and it reaches that page as an"
        " <img>'s src attribute built by the image_url filter, never as an"
        " element's content, so there is nothing for direct-edit.js to make"
        " contenteditable. V1's Tietoa band draws no picture at all, so on"
        " the default skin the field reaches no element whatever. It has no"
        " FIELD_LABELS entry either, so the schema-driven panel form never"
        " draws it — a text input would invite an owner to type a digest by"
        " hand. Its editor is the panel's Kuva row, which uploads a file and"
        " stores the reference the upload answered."
    ),
    ("tietoa", "image_alt"): (
        "rendered as the alt attribute of the portrait band's <img> on V2,"
        " not a text node, so direct-edit.js has nothing to bind: an"
        " attribute is not a place a caret can go. On V1 the band draws no"
        " picture, so the string reaches nothing at all there. It DOES carry"
        " a FIELD_LABELS entry (Kuvan tekstivastine), and that is the whole"
        " reason it is editable anywhere: the generated form is its only"
        " editor, exactly as it is for the hero's two alt fields."
    ),
    ("tietoa", "image_shape"): (
        "not content — it names how the band's picture is CROPPED, circle or"
        " square (app/shapes.py), so there is no element on either public"
        " page whose text it is. It reaches V2 as one word inside a class"
        " attribute, after being resolved: the stored value is never"
        " rendered raw, so binding it would let an in-place edit write a"
        " word the resolver then has to throw away, and the owner would see"
        " their typing vanish on reload. No FIELD_LABELS entry, and"
        " deliberately: a text box an owner could type \"pyöreä\" into is"
        " exactly the value app/shapes.py would have to refuse. Its editor"
        " is the panel's Kuvan muoto row, two buttons that can emit nothing"
        " but \"circle\" or \"square\"."
    ),
    ("palvelut", "image"): (
        "not text — it names an image slot for the services band. That band"
        " is a prose band on V2 and renders its media column ONLY when this"
        " field holds a real reference, so on a store that has none — the"
        " seeded one this document is rendered from — there is not even an"
        " element in the page to consider binding. When it does hold one the"
        " value is an <img> src attribute, which is not bindable either. V1"
        " draws no picture beside the service list. No FIELD_LABELS entry;"
        " its editor is the panel's Kuva row with Palvelut open."
    ),
    ("palvelut", "image_alt"): (
        "the services band's picture describes itself through this string,"
        " and it does so as an alt attribute on V2 — never as a text node,"
        " so there is nothing for direct-edit.js to make contenteditable."
        " The band emits no <img> at all until the picture is set, so on the"
        " seeded store the attribute does not exist. Labelled in the panel"
        " (Kuvan tekstivastine), which is what makes the generated form its"
        " one and only editor."
    ),
    ("palvelut", "image_shape"): (
        "not content — it decides whether the services band's picture is cut"
        " to a circle or a square, and that answer reaches the page as a"
        " class name rather than as anything a visitor reads. The stored"
        " value is resolved before it is rendered (app/shapes.py), so what"
        " the document carries is the resolver's answer and not the field,"
        " and binding a field to a resolved value is the read/write identity"
        " break USR-COP-4's notice_text row describes. Unlabelled on"
        " purpose, so the generated form never offers a free-text crop; the"
        " panel's Kuvan muoto row is its editor."
    ),
    ("vastaanottoajat", "image"): (
        "not text — it names the picture that can run beside the opening"
        " hours. On V2 the band draws it only when the reference is real,"
        " and then only as an <img> src attribute; on V1 the hours render as"
        " day rows with no picture column anywhere near them. So there is no"
        " element on either page whose TEXT this is, in any data state. No"
        " FIELD_LABELS entry, so the panel form never draws it; the Kuva row"
        " with Vastaanottoajat open uploads and clears it."
    ),
    ("vastaanottoajat", "image_alt"): (
        "the description of the picture beside the opening hours, rendered"
        " into that <img>'s alt attribute on V2 and nowhere on V1. An"
        " attribute is not a text node, so direct-edit.js could not make it"
        " editable in place even on the skin that draws it. It carries a"
        " FIELD_LABELS entry (Kuvan tekstivastine) precisely because of"
        " that: with no bindable element, the generated form has to be its"
        " editor or the field would have none."
    ),
    ("vastaanottoajat", "image_shape"): (
        "not content — it is the crop of that picture, circle or square, and"
        " it lands in a class attribute after app/shapes.py has resolved it."
        " There is no element whose text it is on either skin, and the value"
        " the page carries is the resolved one rather than the stored one,"
        " so an in-place editor would be writing into a value it cannot read"
        " back. It has no FIELD_LABELS entry, which is what keeps the"
        " vocabulary closed: the panel's Kuvan muoto row offers the two"
        " crops that render and no third."
    ),
    ("sijainti", "image"): (
        "not text — it names the picture the location band may show beside"
        " its address. The band's one piece of content is that address"
        " paragraph, which IS bound; this field is not, because on V2 it"
        " becomes an <img> src attribute only when a reference is stored,"
        " and on V1 the location band has no picture design to put it in."
        " Unlabelled, so the schema-driven form skips it; the panel's Kuva"
        " row is where a file is uploaded and where the reference is"
        " cleared again."
    ),
    ("sijainti", "image_alt"): (
        "what a visitor who cannot see the location band's picture is told"
        " instead — an alt attribute on V2, absent entirely on V1 and absent"
        " on V2 too until the picture exists. direct-edit.js binds text"
        " nodes, and this reaches no text node in any state, so it is"
        " excluded here and labelled in FIELD_LABELS (Kuvan tekstivastine)"
        " so the generated form can be the editor it would otherwise not"
        " have."
    ),
    ("sijainti", "image_shape"): (
        "not content — the location picture's crop. It is one of two words"
        " (app/shapes.py), it is resolved before it is rendered, and it"
        " arrives on the page inside a class attribute, so no element's text"
        " is ever this field's value. Binding it would also mean binding a"
        " field whose stored \"\" renders as \"circle\", which direct-edit.js"
        " would then write back as the literal word — changing the store"
        " without the owner having chosen anything. No FIELD_LABELS entry;"
        " the panel's Kuvan muoto row is its only editor."
    ),
}

# LLM-COP-89's two layout keys, the same on each of the four split kinds, so
# one reason per key rather than four near-copies of it.
_LAYOUT_EXCLUSIONS = {
    "layout_desktop": (
        "not content — it names how the split section is laid out on PC"
        " (app/layouts.py: automatic, wide, picture left, picture right), so"
        " there is no element on either public page whose text it is. It is"
        " resolved before it reaches the page, and only ever as a class, so"
        " an in-place editor would write into a value it cannot read back."
        " No FIELD_LABELS entry: the panel's button row is its only editor."
    ),
    "layout_phone": (
        "not content — it names how the split section is laid out on a phone"
        " (app/layouts.py: stacked or tabs), resolved before it reaches the"
        " page and only ever as a class, so no element's text is ever this"
        " field's value. No FIELD_LABELS entry: the panel's button row is"
        " its only editor."
    ),
}
for _kind in ("tietoa", "palvelut", "vastaanottoajat", "sijainti"):
    for _key, _reason in _LAYOUT_EXCLUSIONS.items():
        EXCLUDED_SCALARS[(_kind, _key)] = _reason

# LLM-COP-105's `blocks`, on every kind: not a scalar the page binds at all.
for _kind in ("hero", "tietoa", "palvelut", "vastaanottoajat", "yhteydenotto",
              "sijainti"):
    EXCLUDED_SCALARS[(_kind, "blocks")] = (
        "not text — it is null or the section's list of blocks"
        " (app/blocks.py), which says which elements are drawn and in what"
        " order. No element's text is ever its value, so there is nothing"
        " for the in-place editor to bind; a field block's own text stays in"
        " its own, bound key. No FIELD_LABELS entry: the panel's block list"
        " (LLM-COP-107) is its editor."
    )

# LLM-COP-128's `text_align`, on every kind: a constrained choice, not text.
for _kind in ("hero", "tietoa", "palvelut", "vastaanottoajat", "yhteydenotto",
              "sijainti"):
    EXCLUDED_SCALARS[(_kind, "text_align")] = (
        "not content — it names how the section's text is aligned"
        " (app/alignment.py: default, left, centred, right, justified), so"
        " there is no element on either public page whose text it is. It is"
        " resolved before it reaches the page, and only ever as a class, so"
        " an in-place editor would write into a value it cannot read back."
        " No FIELD_LABELS entry: the panel's button row is its only editor."
    )

# 51 scalars across the six kinds: LLM-COP-25's ten, LLM-COP-30's two,
# USR-COP-2's two, USR-COP-4's two and LLM-COP-28's twelve. EXACTLY ONE OF
# THE TWO COUNTS BELOW MOVES — the excluded one — and the bound one does not.
#
# USR-COP-1 moved four scalars out of the deleted on-page form and into
# contact_dialog.html, and V1's served bytes DID change there — but all four
# were already excluded above, the six bound yhteydenotto pairs survive
# intact, and no data-field is added anywhere. In particular
# contact_dialog.html carries none: the whole /muokkaa/sivu document is
# searched, dialog included, so a data-field in that file would push
# BOUND_SCALAR_COUNT up by three without binding anything.
#
# USR-COP-2's two colour fields are both excluded above, so
# BOUND_SCALAR_COUNT does not move and neither public template gains a
# data-field — which is how "the served markup is unchanged" stays true by
# construction rather than by inspection. It does change the served BYTES of
# a site that has CHOSEN a colour, by one <style> element in <head>, and
# nothing else.
#
# USR-COP-4 added the contact band's availability notice — notice_text and
# notice_on — and BOTH are excluded above, so EXCLUDED_SCALAR_COUNT is the
# only number that moves, by two. BOUND_SCALAR_COUNT stays where it is
# because neither public template gained a data-field: the notice paragraph
# is emitted conditionally and carries none, which is also what keeps the
# V1/V2 binding fence (tests/test_page_v2.py) satisfied by construction in
# every data state rather than only the seeded one. That invariant was
# checked before the constant was touched — `grep -c 'data-field='` over
# both templates returns the same two numbers before and after the change.
#
# The counts are NOT the falsifier for THESE two rows, and it would be
# untrue to say they are: direct_html and the V1/V2 fence both render the
# SEEDED store, where notice_on is "", so the paragraph is not in the
# document and no count taken here can see a binding on it. Bind
# notice_text in one template and every number in this file stays put —
# measured. What holds these two rows is a pair of assertions in the two
# tests that render the notice ON, one per skin:
# test_the_availability_notice_shows_the_owners_text_when_it_is_switched_on
# (tests/test_page.py) and its V2 sibling
# test_the_v2_card_shows_the_availability_notice_when_it_is_switched_on
# (tests/test_page_v2.py), each asserting the emitted paragraph carries
# neither data-field. For every OTHER row the counts do remain the
# falsifier for this block: if the bound count had moved, a template grew a
# binding it was not supposed to, and the fix is in the template, never in
# this constant.
#
# The rename of yhteydenotto.send_label's default moves neither count: it
# changes a stored word, not a binding. It does cost the assertion at the
# top of Decision D some of its discriminating power — see the note there.
#
# LLM-COP-28 gave the four editorial kinds a picture each — image, image_alt
# and image_shape — and all twelve are excluded above, so again only
# EXCLUDED_SCALAR_COUNT moves, by twelve. BOUND_SCALAR_COUNT staying at 23 is
# the whole of that artifact's Decision 1 expressed as a number: V1 has no
# editorial-band picture design, so no V1 markup was invented, so no
# data-field was added to page.html — and because none was added to
# page_v2.html either, the V1/V2 fence needed no amendment. This number is
# the falsifier for that decision. If it had moved, a template grew a
# binding it was not supposed to and the fix is in the template, never here.
#
# BOTH NUMBERS WERE MEASURED, not predicted. The unaccounted-list assertion
# above names every scalar that is neither bound nor excused, and the two
# counts were read off this test's own failure message with the twelve rows
# in place and the constants still at 23/16; the len(bound) + len(excluded)
# == scalar-count invariant at the end of the test is what checks the
# arithmetic afterwards.
BOUND_SCALAR_COUNT = 23
# LLM-COP-69 excluded yhteydenotto.form_off, so EXCLUDED_SCALAR_COUNT moved
# by one and BOUND_SCALAR_COUNT did not: no template binds the flag.
# LLM-COP-89 excluded the two layout keys on the four split kinds, so it
# moved by eight, and again no template binds them. LLM-COP-105 excluded
# `blocks` on all six kinds, so it moved by six, and no template binds it.
# LLM-COP-128 excluded `text_align` on all six kinds, so it moved by six
# again, and no template binds it.
EXCLUDED_SCALAR_COUNT = 49


def test_every_scalar_field_is_bound_or_excluded(direct_html):
    ids = section_ids(direct_html)
    bound = []
    excluded = []
    unaccounted = []
    for kind, schema in FIELDS.items():
        for name, descriptor in schema.items():
            if descriptor["type"] == "list":
                continue
            attribute = f'data-section="{ids[kind]}" data-field="{name}"'
            if attribute in direct_html:
                bound.append((kind, name))
            elif EXCLUDED_SCALARS.get((kind, name)):
                excluded.append((kind, name))
            else:
                unaccounted.append((kind, name))

    assert not unaccounted, (
        "scalar fields neither bound in /muokkaa/sivu nor listed in"
        f" EXCLUDED_SCALARS with a reason: {unaccounted}"
    )
    assert len(bound) == BOUND_SCALAR_COUNT, sorted(bound)
    assert len(excluded) == EXCLUDED_SCALAR_COUNT, sorted(excluded)
    assert set(excluded) == set(EXCLUDED_SCALARS)
    assert len(bound) + len(excluded) == sum(
        1
        for schema in FIELDS.values()
        for descriptor in schema.values()
        if descriptor["type"] != "list"
    )


def test_no_list_field_is_bound_in_place(direct_html):
    # Lists are rows, not text nodes; the side panel edits them.
    for kind, schema in FIELDS.items():
        for name, descriptor in schema.items():
            if descriptor["type"] != "list":
                continue
            assert f'data-field="{name}"' not in direct_html, (
                f"list field {kind}.{name} is bound as an in-place text field"
            )


def test_every_rendered_section_carries_its_id_and_kind(direct_html):
    ids = section_ids(direct_html)
    assert set(ids) == set(FIELDS)
    for kind, section_id in ids.items():
        assert f'data-section="{section_id}" data-kind="{kind}"' in direct_html


# --- the public template is not restructured in edit mode -------------------


def test_hero_markup_is_byte_identical_on_the_public_page_and_in_direct_mode(
    direct_admin,
):
    # The artifact's headline hazard, made testable: the data-* attributes
    # are emitted unconditionally, so with draft == published (the seed's
    # own state) the hero section is the same bytes in both documents. The
    # guarded <link> in <head> and the guarded chrome include after </main>
    # are outside the compared slice, so this genuinely constrains the
    # template rather than passing trivially.
    #
    # Since LLM-COP-127 direct mode alone adds one attribute here, the
    # hero's built-in fact cards' data-element="facts" (the drag's hook on a
    # list no data-field binds). It is taken out before the comparison and
    # asserted present, so everything else still has to match byte for byte.
    public = direct_admin.get("/").get_data(as_text=True)
    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    hooked = hero_section_markup(direct)
    assert ' data-element="facts"' in hooked
    assert hero_section_markup(public) == hooked.replace(' data-element="facts"', "")
    assert 'data-field="title"' in hero_section_markup(public)


def test_the_public_page_is_byte_identical_for_anonymous_and_signed_in(
    client, direct_admin
):
    # Nothing about being signed in changes GET /, so the leak test's
    # anonymous half and its authenticated half describe the same document.
    assert (
        client.get("/").get_data(as_text=True)
        == direct_admin.get("/").get_data(as_text=True)
    )


# --- direct mode renders the draft; the public page does not ----------------


def test_direct_mode_renders_the_draft_and_the_public_page_does_not(
    direct_admin, app
):
    hero = copy.deepcopy(SEED_BY_KIND["hero"])
    hero["title"] = "Luonnosotsikko"
    hero_id = stored_row(app, "hero")["id"]
    response = direct_admin.put(
        f"/api/sections/{hero_id}/draft", json=hero, headers=JSON_ACCEPT
    )
    assert response.status_code == 200

    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    assert element_text(direct, "h1") == "Luonnosotsikko"

    public = direct_admin.get("/").get_data(as_text=True)
    assert element_text(public, "h1") == SEED_BY_KIND["hero"]["title"]
    assert "Luonnosotsikko" not in public


def test_hidden_section_is_absent_from_direct_mode(direct_admin, app):
    # draft_sections(conn) without include_hidden — direct mode edits what
    # the page shows, exactly as /muokkaa/esikatselu does.
    set_section_state(app, "tietoa", "hidden")
    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    assert SEED_BY_KIND["tietoa"]["nostolause"] not in direct
    assert 'data-kind="tietoa"' not in direct
    assert 'data-field="nostolause"' not in direct
    # …and the sections still shown are still bound.
    assert 'data-field="title"' in direct


# --- the leak test: no editing chrome anywhere but /muokkaa/sivu ------------


@pytest.fixture
def leaky_documents(direct_admin, client):
    """The three documents that must carry no editing chrome: the public
    page signed in, the public page anonymous, and the draft preview.

    Each is asserted to be a real, rendered page first. Without that, an
    unguarded chrome include raises UndefinedError, Flask answers a 265-byte
    500, and every "chrome is absent" assertion below passes vacuously —
    which is exactly what happened before this fixture checked."""
    documents = {}
    for where, response in (
        ("GET / (signed in)", direct_admin.get("/")),
        ("GET / (anonymous)", client.get("/")),
        ("GET /muokkaa/esikatselu", direct_admin.get("/muokkaa/esikatselu")),
    ):
        assert response.status_code == 200, f"{where} answered {response.status}"
        html = response.get_data(as_text=True)
        assert element_text(html, "h1") == SEED_BY_KIND["hero"]["title"], (
            f"{where} is not the rendered page"
        )
        documents[where] = html
    return documents


@pytest.mark.parametrize("chrome", CHROME_ONLY_STRINGS)
def test_chrome_strings_do_not_leak(leaky_documents, chrome):
    for where, html in leaky_documents.items():
        assert chrome not in html, f"{chrome!r} leaked into {where}"


@pytest.mark.parametrize(
    "leak",
    ["direct-edit.css", "direct-edit.js", "direct-bootstrap", "save-queue.js"],
)
def test_direct_mode_assets_do_not_leak(leaky_documents, leak):
    for where, html in leaky_documents.items():
        assert leak not in html, f"{leak} leaked into {where}"


@pytest.mark.parametrize("attribute", ["contenteditable", "draggable"])
def test_editing_attributes_are_never_in_the_template(
    leaky_documents, direct_html, attribute
):
    # The dashed affordance and the editing attributes come from a class
    # and from JS at boot — never from the template — so Esikatsele and
    # the public page cannot show editing chrome. Asserted absent from
    # /muokkaa/sivu too: the template must not emit them there either.
    for where, html in leaky_documents.items():
        assert attribute not in html, f"{attribute} leaked into {where}"
    assert attribute not in direct_html


def test_the_contact_dialog_opener_coexists_with_direct_mode(
    leaky_documents, direct_html
):
    """LLM-COP-3 binds a click handler to .cta-contact, which is also the
    bound field hero.contact_label — so in direct edit mode one click
    used to both focus the field and open the contact dialog, whose
    backdrop then swallowed every further click and stopped editing.

    direct-edit.js answers that with a capture-phase click listener on
    the document, suppressing clicks on bound fields in edit mode only.
    What this test pins is the *precondition*: COP-3's opener really does
    ship into /muokkaa/sivu alongside direct-edit.js (so the suppression
    is load-bearing, not dead code), and it ships into the public page
    and the preview WITHOUT direct-edit.js (so the dialog still opens
    there — test_direct_mode_assets_do_not_leak is the other half).

    pytest executes no JavaScript, so it cannot prove the click
    behaviour itself. That is verified only in the live browser pass,
    where clicking the hero CTA in direct mode leaves the dialog hidden
    and focuses contact_label, while the same click on / opens it.
    """
    for where, html in leaky_documents.items():
        assert "contact-dialog" in html, f"COP-3's dialog is missing from {where}"
    assert "contact-dialog" in direct_html
    assert "direct-edit.js" in direct_html


def test_the_preview_still_renders_the_draft_page(direct_admin):
    # The leak test above would also pass against an empty document; this
    # pins that /muokkaa/esikatselu is the real page.
    preview = direct_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert element_text(preview, "h1") == SEED_BY_KIND["hero"]["title"]
    assert "preview.js" in preview


# --- the bootstrap: the only pytest purchase on the two browser-only strings


def test_bootstrap_carries_the_field_label_the_tag_is_built_from(direct_html):
    # cp-main-direct-edit.direct-canvas.direct-title.otsikko-tag asserts
    # "OTSIKKO" when the heading is being edited. The tag's text is
    # FIELD_LABELS[kind][field].uppercased, produced by JS on focus, so
    # pytest can only prove the input it is produced from.
    bootstrap = bootstrap_json(direct_html, "direct-bootstrap")
    assert bootstrap["field_labels"]["hero"]["title"] == "Pääotsikko"
    assert "OTSIKKO" in "Pääotsikko".upper()


def test_bootstrap_carries_the_cap_the_counter_is_built_from(direct_html):
    # cp-main-direct-edit.direct-canvas.direct-title.direct-counter asserts
    # "14 / 60 merkkiä" when the heading is being edited. " merkkiä" is
    # server-rendered (asserted above); the count itself is JS.
    #
    # The CAP is the product's promise and is asserted. The NUMERATOR is live
    # data — it counts whatever title happens to be stored — so nothing here
    # pins it. It used to read `len(seeded title) == 13`, a constant that was
    # only true of the mockup persona's name: exactly the "data value promoted
    # to a promise" defect this artifact removes, and the same one filed as
    # LLM-COP-8. The spec's "14 / 60" is spec-delta material, not a constant.
    bootstrap = bootstrap_json(direct_html, "direct-bootstrap")
    assert bootstrap["fields"]["hero"]["title"]["cap"] == 60
    assert FIELDS["hero"]["title"]["cap"] == 60
    assert 0 < len(SEED_BY_KIND["hero"]["title"]) <= 60
    assert '<span class="direct-counter-value"></span> merkkiä' in direct_html


def test_bootstrap_carries_the_draft_payloads_and_the_schema(direct_html):
    bootstrap = bootstrap_json(direct_html, "direct-bootstrap")
    # order, elements and default_order arrived with the drag on the page
    # (LLM-COP-127); test_direct_bootstrap_order_holds_hidden_sections
    # reads them.
    assert set(bootstrap) == {
        "sections", "fields", "field_labels", "section_names", "anchors",
        "order", "elements", "default_order",
    }
    hero = next(s for s in bootstrap["sections"] if s["kind"] == "hero")
    assert hero["payload"] == SEED_BY_KIND["hero"]
    assert bootstrap["section_names"]["tietoa"] == "Tietoa minusta"


# --- the artifact's own reviewer check, through the one write route ---------


HOSTILE_INGRESS = (
    'Palveluita <b>kaikille</b> — '
    '<a href="https://example.fi/" onclick="evil()">lisätietoa</a>'
    "<script>alert(1)</script>"
)
CLEAN_INGRESS = (
    "Palveluita <strong>kaikille</strong> — "
    '<a href="https://example.fi/">lisätietoa</a>'
)


def test_bold_and_link_edit_stores_clean_reads_back_and_publishes_sanitized(
    direct_admin, app
):
    """LLM-COP-6's reviewer check, minus the mouse: a bold+link edit made
    in direct mode reads back correctly in the side panel and renders
    sanitized publicly after publish. Direct mode has no write route of
    its own — it saves through PUT /api/sections/<id>/draft, which is the
    route driven here, so this exercises the seam direct mode uses."""
    hero = copy.deepcopy(SEED_BY_KIND["hero"])
    hero["ingress"] = HOSTILE_INGRESS
    hero_id = stored_row(app, "hero")["id"]

    response = direct_admin.put(
        f"/api/sections/{hero_id}/draft", json=hero, headers=JSON_ACCEPT
    )
    assert response.status_code == 200, response.get_data(as_text=True)

    # 1. What is stored is the sanitized string, exactly.
    stored = json.loads(stored_row(app, "hero")["draft"])
    assert stored["ingress"] == CLEAN_INGRESS

    # 2. It reads back into the side panel byte-identically. Parsed, not
    #    substring-matched: Jinja's tojson escapes '<' as \\u003c.
    shell = direct_admin.get("/muokkaa").get_data(as_text=True)
    panel = bootstrap_json(shell, "bootstrap")
    panel_hero = next(s for s in panel["sections"] if s["kind"] == "hero")
    assert panel_hero["payload"]["ingress"] == CLEAN_INGRESS

    # …and into direct mode's own bootstrap the same way.
    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    direct_hero = next(
        s
        for s in bootstrap_json(direct, "direct-bootstrap")["sections"]
        if s["kind"] == "hero"
    )
    assert direct_hero["payload"]["ingress"] == CLEAN_INGRESS

    # 3. After publish the public page renders it, sanitized.
    assert direct_admin.post("/api/publish").status_code == 200
    public = direct_admin.get("/").get_data(as_text=True)
    intro = element_text(public, "p", cls="intro")
    assert intro is not None
    assert "Palveluita kaikille — lisätietoa" in intro
    assert CLEAN_INGRESS in public
    assert "onclick" not in public
    assert "alert(1)" not in public
    assert "<script>alert" not in public
    assert "<b>" not in public


# --- LLM-COP-50: the contact-form switch in direct edit ----------------------


@pytest.mark.parametrize("style", ["v1", "v2"])
def test_draft_off_changes_direct_edit_not_public(direct_admin, app, style):
    """A draft form_off "off" takes all three openers and the dialog out of
    /muokkaa/sivu, in either skin (Perus and Kuvallinen), and leaves the
    public page as it is until Julkaise. hero-cta-contact.AC2 on
    v2-cp-main-direct-edit, and direct-cta-contact on cp-main-direct-edit.

    While the form is off, hero.contact_label and yhteydenotto.send_label
    lose their in-place binding here, because the buttons that carry them are
    not in the document. That is accepted (LLM-COP-50): both stay editable in
    the side panel at /muokkaa, and the binding returns with the form.

    Planted defect this catches: page_v2.html's hero CTA left unwrapped."""
    hero = copy.deepcopy(SEED_BY_KIND["hero"])
    hero["style"] = style
    contact = copy.deepcopy(SEED_BY_KIND["yhteydenotto"])
    contact["form_off"] = "off"
    for kind, payload in (("hero", hero), ("yhteydenotto", contact)):
        row_id = stored_row(app, kind)["id"]
        response = direct_admin.put(
            f"/api/sections/{row_id}/draft", json=payload, headers=JSON_ACCEPT
        )
        assert response.status_code == 200, kind

    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    assert "direct-edit.js" in direct  # the real direct-edit page
    assert ("v2-header" in direct) == (style == "v2")
    assert cta_contact_count(direct) == 0
    for trace in ("header-contact", "contact-dialog"):
        assert trace not in direct, trace
    assert 'data-field="contact_label"' not in direct
    assert 'data-field="send_label"' not in direct
    # The card's own fields stay bound.
    for field in ("phone", "email", "body", "caveat"):
        assert f'data-field="{field}"' in direct, field

    public = direct_admin.get("/").get_data(as_text=True)
    assert cta_contact_count(public) == 2
    assert "header-contact" in public
    assert "contact-dialog" in public


# --- LLM-COP-80: a switched-off element in direct edit -----------------------


@pytest.mark.parametrize("style", ["v1", "v2"])
def test_direct_edit_hidden_absent_and_kept(direct_admin, app, style):
    """LLM-COP-80 acceptance 7 (integration), both skins: a draft that
    switches the title off shows /muokkaa/sivu without the title's binding —
    absent, as visitors will see it (the owner's answer 1); the side panel is
    its editor. Every other bound element stays. And a save of another field
    made the way direct-edit.js makes one — the whole payload it was handed,
    one field changed — keeps the `hidden` list and the title's text.

    The JS half of that save (direct-edit.js deep-copying the bootstrapped
    payload) is read off the served bootstrap: the payload it starts from
    carries `hidden`."""
    hero = copy.deepcopy(SEED_BY_KIND["hero"])
    hero["style"] = style
    row_id = stored_row(app, "hero")["id"]
    before = direct_admin.get(DIRECT_URL).get_data(as_text=True)

    hero["hidden"] = ["title"]
    response = direct_admin.put(
        f"/api/sections/{row_id}/draft", json=hero, headers=JSON_ACCEPT
    )
    assert response.status_code == 200

    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    assert ("v2-header" in direct) == (style == "v2")
    title = f'data-section="{row_id}" data-field="title"'
    assert title not in direct
    bound = set(re.findall(r'data-section="\d+" data-field="[^"]+"', direct))
    was = set(re.findall(r'data-section="\d+" data-field="[^"]+"', before))
    assert bound == was - {title}

    handed = next(
        section["payload"]
        for section in bootstrap_json(direct, "direct-bootstrap")["sections"]
        if section["id"] == row_id
    )
    assert handed["hidden"] == ["title"]
    handed["kicker"] = "Muokattu yläotsikko"
    response = direct_admin.put(
        f"/api/sections/{row_id}/draft", json=handed, headers=JSON_ACCEPT
    )
    assert response.status_code == 200
    stored = json.loads(stored_row(app, "hero")["draft"])
    assert stored["hidden"] == ["title"]
    assert stored["title"] == SEED_BY_KIND["hero"]["title"]
    assert stored["kicker"] == "Muokattu yläotsikko"


# --- LLM-COP-127: the drag hooks, only in direct mode ------------------------

# Every section as a block list holding its built-in elements and two added
# blocks, so each kind draws through flow() in both looks.
ADDED_BLOCKS = [
    {"type": "phone", "text": "040 123 4567"},
    {"type": "button", "text": "Ajat", "target": "url", "href": "https://example.fi/"},
]

_DATA_BLOCK = re.compile(r' data-block="\d+"')
_DATA_ELEMENT = re.compile(r' data-element="[a-z]+"')


def _main(html):
    return html[html.index("<main") : html.index("</main>")]


def _write_block_lists(admin, app, style):
    from app.blocks import DEFAULT_ORDER

    for kind in DEFAULT_ORDER:
        row = stored_row(app, kind)
        payload = json.loads(row["draft"])
        payload["blocks"] = [
            {"type": "field", "name": name} for name in DEFAULT_ORDER[kind]
        ] + copy.deepcopy(ADDED_BLOCKS)
        if kind == "hero":
            payload["style"] = style
        response = admin.put(
            f"/api/sections/{row['id']}/draft", json=payload, headers=JSON_ACCEPT
        )
        assert response.status_code == 200, (kind, response.get_json())


def _set_style(admin, app, style):
    row = stored_row(app, "hero")
    payload = json.loads(row["draft"])
    payload["style"] = style
    response = admin.put(
        f"/api/sections/{row['id']}/draft", json=payload, headers=JSON_ACCEPT
    )
    assert response.status_code == 200


@pytest.mark.parametrize("rows", ["seeded", "blocks"])
@pytest.mark.parametrize("style", ["v1", "v2"])
def test_public_page_bytes_unchanged_by_drag_hooks(direct_admin, client, app, style, rows):
    """LLM-COP-127 acceptance 1 (integration), both looks, seeded rows and
    block-list rows: the hooks (data-block on each drawn block,
    data-element on an untouched section's built-in lists, the section
    handle) are on /muokkaa/sivu only. The direct page's <main>
    with its data-block attributes taken out is byte for byte the draft
    preview's, so a hook adds nothing but itself; the preview, and the
    public page signed in and anonymous, carry neither hook. Byte identity
    with the base commit's pages is a cmp in the run's report.

    Plants: _blocks.html emitting data-block whatever `direct` says;
    page_v2.html passing True instead of direct_edit; a built-in list's
    data-element drawn whatever direct_edit says."""
    if rows == "blocks":
        _write_block_lists(direct_admin, app, style)
    else:
        _set_style(direct_admin, app, style)
    assert direct_admin.post("/api/publish", headers=JSON_ACCEPT).status_code == 200

    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    preview = direct_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert ("v2-header" in direct) == (style == "v2")
    assert ("v2-header" in preview) == (style == "v2")

    hooks = _DATA_BLOCK.findall(_main(direct))
    lists = _DATA_ELEMENT.findall(_main(direct))
    if rows == "blocks":
        # Two added blocks per section, six sections: at least twelve hooks.
        assert len(hooks) >= 12, hooks
        assert lists == []
    else:
        # An untouched section draws its built-in body, which flow() never
        # reaches: no index to carry. Its lists carry their name instead.
        assert hooks == []
        assert sorted(lists) == sorted(
            f' data-element="{name}"' for name in ("facts", "facts", "services", "days")
        ), lists
    assert _DATA_ELEMENT.sub("", _DATA_BLOCK.sub("", _main(direct))) == _main(preview)
    assert 'class="direct-section-handle"' in chrome_markup(direct)

    for where, html in (
        ("the preview", preview),
        ("/ signed in", direct_admin.get("/").get_data(as_text=True)),
        ("/ anonymous", client.get("/").get_data(as_text=True)),
    ):
        assert ("v2-header" in html) == (style == "v2"), where
        assert "data-block" not in html, where
        assert "data-element" not in html, where
        assert "direct-section-handle" not in html, where
        assert "blocks-panel.js" not in html, where
        if rows == "blocks":
            assert "block-phone" in html, f"{where} draws no added block"


def test_each_drawn_block_carries_its_own_index(direct_admin, app):
    """A data-block is the index of the block in the stored list, so a
    block that draws nothing (here a heading with no text, index 1) leaves
    a gap in the numbers rather than shifting the next one onto it."""
    row = stored_row(app, "tietoa")
    payload = json.loads(row["draft"])
    payload["blocks"] = [
        {"type": "field", "name": "section_label"},
        {"type": "heading", "text": ""},
        {"type": "field", "name": "nostolause"},
        {"type": "phone", "text": "040 123 4567"},
    ]
    response = direct_admin.put(
        f"/api/sections/{row['id']}/draft", json=payload, headers=JSON_ACCEPT
    )
    assert response.status_code == 200
    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    start = direct.index('data-kind="tietoa"')
    band = direct[start : direct.index("</section>", start)]
    assert re.findall(r'<(\w+) data-block="(\d+)"', band) == [("p", "2"), ("p", "3")]
    assert 'data-block="2" class="about-lead" data-section=' in band


def test_direct_bootstrap_order_holds_hidden_sections(direct_admin, app):
    """LLM-COP-127 acceptance 2: PUT /api/sections/order takes every id or
    none, and direct mode draws only the shown sections, so the bootstrap
    carries the whole order: a hidden section's id is in `order` at its
    position. The vocabulary the drag moves with is app/blocks.py's.
    Plant: draft_sections(conn) without include_hidden for the order."""
    from app.blocks import DEFAULT_ORDER, ELEMENTS

    set_section_state(app, "palvelut", "hidden")
    direct = direct_admin.get(DIRECT_URL).get_data(as_text=True)
    bootstrap = bootstrap_json(direct, "direct-bootstrap")

    conn = database.connect(app.config["DATABASE"])
    try:
        everything = [
            row["id"]
            for row in conn.execute("SELECT id FROM sections ORDER BY position")
        ]
        hidden = conn.execute(
            "SELECT id FROM sections WHERE kind = 'palvelut'"
        ).fetchone()["id"]
    finally:
        conn.close()
    assert bootstrap["order"] == everything
    assert hidden in bootstrap["order"]
    assert hidden not in [section["id"] for section in bootstrap["sections"]]
    assert bootstrap["default_order"] == {k: list(v) for k, v in DEFAULT_ORDER.items()}
    assert bootstrap["elements"] == {k: list(v) for k, v in ELEMENTS.items()}
