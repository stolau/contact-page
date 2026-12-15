"""Plan step 3 — app/fields.py: the field-schema module.

Includes the mechanical schema/seed cross-check: every field key every seed
payload writes must be declared, with a type, for that kind, and the seeded
value's shape must match the declared structure. This enforces the brief's
"no field type is restated anywhere else" mechanically.
"""

import pytest

from app.fields import ANCHORS, FIELD_LABELS, FIELDS, HIDEABLE, NAV_LABELS
from app.seed import SEED_SECTIONS


def test_hero_title_cap_is_exactly_60():
    assert FIELDS["hero"]["title"]["type"] == "plain"
    assert FIELDS["hero"]["title"]["cap"] == 60


def test_rich_and_plain_declarations():
    assert FIELDS["hero"]["ingress"]["type"] == "rich"
    assert FIELDS["tietoa"]["leipäteksti"]["type"] == "rich"
    assert FIELDS["hero"]["title"]["type"] == "plain"
    assert FIELDS["hero"]["kicker"]["type"] == "plain"


def test_hero_facts_is_a_list_of_label_value_pairs():
    fact = FIELDS["hero"]["facts"]
    assert fact["type"] == "list"
    assert fact["item"] == {"label": "plain", "value": "plain"}


def test_tietoa_facts_is_a_list_of_label_value_pairs():
    fact = FIELDS["tietoa"]["facts"]
    assert fact["type"] == "list"
    assert fact["item"] == {"label": "plain", "value": "plain"}


def test_style_carries_no_field_label():
    """hero.style is declared, and deliberately has no FIELD_LABELS entry.

    That absence is the whole mechanism keeping it out of the panel form: the
    form is generated from FIELDS + FIELD_LABELS and section-form.js skips
    every field with no label, the hero.portrait precedent. The style's editor
    is the panel's Ulkoasu tab, not a text input the owner could type "banana"
    into.

    Both halves are asserted. Without the first, deleting the field would pass
    this test; without the second, giving it a label would.
    """
    assert FIELDS["hero"]["style"] == {"type": "plain"}
    assert FIELD_LABELS["hero"].get("style") is None
    # The precedent, named so the shape is recognisable rather than a
    # one-off: portrait is the other declared-but-unlabelled hero field.
    assert FIELD_LABELS["hero"].get("portrait") is None
    # And LLM-COP-30's hero.background takes the same shape for the same
    # reason: it names an image slot, and the panel's Taustakuva row is its
    # bespoke control. Labelling it would draw a text input the owner could
    # type a digest into by hand.
    assert FIELD_LABELS["hero"].get("background") is None

    # LLM-COP-28's eight. Every editorial kind declares image and
    # image_shape, and neither carries a label on any of them.
    #
    # image is hero.portrait's shape: it names an image slot, so the panel's
    # generic Kuva row is its editor, and a text input would invite a
    # hand-typed digest. image_shape is hero.style's and
    # yhteydenotto.notice_on's: a constrained vocabulary app/shapes.py
    # resolves, where a free-text box is exactly the value that resolver
    # would then have to refuse. Their sibling image_alt IS labelled on all
    # four kinds — asserted in test_every_new_key_is_a_labelled_plain_field
    # — and each of the three keys is declared on all four, so this block and
    # that parametrize together account for all twelve.
    #
    # The kinds are named in a literal tuple rather than derived from FIELDS,
    # the rule NEW_FIELD_TAILS below states for itself: a derived list would
    # agree with the schema whatever the schema said.
    for kind in ("tietoa", "palvelut", "vastaanottoajat", "sijainti"):
        assert FIELDS[kind]["image"] == {"type": "plain"}, kind
        assert FIELD_LABELS[kind].get("image") is None, kind
        assert FIELDS[kind]["image_shape"] == {"type": "plain"}, kind
        assert FIELD_LABELS[kind].get("image_shape") is None, kind
    # And USR-COP-2's two colours, the same shape a third time. Labelling
    # either would draw a plain text input the owner could type "red" — or a
    # closing </style> — into, which is exactly the value app/palette.py's
    # whitelist exists to reject. Their editor is the Ulkoasu tab's
    # <input type="color">, which can emit nothing but #rrggbb.
    assert FIELD_LABELS["hero"].get("color_main") is None
    assert FIELD_LABELS["hero"].get("color_accent") is None
    # USR-COP-4's yhteydenotto.notice_on is the FIRST unlabelled key outside
    # the hero, which is why it is worth its own sentence rather than one
    # more line above. Same shape, same reason: it is a flag with a
    # constrained vocabulary ("on", or not shown), resolved in Python by
    # app/notice.py, and labelling it would draw a text input the owner
    # could type "kyllä" into — a value that would silently mean off. Its
    # editor is the panel's Ilmoitus row. Its sibling notice_text IS
    # labelled and IS drawn: that one is the owner's sentence.
    assert FIELDS["yhteydenotto"]["notice_on"] == {"type": "plain"}
    assert FIELD_LABELS["yhteydenotto"].get("notice_on") is None
    # LLM-COP-69's form_off, the contact-form switch: the same shape a
    # second time on this kind. Labelling it would draw a text box whose
    # every value but exactly "off" means on.
    assert FIELDS["yhteydenotto"]["form_off"] == {"type": "plain"}
    assert FIELD_LABELS["yhteydenotto"].get("form_off") is None


    # LLM-COP-25 appended a THIRD unlabelled-key candidate and deliberately
    # did not take it: hero.portrait_alt is declared AND labelled, because it
    # renders as an <img> alt attribute — no text node, so no in-place
    # editor — and the generated panel form is therefore its only editor.
    # LLM-COP-30's background_alt is the same shape again. Asserted here so
    # the two shapes stay distinguishable: portrait, background and style
    # have bespoke controls, the two alt texts have none.
    #
    # The label is "Muotokuvan", not "Kuvan": since LLM-COP-30 there are two
    # pictures, and "the image's alt text" beside "Taustakuvan tekstivastine"
    # would not say which image it meant.
    assert FIELD_LABELS["hero"]["portrait_alt"] == "Muotokuvan tekstivastine"


