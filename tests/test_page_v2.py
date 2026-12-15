"""The V2 public template (LLM-COP-23), rendered directly.

Template SELECTION is LLM-COP-22's work, not this artifact's, so nothing
here switches a style: these tests render app/templates/page_v2.html with
exactly the context app/__init__.py:render_page hands page.html and read
the document that comes back. That is deliberate — it keeps this file
true whatever the selector ends up looking like.

WHAT THIS FILE IS REALLY FOR. The direct in-place editor binds by
[data-section][data-field] attributes rendered into the PUBLIC template
(app/static/direct-edit.js:277-323). A second template is a second place
those can go missing, and when one does nothing raises: the field simply
stops being editable. LLM-COP-18 names that as the hazard that decides
the work and LLM-COP-6 is the defect of the same shape this project has
already shipped once. test_v2_binds_exactly_the_fields_v1_binds is the
fence, and tests/browser/test_browser_v2_direct_edit.py types into every
one of them in a real Chrome.

NO SAMPLE COPY IS ASSERTED HERE. The seven V2 documents are deliberately
thin on contains-text — only "Muotokuva", "browse files" and "Ylläpito"
are asserted across all of them — because every other word on that page
is the owner's data, not the product's promise. LLM-COP-8 and LLM-COP-10
were spent undoing the opposite mistake. The list-shaped assertions below
therefore assert that the STORED value reaches the page, never what it
says.
"""

import json
import re
from html import parser as html_parser
from pathlib import Path

import pytest
from flask import render_template, render_template_string

from app import db as database
from app.alignment import TEXT_ALIGN_CHOICES
from app.blocks import DEFAULT_ORDER
from app.fields import ANCHORS, FIELDS, HIDEABLE, NAV_LABELS
from app.sections import contact_dialog_copy, site_chrome, visible_sections
from app.seed import SEED_SECTIONS
from tests.conftest import (
    PERSONA_PATTERN,
    assert_absent_from_app,
    edit_published_payload,
)
from tests.test_direct_edit_css import _declarations, _rules

# LLM-COP-32's fences ask the same questions of both skins, so the three
# instruments are imported rather than retyped — a second copy of
# server_cap_literals would be the very duplication it exists to forbid.
# The precedent for importing another test module is tests/test_page.py,
# which takes DURATION out of tests/test_seed.py.
from tests.test_messages import class_attrs, server_cap_literals

V2_TEMPLATE = "page_v2.html"
V1_TEMPLATE = "page.html"

# A 64-hex digest is the only thing app/images.py:image_url will turn into
# a URL, so this is what "an image has been uploaded" looks like to a
# template. No file has to exist for the markup question these tests ask.
DIGEST = "b" * 64
# The second reference (LLM-COP-30). DIFFERENT from DIGEST on purpose: the
# whole claim of the hero-photo test below is that the two pictures are two
# pictures, and one digest in both fields cannot tell a correct build from
# the one this artifact exists to fix.
BACKGROUND_DIGEST = "c" * 64

# LLM-COP-28's four: one per editorial kind, each a DIFFERENT digest, for
# the reason BACKGROUND_DIGEST is different from DIGEST. Every band now
# stores its own picture, so "each band draws its own" is only falsifiable if
# no two bands could be drawing the same one by accident. A single shared
# constant would let a template that fed all four from one payload pass every
# count below.
SECTION_DIGESTS = {
    "tietoa": "d" * 64,
    "palvelut": "e" * 64,
    "vastaanottoajat": "f" * 64,
    "sijainti": "a" * 64,
}

# The band's <section> class, which is where the alternation is visible. It
# is read with a regex over data-kind rather than by splitting the document,
# because the class and the kind are attributes of the same element and
# asserting them apart would let a build put the right classes on the wrong
# bands.
BAND = re.compile(
    r'<section id="[^"]*" class="v2-band ([^"]+)"'
    r' data-section="\d+" data-kind="([^"]+)"'
)


def band_classes(html):
    """The layout class of every rendered band, keyed by kind.

    `v2-band-media-left`, `v2-band-media-right` or `v2-band-prose` — the
    three the template can emit. The hero and the contact card carry their
    own classes and appear here too; the tests below name the kinds they
    care about rather than asserting the whole map, so a band gaining a class
    does not break a test about a different band.
    """
    return {kind: cls for cls, kind in BAND.findall(html)}


BINDING = re.compile(r'data-section="(\d+)"\s+data-field="([^"]+)"')
KIND = re.compile(r'data-kind="([^"]+)"')


def render_public(app, template):
    """One public document, rendered with render_page's own context.

    Built from the same calls app/__init__.py makes — visible_sections,
    NAV_LABELS/ANCHORS, site_chrome and contact_dialog_copy — so a V2 document
    here is the document the public route would serve if it named this
    template.
    """
    with app.test_request_context("/"):
        conn = database.connect(app.config["DATABASE"])
        try:
            context = dict(
                sections=visible_sections(conn),
                nav_labels=NAV_LABELS,
                anchors=ANCHORS,
                **site_chrome(conn),
                **contact_dialog_copy(conn),
            )
        finally:
            conn.close()
        return render_template(template, **context)


@pytest.fixture
def v2_html(app):
    return render_public(app, V2_TEMPLATE)


def bindings(html):
    """Every (section id, field name) the in-place editor would bind."""
    return set(BINDING.findall(html))


# --- the anti-drift fence ---------------------------------------------------


def test_v2_binds_exactly_the_fields_v1_binds(app):
    """The one test this artifact exists to make pass.

    Set EQUALITY, not containment, and against V1's own rendered document
    rather than a list written down here — a list would have to be
    maintained beside app/templates/page.html and would go stale exactly
    when a field is added to one template and not the other, which is the
    drift it is supposed to catch.

    LLM-COP-23 states the falsification condition in as many words: if the
    two templates drift such that a field editable in V1 is not editable
    in V2, the second-template decision was wrong. This is that condition,
    executable.
    """
    v1 = bindings(render_public(app, V1_TEMPLATE))
    v2 = bindings(render_public(app, V2_TEMPLATE))

    assert v1, "no bindings found in V1 at all — the extractor is wrong"
    assert v2 - v1 == set(), f"V2 binds fields V1 does not: {sorted(v2 - v1)}"
    assert v1 - v2 == set(), (
        "in-place editing silently stops working on V2 for these fields: "
        f"{sorted(v1 - v2)}"
    )


def test_every_v2_binding_names_a_real_field_in_the_schema(app, v2_html):
    """A data-field naming nothing in app/fields.py binds to nothing:
    direct-edit.js looks the descriptor up and returns early when it is
    missing (:282-283), so a typo is silent there too."""
    sections = {
        str(section["id"]): section["kind"]
        for section in visible_sections(
            database.connect(app.config["DATABASE"])
        )
    }
    unknown = [
        (sid, name)
        for sid, name in bindings(v2_html)
        if name not in FIELDS.get(sections.get(sid, ""), {})
    ]
    assert not unknown, f"data-field names no schema field: {unknown}"


def test_v2_carries_the_section_bindings_the_chrome_moves_names_into(app, v2_html):
    """direct-edit.js finds each band by section[data-kind="..."] and moves
    the section-name chip into it (:62-71). A band without the attribute
    silently keeps no name."""
    v1_kinds = KIND.findall(render_public(app, V1_TEMPLATE))
    assert KIND.findall(v2_html) == v1_kinds


@pytest.mark.parametrize(
    "selector,why",
    [
        ('class="portrait', "direct-edit.js anchors the Vaihda kuva pill on it"),
        ("cta-contact", "contact_dialog.html binds it as a dialog opener"),
        ("header-contact", "contact_dialog.html binds it as a dialog opener"),
    ],
)
def test_v2_carries_the_class_hooks_other_files_bind_to(v2_html, selector, why):
    assert selector in v2_html, why


def test_v2_anchors_every_section_the_nav_links_at(app, v2_html):
    """preview.js highlights by getElementById(anchor) (:22-23) and the nav
    links point at the same ids, so every rendered band needs its id."""
    conn = database.connect(app.config["DATABASE"])
    try:
        kinds = [section["kind"] for section in visible_sections(conn)]
    finally:
        conn.close()
    for kind in kinds:
        assert f'id="{ANCHORS[kind]}"' in v2_html, kind


# --- nothing published disappears when the skin changes ---------------------


def test_v2_renders_every_published_section_kind(app, v2_html):
    """LLM-COP-18 answer 4: the kinds V2's designs do not draw still
    appear, in a neutral V2 default. They are explicitly NOT hidden —
    switching style must never silently remove published content."""
    conn = database.connect(app.config["DATABASE"])
    try:
        kinds = [section["kind"] for section in visible_sections(conn)]
    finally:
        conn.close()
    rendered = KIND.findall(v2_html)
    assert sorted(rendered) == sorted(kinds), (
        f"kinds published but not drawn by V2: {sorted(set(kinds) - set(rendered))}"
    )


def test_v2_hides_no_bound_field_behind_a_viewport_class_v1_leaves_visible(app):
    """The tempting way to make V2's desktop hero match its mockup exactly
    is to mark the rest of the hero payload phone-only. That would take
    those fields out of reach of the in-place editor at the desktop
    viewport, which is the only viewport the browser gate runs at — the
    hazard dressed as a layout decision.

    So: whatever V1 hides behind desktop-only/phone-only, V2 may hide too,
    and nothing else.
    """
    hidden = re.compile(
        r'<[^>]*\b(?:desktop-only|phone-only)\b[^>]*data-field="([^"]+)"'
    )
    v1_hidden = set(hidden.findall(render_public(app, V1_TEMPLATE)))
    v2_hidden = set(hidden.findall(render_public(app, V2_TEMPLATE)))
    assert v2_hidden <= v1_hidden, (
        "V2 hides bound fields behind a viewport class that V1 shows: "
        f"{sorted(v2_hidden - v1_hidden)}"
    )


# --- the three strings the seven documents actually assert ------------------


def test_portrait_placeholder_shows_the_two_asserted_strings(v2_html):
    """v2-cp-section-portrait.portrait-section.portrait.portrait-empty
    .portrait-empty-label / .portrait-browse, and the same pair again in
    v2-cp-phone-scroll-1 and v2-cp-phone-scroll-2. Both criteria are
    `when: no portrait image has been uploaded`, which is the seeded
    state: seed.py ships hero.portrait as "".
    """
    assert "Muotokuva" in v2_html
    assert "browse files" in v2_html


def test_admin_link_says_yllapito(v2_html):
    """v2-cp-section-contact.footer.footer-right.footer-admin-link and
    v2-cp-phone-scroll-2.footer.footer-admin-link. Product chrome rather
    than owner content, which is why it is asserted at all."""
    assert "Ylläpito" in v2_html


# --- the uploaded image, and the fallback when there is none ----------------


def test_the_hero_photo_and_the_band_picture_come_from_two_sections(app):
    """The two V2 image sites read two DIFFERENT stored references from two
    DIFFERENT sections — and the second half of that sentence is
    LLM-COP-28's, where the first half was LLM-COP-30's.

    The history is worth keeping, because this one test has now been the
    written-down form of two separate defects.

      * Before LLM-COP-30 there was ONE reference and V2 painted it in both
        places: the owner could not put a photograph behind the hero card
        without also making it their profile picture. This test was called
        ..._reaches_both_the_hero_photo_and_the_portrait and asserted
        `count(one digest) == 2` to say so.
      * LLM-COP-30 split the references and it became
        ..._are_two_different_pictures: hero.background in the hero,
        hero.portrait in the tietoa circle, each digest exactly once. But
        BOTH still came out of the hero row, hoisted across the section
        boundary by a namespace pass at the bottom of the template.
      * LLM-COP-28 deletes that hoist. The band that draws a picture is now
        the section that STORES it, so the circle reads tietoa.image and
        hero.portrait reaches this document nowhere at all.

    So the claim is now three-part: hero.background is in the hero,
    tietoa.image is in the tietoa band, and hero.portrait is NOWHERE. The
    third part is the one that goes red against a build that kept the hoist,
    and it is asserted on a digest that is deliberately set to a valid
    64-hex value — a `not in` over an empty field would hold whatever the
    template did.

    Exactly once matters in both directions. `>= 1` would pass a build that
    fed the hero from the band's picture as well; `== 1` on one digest alone
    would pass a build that dropped the other picture entirely.
    """
    edit_published_payload(
        app,
        "hero",
        lambda p: p.update(portrait=DIGEST, background=BACKGROUND_DIGEST),
    )
    edit_published_payload(
        app, "tietoa", lambda p: p.update(image=SECTION_DIGESTS["tietoa"])
    )
    html = render_public(app, V2_TEMPLATE)

    band = SECTION_DIGESTS["tietoa"]
    assert html.count(f"/kuvat/{band}") == 1, html.count(f"/kuvat/{band}")
    assert html.count(f"/kuvat/{BACKGROUND_DIGEST}") == 1, html.count(
        f"/kuvat/{BACKGROUND_DIGEST}"
    )
    # And each is in ITS OWN site, not merely somewhere on the page: a build
    # that swapped the two would satisfy both counts above.
    assert f'<img class="v2-hero-image" src="/kuvat/{BACKGROUND_DIGEST}"' in html
    assert f'src="/kuvat/{band}"' in html
    assert f'<img class="v2-hero-image" src="/kuvat/{band}"' not in html

    # LLM-COP-28's Decision 3, in the template's own terms: hero.portrait is
    # a V1 field from here. It is SET to a valid digest above, and the hoist
    # that used to carry it here is gone, so this line is the one that fails
    # if it comes back.
    assert f"/kuvat/{DIGEST}" not in html
    assert DIGEST not in html

    assert "has-image" in html
    assert "Muotokuva" not in html
    assert "browse files" not in html


