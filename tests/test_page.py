"""Plan step 6 — GET / rendered from the store, against the governing specs.

One test (or one parametrized case) per addressed contains-text criterion;
each case id cites its spec address (spec.region.child, with an index when a
criterion region asserts several strings). The specs state no testids, so
nothing here invents data-testid selectors — assertions are byte-exact
substrings of the one served document, scoped to the implementation's own
header/nav/section/footer elements where a bare substring would be
ambiguous (nav labels that recur in the copy, or a stored value short enough
to appear elsewhere by accident).

Trap characters are built from the constants in test_seed (the escaped-
verified en dash U+2013 copied from the spec JSON).
"""

import re
from pathlib import Path

import pytest

from app.sections import initials
from app.seed import SEED_SECTIONS
from tests.conftest import (
    PERSONA_PATTERN,
    assert_absent_from_app,
    edit_published_payload,
    element_text,
    set_section_state,
)
from tests.test_direct_edit_css import _declarations, _rules
from tests.test_page_v2 import (
    ALIGN_VALUES,
    BLOCK_KINDS,
    HEADER_MATRIX,
    HIDEABLE_CASES,
    V1_TEMPLATE,
    V2_TEMPLATE,
    assert_alignment_reaches_section_tag,
    assert_blocks_render_in_stored_order,
    assert_button_block_href_per_target,
    assert_card_inks,
    assert_contact_button_block_absent_when_form_off,
    assert_deleted_element_absent_but_kept,
    assert_each_look_its_own_pictures,
    assert_empty_block_draws_nothing,
    assert_header_matrix,
    assert_hero_button_alone,
    assert_hidden_element_absent_rest_stays,
    assert_hidden_switch_hides_field_blocks,
    assert_new_blocks_unbound,
    assert_no_empty_wrapper,
    assert_null_blocks_render_byte_identical,
    assert_picture_switch_in_both_modes,
    assert_section_label_keeps_its_place,
    assert_unset_address_block_draws_nothing,
    assert_untouched_page_bytes_unchanged_by_alignment,
    assert_untouched_pages_byte_identical,
    band_markup,
    field,
    render_public,
    set_blocks,
)
from tests.test_seed import DURATION

SEED_BY_KIND = dict(SEED_SECTIONS)

# --- whole-document byte-exact contains-text criteria -----------------------
#
# LLM-COP-10 split the old 54-row DOCUMENT_CRITERIA table in two, LLM-COP-26
# took two more rows out of what was left, and LLM-COP-25 took three: the
# section kickers became sijainti/tietoa/palvelut/vastaanottoajat/yhteydenotto
# .section_label, a field the panel offers as "Osion otsikko", so the words are
# the owner's. 4 rows stay below; of the rest, 15 became SEEDED_RENDERS, 32 are
# covered by the three list-driven tests (fact cards, about facts, services),
# which assert every stored item rather than a hand-picked few, and 3 became
# CTA_RENDERS further down.
#
# The fourth criterion LLM-COP-25 demoted on the server,
# cp-main-edit.preview-pane.preview-card.preview-palvelut-label, has no row
# anywhere in this suite: the section-list preview card renders the public
# macro (app/templates/_section_row.html), so it follows the stored label with
# no test of its own. That demotion is spec-only.
#
# test_nav_links below is deliberately NOT touched. Its four addresses pin
# NAV_LABELS' words (app/fields.py), which stay hardcoded product chrome after
# LLM-COP-25 — so an owner who renames a kicker still sees the old word in the
# nav link pointing at it. Making nav labels editable is a later unit, and it
# inherits four more demotions on cp-main.header.nav-links.
#
# Byte-exact below: strings the TEMPLATE owns, which no admin can edit.
# "Ota yhteyttä" used to be the one exception, on the ground that the brief
# named it as the product's promise rather than the persona. It is
# hero.contact_label — a stored field the panel offers as "Painike 1"
# (app/fields.py) — so LLM-COP-26 demoted the seven criteria that pinned it
# and hero.services_label, and its rows left this table.
#
# The two labels are deliberately NOT in SEEDED_RENDERS either, for two
# different reasons. A whole-document substring for "Ota yhteyttä" cannot fail
# while the header's button at app/templates/page.html:159 carries those same
# words as a template literal: delete the hero's binding entirely and such a
# row still passes. USR-COP-4 made that argument stronger, not weaker — the
# contact card's send_label now defaults to the same two words, so a seeded
# page carries them on THREE elements, only one of which is the hero's
# binding. "Lue palveluista" has no such literal, so a whole-document
# row does catch a deleted binding — but it cannot say which element rendered
# the value: swap the hero's two bindings and both whole-document rows still
# pass while every element-scoped case goes red.
# They live in CTA_RENDERS below, scoped to the hero's own element, plus
# test_cta_labels_are_data_the_owner_can_change, which stores strings that
# appear nowhere in app/. test_header_contact_button is the criterion that
# legitimately owns that header literal.
#
# Everything that moved pinned a value the owner can change from the admin
# panel. Pinning those is the defect this artifact was filed against: a data
# value promoted to a promise. They now assert that the STORED value reaches
# the page, never what it says.

DOCUMENT_CRITERIA = [
    ("cp-main.hero.portrait-placeholder-0", "Muotokuva"),
    ("cp-main.hero.portrait-placeholder-1", "browse files"),
    ("cp-main-phone.phone-hero.phone-portrait-0", "Kuva"),
    ("cp-main-phone.phone-hero.phone-portrait-1", "browse files"),
]

# (address, kind, field) — the served page must carry the stored string.
SEEDED_RENDERS = [
    ("cp-main.hero.kicker", "hero", "kicker"),
    ("cp-main.hero.main-heading", "hero", "title"),
    ("cp-main.hero.subtitle", "hero", "subtitle"),
    ("cp-main.hero.intro", "hero", "ingress"),
    ("cp-main-phone.phone-hero.phone-intro", "hero", "ingress_mobile"),
    ("cp-main.hero.credentials-row", "hero", "credentials"),
    ("cp-main.about-section.about-lead", "tietoa", "nostolause"),
    ("cp-main.about-section.about-body", "tietoa", "leipäteksti"),
    ("cp-main-phone.phone-palvelut.phone-all-services", "palvelut", "more_label"),
    (
        "cp-main-phone.phone-vastaanotto.phone-booking-note",
        "vastaanottoajat",
        "booking_note",
    ),
    ("cp-main.header.brand", "hero", "brand"),
    ("cp-main-phone.phone-footer.phone-copyright", "hero", "footer"),
    # The three demoted kickers (LLM-COP-25). They now assert that the STORED
    # label reaches the page, never what it says.
    ("cp-main.about-section.about-kicker", "tietoa", "section_label"),
    (
        "cp-main-phone.phone-palvelut.phone-palvelut-label",
        "palvelut",
        "section_label",
    ),
    (
        "cp-main-phone.phone-vastaanotto.phone-vastaanotto-label",
        "vastaanottoajat",
        "section_label",
    ),
]