# The tail each kind's FIELDS entry must end with (LLM-COP-25). Named WHOLE
# rather than as "the last key", so a key inserted between them is caught
# too, and stated here rather than derived from FIELDS — a derived expectation
# would agree with the schema whatever the schema said.
#
# ORDER IS THE HAZARD, not a style preference. validate_payload rebuilds a
# payload in declaration order (app/sanitize.py) and the backfill migrations
# append with setdefault, so a key declared anywhere but last makes the
# owner's first save rewrite every stored payload of that kind and flip every
# one of its badges to Luonnos. That is what this table pins.
NEW_FIELD_TAILS = {
    "hero": [
        "brand",
        "page_title",
        "footer",
        "style",
        "portrait_alt",
        # LLM-COP-30, appended after portrait_alt for the same reason
        # portrait_alt was appended after style: appending is the only
        # position that does not rewrite every stored hero payload.
        "background",
        "background_alt",
        # USR-COP-2, appended after LLM-COP-30's pair for the same reason
        # that pair was appended after portrait_alt. These two read as
        # though they belong beside style — they are the other half of the
        # Ulkoasu tab — and appending is still the only position that does
        # not rewrite every stored hero payload.
        "color_main",
        "color_accent",
        # LLM-COP-83: the switched-off elements list, appended last on every
        # kind of this table for the reason every tail in it is appended.
        "hidden",
        "blocks",  # LLM-COP-105, the section's blocks
        "text_align",  # LLM-COP-128, the text alignment
    ],
    "tietoa": [
        "nostolause",
        "leipäteksti",
        "facts",
        "section_label",
        # LLM-COP-28: every editorial band's own picture — the reference,
        # its alt text and its crop — appended after LLM-COP-25's kicker for
        # the reason every tail in this table is appended. The three are
        # written out in their declared order rather than as a set, because
        # the order is what app/sanitize.py rebuilds a payload in and what
        # _migration_14's setdefault appends in; those two agreeing is what
        # keeps a backfilled row byte-identical to a re-saved one.
        "image",
        "image_alt",
        "image_shape",
        "hidden",  # LLM-COP-83, see hero
        "layout_desktop",  # LLM-COP-89, the split layout
        "layout_phone",
        "blocks",  # LLM-COP-105, the section's blocks
        "text_align",  # LLM-COP-128, the text alignment
    ],
    "palvelut": [
        "services",
        "more_label",
        "section_label",
        # LLM-COP-28: every editorial band's own picture — the reference,
        # its alt text and its crop — appended after LLM-COP-25's kicker for
        # the reason every tail in this table is appended. The three are
        # written out in their declared order rather than as a set, because
        # the order is what app/sanitize.py rebuilds a payload in and what
        # _migration_14's setdefault appends in; those two agreeing is what
        # keeps a backfilled row byte-identical to a re-saved one.
        "image",
        "image_alt",
        "image_shape",
        "hidden",  # LLM-COP-83, see hero
        "layout_desktop",  # LLM-COP-89, the split layout
        "layout_phone",
        "blocks",  # LLM-COP-105, the section's blocks
        "text_align",  # LLM-COP-128, the text alignment
    ],
    "vastaanottoajat": [
        "days",
        "booking_note",
        "section_label",
        # LLM-COP-28: every editorial band's own picture — the reference,
        # its alt text and its crop — appended after LLM-COP-25's kicker for
        # the reason every tail in this table is appended. The three are
        # written out in their declared order rather than as a set, because
        # the order is what app/sanitize.py rebuilds a payload in and what
        # _migration_14's setdefault appends in; those two agreeing is what
        # keeps a backfilled row byte-identical to a re-saved one.
        "image",
        "image_alt",
        "image_shape",
        "hidden",  # LLM-COP-83, see hero
        "layout_desktop",  # LLM-COP-89, the split layout
        "layout_phone",
        "blocks",  # LLM-COP-105, the section's blocks
        "text_align",  # LLM-COP-128, the text alignment
    ],
    "yhteydenotto": [
        "name_label",
        "email_label",
        "message_label",
        "send_label",
        "thanks",
        "section_label",
        "phone",
        "email",
        "body",
        "caveat",
        # USR-COP-4's availability notice, appended after LLM-COP-25's four
        # for the reason every tail in this table is appended: any other
        # position rewrites every stored yhteydenotto payload on the owner's
        # first save. notice_text then notice_on, the text before the flag
        # that switches it on.
        "notice_text",
        "notice_on",
        # LLM-COP-69's contact-form switch, appended after the notice pair
        # for the same reason.
        "form_off",
        "hidden",  # LLM-COP-83, see hero
        "blocks",  # LLM-COP-105, the section's blocks
        "text_align",  # LLM-COP-128, the text alignment
    ],
    "sijainti": [
        "address",
        "section_label",
        # LLM-COP-28: every editorial band's own picture — the reference,
        # its alt text and its crop — appended after LLM-COP-25's kicker for
        # the reason every tail in this table is appended. The three are
        # written out in their declared order rather than as a set, because
        # the order is what app/sanitize.py rebuilds a payload in and what
        # _migration_14's setdefault appends in; those two agreeing is what
        # keeps a backfilled row byte-identical to a re-saved one.
        "image",
        "image_alt",
        "image_shape",
        "hidden",  # LLM-COP-83, see hero
        "layout_desktop",  # LLM-COP-89, the split layout
        "layout_phone",
        "blocks",  # LLM-COP-105, the section's blocks
        "text_align",  # LLM-COP-128, the text alignment
    ],
}