def test_a_non_digest_section_image_falls_back_to_the_placeholder(app):
    """image_url answers None for anything that is not a 64-hex digest, so
    junk in the payload must not become a URL and must not blank the
    placeholder either.

    Re-pointed at tietoa.image by LLM-COP-28, because that is the field the
    circle reads now — and HARDENED at the same time, because in its old
    shape it had quietly become vacuous. Both of its assertions ("etc/passwd
    not in html", "Muotokuva in html") would have held with the image_url
    filter deleted entirely, once V2 stopped reading hero.portrait: an
    unrendered field cannot leak a path and cannot fill a placeholder.

    The third assertion is what fixes that. hero.portrait is planted with a
    VALID digest at the same time, so:

      * a build that still reads hero.portrait for the circle renders a real
        URL and fails on the third line;
      * a build that stopped type-guarding the filter renders the traversal
        path and fails on the first;
      * a build that filled the slot anyway fails on the second.

    Three assertions, three different failures, and no pair of them can be
    satisfied by the same mistake.
    """
    edit_published_payload(
        app, "tietoa", lambda p: p.update(image="../../etc/passwd")
    )
    edit_published_payload(app, "hero", lambda p: p.update(portrait=DIGEST))
    html = render_public(app, V2_TEMPLATE)

    assert "etc/passwd" not in html
    assert "Muotokuva" in html
    assert f"/kuvat/{DIGEST}" not in html


def test_a_non_digest_background_draws_no_hero_image(app):
    """The sibling for LLM-COP-30's second reference: hero.background goes
    through the same image_url filter, so junk there must not become a URL
    either.

    The two fields differ in what is left behind. A refused portrait falls
    back to the placeholder, which has a label and a browse affordance; the
    hero band has no placeholder and needs none — .v2-hero-photo renders
    unconditionally and only the <img> inside it is conditional, so a refused
    background leaves the band exactly as an unset one does. Asserted rather
    than assumed, because "no URL" and "no broken <img>" are two claims.
    """
    edit_published_payload(
        app, "hero", lambda p: p.update(background="../../etc/passwd")
    )
    html = render_public(app, V2_TEMPLATE)

    assert "etc/passwd" not in html
    assert "v2-hero-image" not in html
    assert "has-image" not in html
    assert 'class="v2-hero-photo"' in html


# --- LLM-COP-28: every editorial band draws its own picture -----------------
#
# Four kinds, three new fields each, and the claims divide cleanly: WHICH
# picture a band draws (its own), HOW it is cropped (its own image_shape),
# and WHICH SIDE it sits on (positional, computed down the page). Each has
# its own test below, and the side one has three, because the alternation is
# a property of the SEQUENCE and a single rendering can only ever show one
# point of it.


def set_positions(app, order):
    """Rewrite the page order, the way PUT /api/sections/order does.

    A direct write to the store rather than a route call, and that is on
    purpose here: these are TEMPLATE tests, and the question they ask is what
    page_v2.html renders from a given stored order. The owner's real route to
    that order is proved once, in tests/test_sectionlist.py, where the same
    reordering is driven through PUT /api/sections/order and the resulting
    document's band classes are read — that is the test that makes this one
    more than a fixture.

    `order` is a list of kinds; every kind not named keeps a position after
    them, in its existing relative order, so a caller only has to say what it
    cares about.
    """
    conn = database.connect(app.config["DATABASE"])
    try:
        rows = conn.execute(
            "SELECT id, kind FROM sections ORDER BY position"
        ).fetchall()
        named = [r for kind in order for r in rows if r["kind"] == kind]
        rest = [r for r in rows if r["kind"] not in order]
        for position, row in enumerate(named + rest, start=1):
            conn.execute(
                "UPDATE sections SET position = ? WHERE id = ?",
                (position, row["id"]),
            )
        conn.commit()
    finally:
        conn.close()


def test_each_editorial_band_draws_its_own_stored_picture(app):
    """The heart of the artifact: four kinds, four different digests, and
    each one exactly once and inside its own band.

    Exactly once is what tells "each band reads its own field" apart from
    the arrangement this change replaced, where one hoisted reference was
    handed to whichever band wanted it. A build that fed every band from
    tietoa.image would put one digest on the page four times and the other
    three not at all; a build that kept feeding the circle from
    hero.portrait would leave the tietoa digest at zero.

    IN ITS OWN BAND, not merely somewhere on the page, and that is asserted
    by slicing the document at the <section> boundaries rather than by
    counting. Four counts of one can all be satisfied by four pictures in
    the wrong four bands.

    hero.portrait is planted with a valid digest too, and asserted absent, so
    this test also carries Decision 3 in the state where it is hardest: with
    every band drawing something, a stray hero portrait would be easy to miss
    in a count.
    """
    for kind, digest in SECTION_DIGESTS.items():
        edit_published_payload(app, kind, lambda p, d=digest: p.update(image=d))
    edit_published_payload(app, "hero", lambda p: p.update(portrait=DIGEST))
    html = render_public(app, V2_TEMPLATE)

    for kind, digest in SECTION_DIGESTS.items():
        assert html.count(f"/kuvat/{digest}") == 1, (kind, digest)

    # And each inside the band that stores it. The document is cut at the
    # section that OPENS each band, so "inside" means between this band's
    # opening tag and the next one's — the same read a person does.
    for kind, digest in SECTION_DIGESTS.items():
        assert f"/kuvat/{digest}" in band_markup(html, kind), kind

    assert f"/kuvat/{DIGEST}" not in html
    assert DIGEST not in html


def band_markup(html, kind):
    """The markup of one band: from its <section> tag to the next one.

    Written as a slice over the served document rather than with a parser,
    the way every other structural assertion in this file is: the tests here
    are about the bytes the template emits, and a parser would quietly
    forgive a malformed one.
    """
    start = html.index(f'data-kind="{kind}"')
    start = html.rindex("<section", 0, start)
    following = html.find("<section", start + 1)
    return html[start:] if following == -1 else html[start:following]


@pytest.mark.parametrize(
    "kind", ["tietoa", "palvelut", "vastaanottoajat", "sijainti"]
)
def test_a_square_shape_puts_the_square_class_on_that_bands_picture(app, kind):
    """image_shape "square" reaches the page as one word in the .portrait
    element's class list, and "" does not.

    Asked of every kind, because the shape is passed through a different
    macro path for tietoa (which always renders its slot) than for the three
    prose bands (which render one only when a picture is set), and a build
    that wired the parameter through one path and not the other would pass a
    tietoa-only test.

    BOTH DIRECTIONS IN ONE TEST. The square band is asserted to carry the
    class and the circle band asserted not to, in the same rendering, so the
    assertion cannot be satisfied by a template that puts `square` on every
    picture — which is exactly what an unconditional class would do, and
    exactly what would look right in the one screenshot anyone checks.

    "circle" is the class an unset shape resolves to, and it is asserted
    positively: app/shapes.py answers `circle` for "", so the element carries
    a shape word either way and a MISSING word means the filter did not run.
    """
    other = next(k for k in SECTION_DIGESTS if k != kind)
    edit_published_payload(
        app,
        kind,
        lambda p: p.update(image=SECTION_DIGESTS[kind], image_shape="square"),
    )
    edit_published_payload(
        app,
        other,
        lambda p: p.update(image=SECTION_DIGESTS[other], image_shape=""),
    )
    html = render_public(app, V2_TEMPLATE)

    square = band_markup(html, kind)
    circle = band_markup(html, other)
    assert 'class="portrait square has-image"' in square, kind
    assert "square" not in circle, other
    assert 'class="portrait circle has-image"' in circle, other


def test_an_unknown_shape_draws_the_circle_rather_than_its_own_word(app):
    """The resolver reaches the page, not the stored value.

    A band whose image_shape holds a word app/shapes.py does not know must
    render as a circle — and must not render that word into the class
    attribute, which is what a template writing `{{ p.image_shape }}` raw
    would do. That is not merely untidy: an unrecognised class is a picture
    with no border-radius rule at all, so the page would draw a square that
    nobody chose.
    """
    edit_published_payload(
        app,
        "tietoa",
        lambda p: p.update(
            image=SECTION_DIGESTS["tietoa"], image_shape="pyöreä"
        ),
    )
    html = render_public(app, V2_TEMPLATE)

    band = band_markup(html, "tietoa")
    assert 'class="portrait circle has-image"' in band
    assert "pyöreä" not in html


def test_a_prose_band_with_no_picture_keeps_its_prose_layout(app):
    """v2-cp-section-prose's own note, both halves of it.

    "Each section would have option for image" is the test above; "This
    section is rendered with no image, so the text runs in the left column
    and the right column is empty" is this one. A band with nothing stored
    renders v2-band-prose and emits no media column at all — not an empty
    one, which would take the copy out of the left column and leave a hole.

    tietoa is deliberately excluded from the claim and asserted the other
    way in the same rendering: its design has an asserted placeholder
    criterion (`when: no portrait image has been uploaded`), so it renders
    its slot whether or not a picture exists. That asymmetry is the designs'
    rather than a preference, and stating it here is what stops a later
    reader "fixing" one of the two macros to match the other.
    """
    html = render_public(app, V2_TEMPLATE)  # the seeded store: no pictures

    classes = band_classes(html)
    for kind in ("palvelut", "vastaanottoajat", "sijainti"):
        assert classes[kind] == "v2-band-prose", kind
        assert "v2-band-media" not in band_markup(html, kind), kind

    # tietoa keeps its media column and its placeholder.
    assert classes["tietoa"] == "v2-band-media-left"
    assert 'class="v2-band-media"' in band_markup(html, "tietoa")
    assert "Muotokuva" in band_markup(html, "tietoa")


def test_the_picture_side_alternates_down_the_page_in_stored_order(app):
    """"Starting from left side, then right side" — the design's own words,
    asked of three media bands at once.

    One rendering can only show one point of an alternation, so this test
    sets THREE pictures and reads all three classes: left, right, left. Two
    bands would agree with a template that simply alternated every band, and
    one band would agree with a hardcoded class — which is precisely what
    this template had before, `v2-band-media-left` written into the tietoa
    macro.

    The band WITHOUT a picture is the second half of the claim and it is why
    vastaanottoajat is left empty here: it must not consume a turn. A
    counter that incremented for every band rather than for every band with
    a picture would put sijainti back on the left, and the page would show
    two left-hand pictures in a row — the exact defect the alternation
    exists to prevent.
    """
    for kind in ("tietoa", "palvelut", "sijainti"):
        edit_published_payload(
            app, kind, lambda p, k=kind: p.update(image=SECTION_DIGESTS[k])
        )
    html = render_public(app, V2_TEMPLATE)

    classes = band_classes(html)
    assert classes["tietoa"] == "v2-band-media-left"
    assert classes["palvelut"] == "v2-band-media-right"
    assert classes["vastaanottoajat"] == "v2-band-prose"
    assert classes["sijainti"] == "v2-band-media-left"


def test_a_reordered_store_alternates_by_position_and_not_by_kind(app):
    """The case a hardcoded class could not render, and the reason `side`
    became a parameter of the tietoa macro like every other band's.

    PUT /api/sections/order rewrites `position` for the whole list and
    visible_sections orders by it, so "tietoa is the first band with a
    picture" is an owner-editable fact rather than an invariant. Move a
    palvelut that carries a picture above it and the alternation must follow
    the new order: palvelut left, tietoa right.

    Before this change the tietoa band carried `class="v2-band
    v2-band-media-left"` as a literal, so this rendering would have painted
    two consecutive left-hand pictures — defeating the design note the whole
    feature claims to meet. This is the assertion that says so.

    No spec criterion changes verdict under this order.
    v2-cp-section-portrait's portrait-section has exactly one asserted
    criterion, `is-visible`, which holds on either side; "the section renders
    its image on the left" is a note, in the same sentence that says the
    sections alternate.
    """
    for kind in ("tietoa", "palvelut"):
        edit_published_payload(
            app, kind, lambda p, k=kind: p.update(image=SECTION_DIGESTS[k])
        )
    set_positions(app, ["hero", "palvelut", "tietoa"])
    html = render_public(app, V2_TEMPLATE)

    # The order really moved — asserted before the classes are read, so the
    # test cannot pass by rendering the order it was trying to change.
    kinds = KIND.findall(html)
    assert kinds.index("palvelut") < kinds.index("tietoa")

    classes = band_classes(html)
    assert classes["palvelut"] == "v2-band-media-left"
    assert classes["tietoa"] == "v2-band-media-right"


# --- the section labels and the contact card are the owner's now ------------
#
# Until LLM-COP-25 this template owned five literal strings and its own header
# comment said so. They are stored fields on both skins now, so the rule this
# file has always held to — assert that the STORED value reaches the page,
# never what it says — finally applies to them as well. The values below are
# checked to appear nowhere in app/ first, which is what makes these fail
# against a template that kept its literal.


def test_each_v2_band_renders_its_stored_section_label(app):
    """All five, and the count matters as much as the strings.

    V2 draws these labels through three different constructs: the tietoa
    macro's own <p>, the prose_band macro shared by palvelut, vastaanottoajat
    and sijainti, and the contact card's kicker. A test that checked one band
    would say nothing about the other two constructs, and the prose_band one
    is the one that took a call-site change at three call sites — the shape a
    half-done edit takes.
    """
    labels = {
        "tietoa": "TÄSTÄ ON KYSE",
        "palvelut": "TARJOAMANI PALVELUKOKONAISUUDET",
        "vastaanottoajat": "TAVATTAVISSA NÄINÄ AIKOINA",
        "yhteydenotto": "LAITA VIESTIÄ",
        "sijainti": "LÖYDÄT MINUT TÄÄLTÄ",
    }
    assert_absent_from_app(*labels.values())

    for kind, label in labels.items():
        edit_published_payload(
            app, kind, lambda p, label=label: p.update(section_label=label)
        )

    html = render_public(app, V2_TEMPLATE)
    for kind, label in labels.items():
        assert label in html, kind
    for old in (
        "NÄIN TYÖSKENTELEN",
        "PALVELUT",
        "VASTAANOTTOAJAT",
        "YHTEYDENOTTO",
        "SIJAINTI",
    ):
        assert old not in html, old


