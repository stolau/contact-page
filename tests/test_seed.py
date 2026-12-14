"""Plan step 5 — app/seed.py: neutral placeholder content, seeded once.

The trap strings are built from explicit escapes copied out of the governing
spec JSON (cp-main.about-facts, cp-main-phone.phone-hours) so no editor or
tool can silently swap an en dash (U+2013) or thin space (U+2009) for an
ASCII look-alike.

Since LLM-COP-10 the seed is a template, not a person: these tests assert its
SHAPE and that its trap typography survives, never what its copy says. A test
that pinned a seeded sentence would be re-asserting the mockup persona the
artifact removed.
"""

import json
import re

from app.fields import FIELDS
from app.sections import badge
from app.seed import seed_if_empty
from tests.conftest import PERSONA_PATTERN

EN_DASH = "–"
THIN_SPACE = " "
DURATION = f"45{EN_DASH}90 min"  # cp-main.about-section.about-facts
DAYS = f"Ma{EN_DASH}To"  # cp-main-phone.phone-vastaanotto.phone-hours
HOURS = f"9.00{THIN_SPACE}{EN_DASH}{THIN_SPACE}16.00"  # phone-hours


def _rows(conn):
    return conn.execute(
        "SELECT kind, position, state, draft, published, previous_published"
        " FROM sections ORDER BY position"
    ).fetchall()


def test_seeds_six_published_sections_in_page_order(conn):
    seed_if_empty(conn)
    rows = _rows(conn)
    assert [row["kind"] for row in rows] == [
        "hero",
        "tietoa",
        "palvelut",
        "vastaanottoajat",
        "yhteydenotto",
        "sijainti",
    ]
    assert all(row["state"] == "published" for row in rows)
    assert all(row["previous_published"] is None for row in rows)


def test_every_seeded_section_badge_reads_julkaistu(conn):
    seed_if_empty(conn)
    for row in _rows(conn):
        assert row["draft"] == row["published"]
        assert badge(row["state"], row["draft"], row["published"]) == "Julkaistu"


def test_hero_facts_are_the_four_desktop_cards(conn):
    seed_if_empty(conn)
    (published,) = conn.execute(
        "SELECT published FROM sections WHERE kind = 'hero'"
    ).fetchone()
    facts = json.loads(published)["facts"]
    assert [fact["label"] for fact in facts] == [
        "KOULUTUS",
        "KOKEMUS",
        "OSAAMINEN",
        "ASIAKKAAT",
    ]
    values = [fact["value"] for fact in facts]
    # Shape, not copy: four cards, every one filled with something the owner
    # will replace, and the first still a two-line value — .fact-value is
    # white-space: pre-line, so the newline is designed behaviour.
    assert len(values) == 4
    assert all(value.strip() for value in values)
    assert "\n" in values[0]


def test_tietoa_facts_are_labelled_pairs(conn):
    """LLM-COP-20: every tietoa fact carries its own label, so a caption is
    owner data rather than a positional guess. Key ORDER is asserted for the
    reason test_hero_carries_the_three_site_chrome_keys_last states — a stored
    item whose keys are out of declaration order is rewritten by the first
    no-op save through validate_payload, which flips the badge to Luonnos."""
    seed_if_empty(conn)
    (published,) = conn.execute(
        "SELECT published FROM sections WHERE kind = 'tietoa'"
    ).fetchone()
    facts = json.loads(published)["facts"]
    assert len(facts) == 4
    for fact in facts:
        assert isinstance(fact, dict)
        assert tuple(fact) == ("label", "value")
        assert fact["label"].strip()
        assert fact["value"].strip()
    # The one place the en-dash guarantee is anchored to a field rather than
    # to the whole stored blob. The split makes the value exactly the trap
    # string, so this is now an equality rather than a containment.
    assert facts[3]["value"] == DURATION


def test_the_seed_carries_the_three_mockup_labels(conn):
    """cp-main-edit-sections.expanded-editor draws koulutus / kokemus /
    osaaminen, and since LLM-COP-20 those three captions exist as seeded DATA
    rather than as positional guesses baked into a renderer.

    They are seeded placeholder content the owner may rename, exactly like
    every other string in this file — so this asserts they are PRESENT as
    labels, not that the product promises them. The corresponding *-label
    contains-text criteria are reported for demotion in LLM-COP-20's PR body
    and are NOT claimed satisfied by it: the label reaches the browser only as
    a <textarea>'s assigned .value. See tests/test_sectionlist.py's module
    docstring for that argument in full.

    A PREFIX equality, so it pins the three captions AND their order — the
    order the mockup draws them in — while leaving the tail free: the fourth
    pair (Tapaamiset) is the shipped "Tapaamiset 45–90 min" split at the seam
    it always had, and the list is variable length by design, so asserting the
    whole list would pin a count the spec explicitly does not promise.
    """
    seed_if_empty(conn)
    (published,) = conn.execute(
        "SELECT published FROM sections WHERE kind = 'tietoa'"
    ).fetchone()
    labels = [fact["label"] for fact in json.loads(published)["facts"]]
    assert labels[:3] == ["Koulutus", "Kokemus", "Osaaminen"]