@pytest.mark.parametrize("kind", sorted(NEW_FIELD_TAILS))
def test_the_new_keys_are_declared_last_in_their_kind(kind):
    tail = NEW_FIELD_TAILS[kind]
    assert list(FIELDS[kind])[-len(tail):] == tail


@pytest.mark.parametrize(
    "kind,name",
    [
        ("hero", "portrait_alt"),
        # LLM-COP-30. Its sibling hero.background is deliberately NOT here:
        # it names an image slot and carries no label, which is what
        # test_the_style_field_is_declared_but_unlabelled asserts instead.
        ("hero", "background_alt"),
        ("tietoa", "section_label"),
        ("palvelut", "section_label"),
        ("vastaanottoajat", "section_label"),
        ("yhteydenotto", "section_label"),
        ("yhteydenotto", "phone"),
        ("yhteydenotto", "email"),
        ("yhteydenotto", "body"),
        ("yhteydenotto", "caveat"),
        # USR-COP-4. Its sibling yhteydenotto.notice_on is deliberately NOT
        # here for the same reason hero.background is not: it is a flag, not
        # content, and carries no label — asserted in
        # test_style_carries_no_field_label instead.
        ("yhteydenotto", "notice_text"),
        ("sijainti", "section_label"),
        # LLM-COP-28's four. One per editorial kind, and only the alt text:
        # its two siblings image and image_shape are deliberately NOT here
        # for the same reason hero.background and yhteydenotto.notice_on are
        # not — one names an image slot and the other a crop, neither is
        # text, and neither carries a label. That is asserted in
        # test_style_carries_no_field_label instead.
        ("tietoa", "image_alt"),
        ("palvelut", "image_alt"),
        ("vastaanottoajat", "image_alt"),
        ("sijainti", "image_alt"),
    ],
)
def test_every_new_key_is_a_labelled_plain_field(kind, name):
    """Every one is a plain field WITH a label, and the label is what makes
    them editable at all: section-form.js draws a field only if
    FIELD_LABELS names it, so a declared-but-unlabelled key is a key the
    owner has no way to set and a migration has to backfill anyway."""
    assert FIELDS[kind][name] == {"type": "plain"}
    assert FIELD_LABELS[kind][name]