def test_the_v2_contact_card_renders_its_four_stored_values(app):
    """v2-cp-section-contact.contact-band.contact-card's body, caveat and two
    action rows, which LLM-COP-23 reported unsatisfied because the kind
    stored none of them.

    Every element is emitted unconditionally, so the second half asserts the
    empty case as well: a conditional element would take the binding the
    in-place editor needs off the page for exactly the install that most
    needs it — a MIGRATED one, where all four are backfilled empty.
    """
    values = {
        "phone": "050 123 4567 iltapäivisin",
        "email": "posti@toinenesimerkki.invalid",
        "body": "Kirjoita muutamalla lauseella, mistä on kyse.",
        "caveat": "Älä liitä viestiin salassa pidettäviä liitteitä.",
    }
    assert_absent_from_app(*values.values())

    edit_published_payload(app, "yhteydenotto", lambda p: p.update(**values))
    html = render_public(app, V2_TEMPLATE)
    for value in values.values():
        assert value in html, value

    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(phone="", email="", body="", caveat=""),
    )
    empty = render_public(app, V2_TEMPLATE)
    for cls in (
        "v2-contact-body",
        "v2-contact-caveat",
        "v2-contact-phone",
        "v2-contact-email",
    ):
        assert cls in empty, cls


# --- LLM-COP-45: the phone row IS the spec's call button --------------------
#
# v2-cp-section-contact.contact-band.contact-card lists six children and a
# phone ROW is not among them: the card's phone field is contact-call-button,
# the outlined button under the primary one, and it was rendering as a <p>.
#
# THE HREF IS THE ONLY CONDITIONAL PART, which is what these tests are really
# about. app/telephone.py decides whether the stored field is a dialable
# number — tests/test_telephone.py owns that decision and every string it is
# made from — and what is asserted here is the RENDERING of it: the element,
# its classes and its binding are on the page whatever is stored, and the
# href comes and goes.


def call_button(html):
    """The card's call button, as raw source text. Exactly one, always."""
    found = [tag for tag in tags(html, "a") if "v2-contact-call" in tag]
    assert len(found) == 1, found
    return found[0]


def test_the_v2_cards_phone_row_is_an_outlined_call_button(v2_html):
    """The element the spec draws, in the shape the rest of the suite needs.

    A LINK AND NOT A BUTTON, because it navigates to a tel: URL — and
    because direct-edit.js:302-315 already special-cases a bound <a>,
    setting role="textbox" and draggable="false" with a comment saying why.
    Reported as a spec delta: both documents give this element kind
    "button".

    .button.secondary AND NEVER .primary: RING_SWEEP_COUNTS in
    tests/browser/test_browser_colors.py pins the exact number of primary
    buttons per route, and a primary one here would make three of those
    numbers wrong.

    NO .cta-contact, which tests/browser/test_browser_contact_submit.py
    would see as a second dialog opener inside the section, and no
    desktop-only/phone-only, which the fence above forbids on a bound field
    V1 leaves visible. The v2-contact-phone class STAYS: the unconditional
    emission test looks for exactly that string.

    data-section and data-field stay ADJACENT and in that order, for the
    reason the card's primary button gives: BINDING at the top of this file
    reads them as one pattern.
    """
    tag = call_button(v2_html)
    assert 'class="button secondary v2-contact-call v2-contact-phone"' in tag, tag
    assert re.search(r'data-section="\d+"\s+data-field="phone"', tag), (
        "data-section and data-field must stay adjacent and in that order"
    )
    assert "primary" not in tag, tag
    assert "cta-contact" not in tag, (
        "the call button dials; it must not also be a dialog opener"
    )
    for hidden in ("desktop-only", "phone-only"):
        assert hidden not in tag, (
            f"{hidden} hides a bound field V1 leaves visible at that width"
        )


def test_the_call_button_links_only_when_the_field_is_a_number(app):
    """THE ELEMENT IS UNCONDITIONAL AND THE href IS NOT.

    Each row plants a SHAPE the test chose — a clean number, a number with
    a prefix, the standard Finnish trunk-zero form, an empty field — and
    asks the same three questions of the document that comes back. The
    planted strings are probes, not owner data: what they are here to
    separate is "the field is a number" from "the field contains one".

    "+358 (0)40 123 4567" IS THE ROW THAT MATTERS. An earlier version of
    this rule turned that field into tel:+3580401234567, welding the trunk
    zero into the middle of an E.164 number, and it is the single most
    likely real value this field will ever hold. "Soita 040 123 4567" —
    the design's own sample label — is DELIBERATELY unlinked too; see
    app/telephone.py for the trade and do not "fix" it back.

    The unseeded case is asserted by the FIRST row of all: a fresh store
    holds the seeded placeholder, which is prose, so a new site ships a
    call button with nothing to dial rather than a dead tel: link.
    """
    seeded = call_button(render_public(app, V2_TEMPLATE))
    assert "href=" not in seeded, seeded

    for planted, expected in (
        ("040 123 4567", 'href="tel:0401234567"'),
        ("+358 40 123 4567", 'href="tel:+358401234567"'),
        ("+358 (0)40 123 4567", None),
        ("Soita 040 123 4567", None),
        ("040 123 4567 (arkisin 9-16)", None),
        ("", None),
    ):
        edit_published_payload(
            app, "yhteydenotto", lambda p, v=planted: p.update(phone=v)
        )
        tag = call_button(render_public(app, V2_TEMPLATE))
        # The element, the class and the binding survive every one of them.
        assert "v2-contact-phone" in tag, (planted, tag)
        assert re.search(r'data-section="\d+"\s+data-field="phone"', tag), (
            planted,
            tag,
        )
        if expected is None:
            assert "href=" not in tag, (
                f"{planted!r} produced a link; the whole field must BE the "
                "number, or the visitor taps something nobody typed"
            )
        else:
            assert expected in tag, (planted, tag)


# --- USR-COP-4: the availability notice, on V2 ------------------------------
#
# The V1 siblings of these live in tests/test_page.py. BOTH sets are needed
# and neither is a copy of the other's claim: app/notice.py decides once, and
# what these say is that each skin obeys that one decision — including the
# "off means absent from the bytes" half, which is the assertion a `hidden`
# element would fail on either skin independently.

V2_NOTICE_TEXT = "Vastaanotto on suljettu heinäkuun ajan"


def test_the_v2_card_shows_the_availability_notice_when_it_is_switched_on(app):
    assert_absent_from_app(V2_NOTICE_TEXT)

    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=V2_NOTICE_TEXT, notice_on="on"),
    )

    html = render_public(app, V2_TEMPLATE)
    assert V2_NOTICE_TEXT in html
    assert "v2-contact-notice" in html
    # Between the body and the caveat, which is the reading position the
    # notice takes on both skins. Asserted by document order rather than by
    # a line number, so reformatting the template cannot break it and moving
    # the element can.
    assert (
        html.index("v2-contact-body")
        < html.index("v2-contact-notice")
        < html.index("v2-contact-caveat")
    )
    # Neither field is bound for direct edit here either, and the V1 sibling
    # says the same of its own skin. Held on both, deliberately: a one-sided
    # binding is exactly what the V1/V2 fence exists to catch, and that fence
    # cannot see this element — direct edit renders the seeded store, where
    # notice_on is "" and the notice is not emitted at all.
    assert 'data-field="notice_text"' not in html
    assert 'data-field="notice_on"' not in html


def test_switching_the_v2_notice_off_removes_it_from_the_rendered_bytes(app):
    """The same claim tests/test_page.py makes for V1, asked of V2's own
    document: off means the sentence is not in the served HTML at all, not
    that it is in there wearing `hidden`."""
    assert_absent_from_app(V2_NOTICE_TEXT)

    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=V2_NOTICE_TEXT, notice_on="on"),
    )
    assert V2_NOTICE_TEXT in render_public(app, V2_TEMPLATE)

    edit_published_payload(app, "yhteydenotto", lambda p: p.update(notice_on=""))

    off = render_public(app, V2_TEMPLATE)
    assert V2_NOTICE_TEXT not in off
    assert "v2-contact-notice" not in off


@pytest.mark.parametrize(
    "notice_on,notice_text",
    [
        ("on", ""),
        ("on", "   "),
        ("KYLLÄ", V2_NOTICE_TEXT),
        ("1", V2_NOTICE_TEXT),
        ("", V2_NOTICE_TEXT),
    ],
)
def test_an_empty_or_unrecognised_v2_notice_renders_no_element(
    app, notice_on, notice_text
):
    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=notice_text, notice_on=notice_on),
    )
    assert "v2-contact-notice" not in render_public(app, V2_TEMPLATE)


@pytest.mark.parametrize(
    "key,value",
    [("notice_on", {}), ("notice_on", []), ("notice_text", {}), ("notice_text", [])],
)
def test_a_wrongly_typed_v2_notice_value_renders_rather_than_raising(
    app, key, value
):
    """app/styles.py's recorded 500, asked of the second skin. Rendering at
    all is the assertion: an unguarded membership test or .strip() raises
    inside the template and the whole document is lost, not just the notice.
    """
    edit_published_payload(
        app, "yhteydenotto", lambda p: p.update({"notice_on": "on", key: value})
    )

    html = render_public(app, V2_TEMPLATE)
    assert "v2-contact-card" in html
    assert "v2-contact-notice" not in html


def test_the_v2_notice_is_not_marked_up_or_painted_as_an_error(app):
    """Not a warning (the author's second example is a promise), and
    specifically not wearing this card's own error ink: #ffb4a2 is
    .v2-contact-copy .contact-error's colour in app/static/style-v2.css, and
    reusing it would make an availability note read as a failure. The rule
    reuses .v2-contact-body's #c3d5e3 instead, which is also why this change
    adds no new colour literal to that stylesheet.
    """
    edit_published_payload(
        app,
        "yhteydenotto",
        lambda p: p.update(notice_text=V2_NOTICE_TEXT, notice_on="on"),
    )

    html = render_public(app, V2_TEMPLATE)
    tag = re.search(
        r'<p\b[^>]*class="[^"]*\bv2-contact-notice\b[^"]*"[^>]*>', html
    )
    assert tag is not None, "no p.v2-contact-notice start tag in the document"
    assert "role=" not in tag.group(0), tag.group(0)
    assert "aria-live" not in tag.group(0), tag.group(0)

    # Read by the same relative path test_no_mockup_persona_in_the_v2_files
    # below uses, so there is one convention in this file for reaching a
    # source file rather than two.
    with open("app/static/style-v2.css", encoding="utf-8") as handle:
        css = handle.read()
    rule = re.search(r"\.v2-contact-notice\s*\{[^}]*\}", css)
    assert rule is not None, "no .v2-contact-notice rule in style-v2.css"
    assert "#ffb4a2" not in rule.group(0), rule.group(0)


# --- the lists are the owner's, so only their arity is asserted -------------


def test_one_fact_card_per_stored_hero_fact(app):
    """cp-fact-card, reused rather than redrawn
    (v2-cp-phone-hero.hero.hero-card.card-facts.card-fact-1 states
    `uses: cp-fact-card`). The document asserts no count and no text — "the
    set, the labels and the values are data" — so this asserts the stored
    set reaches the page, and nothing about what it says."""
    edit_published_payload(
        app,
        "hero",
        lambda p: p.update(facts=[{"label": "A", "value": "1"}]),
    )
    html = render_public(app, V2_TEMPLATE)
    assert html.count('class="fact-card"') == 1
    assert 'class="fact-label"' in html
    assert 'class="fact-value"' in html


def test_one_fact_line_per_stored_tietoa_fact(app):
    """v2-cp-section-prose.prose-section.prose-facts and
    v2-cp-section-portrait.portrait-section.bio-facts, both `matches`:
    "one entry per fact line the owner has filled in ... no count is
    asserted"."""
    conn = database.connect(app.config["DATABASE"])
    try:
        stored = json.loads(
            conn.execute(
                "SELECT published FROM sections WHERE kind = 'tietoa'"
            ).fetchone()["published"]
        )
    finally:
        conn.close()
    # Scoped to the band that owns them: the vastaanottoajat band draws a
    # row of its own, and a whole-document count would add the two together.
    band = re.search(
        r'<section[^>]*data-kind="tietoa".*?</section>',
        render_public(app, V2_TEMPLATE),
        flags=re.DOTALL,
    )
    assert band is not None, "no tietoa band in the V2 document"
    assert band.group(0).count('class="v2-fact-line"') == len(stored["facts"])


# --- V1 is untouched, and no mockup persona rode in --------------------------


def test_v1_still_links_its_own_stylesheet_and_not_v2s(client):
    """V2 is a second file, never an edit of the first: the public route
    still serves V1 and V1 still loads style.css alone. The rest of the
    suite pins V1's bytes in detail; this is the one-line guard that the
    second stylesheet did not leak into the first document."""
    html = client.get("/").get_data(as_text=True)
    assert "style.css" in html
    assert "style-v2.css" not in html


@pytest.mark.parametrize("path", ["app/templates/page_v2.html", "app/static/style-v2.css"])
def test_no_mockup_persona_in_the_v2_files(path):
    """The V2 mockups are one speech therapist's page. LLM-COP-10 took that
    identity out of a product that is a GENERIC contact page, and a second
    template is the obvious place for it to walk back in — every V2 design
    note quotes her copy as "sample data from the mockup, not the
    product's promise"."""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    hits = re.findall(PERSONA_PATTERN, text, flags=re.IGNORECASE)
    assert not hits, f"{path} carries mockup persona text: {sorted(set(hits))}"