def test_response_is_200_html_utf8(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.content_type == "text/html; charset=utf-8"


@pytest.mark.parametrize(
    "address,expected",
    [pytest.param(a, e, id=a) for a, e in DOCUMENT_CRITERIA],
)
def test_document_contains_text(page_html, address, expected):
    assert expected in page_html, f"{address}: {expected!r} not in document"


@pytest.mark.parametrize(
    "address,kind,field",
    [pytest.param(a, k, f, id=a) for a, k, f in SEEDED_RENDERS],
)
def test_seeded_value_reaches_the_page(page_html, address, kind, field):
    """The criterion is that the element renders the STORED value — not that
    the value is any particular words. This still exercises seed -> database ->
    visible_sections -> template; it fails whenever that pipeline drops a
    field, and it keeps passing when the owner rewrites their copy."""
    value = SEED_BY_KIND[kind][field]
    assert value.strip(), f"{address}: seeded {kind}.{field} is empty"
    assert value in page_html, f"{address}: stored {kind}.{field} not rendered"


def test_hero_fact_cards_render_their_stored_labels_and_values(page_html):
    # cp-main.hero.fact-cards — four cards, each label and value from the
    # store. The labels were byte-exact criteria until LLM-COP-10; they are
    # payload data the owner can rename, so they are read from the seed.
    for fact in SEED_BY_KIND["hero"]["facts"]:
        assert fact["label"] in page_html
        for line in fact["value"].split("\n"):
            assert line in page_html


def test_about_facts_render_their_stored_strings(page_html):
    # cp-main.about-section.about-facts. Since LLM-COP-20 a tietoa fact is a
    # {label, value} pair, so this reads one level deeper — it still asserts
    # that every stored item reaches the page, now both halves of it.
    for fact in SEED_BY_KIND["tietoa"]["facts"]:
        assert fact["label"] in page_html
        assert fact["value"] in page_html
    assert DURATION in page_html  # the en-dash guarantee, on the served page


def test_services_render_their_stored_strings(page_html):
    # cp-main-phone.phone-palvelut.phone-services.*
    for service in SEED_BY_KIND["palvelut"]["services"]:
        assert service in page_html


# --- criteria scoped to the implementation's own elements -------------------


def test_header_brand(page_html):
    # cp-main.header.brand / cp-main-phone.phone-header.phone-brand — the
    # brand element carries the STORED site name, not a template literal, and
    # the phone avatar carries initials derived from it. Before LLM-COP-10
    # both were hard-coded in page.html and no admin could change them.
    seeded = SEED_BY_KIND["hero"]["brand"]
    brand = element_text(page_html, "span", cls="brand")
    assert brand is not None
    assert seeded in brand
    assert initials(seeded) in brand


@pytest.mark.parametrize(
    "address,label",
    [
        pytest.param("cp-main.header.nav-links-0", "Tietoa", id="cp-main.header.nav-links-0"),
        pytest.param("cp-main.header.nav-links-1", "Palvelut", id="cp-main.header.nav-links-1"),
        pytest.param("cp-main.header.nav-links-2", "Vastaanotto", id="cp-main.header.nav-links-2"),
        pytest.param("cp-main.header.nav-links-3", "Sijainti", id="cp-main.header.nav-links-3"),
    ],
)
def test_nav_links(page_html, address, label):
    nav = element_text(page_html, "nav")
    assert nav is not None
    assert label in nav, f"{address}: {label!r} not in the nav element"


def test_header_contact_button(page_html):
    # cp-main.header.header-contact-button
    header = element_text(page_html, "header")
    assert header is not None
    assert "Ota yhteyttä" in header


# (address, tag, class token, hero field) — the CTA labels are stored fields
# (app/fields.py; the panel offers them as "Painike 1"/"Painike 2"), so the
# criterion is that the element renders the STORED value. Scoped to the
# element, never the document — see the comment above DOCUMENT_CRITERIA.
#
# The first two rows resolve to THE SAME ELEMENT and are not independent phone
# coverage: the hero's contact button carries no phone-only/desktop-only class,
# so it is the contact button in both views, while the header's copy at
# app/templates/page.html:128 is desktop-only and is not the phone view's
# contact button at all. Two rows because two spec addresses land on it, per
# this file's case-id-cites-its-address convention; the assertion is one and
# the same.
CTA_RENDERS = [
    ("cp-main.hero.cta-row.cta-contact", "button", "cta-contact", "contact_label"),
    ("cp-main-phone.phone-hero.phone-contact-button", "button", "cta-contact", "contact_label"),
    ("cp-main.hero.cta-row.cta-services", "a", "cta-services", "services_label"),
]


@pytest.mark.parametrize(
    "address,tag,cls,field",
    [pytest.param(a, t, c, f, id=a) for a, t, c, f in CTA_RENDERS],
)
def test_hero_cta_carries_the_stored_label(page_html, address, tag, cls, field):
    """The hero's own element renders the stored label.

    Element-scoped on purpose, for two different reasons. For "Ota yhteyttä"
    a whole-document check cannot fail at all: the header's template literal
    at app/templates/page.html:128 satisfies it even with the hero binding
    deleted. "Lue palveluista" has no such literal, so a whole-document check
    does catch a deleted binding — but it cannot say which element rendered
    the value: swap the two bindings and both whole-document rows still pass
    while all three of these go red.
    """
    value = SEED_BY_KIND["hero"][field]
    assert value.strip(), f"{address}: seeded hero.{field} is empty"
    text = element_text(page_html, tag, cls=cls)
    assert text is not None, f"{address}: no {tag}.{cls} in the served page"
    assert value in text, f"{address}: stored hero.{field} not in {tag}.{cls}"


def test_phone_menu_glyph_present(page_html):
    # cp-main-phone.phone-header.phone-menu asserts only is-visible; a test
    # client cannot prove CSS visibility, so this proves the element exists
    # in the served document (true visibility needs a browser check).
    assert element_text(page_html, "button", cls="menu-toggle") is not None


def test_phone_hours(page_html):
    """cp-main-phone.phone-vastaanotto.phone-hours — the region now asserts
    only is-visible, so both halves are here: the hours section exists, and
    every stored day row reaches it.

    Four byte-exact cases used to pin DAYS, HOURS, "Pe" and "Etävastaanotto".
    Those are the seeded vastaanottoajat.days rows, which the owner edits
    from the section form's "Päivät" (days.label) and "Ajat" (days.hours) —
    owner data, not a product promise, so LLM-COP-36 demoted them. This reads
    the rows out of the seed instead, which covers EVERY row rather than the
    four strings someone happened to write down, and keeps passing when the
    owner rewrites their opening times.
    """
    hours = element_text(page_html, "section", cls="hours-section")
    assert hours is not None, "no section.hours-section in the served page"
    days = SEED_BY_KIND["vastaanottoajat"]["days"]
    assert days, "the seed has no vastaanottoajat.days rows to serve"
    for index, day in enumerate(days):
        for field in ("label", "hours"):
            value = day[field]
            assert value.strip(), f"seeded days[{index}].{field} is empty"
            assert value in hours, (
                f"stored days[{index}].{field} not in the hours section"
            )


@pytest.mark.parametrize(
    "address,expected",
    [
        pytest.param(
            "cp-main-phone.phone-footer.phone-copyright",
            SEED_BY_KIND["hero"]["footer"],
            id="cp-main-phone.phone-footer.phone-copyright",
        ),
        pytest.param(
            "cp-main-phone.phone-footer.phone-yllapito",
            "Ylläpito",
            id="cp-main-phone.phone-footer.phone-yllapito",
        ),
    ],
)
def test_footer(page_html, address, expected):
    # The copyright line was two byte-exact criteria ("© 2026", "toiminimi")
    # against a template literal. It is now one stored field, so the case
    # asserts the WHOLE seeded footer reaches the page — strictly stronger
    # than the 6-character substring it replaces. "Ylläpito" is the admin link
    # the template owns and stays byte-exact.
    footer = element_text(page_html, "footer")
    assert footer is not None
    assert expected in footer, f"{address}: {expected!r} not in the footer"


# --- data-driven behaviour: nav and card counts follow the store ------------


def test_hiding_sijainti_removes_it_from_nav_and_body(app, client):
    before = client.get("/").get_data(as_text=True)
    assert "Sijainti" in element_text(before, "nav")
    assert 'id="sijainti"' in before

    set_section_state(app, "sijainti", "hidden")

    after = client.get("/").get_data(as_text=True)
    nav = element_text(after, "nav")
    assert "Sijainti" not in nav
    assert "Tietoa" in nav
    assert "Palvelut" in nav
    assert "Vastaanotto" in nav
    assert 'id="sijainti"' not in after


def test_service_card_count_follows_the_data(app, client):
    seeded = SEED_BY_KIND["palvelut"]["services"]
    removed, kept = seeded[1], [seeded[0], seeded[2]]
    before = client.get("/").get_data(as_text=True)
    assert removed in before

    edit_published_payload(
        app, "palvelut", lambda p: p["services"].remove(removed)
    )

    after = client.get("/").get_data(as_text=True)
    assert removed not in after
    for service in kept:
        assert service in after


@pytest.mark.parametrize(
    "url",
    [
        "/",
        "/muokkaa",
        "/muokkaa/esikatselu",
        "/muokkaa/sivu",
        "/muokkaa/osiot",
        "/yllapito/viestit",
        "/yllapito/alustus",
    ],
)
def test_no_identity_string_reaches_any_served_document(logged_in_admin, url):
    """The real standing guard for LLM-COP-10.

    The artifact's first layer is identity HARD-CODED IN TEMPLATES, unreachable
    by the admin. A guard that reads only the stored payloads cannot see that
    layer at all: put the persona back into page.html's footer and a
    seed-only check stays green. This one reads the SERVED DOCUMENT, so it
    fails on a template literal, and it covers the four admin <title>s as well
    — nothing else in the suite asserts those.
    """
    response = logged_in_admin.get(url)
    assert response.status_code == 200, f"{url} answered {response.status}"
    html = response.get_data(as_text=True)
    found = re.findall(PERSONA_PATTERN, html, re.IGNORECASE)
    assert found == [], f"{url} serves identity string(s): {sorted(set(found))}"


def test_site_chrome_is_data_the_owner_can_change(app, client):
    """LLM-COP-10's central claim, asserted without reference to the seed.

    The site name, the browser title and the footer are stored fields, so
    changing them changes the served page. This is the one case the seed
    cannot satisfy by equalling itself: the expected strings appear nowhere
    in app/, so it fails against any implementation that keeps a template
    literal. It also closes LLM-COP-7's deferral, which reported that its
    wizard could not offer these three.
    """
    def rewrite(payload):
        payload["brand"] = "Testi Yritys"
        payload["page_title"] = "Testiselaimen otsikko"
        payload["footer"] = "© 2030 Testi Yritys ja kumppanit"

    edit_published_payload(app, "hero", rewrite)

    after = client.get("/").get_data(as_text=True)
    assert "<title>Testiselaimen otsikko</title>" in after
    brand = element_text(after, "span", cls="brand")
    assert "Testi Yritys" in brand
    assert "TY" in brand  # initials recomputed from the new brand
    assert "© 2030 Testi Yritys ja kumppanit" in element_text(after, "footer")


def test_cta_labels_are_data_the_owner_can_change(app, client):
    """LLM-COP-26's central claim, asserted without reference to the seed.

    Both hero call-to-action labels are stored fields, so changing them
    changes the served page. As in the site-chrome case above, the expected
    strings appear nowhere in app/, so this fails against any implementation
    that keeps a template literal in the hero.

    The third assertion is the header's own Ota yhteyttä (page.html:159,
    criterion cp-main.header.header-contact-button), which is a TEMPLATE
    literal and must not follow the field. It is not decoration: bind that
    button to hero.contact_label and the header silently starts tracking a
    field the spec says it does not, while test_header_contact_button stays
    green because it runs on the seeded page where the field still holds the
    same words. This assertion is the only one that catches that ALONE.

    A premise that has to be stated since USR-COP-1: there are now TWO
    buttons carrying .cta-contact — the hero's and the contact card's — and
    element_text returns the FIRST, which is the hero's by document order
    alone. So the count is asserted here and the hero's stored string is what
    the matched element must carry. Flip the two sections and this goes red
    instead of quietly measuring the card's button. (It would have gone red
    anyway, the card's button saying "Ota yhteyttä" — but accidental safety
    is not safety.)
    """
    def rewrite(payload):
        payload["contact_label"] = "Soita minulle heti"
        payload["services_label"] = "Katso mitä teen"

    edit_published_payload(app, "hero", rewrite)
    after = client.get("/").get_data(as_text=True)

    assert len(re.findall(r'class="[^"]*\bcta-contact\b[^"]*"', after)) == 2

    contact = element_text(after, "button", cls="cta-contact")
    assert contact is not None, "no button.cta-contact in the served page"
    assert "Soita minulle heti" in contact

    services = element_text(after, "a", cls="cta-services")
    assert services is not None, "no a.cta-services in the served page"
    assert "Katso mitä teen" in services

    header_cta = element_text(after, "button", cls="header-contact")
    assert header_cta is not None, "no button.header-contact in the served page"
    assert "Ota yhteyttä" in header_cta


# The five renamed kickers and the four contact values, as strings that
# appear NOWHERE in app/ — asserted, not assumed, by assert_absent_from_app.
# That is what makes the two tests below fail against an implementation that
# kept its template literal: a rename to words the template could itself have
# produced proves nothing at all.
RENAMED_LABELS = {
    "tietoa": "TYÖTAPANI PÄHKINÄNKUORESSA",
    "palvelut": "MITÄ TARJOAN ASIAKKAILLE",
    "vastaanottoajat": "MILLOIN OLEN TAVATTAVISSA",
    "yhteydenotto": "OTA ROHKEASTI YHTEYTTÄ",
    "sijainti": "MISTÄ MINUT LÖYTÄÄ",
}

CONTACT_VALUES = {
    "phone": "040 000 0000 arkisin",
    "email": "yhteys@esimerkkidomain.invalid",
    "body": "Vastaan viesteihin yleensä kahden arkipäivän kuluessa.",
    "caveat": "Kiireellisissä asioissa soita, älä kirjoita.",
}


def test_section_labels_are_data_the_owner_can_change(app, client):
    """LLM-COP-25's central claim for group 3, asserted without reference to
    the seed: all five section kickers are stored fields.

    Until this change they were template literals at page.html:61, 77, 87,
    102 and 114 with no data-field, and LLM-COP-19 proved no owner could
    rename them. So the test rewrites all five published labels to strings
    that exist nowhere in app/ and looks for them on the served page. It
    fails against any implementation that still renders a literal — including
    one that binds four of the five, which is the likelier mistake.

    ALL FIVE, not the three that had spec criteria. Nothing in the suite
    covered the yhteydenotto or sijainti kickers before, so trimming this to
    the demoted three would leave the two nobody was watching still unwatched.

    The last block is the one that must NOT follow the field, and it is not
    decoration. NAV_LABELS (app/fields.py) stays hardcoded product chrome
    after this change: an owner who renames the sijainti kicker still sees
    "Sijainti" in the nav link pointing at it. That divergence is a known,
    named consequence — and if a later unit wires the nav to section_label,
    this assertion is what says so out loud instead of letting four spec
    criteria on cp-main.header.nav-links quietly become false.
    """
    assert_absent_from_app(*RENAMED_LABELS.values())

    for kind, label in RENAMED_LABELS.items():
        edit_published_payload(
            app, kind, lambda payload, label=label: payload.update(
                section_label=label
            )
        )

    after = client.get("/").get_data(as_text=True)
    for kind, label in RENAMED_LABELS.items():
        assert label in after, kind
    # ...and every word the template used to own is gone with them. Both
    # halves are needed: without this one a build that rendered the literal
    # AND the stored value — a half-done binding that appended rather than
    # replaced — would pass on the first loop alone.
    for old in (
        "NÄIN TYÖSKENTELEN",
        "PALVELUT",
        "VASTAANOTTOAJAT",
        "YHTEYDENOTTO",
        "SIJAINTI",
    ):
        assert old not in after, old

    nav = element_text(after, "nav")
    assert nav is not None, "no <nav> in the served page"
    assert "Sijainti" in nav
    assert RENAMED_LABELS["sijainti"] not in nav


def test_the_contact_cards_four_fields_are_data_the_owner_can_change(
    app, client
):
    """LLM-COP-25's central claim for group 2: the contact card's phone,
    email, body and caveat are stored fields on yhteydenotto.

    Before this change the kind stored none of them — LLM-COP-23 reported the
    V2 addresses unsatisfied rather than faking them — so there was no way to
    publish a phone number at all. Each value is a string absent from app/,
    so a hardcoded element would fail here rather than pass by looking right.

    Each is read out of its OWN element rather than as a bare substring of
    the document, because the claim is that four separate bindings exist: a
    single element carrying all four values concatenated would satisfy a
    substring check and leave three fields uneditable in place.
    """
    assert_absent_from_app(*CONTACT_VALUES.values())

    edit_published_payload(
        app, "yhteydenotto", lambda payload: payload.update(**CONTACT_VALUES)
    )

    after = client.get("/").get_data(as_text=True)
    for field, cls in (
        ("body", "contact-body"),
        ("phone", "contact-phone"),
        ("email", "contact-email"),
        ("caveat", "contact-caveat"),
    ):
        text = element_text(after, "p", cls=cls)
        assert text is not None, f"no p.{cls} in the served page"
        assert text.strip() == CONTACT_VALUES[field], cls


# --- USR-COP-4: the availability notice, on V1 ------------------------------
#
# The notice is the one element in this band that is NOT emitted
# unconditionally, and every test below is about that decision rather than
# about the words. Its sibling set on V2 lives in tests/test_page_v2.py; both
# are needed, because the whole claim is that the resolver decides once and
# both skins obey it.

NOTICE_TEXT = "Ajanvaraus on tauolla marraskuun loppuun asti"
# The author's other example, and it is a PROMISE. Asserted alongside the
# first so nothing here can quietly become "warnings only".
NOTICE_PROMISE = "Uusia aikoja avautuu heti alkuvuodesta"


def test_the_availability_notice_shows_the_owners_text_when_it_is_switched_on(
    app, client
):
    """The stored sentence reaches the page, inside its own element.

    Read out of p.contact-notice rather than as a bare substring of the
    document: a document-wide check would pass with the text rendered into
    the body paragraph, which is the arrangement this feature exists not to
    be.
    """
    assert_absent_from_app(NOTICE_TEXT, NOTICE_PROMISE)

    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=NOTICE_TEXT, notice_on="on"),
    )

    after = client.get("/").get_data(as_text=True)
    text = element_text(after, "p", cls="contact-notice")
    assert text is not None, "no p.contact-notice in the served page"
    assert text.strip() == NOTICE_TEXT

    # And it carries NEITHER binding. Both fields are excluded from direct
    # edit on purpose (app/templates/page.html, and the two reasons in
    # tests/test_direct_edit.py's EXCLUDED_SCALARS), and this is the only
    # place that can hold it: direct edit's bound-attribute count renders
    # the seeded store, where notice_on is "", so the element is not in the
    # document at all and no count there can ever see its binding.
    assert 'data-field="notice_text"' not in after
    assert 'data-field="notice_on"' not in after

    edit_published_payload(
        app, "yhteydenotto", lambda p: p.update(notice_text=NOTICE_PROMISE)
    )
    promise = element_text(
        client.get("/").get_data(as_text=True), "p", cls="contact-notice"
    )
    assert promise is not None
    assert promise.strip() == NOTICE_PROMISE