# What HIDEABLE must never name (LLM-COP-83): the pictures' alt text and
# crop, the hero's background, the site-wide chrome parked on the hero, the
# flags, and `hidden` itself. The hero's portrait and each band's image are
# switchable since LLM-COP-154 (PICTURES below). Written out rather than
# derived, the NEW_FIELD_TAILS rule.
NOT_HIDEABLE = {
    "portrait_alt",
    "background",
    "background_alt",
    "image_alt",
    "image_shape",
    "brand",
    "page_title",
    "footer",
    "style",
    "color_main",
    "color_accent",
    "notice_on",
    "form_off",
    "hidden",
}

# The one switchable picture of each kind that has one (LLM-COP-154).
PICTURES = {
    "hero": "portrait",
    "tietoa": "image",
    "palvelut": "image",
    "vastaanottoajat": "image",
    "sijainti": "image",
}


def test_hideable_names_are_fields():
    """Every switchable name is a key of its own kind, except hero's
    header_contact (the header button, which has no field), none is a
    picture, alt text or chrome key, no name repeats, and every kind carries
    `hidden`, a list of plain strings with no label — followed by
    LLM-COP-89's two layout keys on the four split kinds, LLM-COP-105's
    blocks and LLM-COP-128's text_align. The pictures are switchable on
    their own kind only (LLM-COP-154). Planted defects this catches:
    `background` added to HIDEABLE["hero"]; `image` left off a band."""
    assert list(HIDEABLE) == list(FIELDS)
    for kind, names in HIDEABLE.items():
        assert names, kind
        assert len(set(names)) == len(names), kind
        for name in names:
            if (kind, name) == ("hero", "header_contact"):
                continue
            assert name in FIELDS[kind], (kind, name)
        assert not set(names) & NOT_HIDEABLE, kind
        assert set(names) & {"portrait", "image"} == (
            {PICTURES[kind]} if kind in PICTURES else set()
        ), kind
        tail = (
            ["hidden"]
            + (LAYOUT_KEYS if kind in SPLIT_KINDS else [])
            + ["blocks"]  # LLM-COP-105
            + ["text_align"]  # LLM-COP-128
        )
        assert list(FIELDS[kind])[-len(tail):] == tail, kind
        assert FIELDS[kind]["hidden"] == {"type": "list", "item": "plain"}, kind
        assert "hidden" not in FIELD_LABELS[kind], kind
    assert "header_contact" in HIDEABLE["hero"]
    assert "header_contact" not in FIELDS["hero"]