# --- LLM-COP-32: the card's button sends the card ---------------------------
#
# (It read "Lähetä" then. USR-COP-4 renamed the default to "Ota yhteyttä",
# which is what the button has actually done since USR-COP-1 — it opens the
# dialog — so it is named below by its binding, send_label, and by its class,
# never by its words.)
#
# V2 is the skin the artifact was actually filed against: its contact card
# rendered a real form with three real inputs and a button that carried
# .cta-contact, so filling it in and pressing that button threw the answers away
# and opened a dialog asking the same three questions again. The tests below
# pin the two halves of the fix that a later edit could undo silently —
# the class the button must NOT have, and the association it must have
# instead — plus the consent the second collection path has to carry.
#
# tests/browser/test_browser_contact_submit.py drives all of it in a real
# Chrome. These are the cheap fences that say WHY the browser test would
# start failing.


def tags(html, name):
    """Every <name ...> start tag in the document, as raw source text."""
    return re.findall(rf"<{name}\b[^>]*>", html)


def test_v2s_card_button_opens_the_dialog_and_submits_nothing(v2_html):
    """The card's button is an OPENER again, and this time there is nothing
    left on the card for it to submit.

    LLM-COP-32 made it a submitter because the class had it reopening a
    dialog over the answers the visitor had already typed into the card.
    USR-COP-1 removes the other half of that collision instead: the card's
    form is gone, the product collects a message in one place, so the button
    carries .cta-contact and opens the dialog.

    form= ABSENT is asserted, not merely unchecked. An out-of-form submitter
    is associated by that attribute alone, so one left pointing at a form
    that no longer exists is a button that looks wired and is not.

    data-section and data-field stay ADJACENT and in that order, because
    BINDING at the top of this file reads them as one pattern and the
    in-place editor's whole V1/V2 fence is built on it.
    """
    send = [tag for tag in tags(v2_html, "button") if "v2-contact-primary" in tag]
    assert len(send) == 1, send
    tag = send[0]

    assert "cta-contact" in tag, (
        "the card's button opens nothing — the card has no form left to send,"
        " so a button without the opener class does nothing at all"
    )
    assert 'type="button"' in tag, tag
    assert 'form=' not in tag, (
        "the button still names a form; the card's form is gone, so this "
        "points at nothing"
    )
    assert re.search(r'data-section="\d+"\s+data-field="send_label"', tag), (
        "data-section and data-field must stay adjacent and in that order"
    )
    # Both halves are falsifiable, and the exact strings matter. V2's form
    # carried class="contact-form v2-contact-form", so 'class="contact-form"'
    # WITH the closing quote never appeared in this document even at head —
    # asserting its absence would have passed against every build. The open
    # prefix is what actually catches it. A bare "contact-form" would be
    # wrong in the other direction: contact_dialog.html:130's querySelectorAll
    # names form.contact-form in the script that ships with every page.
    assert "v2-contact-form" not in v2_html
    assert 'class="contact-form' not in v2_html


def test_v2s_hero_button_is_still_the_dialogs_opener(v2_html):
    """The half of the ask that was already right.

    test_v2_carries_the_class_hooks_other_files_bind_to only asks whether
    the string "cta-contact" is anywhere in the document, which stays true
    while the class sits on entirely the wrong control. This says WHICH
    buttons carry it: exactly two since USR-COP-1 — the hero's contact_label
    and the card's send_label — and they are named by field, so "two openers"
    cannot be satisfied by the class landing on some other pair of controls.
    """
    openers = [tag for tag in tags(v2_html, "button") if "cta-contact" in tag]
    assert len(openers) == 2, openers
    fields = sorted(
        re.search(r'data-field="([^"]+)"', tag).group(1)
        for tag in openers
        if re.search(r'data-field="([^"]+)"', tag)
    )
    assert fields == ["contact_label", "send_label"], openers
    # And the top bar, which the artifact says must keep working, is still
    # the other opener contact_dialog.html binds.
    assert "header-contact" in v2_html


def test_v2s_footer_carries_the_privacy_link(v2_html):
    """v2-cp-section-contact.footer.footer-right — "Address, a privacy link
    and the admin link, separated by dots" — was unsatisfied: the footer
    rendered the owner's copyright line and the Ylläpito link and nothing
    else.

    Half of that address is now met. It is asserted here because the card's
    own Tietosuojaseloste link went with the deleted form, and a visitor who
    never opens the contact dialog would otherwise have no way to reach the
    privacy statement at all. Scoped to the <footer>: the dialog's consent row
    carries a .gdpr-open of its own, so a document-wide check would be
    satisfied by that one.

    Still unmet and reported rather than faked: the street address, and the
    dot separators.
    """
    footer = re.search(r"<footer\b.*?</footer>", v2_html, re.DOTALL)
    assert footer is not None, "no <footer> in the V2 document"
    link = re.search(
        r'<a[^>]*class="[^"]*\bgdpr-open\b[^"]*"[^>]*>(.*?)</a>',
        footer.group(0),
        re.DOTALL,
    )
    assert link is not None, "no a.gdpr-open in the V2 footer"
    assert link.group(1).strip() == "Tietosuojaseloste"


def test_v2_serves_the_gdpr_dialog_hidden_and_names_the_endpoint_once(v2_html):
    """The new dialog reaches this skin too, shut, and brings no second
    copy of the endpoint with it.

    The once-and-only-once rule on /api/messages is what keeps the
    submission path a single source of truth; a second inline script is the
    obvious way to break it, and the GDPR dialog is exactly that — a second
    inline script, included on both skins.
    """
    roots = class_attrs(v2_html, "gdpr-dialog")
    assert len(roots) == 1, roots
    assert "hidden" in roots[0][1], roots[0][1]
    assert v2_html.count('id="gdpr-dialog-script"') == 1
    assert v2_html.count("/api/messages") == 1


def test_v2s_client_never_duplicates_the_servers_length_caps(v2_html):
    """The same fence tests/test_messages.py lays over the V1 document.

    Both skins include the one script, so the JavaScript half is the same
    text twice — but the MARKUP half is not: a maxlength copied into this
    template alone would pass over there and fail here, which is the whole
    reason this is asked of the served document rather than of the script.
    """
    assert server_cap_literals(v2_html) == []


# --- LLM-COP-50: the owner's contact-form switch ------------------------------


def test_published_off_v2_card_keeps_its_call_and_email_actions(app):
    """V2's contact card holds the form button IN the action column beside
    the call button and the email row (v2-cp-section-contact), so the off
    state must take the one and leave the other two. And both skins drop the
    same two bindings (hero.contact_label, yhteydenotto.send_label), so the
    V1/V2 binding fence above, pinned to seeded (on) data, holds in the off
    state too. Planted defect this catches: one skin's card or hero opener
    left unwrapped, which leaves a binding the other skin dropped."""
    edit_published_payload(
        app, "yhteydenotto", lambda p: p.update(form_off="off")
    )
    v1_html = render_public(app, V1_TEMPLATE)
    v2_html = render_public(app, V2_TEMPLATE)

    assert "v2-contact-primary" not in v2_html
    assert "cta-contact" not in v2_html
    assert "header-contact" not in v2_html
    assert "v2-contact-phone" in v2_html
    assert "v2-contact-email" in v2_html

    v1, v2 = bindings(v1_html), bindings(v2_html)
    assert v1 == v2, sorted(v1 ^ v2)
    fields = {name for _, name in v1}
    assert "contact_label" not in fields
    assert "send_label" not in fields
    assert {"phone", "email", "body", "caveat"} <= fields


# --- LLM-COP-80: a show/hide switch for each element --------------------------
#
# Integration tests: the real store, the real filters and both public
# templates, rendered with render_page's own context. The helpers below are
# imported by tests/test_page.py, which asks the same questions of V1.

# Where a HIDEABLE name is a list, the element carries no data-field (lists
# are never bound in place), so its absence is read off the class each skin
# draws one item with. A name not here is a bound element and is read off its
# binding.
# The header button's own class attribute: the bare word "header-contact"
# also sits in contact_dialog.html's opener query, which stays while the form
# is on.
HEADER_BUTTON = 'class="button primary header-contact'

LIST_MARKERS = {
    V1_TEMPLATE: {
        ("hero", "facts"): 'class="fact-card"',
        ("tietoa", "facts"): 'class="about-facts"',
        ("palvelut", "services"): 'class="service-card"',
        ("vastaanottoajat", "days"): 'class="hours-row"',
        ("hero", "header_contact"): HEADER_BUTTON,
    },
    V2_TEMPLATE: {
        ("hero", "facts"): 'class="fact-card"',
        ("tietoa", "facts"): 'class="v2-fact-line"',
        ("palvelut", "services"): 'class="v2-service-item"',
        ("vastaanottoajat", "days"): 'class="v2-hours-line"',
        ("hero", "header_contact"): HEADER_BUTTON,
    },
}

HIDEABLE_CASES = [(kind, name) for kind, names in HIDEABLE.items() for name in names]

# The pictures (LLM-COP-154) carry no data-field. Each look draws only its
# own: V1 the hero's portrait, V2 each band's picture half. Read inside the
# section, since another band's picture half has the same class.
PICTURE_MARKERS = {
    V1_TEMPLATE: {("hero", "portrait"): 'class="portrait'},
    V2_TEMPLATE: {
        (kind, "image"): 'class="v2-band-media"'
        for kind in ("tietoa", "palvelut", "vastaanottoajat", "sijainti")
    },
}


def section_id(html, kind):
    """The rendered id of the one section of KIND."""
    match = re.search(r'data-section="(\d+)" data-kind="' + kind + '"', html)
    assert match, kind
    return match.group(1)


def hide(app, kind, *names):
    """Switch NAMES off in KIND's published (and draft) payload."""
    edit_published_payload(app, kind, lambda p: p.update(hidden=list(names)))


def assert_hidden_element_absent_rest_stays(app, template, kind, name):
    """Hide one element; it is gone and every other binding is still there.

    The marker is checked present BEFORE the hide, so a marker that never
    matched cannot pass as absent. A picture is asked of
    assert_picture_switch."""
    if name in ("portrait", "image"):
        assert_picture_switch(app, template, kind, name)
        return
    before = render_public(app, template)
    sid = section_id(before, kind)
    marker = LIST_MARKERS[template].get((kind, name))
    if marker is None:
        marker = f'data-section="{sid}" data-field="{name}"'
    assert marker in before, (template, kind, name)

    hide(app, kind, name)
    after = render_public(app, template)

    assert marker not in after, (template, kind, name)
    gone = {(sid, name)} if (sid, name) in bindings(before) else set()
    assert bindings(after) == bindings(before) - gone, sorted(
        bindings(before) ^ bindings(after)
    )


@pytest.mark.parametrize("kind, name", HIDEABLE_CASES)
def test_hidden_element_absent_rest_stays(app, kind, name):
    """LLM-COP-80 acceptance 1, V2: every (kind, name) in HIDEABLE, switched
    off on its own, leaves the published page without that element and with
    every other bound element. Planted defects this catches: page_v2.html's
    hero kicker unwrapped; the contact card's phone unwrapped."""
    assert_hidden_element_absent_rest_stays(app, V2_TEMPLATE, kind, name)


def assert_picture_switch(app, template, kind, name):
    """One picture, given a stored reference, switched off: gone from its
    own section where the look draws it and nothing else moved; where the
    look does not draw it, no byte moved at all. The reference stays stored,
    so the switch loses nothing."""
    if name == "image":
        give_pictures(app, kind)
        digest = SECTION_DIGESTS[kind]
    else:
        edit_published_payload(app, "hero", lambda p: p.update(portrait=DIGEST))
        digest = DIGEST
    before = render_public(app, template)
    marker = PICTURE_MARKERS[template].get((kind, name))
    hide(app, kind, name)
    after = render_public(app, template)
    if marker is None:
        assert after == before, (template, kind, name)
    else:
        assert marker in band_markup(before, kind), (template, kind, name)
        assert marker not in band_markup(after, kind), (template, kind, name)
        assert bindings(after) == bindings(before)
    conn = database.connect(app.config["DATABASE"])
    try:
        (published,) = conn.execute(
            "SELECT published FROM sections WHERE kind = ?", (kind,)
        ).fetchone()
    finally:
        conn.close()
    assert json.loads(published)[name] == digest


def assert_no_empty_wrapper(app, template):
    """Every element of a wrapper switched off leaves no wrapper behind."""
    hide(app, "hero", "contact_label", "services_label")
    hide(app, "tietoa", "nostolause", "leipäteksti", "facts")
    hide(app, "yhteydenotto", "section_label", "body", "phone", "email",
         "caveat", "send_label")
    html = render_public(app, template)
    assert "cta-row" not in html
    assert "cta-services" not in html
    if template == V1_TEMPLATE:
        assert "about-columns" not in html
        assert 'class="contact-copy"' not in html
    else:
        tietoa = band_markup(html, "tietoa")
        assert "v2-band-copy" not in tietoa
        assert "v2-contact-copy" not in html
        assert "v2-contact-actions" not in html
    # Each band itself stays, with its anchor: hiding a section is Piilota.
    for kind in ("hero", "tietoa", "yhteydenotto"):
        assert f'id="{ANCHORS[kind]}"' in html, kind


def test_no_empty_wrapper(app):
    """LLM-COP-80 acceptance 3, V2: the hero's button row, the portrait
    band's copy column and the contact card's two columns are not drawn when
    everything in them is switched off. Planted defect this catches: the
    .v2-contact-copy wrapper left unconditional."""
    assert_no_empty_wrapper(app, V2_TEMPLATE)


def test_a_prose_band_with_all_copy_off_draws_no_copy_column(app):
    """V2's prose bands carry their copy in .v2-band-copy through a caller;
    with services and the link both off, palvelut keeps its label and draws
    no empty column."""
    hide(app, "palvelut", "services", "more_label")
    band = band_markup(render_public(app, V2_TEMPLATE), "palvelut")
    assert "v2-band-copy" not in band
    assert 'data-field="section_label"' in band


HEADER_MATRIX = [
    ("", False, True),
    ("", True, False),
    ("off", False, False),
    ("off", True, False),
]