def test_stored_json_carries_the_trap_typography_byte_exact(conn):
    seed_if_empty(conn)
    blob = "".join(
        row["published"] for row in conn.execute("SELECT published FROM sections")
    )
    assert DURATION in blob
    assert DAYS in blob
    assert HOURS in blob


def test_hero_carries_the_site_wide_keys_last(conn):
    """The site-wide keys are seeded and near the END of hero's key order, in
    the order they were introduced: LLM-COP-10's brand/page_title/footer,
    then LLM-COP-22's style. The newest key is last; nothing is ever inserted
    mid-list. Order is load-bearing — validate_payload rebuilds a payload in
    FIELDS declaration order, so a key stored out of order makes the first
    no-op save rewrite the row and flip its badge to Luonnos.

    The tail is named WHOLE on purpose: the next key has to extend this list
    deliberately rather than slip past a suffix check.

    The tail is no longer "the site-wide keys", and that is the deliberate
    part of LLM-COP-25's edit here: portrait_alt is hero CONTENT, not site
    chrome, but it sits after the chrome keys because appending is the only
    safe position for any new key of any kind. It is therefore correct that
    tests/test_sections.py's site_chrome dict equality was NOT extended with
    it — that dict names chrome, and this key is not chrome.
    """
    seed_if_empty(conn)
    (published,) = conn.execute(
        "SELECT published FROM sections WHERE kind = 'hero'"
    ).fetchone()
    payload = json.loads(published)
    assert list(payload)[-12:] == [
        "brand",
        "page_title",
        "footer",
        "style",
        "portrait_alt",
        "background",
        "background_alt",
        "color_main",
        "color_accent",
        # LLM-COP-83's switched-off elements, appended last on every kind.
        "hidden",
        # LLM-COP-105's blocks, appended last on every kind after that.
        "blocks",
        # LLM-COP-128's text alignment, appended last on every kind after
        # that.
        "text_align",
    ]
    assert all(payload[key].strip() for key in ("brand", "page_title", "footer"))
    # style is the one site-wide key seeded EMPTY: "" means "no style
    # chosen", which app/styles.py resolves to the default template.
    assert payload["style"] == ""
    # portrait_alt is seeded empty too, for a different reason: the seed ships
    # no picture, and alt text for a picture that does not exist would be an
    # invented description.
    assert payload["portrait_alt"] == ""
    # LLM-COP-30's pair, empty for both reasons at once: the seed ships no
    # background picture either, so there is neither a reference to store nor
    # anything to describe. A seeded background would also be the one thing
    # _migration_9 must never do — put a picture on a page that had none.
    assert payload["background"] == ""
    assert payload["background_alt"] == ""
    # USR-COP-2's two colours, empty for the reason style is: "" is "skin
    # default", and app/palette.py emits no <style> block at all for it — so
    # a fresh install serves the bytes it served before the keys existed.
    # Either skin's real literal here would also drop the BLANK_PUBLISHED
    # refusal from a blank hero's Näytä osio, since app/sectionlist.py
    # compares a published payload to blank_payload(kind) by value.
    assert payload["color_main"] == ""
    assert payload["color_accent"] == ""
    assert list(payload) == list(FIELDS["hero"])


def test_every_seeded_payload_carries_every_declared_key_in_order(conn):
    """The hero's `list(payload) == list(FIELDS[kind])` asked of ALL SIX
    kinds, which until LLM-COP-25 only the hero was asked.

    Two failures it catches, and the suite caught neither before. A key
    declared in FIELDS and forgotten in the seed reaches the owner as a 400
    on their FIRST SAVE of that section — validate_payload demands every
    declared key — and nothing else here would have gone red. A key seeded in
    a different order from its declaration makes that first save rewrite the
    row and flip the badge to Luonnos on a site nobody has edited.

    tests/test_fields.py already checks the converse (every seeded key is
    declared); this is the direction that was missing.
    """
    seed_if_empty(conn)
    for kind in FIELDS:
        (published, draft) = conn.execute(
            "SELECT published, draft FROM sections WHERE kind = ?", (kind,)
        ).fetchone()
        assert list(json.loads(published)) == list(FIELDS[kind]), kind
        assert list(json.loads(draft)) == list(FIELDS[kind]), kind