def test_switching_the_notice_off_removes_it_from_the_served_bytes(app, client):
    """THE ASSERTION THIS WHOLE DESIGN TURNS ON, and the one a `hidden`
    element would fail.

    "Switched off" has to mean ABSENT FROM THE DOCUMENT, not invisible in it.
    An always-emitted paragraph carrying `hidden` would keep the withdrawn
    sentence in the served HTML, where view-source shows it and a search
    engine indexes it — a stale "no appointments" outliving the owner's
    decision is precisely the defect the toggle exists to prevent. So the
    text is asserted absent from the raw response bytes, not merely absent
    from a rendered element.

    And the second half is the other half of the feature: the store still
    holds the sentence. Two fields rather than one is exactly what buys
    that, and this is where it is proved rather than promised.
    """
    assert_absent_from_app(NOTICE_TEXT)

    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=NOTICE_TEXT, notice_on="on"),
    )
    assert NOTICE_TEXT in client.get("/").get_data(as_text=True)

    # The TEXT is left exactly where it is; only the flag moves.
    edit_published_payload(app, "yhteydenotto", lambda p: p.update(notice_on=""))

    after = client.get("/").get_data(as_text=True)
    assert NOTICE_TEXT not in after
    assert "contact-notice" not in after

    # And the sentence survived. Proved by switching the flag back on and
    # nothing else — no second write of notice_text anywhere in this test —
    # so the text reappearing can only mean the store kept it through the
    # off state. Reading the column directly would prove the same thing more
    # weakly: this way the round trip through the real route is what answers.
    edit_published_payload(
        app, "yhteydenotto", lambda p: p.update(notice_on="on")
    )
    back = element_text(
        client.get("/").get_data(as_text=True), "p", cls="contact-notice"
    )
    assert back is not None, "the notice did not come back when re-enabled"
    assert back.strip() == NOTICE_TEXT