def assert_header_matrix(app, template, form_off, header_hidden, drawn):
    edit_published_payload(
        app, "yhteydenotto", lambda p: p.update(form_off=form_off)
    )
    if header_hidden:
        hide(app, "hero", "header_contact")
    html = render_public(app, template)
    assert (HEADER_BUTTON in html) == drawn


def assert_hero_button_alone(app, template):
    """The hero's own contact button off leaves the header button and the
    dialog: the switches are per element, the form switch is the one that
    takes every opener."""
    hide(app, "hero", "contact_label")
    html = render_public(app, template)
    assert 'data-field="contact_label"' not in html
    assert HEADER_BUTTON in html
    assert "contact-dialog" in html
    assert 'data-field="send_label"' in html


@pytest.mark.parametrize("form_off, header_hidden, drawn", HEADER_MATRIX)
def test_header_button_switch_and_form_off(app, form_off, header_hidden, drawn):
    """LLM-COP-80 acceptance 4, V2: the header button is drawn only while the
    form is on AND its own switch is on. Planted defect this catches: the
    header condition reading only the new flag."""
    assert_header_matrix(app, V2_TEMPLATE, form_off, header_hidden, drawn)


def test_hero_contact_hidden_alone_keeps_header_and_dialog(app):
    assert_hero_button_alone(app, V2_TEMPLATE)


# --- LLM-COP-84: a split band's PC and phone layout ------------------------
#
# The four split kinds store layout_desktop and layout_phone (LLM-COP-89's
# keys, resolved by its layout_desktop / layout_phone filters). On PC a
# stored side overrides the positional alternation for that band alone and
# `full` is Leveä; on a phone `tabs` adds a Teksti | Kuva switch over the
# band's two existing halves. "" on both is today's page, byte for byte.

SPLIT_KINDS = ("tietoa", "palvelut", "vastaanottoajat", "sijainti")
PROSE_KINDS = ("palvelut", "vastaanottoajat", "sijainti")
SIDE_CLASS = {
    "left": "v2-band-media-left",
    "right": "v2-band-media-right",
    "full": "v2-band-wide",
}


def set_layout(app, kind, desktop=None, phone=None):
    """Store one band's layout in both columns, as the panel's rows would."""
    def edit(payload):
        if desktop is not None:
            payload["layout_desktop"] = desktop
        if phone is not None:
            payload["layout_phone"] = phone
    edit_published_payload(app, kind, edit)


def give_pictures(app, *kinds):
    for kind in kinds:
        edit_published_payload(
            app, kind, lambda p, k=kind: p.update(image=SECTION_DIGESTS[k])
        )


def copy_names(kind):
    """The switchable elements of KIND's copy half: every HIDEABLE name but
    the label, which sits outside both halves, and the picture, which is the
    other half."""
    return [name for name in HIDEABLE[kind] if name not in ("section_label", "image")]


class _Tree(html_parser.HTMLParser):
    """The open elements above every tag, for "is X inside Y" questions.

    Each start tag is recorded with the attributes of every element still
    open around it, so an assertion can ask which panel, if any, a bound
    element sits in. Void elements are never pushed."""

    VOID = frozenset({"img", "br", "hr", "input", "meta", "link", "source", "wbr"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.tags = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs, [dict(a) for _t, a in self.stack]))
        if tag not in self.VOID:
            self.stack.append((tag, attrs))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break


def parse(markup):
    tree = _Tree()
    tree.feed(markup)
    return tree.tags


def test_automatic_layout_is_byte_identical(app):
    """Automaattinen and Allekkain add no byte (LLM-COP-84).

    "" is what the seed and _migration_18 store, so it has to draw the page
    the install drew before the choice existed. Asked as an equality the
    template cannot satisfy by accident: three bands with pictures render
    left, right, left on "", and storing exactly those three sides
    explicitly must render the SAME document — so "" is the alternation and
    nothing more. Then again with LLM-COP-80's switches off, where the copy
    columns are already conditional.

    And nothing of the phone switch reaches a page that did not ask for it:
    no tablist, no tabpanel, no Leveä class, no script.

    Planted defects this catches: "" mapped to `left` in the dispatch loop
    (palvelut would render left on "" and right when stored); the label's
    switch-only id written on every prose band."""
    give_pictures(app, "tietoa", "palvelut", "sijainti")
    for switches_off in (False, True):
        if switches_off:
            hide(app, "tietoa", "facts")
            hide(app, "palvelut", "more_label")
            hide(app, "sijainti", "section_label")
        for kind in SPLIT_KINDS:
            set_layout(app, kind, desktop="", phone="")
        automatic = render_public(app, V2_TEMPLATE)

        classes = band_classes(automatic)
        assert classes["tietoa"] == "v2-band-media-left"
        assert classes["palvelut"] == "v2-band-media-right"
        assert classes["sijainti"] == "v2-band-media-left"
        for marker in ('role="tablist"', 'role="tabpanel"', "v2-band-wide",
                       "halves.js"):
            assert marker not in automatic, (switches_off, marker)
        # The label's id exists only to name a tab list. Matched as an id
        # attribute: `-label"` alone also ends class="fact-label".
        assert not re.search(r'id="[^"]*-label"', automatic), switches_off

        set_layout(app, "tietoa", desktop="left")
        set_layout(app, "palvelut", desktop="right")
        set_layout(app, "sijainti", desktop="left")
        explicit = render_public(app, V2_TEMPLATE)
        assert explicit == automatic, switches_off


@pytest.mark.parametrize("side", ["left", "right", "full"])
@pytest.mark.parametrize("kind", SPLIT_KINDS)
def test_stored_side_overrides_alternation(app, kind, side):
    """Each split kind with a picture, stored left, right and full, draws
    that layout whatever its position says. The band is the only one with
    a picture besides tietoa (which always draws its slot), so its
    positional side is fixed and known — left for tietoa, right for the
    others — and a stored value equal to it would prove nothing, which is
    why all three values are asked of every kind.

    Planted defect this catches: the loop ignoring the stored value for the
    first media band (tietoa's `right` and `full` stay left)."""
    give_pictures(app, kind)
    set_layout(app, kind, desktop=side)
    html = render_public(app, V2_TEMPLATE)
    assert band_classes(html)[kind] == SIDE_CLASS[side]


def test_alternation_counter_unchanged_by_override(app):
    """A band forced to one side leaves every Automaattinen band where it
    was: the override is for that band alone and never moves the counter,
    so reordering keeps working for the rest.

    Planted defect this catches: the override written back into the
    counter, which would put palvelut on the left after a forced-right
    tietoa."""
    give_pictures(app, "tietoa", "palvelut", "sijainti")
    set_layout(app, "tietoa", desktop="right")
    classes = band_classes(render_public(app, V2_TEMPLATE))
    assert classes["tietoa"] == "v2-band-media-right"
    assert classes["palvelut"] == "v2-band-media-right"
    assert classes["sijainti"] == "v2-band-media-left"


@pytest.mark.parametrize(
    "desktop, phone",
    [("left", ""), ("right", ""), ("full", ""), ("", "tabs")],
)
@pytest.mark.parametrize("kind", PROSE_KINDS)
def test_empty_half_falls_back_without_a_picture(app, kind, desktop, phone):
    """A prose band with no picture has one half: it renders exactly the
    bytes Automaattinen and Allekkain render, whatever is stored — no side,
    no Leveä, no switch with nothing to switch to.

    Planted defect this catches: the tablist emitted when layout_phone is
    tabs regardless of content."""
    baseline = render_public(app, V2_TEMPLATE)
    set_layout(app, kind, desktop=desktop, phone=phone)
    assert render_public(app, V2_TEMPLATE) == baseline


@pytest.mark.parametrize("kind", SPLIT_KINDS)
def test_empty_half_falls_back_with_the_copy_switched_off(app, kind):
    """Every element of a band's copy switched off, its label still on:
    the copy half is not drawn (LLM-COP-80), so with tabs stored there is
    no tablist and no panel — the label alone is not a half.

    Planted defect this catches: the copy test reading section_label as
    copy, which would draw a switch over a picture and nothing."""
    give_pictures(app, kind)
    set_layout(app, kind, phone="tabs")
    hide(app, kind, *copy_names(kind))
    band = band_markup(render_public(app, V2_TEMPLATE), kind)
    assert 'data-field="section_label"' in band
    assert "v2-band-copy" not in band
    assert 'role="tablist"' not in band
    assert 'role="tabpanel"' not in band


@pytest.mark.parametrize("kind", SPLIT_KINDS)
def test_phone_switch_markup(app, kind):
    """Välilehdet stored on a band with both halves: the band carries a
    WAI-ARIA tab list, served `hidden` for halves.js to reveal, with Teksti
    then Kuva, each tab naming a panel by aria-controls — and those panels
    are the band's own .v2-band-copy and .v2-band-media, labelled back by
    their tabs.

    The halves are not wrapped, so every bound element the copy draws is
    inside the Teksti panel, and the section label is in neither: it names
    the band whichever half shows. An element switched off stays absent
    (LLM-COP-80); tabs do not bring it back. The script is loaded because
    a band asked for it.

    Planted defect this catches: the label moved into the copy panel."""
    give_pictures(app, kind)
    set_layout(app, kind, phone="tabs")
    names = copy_names(kind)
    off = names[0] if len(names) > 1 else None
    if off:
        hide(app, kind, off)
    html = render_public(app, V2_TEMPLATE)
    band = band_markup(html, kind)
    tags = parse(band)
    anchor = ANCHORS[kind]

    lists = [(t, a) for t, a, _up in tags if a.get("role") == "tablist"]
    assert len(lists) == 1, lists
    assert "hidden" in lists[0][1]
    # Named by the band's label (the other two cases are the next test's).
    assert lists[0][1].get("aria-labelledby") == f"{anchor}-label"
    assert f'id="{anchor}-label"' in band

    tabs = [a for _t, a, _up in tags if a.get("role") == "tab"]
    assert [a["id"] for a in tabs] == [f"{anchor}-teksti-tab", f"{anchor}-kuva-tab"]
    assert [a["aria-selected"] for a in tabs] == ["true", "false"]
    labels = re.findall(r'role="tab"[^>]*>([^<]*)<', band)
    assert labels == ["Teksti", "Kuva"]

    panels = {a["id"]: a for _t, a, _up in tags if a.get("role") == "tabpanel"}
    assert set(panels) == {a["aria-controls"] for a in tabs}
    assert panels[f"{anchor}-teksti"]["class"] == "v2-band-copy"
    assert panels[f"{anchor}-kuva"]["class"] == "v2-band-media"
    for tab in tabs:
        assert panels[tab["aria-controls"]]["aria-labelledby"] == tab["id"]

    bound = [(a["data-field"], up) for _t, a, up in tags if "data-field" in a]
    assert bound, "the band drew no bound element"
    for name, up in bound:
        inside = [u.get("id") for u in up if u.get("role") == "tabpanel"]
        if name == "section_label":
            assert inside == [], "the label is inside a panel"
        else:
            assert inside == [f"{anchor}-teksti"], (name, inside)
    if off:
        assert f'data-field="{off}"' not in band

    assert "/static/halves.js" in html


@pytest.mark.parametrize("case", ["label-on", "label-off", "label-empty"])
@pytest.mark.parametrize("kind", SPLIT_KINDS)
def test_phone_switch_is_named_by_the_band(app, kind, case):
    """The tab list carries the band's name, or a screen reader hears
    "Teksti, tab, 1 of 2" on every band alike. With the label drawn the
    list is aria-labelledby the label, which gets its id only on a switched
    band; with the label switched off (LLM-COP-80) the stored label text is
    the list's aria-label; with that text empty there is no name to give
    and neither attribute is written.

    Planted defects this catches: aria-labelledby dropped from the list;
    aria-label dropped for a switched-off label; aria-label written for an
    empty label too (`{% elif label %}` loosened to `{% else %}`)."""
    give_pictures(app, kind)
    set_layout(app, kind, phone="tabs")
    if case == "label-off":
        hide(app, kind, "section_label")
    if case == "label-empty":
        edit_published_payload(app, kind, lambda p: p.update(section_label=""))
        hide(app, kind, "section_label")
    stored = json.loads(
        next(
            row for row in _rows(app) if row["kind"] == kind
        )["published"]
    )["section_label"]
    tags = parse(band_markup(render_public(app, V2_TEMPLATE), kind))
    anchor = ANCHORS[kind]
    tablist = next(a for _t, a, _up in tags if a.get("role") == "tablist")
    labels = [a for _t, a, _up in tags if a.get("data-field") == "section_label"]

    if case == "label-on":
        assert labels and labels[0].get("id") == f"{anchor}-label"
        assert tablist.get("aria-labelledby") == f"{anchor}-label"
        assert "aria-label" not in tablist
    elif case == "label-off":
        assert labels == []
        assert stored
        assert tablist.get("aria-label") == stored
        assert "aria-labelledby" not in tablist
    else:
        assert labels == []
        assert "aria-label" not in tablist
        assert "aria-labelledby" not in tablist


def _rows(app):
    conn = database.connect(app.config["DATABASE"])
    try:
        return conn.execute("SELECT kind, published FROM sections").fetchall()
    finally:
        conn.close()


def test_layout_keys_not_on_hero_or_contact(app):
    """hero and yhteydenotto are not split bands: whatever layout keys an
    API client stores on them, their markup — and the page — is unchanged,
    and no switch script is loaded for them.

    Planted defect this catches: the layout filter applied in the hero
    macro."""
    baseline = render_public(app, V2_TEMPLATE)
    for kind in ("hero", "yhteydenotto"):
        edit_published_payload(
            app,
            kind,
            lambda p: p.update(layout_desktop="full", layout_phone="tabs"),
        )
    assert render_public(app, V2_TEMPLATE) == baseline


# --- block mode (LLM-COP-106) ------------------------------------------------
#
# A section whose `blocks` is a list draws those blocks in that order; one
# whose `blocks` is null draws the built-in body, byte for byte. The helpers
# below take the template, so tests/test_page.py asks every question of V1
# with the same code, as LLM-COP-80's fences do.