# LLM-COP-89: the kinds whose section is split into two halves, and the two
# keys that store each one's PC and phone layout.
SPLIT_KINDS = ("tietoa", "palvelut", "vastaanottoajat", "sijainti")
LAYOUT_KEYS = ["layout_desktop", "layout_phone"]


def test_layout_keys_close_the_four_kinds():
    """LLM-COP-89: tietoa, palvelut, vastaanottoajat and sijainti end in
    `hidden, layout_desktop, layout_phone`, both layout keys plain; hero and
    yhteydenotto declare neither; neither has a FIELD_LABELS entry, so the
    generated form never draws a text box for them. Planted defect this
    catches: a label added for layout_desktop."""
    for kind in SPLIT_KINDS:
        # Followed only by LLM-COP-105's blocks and LLM-COP-128's text_align.
        assert list(FIELDS[kind])[-5:] == (
            ["hidden"] + LAYOUT_KEYS + ["blocks", "text_align"]
        ), kind
        for key in LAYOUT_KEYS:
            assert FIELDS[kind][key] == {"type": "plain"}, (kind, key)
    for kind in ("hero", "yhteydenotto"):
        for key in LAYOUT_KEYS:
            assert key not in FIELDS[kind], (kind, key)
    for kind in FIELDS:
        for key in LAYOUT_KEYS:
            assert key not in FIELD_LABELS[kind], (kind, key)


def test_nav_label_map():
    assert NAV_LABELS == {
        "hero": None,
        "tietoa": "Tietoa",
        "palvelut": "Palvelut",
        "vastaanottoajat": "Vastaanotto",
        "yhteydenotto": None,
        "sijainti": "Sijainti",
    }


def test_every_kind_has_an_anchor():
    assert set(ANCHORS) == set(FIELDS)
    assert all(isinstance(a, str) and a for a in ANCHORS.values())


@pytest.mark.parametrize(
    "kind,payload", SEED_SECTIONS, ids=[kind for kind, _ in SEED_SECTIONS]
)
def test_every_seeded_key_is_declared_with_matching_shape(kind, payload):
    """The mechanical cross-check (plan step 3, strengthened criterion)."""
    assert kind in FIELDS, f"seed writes undeclared kind {kind!r}"
    schema = FIELDS[kind]
    for key, value in payload.items():
        assert key in schema, f"seed writes undeclared field {kind}.{key}"
        descriptor = schema[key]
        assert "type" in descriptor, f"{kind}.{key} declared without a type"
        kind_of_field = descriptor["type"]
        if kind_of_field in ("plain", "rich"):
            assert isinstance(value, str), (
                f"{kind}.{key} is {kind_of_field} but seed wrote "
                f"{type(value).__name__}"
            )
            if "cap" in descriptor:
                assert len(value) <= descriptor["cap"], (
                    f"{kind}.{key} seed value exceeds its cap of "
                    f"{descriptor['cap']}"
                )
        elif kind_of_field == "list":
            assert isinstance(value, list), (
                f"{kind}.{key} is a list field but seed wrote "
                f"{type(value).__name__}"
            )
            item_shape = descriptor["item"]
            for item in value:
                if item_shape == "plain":
                    assert isinstance(item, str), (
                        f"{kind}.{key} is declared list-of-plain-strings "
                        f"but seed wrote a {type(item).__name__} item"
                    )
                else:
                    assert isinstance(item, dict), (
                        f"{kind}.{key} is declared list-of-pairs but seed "
                        f"wrote a {type(item).__name__} item"
                    )
                    assert set(item) == set(item_shape), (
                        f"{kind}.{key} item keys {sorted(item)} do not "
                        f"match declared keys {sorted(item_shape)}"
                    )
                    for item_key, item_value in item.items():
                        assert item_shape[item_key] == "plain"
                        assert isinstance(item_value, str)
        elif kind_of_field == "blocks":
            # LLM-COP-105: null, the built-in layout, is the seed's value.
            assert value is None, f"{kind}.{key} seed value is not null"
        else:
            pytest.fail(f"{kind}.{key} has unknown type {kind_of_field!r}")