@pytest.mark.parametrize(
    "notice_on,notice_text",
    [
        # The flag on, with nothing to say.
        ("on", ""),
        ("on", "   "),
        # The spellings an owner would type if the flag were ever a text box,
        # which is why it is not one (tests/test_fields.py).
        ("KYLLÄ", NOTICE_TEXT),
        ("ON", NOTICE_TEXT),
        ("1", NOTICE_TEXT),
        ("on ", NOTICE_TEXT),
        ("", NOTICE_TEXT),
    ],
)
def test_an_empty_or_unrecognised_notice_renders_nothing_and_still_200s(
    app, client, notice_on, notice_text
):
    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=notice_text, notice_on=notice_on),
    )

    response = client.get("/")
    assert response.status_code == 200
    assert "contact-notice" not in response.get_data(as_text=True)


@pytest.mark.parametrize(
    "key,value",
    [
        ("notice_on", {}),
        ("notice_on", []),
        ("notice_on", {"on": True}),
        ("notice_text", {}),
        ("notice_text", []),
        ("notice_text", 7),
    ],
)
def test_a_wrongly_typed_notice_value_serves_200_rather_than_500(
    app, client, key, value
):
    """app/styles.py records a REAL 500 caused by ignoring exactly this, and
    this is that failure made executable for the new pair.

    The values are written straight into the store, past validate_payload —
    which is honest, because that is the only way they can get there. Nothing
    in the app writes a JSON object into a plain field; an API client, a
    rolled-back build or a hand-edited sqlite file can. `in` on a dict hashes
    its operand and .strip() on one raises AttributeError, so both of these
    take a different path from a merely unrecognised string, and an unknown
    string could never have caught it.
    """
    # The flag is set to "on" in both cases on purpose. For the notice_text
    # rows it is what carries the request PAST the flag check and into the
    # text guard, which is the second of the two isinstance calls and the one
    # an implementation copied from resolve_style would not have.
    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update({"notice_on": "on", key: value}),
    )

    response = client.get("/")
    assert response.status_code == 200
    assert "contact-notice" not in response.get_data(as_text=True)