BLOCK_KINDS = tuple(DEFAULT_ORDER)

# The inline switch each section macro carries (app/templates/page.html's
# note under service_card). The `else` must be followed at once by the
# built-in body and the `endif` must follow it at once: any byte between them
# would be a byte a null section serves that it did not serve before.
BLOCK_OPEN = re.compile(
    r"\{% if p\.blocks is block_list %\}\{\{ [^{}]+ \}\}\{% else %\}(?=[<{])"
)
BLOCK_CLOSE = re.compile(r"(?<=[>}])\{% endif %\}\{# end of the built-in body #\}")


# Where each template's block-mode definitions begin and end, and the
# built-in bytes that follow them (what followed the macro before them at
# 348e73e, before LLM-COP-106).
BLOCK_DEFINITIONS = {
    V1_TEMPLATE: ('{% import "_blocks.html" as blocks %}',
                  "{% macro block_body(", "\n\n{% macro hero(p, sid='') -%}"),
    V2_TEMPLATE: ('{% import "_blocks.html" as blocks %}',
                  "{% macro prose_blocks(", "\n\n{# ---- hero: v2-cp-hero"),
}


def field(name):
    return {"type": "field", "name": name}


def set_blocks(app, kind, blocks, **extra):
    edit_published_payload(app, kind, lambda p: p.update(blocks=blocks, **extra))


def without_block_mode(app, template):
    """The template's source with every block-mode switch taken out — the
    built-in bodies alone, which is what the file held before LLM-COP-106."""
    source, _filename, _uptodate = app.jinja_env.loader.get_source(
        app.jinja_env, template
    )
    assert len(BLOCK_OPEN.findall(source)) == len(BLOCK_KINDS), template
    assert len(BLOCK_CLOSE.findall(source)) == len(BLOCK_KINDS), template
    source = BLOCK_CLOSE.sub("", BLOCK_OPEN.sub("", source))

    # The block-mode definitions sit at the top level, between two built-in
    # tags: from the _blocks.html import to the end of the last block-mode
    # macro. They must touch the built-in bytes on both sides and render to
    # nothing on their own, so a stray byte anywhere in or around them — the
    # one place this unit adds bytes outside a wrapper — fails here.
    first, last, after = BLOCK_DEFINITIONS[template]
    start = source.index(first)
    end = source.index("{%- endmacro %}", source.index(last)) + len("{%- endmacro %}")
    assert source[:start].endswith("{%- endmacro %}"), template
    assert source[end:].startswith(after), template
    assert app.jinja_env.from_string(source[start:end]).render() == "", template
    return source[:start] + source[end:]


def render_built_in(app, template):
    """render_public, with the block-mode switches taken out of TEMPLATE."""
    source = without_block_mode(app, template)
    with app.test_request_context("/"):
        conn = database.connect(app.config["DATABASE"])
        try:
            context = dict(
                sections=visible_sections(conn),
                nav_labels=NAV_LABELS,
                anchors=ANCHORS,
                **site_chrome(conn),
                **contact_dialog_copy(conn),
            )
        finally:
            conn.close()
        return render_template_string(source, **context)


def assert_null_blocks_render_byte_identical(app, template):
    """For `blocks: null` (and for a payload with no `blocks` key) every
    section serves exactly the bytes of its built-in body: equal to the same
    template with the block-mode switches removed, in the seeded state, with
    switches off, with pictures and layouts set, with the form off."""
    for kind in BLOCK_KINDS:
        assert dict(SEED_SECTIONS)[kind]["blocks"] is None, kind
    assert render_public(app, template) == render_built_in(app, template)

    hide(app, "hero", "kicker", "services_label")
    hide(app, "tietoa", "facts")
    hide(app, "yhteydenotto", "phone", "send_label")
    give_pictures(app, "palvelut", "sijainti")
    set_layout(app, "tietoa", desktop="full", phone="tabs")
    set_layout(app, "palvelut", desktop="right", phone="tabs")
    edit_published_payload(app, "yhteydenotto", lambda p: p.update(form_off="off"))
    assert render_public(app, template) == render_built_in(app, template)

    for kind in BLOCK_KINDS:
        edit_published_payload(app, kind, lambda p: p.pop("blocks"))
    assert render_public(app, template) == render_built_in(app, template)


def bound_order(markup):
    """The field names bound in MARKUP, in document order."""
    return [name for _sid, name in BINDING.findall(markup)]


def assert_blocks_render_in_stored_order(app, template):
    """Every kind, its elements in the reverse of today's order: the bound
    elements come out in that order, with the same section id; and new blocks
    come out in theirs."""
    before = render_public(app, template)
    for kind in BLOCK_KINDS:
        set_blocks(app, kind, [field(n) for n in reversed(DEFAULT_ORDER[kind])])
    html = render_public(app, template)
    for kind in BLOCK_KINDS:
        sid = section_id(before, kind)
        markup = band_markup(html, kind)
        drawn = bound_order(markup)
        assert drawn, kind
        expected = [n for n in reversed(DEFAULT_ORDER[kind]) if n in drawn]
        # The label keeps its built-in place (see the test below), so the
        # order is asked of the rest.
        assert [n for n in drawn if n != "section_label"] == [
            n for n in expected if n != "section_label"
        ], kind
        assert set(BINDING.findall(markup)) == {(sid, n) for n in drawn}, kind

    set_blocks(app, "palvelut", [
        {"type": "list", "items": ["Kolmas lohko"]},
        {"type": "text", "text": "Toinen lohko"},
        {"type": "heading", "text": "Ensimmäinen lohko"},
        field("more_label"),
    ])
    markup = band_markup(render_public(app, template), "palvelut")
    positions = [markup.index(s) for s in (
        "Kolmas lohko", "Toinen lohko", "Ensimmäinen lohko", 'data-field="more_label"'
    )]
    assert positions == sorted(positions), positions


def assert_section_label_keeps_its_place(app, template, kind):
    """The label placed LAST is still drawn before the content; deleted from
    the list it is gone."""
    rest = [field(n) for n in DEFAULT_ORDER[kind] if n != "section_label"]
    set_blocks(app, kind, rest + [field("section_label")])
    markup = band_markup(render_public(app, template), kind)
    label = markup.index('data-field="section_label"')
    first = min(markup.index(f'data-field="{b["name"]}"') for b in rest
                if f'data-field="{b["name"]}"' in markup)
    assert label < first, kind
    if template == V2_TEMPLATE:
        copy_at = markup.index('class="v2-band-copy"')
        assert label < copy_at, kind
        for tag, attrs, above in parse(markup):
            if attrs.get("data-field") == "section_label":
                assert not any("v2-band-copy" in a.get("class", "") for a in above)

    set_blocks(app, kind, rest)
    markup = band_markup(render_public(app, template), kind)
    assert 'data-field="section_label"' not in markup, kind
    assert 'data-field="' in markup, kind


NEW_BLOCKS = [
    {"type": "heading", "text": "Uusi otsikko"},
    {"type": "text", "text": "<p>Uusi teksti</p>"},
    {"type": "list", "items": ["Uusi kohta"]},
    {"type": "button", "text": "Uusi painike", "target": "url",
     "href": "https://example.fi/"},
    {"type": "link", "text": "Uusi linkki", "href": "https://example.fi/a"},
    {"type": "picture", "image": "d" * 64, "alt": "Uusi kuva"},
    {"type": "phone", "text": "040 123 4567"},
    {"type": "email", "text": "uusi@example.fi"},
]


def assert_binding_fence_holds_in_block_mode(app):
    """tests/test_page_v2.py's set equality, over a block-mode store."""
    for kind in BLOCK_KINDS:
        set_blocks(app, kind, NEW_BLOCKS[:3] + [
            field(n) for n in reversed(DEFAULT_ORDER[kind])
        ] + NEW_BLOCKS[3:])
    v1 = bindings(render_public(app, V1_TEMPLATE))
    v2 = bindings(render_public(app, V2_TEMPLATE))
    assert v1
    assert v1 == v2, sorted(v1 ^ v2)


def assert_deleted_element_absent_but_kept(app, template):
    """An element missing from the list is not in the document, and its key
    still holds its text."""
    marker = "Poistettu otsikko pysyy tallessa"
    edit_published_payload(app, "hero", lambda p: p.update(title=marker))
    set_blocks(app, "hero", [field(n) for n in DEFAULT_ORDER["hero"] if n != "title"])
    html = render_public(app, template)
    assert 'data-field="title"' not in html
    assert marker not in html
    assert 'data-field="kicker"' in html
    conn = database.connect(app.config["DATABASE"])
    try:
        row = conn.execute(
            "SELECT published FROM sections WHERE kind = 'hero'"
        ).fetchone()
    finally:
        conn.close()
    assert json.loads(row["published"])["title"] == marker


def assert_contact_button_block_absent_when_form_off(app, template):
    """A `contact` button is absent while the form is off; a `url` one stays."""
    set_blocks(app, "palvelut", [
        {"type": "button", "text": "Avaa lomake", "target": "contact", "href": ""},
        {"type": "button", "text": "Verkkosivu", "target": "url",
         "href": "https://example.fi/"},
    ])
    on = band_markup(render_public(app, template), "palvelut")
    assert "Avaa lomake" in on and "Verkkosivu" in on
    assert re.search(r'<button type="button" class="button primary cta-contact[^"]*">Avaa lomake</button>', on)
    edit_published_payload(app, "yhteydenotto", lambda p: p.update(form_off="off"))
    off = band_markup(render_public(app, template), "palvelut")
    assert "Avaa lomake" not in off
    assert "Verkkosivu" in off


def assert_hidden_switch_hides_field_blocks(app, template):
    """A field block named in `hidden` is absent (LLM-COP-101, Q2)."""
    for kind in BLOCK_KINDS:
        set_blocks(app, kind, [field(n) for n in DEFAULT_ORDER[kind]])
    hide(app, "tietoa", "nostolause")
    hide(app, "yhteydenotto", "phone")
    html = render_public(app, template)
    assert 'data-field="nostolause"' not in html
    assert 'data-field="phone"' not in html
    assert 'data-field="leipäteksti"' in html
    assert 'data-field="email"' in html


def assert_button_block_href_per_target(app, template):
    """section -> "#<anchor>", phone -> tel: only for a number, email ->
    mailto:, url as stored, contact -> a .cta-contact button, no href."""
    set_blocks(app, "palvelut", [
        {"type": "button", "text": "Osioon", "target": "section", "href": "vastaanottoajat"},
        {"type": "button", "text": "Soittoon", "target": "phone", "href": "040 123 4567"},
        {"type": "button", "text": "Ei numero", "target": "phone", "href": "arkisin"},
        {"type": "button", "text": "Postiin", "target": "email", "href": "a@example.fi"},
        {"type": "button", "text": "Verkkoon", "target": "url", "href": "https://example.fi/x"},
        {"type": "button", "text": "Lomakkeeseen", "target": "contact", "href": ""},
    ])
    markup = band_markup(render_public(app, template), "palvelut")
    links = re.findall(
        r'<a class="button secondary[^"]*"(?: href="([^"]*)")?>([^<]*)</a>', markup
    )
    assert {text: href for href, text in links} == {
        "Osioon": "#vastaanotto",
        "Soittoon": "tel:0401234567",
        "Ei numero": "",
        "Postiin": "mailto:a@example.fi",
        "Verkkoon": "https://example.fi/x",
    }
    contact = re.search(r"<button [^>]*>Lomakkeeseen</button>", markup).group(0)
    assert "cta-contact" in contact and "href" not in contact


def assert_unset_address_block_draws_nothing(app, template):
    """A link and a section, an email and a url button with href "" draw no
    element; the blocks around them draw; with an address they draw."""
    def blocks(href, section, email):
        return [
            {"type": "heading", "text": "Ennen"},
            {"type": "link", "text": "Linkki", "href": href},
            {"type": "button", "text": "Osio", "target": "section", "href": section},
            {"type": "button", "text": "Posti", "target": "email", "href": email},
            {"type": "button", "text": "Verkko", "target": "url", "href": href},
            {"type": "heading", "text": "Jälkeen"},
        ]
    set_blocks(app, "palvelut", blocks("", "", ""))
    markup = band_markup(render_public(app, template), "palvelut")
    assert "Ennen" in markup and "Jälkeen" in markup
    for text in (">Linkki<", ">Osio<", ">Posti<", ">Verkko<"):
        assert text not in markup, text
    for href in ('href=""', 'href="#"', 'href="mailto:"'):
        assert href not in markup, href
    assert "cta-row" not in markup

    set_blocks(app, "palvelut", blocks("https://example.fi/", "tietoa", "a@example.fi"))
    markup = band_markup(render_public(app, template), "palvelut")
    for text in (">Linkki<", ">Osio<", ">Posti<", ">Verkko<"):
        assert text in markup, text


def assert_new_blocks_unbound(app, template):
    """No new-type block carries data-field."""
    set_blocks(app, "palvelut", NEW_BLOCKS)
    markup = band_markup(render_public(app, template), "palvelut")
    for block in NEW_BLOCKS:
        text = block.get("text") or block.get("alt") or block["items"][0]
        assert text.replace("<p>", "").replace("</p>", "") in markup, block
    assert "data-field" not in markup


def test_null_blocks_renders_byte_identical(app):
    """LLM-COP-106: an untouched section moves no byte on V2. Planted defects
    this catches: the wrapper written with a newline after its `else`; a
    newline between the built-in macro before the block-mode definitions and
    their import."""
    assert_null_blocks_render_byte_identical(app, V2_TEMPLATE)


def test_blocks_render_in_stored_order(app):
    """LLM-COP-106, V2. Planted defect this catches: DEFAULT_ORDER iterated
    instead of p.blocks (one plant per family: field blocks, new blocks)."""
    assert_blocks_render_in_stored_order(app, V2_TEMPLATE)