def test_every_editorial_band_seeds_its_picture_empty(conn):
    """LLM-COP-28's twelve keys, all of them "", asserted one by one.

    The test above already derives from FIELDS, so it would go green on a
    seed that shipped a digest, a description and the word "circle". These
    twelve lines are the deliberate edits, written the way LLM-COP-30's pair
    was written into the hero's own test above rather than left to a
    derivation that agrees with whatever the seed says.

    Each key is "" for its own reason.

    `image`: the seed ships no picture at all — hero.portrait is "" for the
    same reason — so there is no reference to store. A seeded one would also
    be a reference to a file no install has, which app/images.py would count
    as referenced and never collect.

    `image_alt`: alt text for a picture that does not exist would be an
    invented description, verbatim the reason portrait_alt is seeded empty.

    `image_shape`: "" rather than the literal "circle", and that is
    mechanical rather than tidy. app/sectionlist.py compares a published
    payload to blank_payload(kind) BY VALUE and blank_payload gives "" for
    every plain field, so a real literal here would quietly drop the
    BLANK_PUBLISHED refusal from a blank section's Näytä osio — the hazard
    hero.style and the two colours are seeded empty to avoid. app/shapes.py
    resolves "" to the circle, which is the crop the shipped stylesheet
    already drew, so the seeded page is unchanged either way.
    """
    seed_if_empty(conn)
    for kind in ("tietoa", "palvelut", "vastaanottoajat", "sijainti"):
        (published, draft) = conn.execute(
            "SELECT published, draft FROM sections WHERE kind = ?", (kind,)
        ).fetchone()
        for column, text in (("published", published), ("draft", draft)):
            payload = json.loads(text)
            assert payload["image"] == "", (kind, column)
            assert payload["image_alt"] == "", (kind, column)
            assert payload["image_shape"] == "", (kind, column)
        # And the three are the kind's LAST three keys, in this order. Said
        # here as well as in tests/test_fields.py because that file pins the
        # DECLARATION and this one pins what was actually written to the
        # store: a seed that carried them in another order would rewrite the
        # row and flip the badge on the owner's first save.
        # LLM-COP-83's `hidden`, LLM-COP-89's two layout keys,
        # LLM-COP-105's blocks and LLM-COP-128's text_align follow.
        assert list(json.loads(published))[-8:] == [
            "image",
            "image_alt",
            "image_shape",
            "hidden",
            "layout_desktop",
            "layout_phone",
            "blocks",
            "text_align",
        ], kind


def test_no_identity_string_survives_anywhere_in_the_seed(conn):
    """The standing guard for LLM-COP-10. This is a GENERIC contact page, so
    the shipped seed must name no person, practice, registration or register.
    The pattern lives in tests/conftest.py — see PERSONA_PATTERN there for why
    that is the only place in the suite allowed to spell it out."""
    seed_if_empty(conn)
    blob = "".join(
        row["published"] + row["draft"]
        for row in conn.execute("SELECT draft, published FROM sections")
    )
    assert re.findall(PERSONA_PATTERN, blob, re.IGNORECASE) == []


def test_second_seed_call_inserts_nothing(conn):
    seed_if_empty(conn)
    before = [tuple(row) for row in _rows(conn)]
    seed_if_empty(conn)
    after = [tuple(row) for row in _rows(conn)]
    assert len(before) == 6
    assert after == before


def test_the_seed_leaves_the_contact_form_on(conn):
    """LLM-COP-69: yhteydenotto.form_off is seeded "", the form on, and as
    the kind's last key. Written out rather than derived from FIELDS, so a
    seed that shipped "off" — a fresh site with no way to be contacted —
    goes red here."""
    seed_if_empty(conn)
    (published, draft) = conn.execute(
        "SELECT published, draft FROM sections WHERE kind = 'yhteydenotto'"
    ).fetchone()
    for column, text in (("published", published), ("draft", draft)):
        payload = json.loads(text)
        assert payload["form_off"] == "", column
        assert list(payload)[-6:] == [
            "notice_text",
            "notice_on",
            "form_off",
            "hidden",
            "blocks",
            "text_align",
        ], column


def test_the_seed_switches_no_element_off(conn):
    """LLM-COP-83: every kind is seeded with `hidden` [], in both columns, so
    a fresh site draws every element it drew before the switch existed. It
    is followed only by LLM-COP-89's two layout keys, both "" (today's
    look), on the four split kinds, and then by LLM-COP-105's blocks and
    LLM-COP-128's text_align. Planted defect this catches:
    a seed that names an element, which takes it off a fresh page."""
    seed_if_empty(conn)
    rows = conn.execute("SELECT kind, published, draft FROM sections").fetchall()
    assert len(rows) == 6
    for kind, published, draft in rows:
        for column, text in (("published", published), ("draft", draft)):
            payload = json.loads(text)
            assert payload["hidden"] == [], (kind, column)
            if kind in ("tietoa", "palvelut", "vastaanottoajat", "sijainti"):
                assert list(payload)[-5:] == [
                    "hidden",
                    "layout_desktop",
                    "layout_phone",
                    "blocks",
                    "text_align",
                ], (kind, column)
                assert payload["layout_desktop"] == "", (kind, column)
                assert payload["layout_phone"] == "", (kind, column)
            else:
                assert list(payload)[-3:] == [
                    "hidden",
                    "blocks",
                    "text_align",
                ], (kind, column)