def test_the_notice_is_not_marked_up_as_an_error(app, client):
    """The author's own second example is a promise ("Seuraavat ajat mm.yyyy
    alussa"), so the tone is the owner's to set and the markup must not set
    it for them. No role="alert", no aria-live: an assistive technology that
    interrupts the page for an availability note is asserting an urgency the
    product has no way to know about.
    """
    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=NOTICE_TEXT, notice_on="on"),
    )

    after = client.get("/").get_data(as_text=True)
    tag = re.search(r'<p\b[^>]*class="[^"]*\bcontact-notice\b[^"]*"[^>]*>', after)
    assert tag is not None, "no p.contact-notice start tag in the served page"
    assert "role=" not in tag.group(0), tag.group(0)
    assert "aria-live" not in tag.group(0), tag.group(0)


def test_fact_card_count_follows_the_data(app, client):
    seeded = SEED_BY_KIND["hero"]["facts"]
    dropped, kept = seeded[2], [seeded[0], seeded[1], seeded[3]]

    def drop_third_card(payload):
        payload["facts"] = [
            fact for fact in payload["facts"] if fact["label"] != dropped["label"]
        ]

    before = client.get("/").get_data(as_text=True)
    assert dropped["value"] in before

    edit_published_payload(app, "hero", drop_third_card)

    after = client.get("/").get_data(as_text=True)
    assert dropped["label"] not in after
    assert dropped["value"] not in after
    for fact in kept:
        assert fact["label"] in after
        for line in fact["value"].split("\n"):
            assert line in after


# --- USR-COP-1: two buttons, one job ----------------------------------------


def test_both_v1_contact_buttons_open_the_dialog(page_html):
    """V1's two contact buttons are the same kind of thing again.

    No V1 spec addresses the deleted on-page form — cp-main's screenshot ends
    inside the about section and cp-main-phone has no yhteydenotto region at
    all — so this is not a criterion test. It is the fence under the behaviour
    change: the page collects a message in ONE place, the dialog, so the
    hero's Ota yhteyttä and the contact card's button both carry .cta-contact
    and both open it — and since USR-COP-4 renamed the card's default the two
    read the same words, which is why this test never looks at their text.
    Neither may submit anything: there is no form on the
    page any more, and a type="submit" outside a form is a button that looks
    like it does something and does not.

    Asserted on the button tags rather than on the document, because
    "cta-contact is somewhere in the page" stays true with the class on one
    control and missing from the other, which is exactly the state being
    forbidden. WHICH two is pinned by data-field, so the count cannot be
    satisfied by the class landing on the wrong pair.
    """
    buttons = re.findall(r"<button\b[^>]*>", page_html)

    openers = [tag for tag in buttons if "cta-contact" in tag]
    assert len(openers) == 2, openers
    fields = sorted(
        re.search(r'data-field="([^"]+)"', tag).group(1)
        for tag in openers
        if re.search(r'data-field="([^"]+)"', tag)
    )
    assert fields == ["contact_label", "send_label"], openers

    for tag in openers:
        assert 'type="button"' in tag, tag

    # No button on the PAGE submits anything, and no form is left for one to
    # submit. The dialog's own Lähetä viesti is the one submitter in the
    # document and stays one — its form is the send path — so it is named
    # here rather than excluded by a scope that would also hide a regression.
    submitters = [tag for tag in buttons if 'type="submit"' in tag]
    assert len(submitters) == 1, submitters
    assert "cd-submit" in submitters[0], submitters[0]
    assert 'class="contact-form"' not in page_html


def test_the_footer_carries_the_privacy_link(page_html):
    """v2-cp-section-contact.footer.footer-right describes a privacy link in
    the footer, and it was unsatisfied on both skins: the footer rendered the
    owner's copyright line and the Ylläpito link and nothing else.

    It is asserted here because the on-page form's own Tietosuojaseloste link
    is gone with the form, and a visitor who never opens the contact dialog
    would otherwise have no way to reach the privacy statement at all. Scoped
    to the <footer>: the dialog's consent row carries a .gdpr-open of its own,
    so a document-wide check would be satisfied by that one.
    """
    footer = re.search(r"<footer\b.*?</footer>", page_html, re.DOTALL)
    assert footer is not None, "no <footer> in the served page"
    link = re.search(
        r'<a[^>]*class="[^"]*\bgdpr-open\b[^"]*"[^>]*>(.*?)</a>',
        footer.group(0),
        re.DOTALL,
    )
    assert link is not None, "no a.gdpr-open in the footer"
    assert link.group(1).strip() == "Tietosuojaseloste"


# --- LLM-COP-28: V1 renders no editorial-band picture -----------------------


def test_v1_renders_no_editorial_band_picture(app, client):
    """The artifact's Decision 1, made falsifiable instead of asserted in
    prose.

    Every editorial kind — tietoa, palvelut, vastaanottoajat, sijainti —
    stores an `image`, an `image_alt` and an `image_shape` since LLM-COP-28,
    and V1 draws NONE of them. That is a decision rather than an omission,
    and the reasoning is worth restating where the test lives:

      * V1 has no design for a picture beside an editorial band. Inventing
        one would be inventing a design, which is the mistake LLM-COP-8 and
        LLM-COP-10 were spent undoing.
      * The V1/V2 binding fence (tests/test_page_v2.py) means a field bound
        in one template is bound in both — so LLM-COP-25's four contact
        fields HAD to grow V1 elements, and page.html says so in its own
        comment. These three do not, because none of them is bound in EITHER
        template: an image slot, an alt attribute and a crop are not text
        nodes, so the fence is satisfied by construction here rather than by
        adding markup.
      * The field is still stored and still editable on V1, deliberately, so
        an owner who switches to V2 tomorrow finds their picture already
        there — the rule app/db.py wrote down for hero.background, applied
        to the mirror case.

    A PROSE CLAIM CANNOT FAIL, so this asserts it over a document rendered
    with all four pictures set to real digests: none of the four URLs is in
    the page, none of the four alt strings is, and the only .portrait element
    on the page is the hero's. A build that grew a V1 band picture "to keep
    the skins consistent" fails here.

    The alt strings are checked to appear nowhere in app/ first, so the
    absence assertions cannot be satisfied by a template that hard-coded
    them.
    """
    kinds = ("tietoa", "palvelut", "vastaanottoajat", "sijainti")
    digests = {kind: chr(ord("a") + i) * 64 for i, kind in enumerate(kinds)}
    alts = {
        "tietoa": "Kirjoituspöytä ja kahvikuppi, lämmin sivuvalo",
        "palvelut": "Kaksi tuolia vastakkain, pehmeä varjo",
        "vastaanottoajat": "Seinäkello ja kalenteri, kapea rajaus",
        "sijainti": "Talon sisäänkäynti kadulta, harmaa päivä",
    }
    for alt in alts.values():
        assert_absent_from_app(alt)

    for kind in kinds:
        edit_published_payload(
            app,
            kind,
            lambda p, k=kind: p.update(
                image=digests[k], image_alt=alts[k], image_shape="square"
            ),
        )

    html = client.get("/").get_data(as_text=True)

    for kind in kinds:
        assert f"/kuvat/{digests[kind]}" not in html, kind
        assert digests[kind] not in html, kind
        assert alts[kind] not in html, kind

    # No square crop reaches V1 either: the class exists only in
    # app/static/style-v2.css, so a V1 element wearing it would be a picture
    # with no rule to draw it.
    assert "square" not in html

    # Exactly one .portrait on the page, and it is the hero's — the element
    # direct-edit.js anchors its disabled Vaihda kuva pill on. This is what
    # "no .portrait outside the hero" means as an assertion rather than as a
    # description: a band that grew one would push the count to two.
    portraits = re.findall(r'<div class="portrait[^"]*"', html)
    assert len(portraits) == 1, portraits
    hero = re.search(
        r'<section[^>]*data-kind="hero".*?(?=<section|\Z)', html, re.DOTALL
    )
    assert hero is not None, "no hero section in the served page"
    assert 'class="portrait' in hero.group(0)