@pytest.mark.parametrize("kind", ["tietoa", "palvelut"])
def test_section_label_keeps_its_place(app, kind):
    """LLM-COP-106, V2: the label stays above, and outside, .v2-band-copy.
    Planted defect this catches: the label drawn in the block loop."""
    assert_section_label_keeps_its_place(app, V2_TEMPLATE, kind)


def test_binding_fence_holds_in_block_mode(app):
    """LLM-COP-106: V1 and V2 bind the same pairs in block mode. Planted
    defect this catches: a field block macro in V2 only."""
    assert_binding_fence_holds_in_block_mode(app)


def test_deleted_element_is_absent_but_kept(app):
    """LLM-COP-106 (Q2), V2. Planted defect this catches: falling back to
    the built-in body when an element is missing."""
    assert_deleted_element_absent_but_kept(app, V2_TEMPLATE)


def test_contact_button_block_absent_when_form_off(app):
    assert_contact_button_block_absent_when_form_off(app, V2_TEMPLATE)


def test_hidden_switch_still_hides_field_blocks(app):
    assert_hidden_switch_hides_field_blocks(app, V2_TEMPLATE)


def test_button_block_href_per_target(app):
    assert_button_block_href_per_target(app, V2_TEMPLATE)


def test_unset_address_block_draws_nothing(app):
    """The owner's 2026-12-13 decision, V2."""
    assert_unset_address_block_draws_nothing(app, V2_TEMPLATE)


def test_new_blocks_unbound(app):
    assert_new_blocks_unbound(app, V2_TEMPLATE)


def test_v2_contact_card_one_column_in_block_mode(app):
    """LLM-COP-101 Q4: an edited contact card is ONE .v2-contact-card with
    the one-column modifier, its blocks in stored order and no
    .v2-contact-copy / .v2-contact-actions; null keeps both halves; [] draws
    no card. Planted defects this catches: block mode still wrapping the
    actions in .v2-contact-actions; the card drawn for an empty list."""
    untouched = band_markup(render_public(app, V2_TEMPLATE), "yhteydenotto")
    assert 'class="v2-contact-copy"' in untouched
    assert 'class="v2-contact-actions"' in untouched
    assert "v2-contact-card-single" not in untouched

    order = ["email", "phone", "send_label", "caveat", "body", "section_label"]
    set_blocks(app, "yhteydenotto", [{"type": "heading", "text": "Kerro"}]
               + [field(n) for n in order])
    card = band_markup(render_public(app, V2_TEMPLATE), "yhteydenotto")
    assert card.count('class="v2-contact-card v2-contact-card-single"') == 1
    assert "v2-contact-copy" not in card
    assert "v2-contact-actions" not in card
    drawn = bound_order(card)
    assert drawn[0] == "section_label"
    assert drawn[1:] == [n for n in order if n != "section_label"]
    assert card.index("section_label") < card.index("Kerro") < card.index('data-field="email"')

    set_blocks(app, "yhteydenotto", [])
    card = band_markup(render_public(app, V2_TEMPLATE), "yhteydenotto")
    assert "v2-contact-card" not in card
    assert f'id="{ANCHORS["yhteydenotto"]}"' in card


def test_phone_email_block_look_per_skin_v2(app):
    """LLM-COP-106, V2: a phone block is an outlined button reading
    `Soita <number>`; an email block a plain mailto: line."""
    set_blocks(app, "palvelut", [
        {"type": "phone", "text": "040 123 4567"},
        {"type": "email", "text": "a@example.fi"},
    ])
    markup = band_markup(render_public(app, V2_TEMPLATE), "palvelut")
    assert re.search(
        r'<a class="button secondary v2-block-phone" href="tel:0401234567">'
        r"Soita 040 123 4567</a>", markup)
    assert '<a href="mailto:a@example.fi">a@example.fi</a>' in markup
    assert "Puhelin" not in markup and "Sähköposti" not in markup


def test_phone_email_share_one_reach_row_v2(app):
    """LLM-COP-115 test 3, V2: in the hero a phone block and an email block
    sit in one .v2-block-reach row. Planted defect this catches: page_v2.html's
    hero flow call passing False for `reach`."""
    set_blocks(app, "hero", [
        {"type": "phone", "text": "040 123 4567"},
        {"type": "email", "text": "a@example.fi"},
    ])
    rows = re.findall(r'<div class="v2-block-reach">(.*?)</div>',
                      band_markup(render_public(app, V2_TEMPLATE), "hero"), re.DOTALL)
    assert len(rows) == 1, rows
    assert "v2-block-phone" in rows[0] and "v2-block-email" in rows[0]


def test_split_band_blocks_in_text_half(app):
    """Every block of a split band sits inside .v2-band-copy; the picture half
    is the built-in one; Välilehdet is still drawn. Planted defect this
    catches: blocks emitted after .v2-band-copy closes."""
    give_pictures(app, "palvelut")
    set_layout(app, "palvelut", phone="tabs")
    media = re.search(r'<div class="v2-band-media".*?</div></div>',
                      band_markup(render_public(app, V2_TEMPLATE), "palvelut"), re.DOTALL).group(0)
    set_blocks(app, "palvelut", [field("section_label"), field("image")] + NEW_BLOCKS
               + [field("services")])
    markup = band_markup(render_public(app, V2_TEMPLATE), "palvelut")
    assert media in markup
    assert 'role="tablist"' in markup
    texts = {"Uusi otsikko", "Uusi teksti", "Uusi kohta", "Uusi painike",
             "Uusi linkki", "Soita 040 123 4567", "uusi@example.fi"}
    inside = 0
    for tag, attrs, above in parse(markup):
        cls = attrs.get("class", "")
        if "v2-block-" in cls or "v2-service-list" in cls:
            assert any("v2-band-copy" in a.get("class", "") for a in above), cls
            inside += 1
    assert inside >= len(NEW_BLOCKS)
    copy_start = markup.index('class="v2-band-copy"')
    for text in texts:
        assert markup.index(text) > copy_start, text


EMPTY_BLOCKS = [
    {"type": "heading", "text": " "},
    {"type": "text", "text": "<p></p>"},
    {"type": "list", "items": []},
    {"type": "list", "items": ["", " "]},
    {"type": "button", "text": "", "target": "url", "href": "https://example.fi/"},
    {"type": "button", "text": "Soita nyt", "target": "phone", "href": ""},
    {"type": "link", "text": "", "href": "https://example.fi/"},
    {"type": "phone", "text": ""},
    {"type": "email", "text": ""},
]


def assert_empty_block_draws_nothing(app, template):
    """A new block whose own content is empty draws no element — no empty
    heading, text or list, no nameless link or button, no phone button with
    no number, no caption over nothing — while the blocks around it draw."""
    around = [{"type": "heading", "text": "Ennen"}]
    set_blocks(app, "yhteydenotto", around + EMPTY_BLOCKS + [
        {"type": "heading", "text": "Jälkeen"}])
    markup = band_markup(render_public(app, template), "yhteydenotto")
    assert "Ennen" in markup and "Jälkeen" in markup
    assert markup.count("block-heading") == 2
    for marker in ("block-text", "block-list", "block-button", "block-link",
                   "block-phone", "block-email", "Soita", "Puhelin",
                   "Sähköposti", "cta-row", "reach"):
        assert marker not in markup, marker


def test_empty_block_draws_nothing(app):
    """V2. Planted defects this catches, one per family: the heading drawn
    without its text test; the list drawn with no item; the list's blank
    items kept (`block['items']|list` for the trim-and-drop); the phone
    button drawn with an empty href; the phone block drawn with no number."""
    assert_empty_block_draws_nothing(app, V2_TEMPLATE)


# The inks of the dark contact card, per skin: the rule each stylesheet must
# carry so that a link — a rich-text one included — and the filled opener are
# not drawn in an accent walked for the light surfaces (LLM-COP-106).
CARD_INKS = {
    V1_TEMPLATE: ("style.css", "block-card", [
        (".block-card a:not(.button)", "color", "var(--paper)"),
        (".block-card .button.primary", "box-shadow", "0 0 0 1px var(--paper)"),
    ]),
    V2_TEMPLATE: ("style-v2.css", "v2-contact-card", [
        (".v2-contact-card .v2-block-text a", "color", "var(--v2-rust-fg-navy)"),
        (".v2-contact-card .button.primary", "box-shadow",
         "0 0 0 1px var(--v2-rust-ring-navy)"),
    ]),
}


def assert_card_inks(app, template):
    """An edited contact section in its default order, plus a text block
    holding a link, draws the link and the filled send button on the card;
    and the stylesheet paints both for the card's ground."""
    sheet, card_class, expected = CARD_INKS[template]
    set_blocks(app, "yhteydenotto", [
        {"type": "text", "text": '<p>Lue <a href="https://example.fi/">ohjeet</a> ensin.</p>'},
    ] + [field(n) for n in DEFAULT_ORDER["yhteydenotto"]])
    markup = band_markup(render_public(app, template), "yhteydenotto")
    seen = set()
    for tag, attrs, above in parse(markup):
        on_card = any(card_class in a.get("class", "").split() for a in above)
        if tag == "a" and attrs.get("href") == "https://example.fi/":
            assert on_card
            seen.add("link")
        if attrs.get("data-field") == "send_label":
            assert on_card and "primary" in attrs["class"].split()
            seen.add("send")
    assert seen == {"link", "send"}, seen

    rules = _rules((Path(app.static_folder) / sheet).read_text(encoding="utf-8"))
    for selector, prop, value in expected:
        found = [v for at, selectors, body in rules if not at and selector in selectors
                 for p, v in _declarations(body) if p == prop]
        assert found and found[-1] == value, (selector, found)


def test_contact_card_inks_on_its_dark_ground(app):
    """V2: a link inside a text block on the navy card takes the navy-walked
    ink. Planted defect this catches: the `.v2-contact-card .v2-block-text a`
    selector dropped, which leaves it --v2-rust-fg at 2.2:1."""
    assert_card_inks(app, V2_TEMPLATE)


# --- LLM-COP-129: the section's text alignment -------------------------------
# The questions are asked of both looks; tests/test_page.py asks them of
# page.html with the same helpers.

ALIGN_VALUES = [value for value, _label in TEXT_ALIGN_CHOICES if value]
# Every piece LLM-COP-129 wrote into a public template: the helper's
# definition, its call on each section tag, and the prose band's `align`
# argument. Counted per template below, so a strip that matched nothing
# cannot pass as "no byte moved".
ALIGN_DEFINITION = re.compile(
    r"\{#\n\n  The section's text alignment \(LLM-COP-129\).*?"
    r"\{% macro align_class\(p\) %\}.*?\{% endmacro %\}",
    re.DOTALL,
)
ALIGN_PIECES = re.compile(
    r"\{\{ align_class\(p\) \}\}|\{\{ align \}\}|, align_class\(p\)(?=\) %\})|, align=''(?=\) -%\})"
)
ALIGN_PIECE_COUNTS = {V1_TEMPLATE: 6, V2_TEMPLATE: 10}
SECTION_TAG = re.compile(
    r'<section id="[^"]*" class="([^"]*)" data-section="\d+" data-kind="([^"]+)"'
)


def without_alignment(app, template):
    """TEMPLATE's source with LLM-COP-129's pieces taken out — the file as
    it stood before the alignment existed."""
    source, _filename, _uptodate = app.jinja_env.loader.get_source(
        app.jinja_env, template
    )
    assert len(ALIGN_DEFINITION.findall(source)) == 1, template
    source = ALIGN_DEFINITION.sub("", source)
    assert len(ALIGN_PIECES.findall(source)) == ALIGN_PIECE_COUNTS[template], template
    return ALIGN_PIECES.sub("", source)


def render_unaligned(app, template):
    """render_public, with the alignment taken out of TEMPLATE."""
    source = without_alignment(app, template)
    with app.test_request_context("/"):
        conn = database.connect(app.config["DATABASE"])
        try:
            context = dict(
                sections=visible_sections(conn),
                nav_labels=NAV_LABELS,
                anchors=ANCHORS,
                **site_chrome(conn),
                **contact_dialog_copy(conn),
            )
        finally:
            conn.close()
        return render_template_string(source, **context)


def set_align(app, kind, value):
    edit_published_payload(app, kind, lambda p: p.update(text_align=value))


def section_classes(html):
    """Each section tag's class tokens, keyed by kind."""
    return {kind: cls.split() for cls, kind in SECTION_TAG.findall(html)}


def align_tokens(classes):
    return [token for token in classes if token.startswith("align-")]


def assert_untouched_page_bytes_unchanged_by_alignment(app, template):
    """With "" (Oletus) everywhere the page is byte for byte the template
    without the alignment: seeded, with pictures and the phone switch, and
    with every section frozen into a block list; and so is a stored value
    the vocabulary does not know."""
    for kind in BLOCK_KINDS:
        assert dict(SEED_SECTIONS)[kind]["text_align"] == "", kind
    seeded = render_public(app, template)
    assert seeded == render_unaligned(app, template)
    assert "align-" not in "".join(cls for cls, _kind in SECTION_TAG.findall(seeded))

    give_pictures(app, "palvelut", "sijainti")
    set_layout(app, "palvelut", desktop="right", phone="tabs")
    assert render_public(app, template) == render_unaligned(app, template)

    for kind in BLOCK_KINDS:
        set_blocks(app, kind, [field(n) for n in DEFAULT_ORDER[kind]])
    assert render_public(app, template) == render_unaligned(app, template)

    for kind, value in zip(BLOCK_KINDS, ("bogus", "Center", "left ", " ", "align", "justified")):
        set_align(app, kind, value)
    assert render_public(app, template) == render_unaligned(app, template)


def assert_alignment_reaches_section_tag(app, template, kind, value):
    """KIND stored VALUE carries exactly `align-VALUE` on its section tag,
    with its built-in body and with a block list, and no other section
    carries any alignment class."""
    set_align(app, kind, value)
    for body in ("built-in", "blocks"):
        if body == "blocks":
            set_blocks(app, kind, [field(n) for n in DEFAULT_ORDER[kind]]
                       + [{"type": "heading", "text": "Otsikko"}])
        classes = section_classes(render_public(app, template))
        assert set(classes) == set(BLOCK_KINDS), (body, sorted(classes))
        for other, tokens in classes.items():
            expected = [f"align-{value}"] if other == kind else []
            assert align_tokens(tokens) == expected, (body, other, tokens)


def test_untouched_page_bytes_unchanged_by_alignment(app):
    """LLM-COP-129, V2: Oletus adds no byte. Planted defect this catches: a
    class token emitted for "" (the helper's `if` dropped)."""
    assert_untouched_page_bytes_unchanged_by_alignment(app, V2_TEMPLATE)


@pytest.mark.parametrize("value", ALIGN_VALUES)
@pytest.mark.parametrize("kind", BLOCK_KINDS)
def test_each_alignment_reaches_every_section_tag(app, kind, value):
    """LLM-COP-129, V2: every kind's tag, built-in and block-mode, the
    picture-less prose band included. Planted defect this catches: the
    helper dropped from the built-in tietoa tag."""
    assert_alignment_reaches_section_tag(app, V2_TEMPLATE, kind, value)


@pytest.mark.parametrize("kind", ["palvelut", "sijainti"])
def test_alignment_reaches_a_band_with_a_picture(app, kind):
    """LLM-COP-129, V2: a prose kind with a picture draws the split band,
    and the class rides on it too."""
    give_pictures(app, kind)
    set_align(app, kind, "right")
    classes = section_classes(render_public(app, V2_TEMPLATE))[kind]
    assert "v2-band-prose" not in classes, classes
    assert align_tokens(classes) == ["align-right"], classes


# The stylesheets' side. Selectors are read whole: _rules splits a prelude
# on every comma, which cuts an `:is(...)` list apart, so each rule's
# selectors are joined back before a token is looked for.
ALIGN_SHEETS = ("style.css", "style-v2.css")
PHONE = "@media (max-width: 720px)"
# Kept as they are under every choice (LLM-COP-121, Q3): no alignment rule
# may name them, and each keeps its own text-align.
KEPT_SELECTORS = (r"\.fact-card(?![\w-])", r"\.v2-fact-cards\s+li\b",
                  r"\.block-list(?![\w-])", r"\.v2-block-list(?![\w-])")
KEPT_OWN_LEFT = {
    "style.css": (".fact-card", ".contact-form", ".block-list"),
    "style-v2.css": (".v2-fact-cards", ".v2-block-list", ".v2-contact-form",
                     ".v2-service-list"),
}


def sheet_rules(app, sheet):
    rules = _rules((Path(app.static_folder) / sheet).read_text(encoding="utf-8"))
    return [(at, ", ".join(selectors), _declarations(body)) for at, selectors, body in rules]


@pytest.mark.parametrize("sheet", ALIGN_SHEETS)
def test_alignment_rules_per_look(app, sheet):
    """LLM-COP-129: each look draws all four choices; inside the 720px
    block Tasattu is Vasen — every paragraph rule that justifies on a PC has
    its twin there setting `left`, and nothing on a phone justifies; no
    alignment rule names what keeps its look, and each of those sets its
    own `text-align: left`. Planted defect this catches: the phone override
    missing from the 720px block (one plant per stylesheet)."""
    rules = sheet_rules(app, sheet)
    aligned = [r for r in rules if re.search(r"\.align-[a-z]+\b", r[1])]
    for value in ALIGN_VALUES:
        token = re.compile(rf"\.align-{value}\b")
        assert any(not at and token.search(sel) for at, sel, _d in aligned), value

    justified = [sel for at, sel, decls in aligned
                 if not at and ("text-align", "justify") in decls]
    assert justified, sheet
    phone = [(sel, decls) for at, sel, decls in aligned if PHONE in at]
    for selector in justified:
        assert (selector, ("text-align", "left")) in [
            (sel, d) for sel, decls in phone for d in decls
        ], selector
    for at, sel, decls in rules:
        if PHONE in at:
            assert ("text-align", "justify") not in decls, sel

    for _at, sel, _decls in aligned:
        for kept in KEPT_SELECTORS:
            assert not re.search(kept, sel), (kept, sel)
    for selector in KEPT_OWN_LEFT[sheet]:
        own = [decls for at, sel, decls in rules if not at and sel == selector]
        assert any(("text-align", "left") in decls for decls in own), selector


# --- LLM-COP-154: the pictures are elements -------------------------------
#
# The helpers are asked of both looks; tests/test_page.py imports them for
# V1, as it does the LLM-COP-80 and LLM-COP-106 ones above.

PICTURE_OF = {
    "hero": "portrait",
    "tietoa": "image",
    "palvelut": "image",
    "vastaanottoajat": "image",
    "sijainti": "image",
}


def run_migration_21(app):
    conn = database.connect(app.config["DATABASE"])
    try:
        database._migration_21(conn)
        conn.commit()
    finally:
        conn.close()


# Where each look draws its picture on an untouched (seeded) page: the bytes
# the build before LLM-COP-154 served, from the section tag to the element
# after the picture. Literal, so the picture cannot have moved or changed a
# byte unnoticed; {sid} is the section's id.
UNTOUCHED_PICTURE = {
    V1_TEMPLATE: ("hero", (
        '<section id="hero" class="hero" data-section="{sid}" data-kind="hero">\n'
        '  <div class="portrait">\n    \n'
        '    <span class="portrait-icon" aria-hidden="true">&#128100;</span>\n'
        '    <span class="portrait-label desktop-only">Muotokuva</span>\n'
        '    <span class="portrait-label phone-only">Kuva</span>\n'
        '    <span class="portrait-browse">or browse files</span>\n    \n'
        '  </div>\n  \n'
        '  <p class="kicker" data-section="{sid}" data-field="kicker">'
    )),
    V2_TEMPLATE: ("tietoa", (
        '<section id="tietoa" class="v2-band v2-band-media-left"'
        ' data-section="{sid}" data-kind="tietoa">\n'
        '  <div class="v2-band-media"><div class="portrait circle">\n'
        '  <span class="portrait-icon" aria-hidden="true">&#128247;</span>\n'
        '  <span class="portrait-label">Muotokuva</span>\n'
        '  <span class="portrait-browse">or browse files</span>\n'
        '</div></div>\n'
        '  <p class="section-kicker v2-section-label about-kicker"'
        ' data-section="{sid}" data-field="section_label">'
    )),
}


def assert_untouched_pages_byte_identical(app, template):
    """LLM-COP-154 acceptance 4: a seeded site, every `blocks` null, draws
    its picture where and as it did, and _migration_21 changes no byte of
    it."""
    for kind in BLOCK_KINDS:
        assert dict(SEED_SECTIONS)[kind]["blocks"] is None, kind
    before = render_public(app, template)
    kind, expected = UNTOUCHED_PICTURE[template]
    sid = section_id(before, kind)
    assert band_markup(before, kind).startswith(expected.format(sid=sid))
    run_migration_21(app)
    assert render_public(app, template) == before


def assert_each_look_its_own_pictures(app, template):
    """LLM-COP-154 acceptance 7: with every picture set and every list
    holding its picture's block, V1 draws only the hero's portrait and V2
    only the bands' pictures."""
    edit_published_payload(app, "hero", lambda p: p.update(portrait=DIGEST))
    give_pictures(app, *SPLIT_KINDS)
    for kind, name in PICTURE_OF.items():
        set_blocks(app, kind, [field(name)] + [
            field(n) for n in DEFAULT_ORDER[kind] if n != name
        ])
    html = render_public(app, template)
    hero = band_markup(html, "hero")
    if template == V1_TEMPLATE:
        assert len(re.findall(r'class="portrait[ "]', hero)) == 1
        assert f"/kuvat/{DIGEST}" in hero
        assert "v2-band-media" not in html
        for digest in SECTION_DIGESTS.values():
            assert digest not in html
    else:
        assert 'class="portrait' not in hero
        assert DIGEST not in html
        for kind in SPLIT_KINDS:
            band = band_markup(html, kind)
            assert band.count('class="v2-band-media"') == 1, kind
            assert f"/kuvat/{SECTION_DIGESTS[kind]}" in band, kind


def test_v2_untouched_pages_byte_identical(app):
    assert_untouched_pages_byte_identical(app, V2_TEMPLATE)


def test_v2_each_look_its_own_pictures(app):
    """Planted defect this catches: the field callback drawing the hero's
    portrait on V2."""
    assert_each_look_its_own_pictures(app, V2_TEMPLATE)


# What an edited band served before LLM-COP-154, its list holding no picture
# block yet: the picture in its own half, the blocks in the copy half. The
# bytes the build before it rendered, {sid} the section's id.
EDITED_BANDS = {
    "tietoa": (
        {"section_label": "Minusta", "nostolause": "Lause"},
        '<section id="tietoa" class="v2-band v2-band-media-left" data-section="{sid}"'
        ' data-kind="tietoa">\n'
        '  <div class="v2-band-media"><div class="portrait circle has-image">\n'
        '  <img class="portrait-image" src="/kuvat/' + SECTION_DIGESTS["tietoa"]
        + '" alt="">\n</div></div>\n'
        '  <p class="section-kicker v2-section-label about-kicker" data-section="{sid}"'
        ' data-field="section_label">Minusta</p>\n'
        '  <div class="v2-band-copy"><div class="v2-blocks"><h2 class="v2-band-heading"'
        ' data-section="{sid}" data-field="nostolause">Lause</h2></div></div>\n'
        '</section>',
    ),
    "palvelut": (
        {"section_label": "Palvelut", "more_label": "Kaikki"},
        '<section id="palvelut" class="v2-band v2-band-media-right" data-section="{sid}"'
        ' data-kind="palvelut">\n'
        '  <div class="v2-band-media"><div class="portrait circle has-image">\n'
        '  <img class="portrait-image" src="/kuvat/' + SECTION_DIGESTS["palvelut"]
        + '" alt="">\n</div></div>\n'
        '  <p class="section-kicker v2-section-label" data-section="{sid}"'
        ' data-field="section_label">Palvelut</p>\n'
        '  <div class="v2-band-copy"><div class="v2-blocks"><a class="v2-band-link'
        ' all-services" href="#palvelut" data-section="{sid}" data-field="more_label">'
        'Kaikki</a></div></div>\n'
        '</section>',
    ),
}


def test_v2_edited_band_bytes_after_migration(app):
    """LLM-COP-154 acceptance 5: an edited band, stored before the upgrade
    without a picture block, is served after _migration_21 byte for byte as
    it was, its picture still in .v2-band-media (the owner's Q3: the picture
    keeps its half until the grid places it) and the alternation unchanged.
    Planted defect this catches: flow drawing the `image` block inside
    .v2-blocks."""
    give_pictures(app, "tietoa", "palvelut")
    for kind, (texts, _expected) in EDITED_BANDS.items():
        rest = [name for name in texts if name != "section_label"]
        set_blocks(app, kind, [field("section_label")] + [field(n) for n in rest],
                   **texts)
    run_migration_21(app)
    html = render_public(app, V2_TEMPLATE)
    for kind, (_texts, expected) in EDITED_BANDS.items():
        band = band_markup(html, kind)
        band = band[:band.index("</section>") + len("</section>")]
        assert band == expected.format(sid=section_id(html, kind)), kind


def assert_picture_switch_in_both_modes(app, template):
    """LLM-COP-154 acceptance 8: a picture switched off is not drawn, in an
    untouched section and in an edited one."""
    edit_published_payload(app, "hero", lambda p: p.update(portrait=DIGEST))
    give_pictures(app, *SPLIT_KINDS)
    for mode in ("built-in", "blocks"):
        if mode == "blocks":
            for kind in PICTURE_OF:
                set_blocks(app, kind, [field(n) for n in DEFAULT_ORDER[kind]])
        for kind, name in PICTURE_OF.items():
            hide(app, kind, name)
        html = render_public(app, template)
        assert 'class="portrait' not in band_markup(html, "hero"), mode
        assert "v2-band-media" not in html, mode
        for kind in SPLIT_KINDS:
            # The text is still there: only the picture went.
            assert 'data-field="section_label"' in band_markup(html, kind), (mode, kind)
        for kind, name in PICTURE_OF.items():
            hide(app, kind)


def test_v2_picture_switch(app):
    """Planted defects this catches: the tietoa built-in half drawn whatever
    the switch; has_media ignoring the switch (the next band's side)."""
    assert_picture_switch_in_both_modes(app, V2_TEMPLATE)
    give_pictures(app, "tietoa", "palvelut")
    for blocks in (None, "edited"):
        if blocks:
            set_blocks(app, "tietoa", [field(n) for n in DEFAULT_ORDER["tietoa"]])
            set_blocks(app, "palvelut", [field(n) for n in DEFAULT_ORDER["palvelut"]])
        hide(app, "tietoa")
        assert band_classes(render_public(app, V2_TEMPLATE))["palvelut"] == (
            "v2-band-media-right"
        ), blocks
        hide(app, "tietoa", "image")
        classes = band_classes(render_public(app, V2_TEMPLATE))
        # tietoa without its picture is a band with none, and palvelut, now
        # the first band with a picture, takes the left.
        assert classes["tietoa"] == "v2-band-prose", blocks
        assert classes["palvelut"] == "v2-band-media-left", blocks
    # Deleted from an edited band's list, as switched off.
    hide(app, "tietoa")
    set_blocks(app, "tietoa", [field(n) for n in DEFAULT_ORDER["tietoa"] if n != "image"])
    classes = band_classes(render_public(app, V2_TEMPLATE))
    assert classes["tietoa"] == "v2-band-prose"
    assert classes["palvelut"] == "v2-band-media-left"