def test_v1_still_draws_the_hero_portrait_after_the_bands_got_their_own(
    app, client
):
    """The other half of Decision 3, and it is asserted rather than assumed
    because the migration deliberately did NOT clear this field.

    V2 stopped reading hero.portrait when the bands got their own pictures.
    V1 did not, and must not: DEFAULT_STYLE is "v1", so this is the default
    skin's portrait, and clearing the field to tidy up after _migration_14's
    copy would have blanked the picture of every V1 install on deploy.

    Asserted through the real public route with a real digest in the field,
    next to its own alt text, so "V1 draws it" means the src and the
    description reach the served document paired — not merely that some
    <img> is emitted.
    """
    digest = "9" * 64
    alt = "Muotokuva ikkunan edessä, pehmeä vastavalo"
    assert_absent_from_app(alt)
    edit_published_payload(
        app, "hero", lambda p: p.update(portrait=digest, portrait_alt=alt)
    )

    html = client.get("/").get_data(as_text=True)
    assert f'src="/kuvat/{digest}" alt="{alt}"' in html
    assert "has-image" in html


# --- LLM-COP-50: the owner's contact-form switch ------------------------------

# Values no seed or other test writes, so "still on the page" can only mean
# the off state kept them.
FORM_OFF_PHONE = "040 765 4321"
FORM_OFF_EMAIL = "lomake.pois@example.fi"
FORM_OFF_BODY = "Soita tai lähetä sähköpostia, vastaan pian."
FORM_OFF_CAVEAT = "Älä lähetä terveystietoja sähköpostilla."

# Every trace of the message form in a served document: the three openers,
# the dialog, and the endpoint the dialog's script posts to.
FORM_TRACES = ("header-contact", "cta-contact", "contact-dialog", "/api/messages")


@pytest.mark.parametrize("style", ["v1", "v2"])
def test_published_off_serves_no_opener_and_no_dialog(app, client, style):
    """Published form_off "off", per skin: the header button, the hero CTA,
    the card's button and the dialog are ABSENT from the served bytes, not
    `hidden` in them, and the card keeps its phone, email, body and caveat.

    Each skin's openers are written out separately in its own template, so
    one skin can keep an opener the other dropped; that is why both run.
    Planted defect this catches: page_v2.html's header opener left unwrapped.
    """
    edit_published_payload(app, "hero", lambda p: p.update(style=style))
    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(
            phone=FORM_OFF_PHONE,
            email=FORM_OFF_EMAIL,
            body=FORM_OFF_BODY,
            caveat=FORM_OFF_CAVEAT,
        ),
    )
    # The on state first, so the absences below are the switch's doing.
    before = client.get("/").get_data(as_text=True)
    for trace in FORM_TRACES:
        assert trace in before, (style, trace)

    edit_published_payload(app, "yhteydenotto", lambda p: p.update(form_off="off"))

    response = client.get("/")
    assert response.status_code == 200
    after = response.get_data(as_text=True)
    for trace in FORM_TRACES:
        assert trace not in after, (style, trace)
    for kept in (FORM_OFF_PHONE, FORM_OFF_EMAIL, FORM_OFF_BODY, FORM_OFF_CAVEAT):
        assert kept in after, (style, kept)
    # The section itself stays: only the form goes.
    assert 'data-kind="yhteydenotto"' in after
    # The privacy statement is still reachable from the footer.
    assert "gdpr-dialog" in after

    # And back on: one flag write restores every opener.
    edit_published_payload(app, "yhteydenotto", lambda p: p.update(form_off=""))
    back = client.get("/").get_data(as_text=True)
    for trace in FORM_TRACES:
        assert trace in back, (style, trace)


@pytest.mark.parametrize("value", [{}, "OFF", "off "])
def test_unrecognised_form_off_renders_the_form(app, client, value):
    """Only the exact stored "off" turns the form off (app/notice.py). An
    object, another case or a stray space falls back to the form being on,
    and never 500s: a corrupt value must not take the owner's contact channel
    down. Written past validate_payload, which is the only way such a value
    reaches the store. Planted defect this catches: the template testing the
    raw value's truthiness instead of the resolved contact_form_off."""
    edit_published_payload(app, "yhteydenotto", lambda p: p.update(form_off=value))

    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "header-contact" in html
    assert len(re.findall(r'class="[^"]*\bcta-contact\b[^"]*"', html)) == 2
    assert "contact-dialog" in html


# --- LLM-COP-80: a show/hide switch for each element --------------------------
#
# Integration tests over V1 (page.html). The helpers are tests/test_page_v2.py's
# — the same questions asked of the other skin — imported at the top rather
# than retyped, the way this file already takes DURATION out of
# tests/test_seed.py.

@pytest.mark.parametrize("kind, name", HIDEABLE_CASES)
def test_hidden_element_absent_rest_stays(app, kind, name):
    """LLM-COP-80 acceptance 1, V1: every (kind, name) in HIDEABLE, switched
    off on its own, leaves the published page without that element and with
    every other bound element. Planted defects this catches: the tietoa
    nostolause unwrapped; the hero .fact-cards items still rendered."""
    assert_hidden_element_absent_rest_stays(app, V1_TEMPLATE, kind, name)


def test_no_empty_wrapper(app):
    """LLM-COP-80 acceptance 3, V1: no .cta-row, .about-columns or
    .contact-copy is drawn when everything in it is switched off."""
    assert_no_empty_wrapper(app, V1_TEMPLATE)


@pytest.mark.parametrize("form_off, header_hidden, drawn", HEADER_MATRIX)
def test_header_button_switch_and_form_off(app, form_off, header_hidden, drawn):
    """LLM-COP-80 acceptance 4, V1: the header button only for form on AND
    its own switch on."""
    assert_header_matrix(app, V1_TEMPLATE, form_off, header_hidden, drawn)


def test_hero_contact_hidden_alone_keeps_header_and_dialog(app):
    assert_hero_button_alone(app, V1_TEMPLATE)


# --- block mode (LLM-COP-106), V1 ---------------------------------------------
# The questions are tests/test_page_v2.py's, asked of page.html.


def test_null_blocks_renders_byte_identical(app):
    """LLM-COP-106: an untouched section moves no byte on V1, the default
    skin and the live owner's page. Planted defects this catches: the wrapper
    written with a newline after its `else`; a newline between the built-in
    macro before the block-mode definitions and their import."""
    assert_null_blocks_render_byte_identical(app, V1_TEMPLATE)


def test_blocks_render_in_stored_order(app):
    assert_blocks_render_in_stored_order(app, V1_TEMPLATE)


@pytest.mark.parametrize("kind", ["tietoa", "palvelut"])
def test_section_label_keeps_its_place(app, kind):
    """V1 draws the label first, before the first block, whatever its index."""
    assert_section_label_keeps_its_place(app, V1_TEMPLATE, kind)


def test_deleted_element_is_absent_but_kept(app):
    assert_deleted_element_absent_but_kept(app, V1_TEMPLATE)


def test_contact_button_block_absent_when_form_off(app):
    assert_contact_button_block_absent_when_form_off(app, V1_TEMPLATE)


def test_hidden_switch_still_hides_field_blocks(app):
    assert_hidden_switch_hides_field_blocks(app, V1_TEMPLATE)


def test_button_block_href_per_target(app):
    assert_button_block_href_per_target(app, V1_TEMPLATE)


def test_unset_address_block_draws_nothing(app):
    """The owner's 2026-12-13 decision, V1."""
    assert_unset_address_block_draws_nothing(app, V1_TEMPLATE)


def test_new_blocks_unbound(app):
    assert_new_blocks_unbound(app, V1_TEMPLATE)


def test_phone_email_block_look_per_skin(app):
    """V1: a phone block is the caption Puhelin over a tel: link, an email
    block the caption Sähköposti over a mailto: link; in the hero and the
    contact section the two sit in one row. Planted defect this catches: the
    V2 macro (an outlined `Soita` button) used for V1."""
    reach = [{"type": "phone", "text": "040 123 4567"},
             {"type": "email", "text": "a@example.fi"}]
    set_blocks(app, "palvelut", reach)
    set_blocks(app, "yhteydenotto", reach)
    html = render_public(app, V1_TEMPLATE)
    markup = band_markup(html, "palvelut")
    assert re.search(
        r'<span class="block-caption">Puhelin</span>'
        r'<a class="block-reach-value" href="tel:0401234567">040 123 4567</a>',
        markup)
    assert re.search(
        r'<span class="block-caption">Sähköposti</span>'
        r'<a class="block-reach-value" href="mailto:a@example.fi">a@example.fi</a>',
        markup)
    assert "Soita" not in markup
    assert "block-reach" in band_markup(html, "yhteydenotto")
    assert 'class="block-reach"' not in markup


def test_section_row_preview_renders_block_mode(app, logged_in_admin):
    """The section list imports page.html with no contact_form_off bound
    (app/templates/_section_row.html); a block-mode preview still renders,
    contact button included. Planted defect this catches: attribute access
    on the unbound name in a block macro."""
    set_blocks(app, "palvelut", [
        {"type": "heading", "text": "Esikatselun otsikko"},
        {"type": "button", "text": "Esikatselun painike", "target": "contact",
         "href": ""},
    ])
    response = logged_in_admin.get("/muokkaa/osiot")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Esikatselun otsikko" in html
    assert "Esikatselun painike" in html


def test_empty_block_draws_nothing(app):
    """V1. Planted defects this catches, one per family: the heading drawn
    without its text test; the list drawn with no item; the list's blank
    items kept (`block['items']|list` for the trim-and-drop); the email
    caption drawn over nothing."""
    assert_empty_block_draws_nothing(app, V1_TEMPLATE)


def test_edited_contact_section_draws_its_blocks_on_the_card(app):
    """The owner's decision on LLM-COP-106: on V1 an edited contact section
    draws its blocks on the dark card the accepted contact-blocks design
    shows, the label above it as today; an untouched one has no card.
    Planted defect this catches: the card class written for every kind."""
    untouched = band_markup(render_public(app, V1_TEMPLATE), "yhteydenotto")
    assert "block-card" not in untouched
    set_blocks(app, "yhteydenotto", [
        {"type": "field", "name": "section_label"},
        {"type": "phone", "text": "040 123 4567"},
        {"type": "email", "text": "a@example.fi"},
    ])
    set_blocks(app, "palvelut", [{"type": "heading", "text": "Palvelut"}])
    html = render_public(app, V1_TEMPLATE)
    markup = band_markup(html, "yhteydenotto")
    assert markup.count('class="blocks block-card"') == 1
    card = markup[markup.index('class="blocks block-card"'):]
    assert "Puhelin" in card and "Sähköposti" in card
    assert markup.index('data-field="section_label"') < markup.index("block-card")
    assert "block-card" not in band_markup(html, "palvelut")


def test_contact_card_inks_on_its_dark_ground(app):
    """V1: on the edited contact section's dark card every link, a rich-text
    one included, is --paper and the filled send button has a --paper ring.
    Planted defects this catches: the link rule narrowed back to .block-link
    (a rich-text link at 2.17:1); the ring rule dropped (the accent fill at
    2.17:1 with a transparent ring)."""
    assert_card_inks(app, V1_TEMPLATE)


def test_link_block_stands_on_its_own_line(app):
    """Two consecutive V1 link blocks, and a link before the contact card's
    send button, are written with no whitespace between them
    (app/templates/_blocks.html), so the link block's box must be
    block-level or they run together ("EnsimmäinenToinen"). Planted defect
    this catches: `.block-link` back to `display: inline-block`. And a
    table box ignores the hero's text-align, so the hero centres its link
    blocks with auto side margins. Planted defect this catches: the
    `.hero .block-link` rule deleted (hero links flush left)."""
    set_blocks(app, "palvelut", [
        {"type": "link", "text": "Ensimmäinen", "href": "https://example.fi/1"},
        {"type": "link", "text": "Toinen", "href": "https://example.fi/2"},
    ])
    markup = band_markup(render_public(app, V1_TEMPLATE), "palvelut")
    assert "Ensimmäinen</a><a " in markup
    rules = _rules((Path(app.static_folder) / "style.css").read_text(encoding="utf-8"))
    display = [v for at, selectors, body in rules if not at and ".block-link" in selectors
               for p, v in _declarations(body) if p == "display"]
    assert display and display[-1] in ("block", "table", "flex", "grid"), display
    hero = dict(p_v for at, selectors, body in rules if not at and ".hero .block-link" in selectors
                for p_v in _declarations(body))
    assert hero.get("margin-left") == "auto" and hero.get("margin-right") == "auto", hero


# --- block flow grouping, unset picture, escaping (LLM-COP-115) ---------------
# Rendering rules of app/templates/_blocks.html's flow() that LLM-COP-106
# changed and no test above pins: which drawn blocks share a row, a picture
# with no stored image, and autoescaping of plain block text.

CTA_ROW = re.compile(r'<div class="cta-row block-cta-row">(.*?)</div>', re.DOTALL)


def url_button(text, href="https://example.fi/"):
    return {"type": "button", "text": text, "target": "url", "href": href}


def test_consecutive_buttons_share_one_cta_row(app):
    """LLM-COP-115 test 1, V1: consecutive drawn buttons share one .cta-row,
    a heading splits them, a url button with no href between two drawn ones
    does not, and the hero's two built-in openers share one row. Planted
    defects this catches: `{%- if row -%}` for `row and row != before`
    (each button its own row); `_row` answering "" for a button (no row);
    rows read from every stored block instead of the drawn ones (the unset
    button splits the row)."""
    set_blocks(app, "palvelut", [
        url_button("Ensimmäinen"),
        {"type": "button", "text": "Postiin", "target": "email", "href": "a@example.fi"},
        {"type": "heading", "text": "Välissä"},
        url_button("Viimeinen"),
    ])
    markup = band_markup(render_public(app, V1_TEMPLATE), "palvelut")
    rows = CTA_ROW.findall(markup)
    assert markup.count('class="cta-row') == 2, markup
    assert [row.count('class="button secondary') for row in rows] == [2, 1], rows
    assert "Ensimmäinen" in rows[0] and "Postiin" in rows[0]
    assert "Viimeinen" in rows[1]

    set_blocks(app, "palvelut", [
        url_button("Ensimmäinen"), url_button("Ei osoitetta", href=""),
        url_button("Viimeinen"),
    ])
    markup = band_markup(render_public(app, V1_TEMPLATE), "palvelut")
    rows = CTA_ROW.findall(markup)
    assert markup.count('class="cta-row') == len(rows) == 1, markup
    assert "Ensimmäinen" in rows[0] and "Viimeinen" in rows[0]
    assert "Ei osoitetta" not in rows[0]

    set_blocks(app, "hero", [{"type": "field", "name": "contact_label"},
                              {"type": "field", "name": "services_label"}])
    markup = band_markup(render_public(app, V1_TEMPLATE), "hero")
    rows = CTA_ROW.findall(markup)
    assert markup.count('class="cta-row') == len(rows) == 1, markup
    assert 'data-field="contact_label"' in rows[0]
    assert 'data-field="services_label"' in rows[0]


REACH = [{"type": "phone", "text": "040 123 4567"},
         {"type": "email", "text": "a@example.fi"}]


def test_phone_email_share_one_reach_row_v1(app):
    """LLM-COP-115 test 2, V1: in the hero and the contact section a phone
    block and an email block sit in one .block-reach row; in palvelut there
    is no row. Planted defect this catches: page.html's flow call passing
    False for `reach`, so nothing is grouped."""
    for kind in ("hero", "yhteydenotto", "palvelut"):
        set_blocks(app, kind, REACH)
    html = render_public(app, V1_TEMPLATE)
    for kind in ("hero", "yhteydenotto"):
        rows = re.findall(r'<div class="block-reach">(.*?)</div>',
                          band_markup(html, kind), re.DOTALL)
        assert len(rows) == 1, (kind, rows)
        assert rows[0].count('class="block-reach-item') == 2, (kind, rows[0])
        assert "block-phone" in rows[0] and "block-email" in rows[0], kind
    markup = band_markup(html, "palvelut")
    assert markup.count('class="block-reach-item') == 2
    assert 'class="block-reach"' not in markup


@pytest.mark.parametrize("template", [V1_TEMPLATE, V2_TEMPLATE])
def test_unset_picture_block_draws_nothing(app, template):
    """LLM-COP-115 test 4, both skins: the picture block the panel's Kuva
    option inserts, with no stored image, draws no <img> and no picture
    class, and the headings around it still draw. Planted defect this
    catches: the `{% if src %}` around the picture's <img> dropped."""
    set_blocks(app, "palvelut", [
        {"type": "heading", "text": "Ennen"},
        {"type": "picture", "image": "", "alt": ""},
        {"type": "heading", "text": "Jälkeen"},
    ])
    markup = band_markup(render_public(app, template), "palvelut")
    assert "Ennen</h2>" in markup and "Jälkeen</h2>" in markup
    assert "block-picture" not in markup
    assert "<img" not in markup


STORED_MARKUP = "<img src=x onerror=alert(1)>"


@pytest.mark.parametrize("template", [V1_TEMPLATE, V2_TEMPLATE])
def test_plain_block_text_renders_escaped(app, template):
    """LLM-COP-115 test 5, both skins: markup stored in a heading, a list
    item, a link's text and a picture's alt reaches the page only escaped;
    the validator stores plain block text as typed (app/blocks.py), so
    autoescaping is the only guard. Planted defects this catches, one per
    family: `{{ block.text|safe }}` on the heading; `{{ item|safe }}` on a
    list item."""
    set_blocks(app, "palvelut", [
        {"type": "heading", "text": STORED_MARKUP},
        {"type": "list", "items": [STORED_MARKUP]},
        {"type": "link", "text": STORED_MARKUP, "href": "https://example.fi/"},
        {"type": "picture", "image": "d" * 64, "alt": STORED_MARKUP},
    ])
    markup = band_markup(render_public(app, template), "palvelut")
    assert "<img src=x" not in markup
    assert markup.count("&lt;img src=x onerror=alert(1)&gt;") == 4


# --- LLM-COP-129: the section's text alignment, V1 ---------------------------
# The questions are tests/test_page_v2.py's, asked of page.html.


def test_untouched_page_bytes_unchanged_by_alignment(app):
    """LLM-COP-129, V1: Oletus adds no byte. Planted defect this catches: a
    class token emitted for "" (the helper's `if` dropped)."""
    assert_untouched_page_bytes_unchanged_by_alignment(app, V1_TEMPLATE)


@pytest.mark.parametrize("value", ALIGN_VALUES)
@pytest.mark.parametrize("kind", BLOCK_KINDS)
def test_each_alignment_reaches_every_section_tag(app, kind, value):
    """LLM-COP-129, V1: every kind's tag, built-in and block-mode. Planted
    defect this catches: the helper dropped from the vastaanottoajat tag."""
    assert_alignment_reaches_section_tag(app, V1_TEMPLATE, kind, value)


# --- LLM-COP-154: the portrait is an element, V1 -----------------------------
# The questions are tests/test_page_v2.py's, asked of page.html, plus the one
# only V1 can answer: the portrait drawn where the hero's list puts it.


def test_untouched_pages_byte_identical(app):
    """Planted defect this catches: the untouched hero's portrait drawn
    after its elements, or through the block path."""
    assert_untouched_pages_byte_identical(app, V1_TEMPLATE)


def test_perus_portrait_at_its_place(app):
    """LLM-COP-154 acceptance 6: a hero list [kicker, title, portrait,
    subtitle] draws one portrait, between the title and the subtitle, inside
    the hero's block column and with no data-field. Planted defect this
    catches: page.html still drawing the slot before block_body (the
    portrait twice, or on top)."""
    set_blocks(app, "hero", [field(n) for n in ("kicker", "title", "portrait", "subtitle")])
    hero = band_markup(render_public(app, V1_TEMPLATE), "hero")
    assert len(re.findall(r'class="portrait[ "]', hero)) == 1
    at = hero.index('class="portrait')
    assert hero.index('data-field="title"') < at < hero.index('data-field="subtitle"')
    assert hero.index('<div class="blocks">') < at
    assert 'data-field="portrait"' not in hero


def test_each_look_its_own_pictures(app):
    """Planted defect this catches: page.html's field callback drawing a
    band's picture."""
    assert_each_look_its_own_pictures(app, V1_TEMPLATE)


def test_picture_switch(app):
    """Planted defect this catches: the untouched hero's slot drawn whatever
    the switch."""
    assert_picture_switch_in_both_modes(app, V1_TEMPLATE)
