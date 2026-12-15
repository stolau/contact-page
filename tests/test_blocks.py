"""A section's blocks, stored, validated and kept (LLM-COP-105, the back end
of LLM-COP-101) — app/blocks.py through the real draft PUT.

Every refusal and every kept value is asked of PUT /api/sections/<id>/draft
on a seeded app, so what is proven is what the panel will meet: the route,
validate_payload, validate_blocks and the stored bytes. A refused block is a
400 whose `blocks` message names the block's position ("lohko <n>: ...",
counted from 1), and the stored draft is left as it was.
"""

import copy
import json
import re

import pytest

from app import db as database
from app.blocks import BLOCK_TYPES, BUTTON_TARGETS, DEFAULT_ORDER, ELEMENTS
from app.fields import FIELD_LABELS, FIELDS, HIDEABLE
from app.sections import badge
from app.seed import SEED_SECTIONS
from app.summary import blank_payload
from tests.conftest import delete_section, edit_published_payload, section_rows
from tests.test_images import VALID_PNG, collect, digests_in_store, upload_aged

SEED_BY_KIND = dict(SEED_SECTIONS)
JSON_ACCEPT = {"Accept": "application/json"}


def row_of(app, kind):
    return next(row for row in section_rows(app) if row["kind"] == kind)


def put_blocks(admin, app, kind, blocks):
    """PUT the seeded payload of `kind` with `blocks` set, the caller's key
    order kept on the wire (json= would sort the keys)."""
    payload = copy.deepcopy(SEED_BY_KIND[kind])
    payload["blocks"] = blocks
    return admin.put(
        f"/api/sections/{row_of(app, kind)['id']}/draft",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
        headers=JSON_ACCEPT,
    )


def stored_blocks(app, kind):
    return json.loads(row_of(app, kind)["draft"])["blocks"]


def heading(text="Otsikko"):
    return {"type": "heading", "text": text}


def button(target, href, text="Painike"):
    return {"type": "button", "text": text, "target": target, "href": href}


# --- refusals ----------------------------------------------------------------

# (case id, kind, blocks, the 1-based position the message must name). One
# family per group, each the defect a plant in app/blocks.py would let in.
REFUSED = [
    # Unknown type, and a type that is not even a string.
    ("unknown-type", "hero", [{"type": "video", "text": "x"}], 1),
    ("unhashable-type", "hero", [heading(), {"type": [], "text": "x"}], 2),
    ("not-an-object", "hero", ["heading"], 1),
    # Missing or extra key.
    ("missing-key", "hero", [{"type": "heading"}], 1),
    ("extra-key", "hero", [{"type": "heading", "text": "x", "size": "2"}], 1),
    ("button-missing-href", "hero", [
        {"type": "button", "text": "x", "target": "contact"}], 1),
    # A field block naming no element of its kind.
    ("facts-on-sijainti", "sijainti", [{"type": "field", "name": "facts"}], 1),
    ("header-contact", "hero", [{"type": "field", "name": "header_contact"}], 1),
    ("notice-off-yhteydenotto", "tietoa", [{"type": "field", "name": "notice"}], 1),
    # A picture on a kind that has no such picture (LLM-COP-154).
    ("image-on-hero", "hero", [{"type": "field", "name": "image"}], 1),
    ("portrait-on-tietoa", "tietoa", [{"type": "field", "name": "portrait"}], 1),
    ("image-on-yhteydenotto", "yhteydenotto", [
        {"type": "field", "name": "image"}], 1),
    ("background-on-hero", "hero", [{"type": "field", "name": "background"}], 1),
    ("name-not-text", "tietoa", [{"type": "field", "name": ["facts"]}], 1),
    # The same element twice.
    ("duplicate-element", "tietoa", [
        {"type": "field", "name": "section_label"},
        heading(),
        {"type": "field", "name": "section_label"},
    ], 3),
    # Over a cap.
    ("41-blocks", "palvelut", [heading()] * 41, 41),
    ("heading-121", "hero", [heading("x" * 121)], 1),
    ("button-text-61", "hero", [button("contact", "", "x" * 61)], 1),
    ("link-text-61", "hero", [
        {"type": "link", "text": "x" * 61, "href": "https://example.fi"}], 1),
    ("list-51-items", "hero", [{"type": "list", "items": ["x"] * 51}], 1),
    # An unsafe href, on a link and on a url button.
    ("link-javascript", "hero", [
        {"type": "link", "text": "x", "href": "javascript:alert(1)"}], 1),
    ("link-path", "hero", [{"type": "link", "text": "x", "href": "/x"}], 1),
    ("url-javascript", "hero", [heading(), button("url", "javascript:alert(1)")], 2),
    ("url-path", "hero", [button("url", "/x")], 1),
    # A target outside BUTTON_TARGETS.
    ("target-page", "hero", [button("page", "")], 1),
    ("target-not-text", "hero", [button(None, "")], 1),
    # The per-target href rule.
    ("section-anchor-value", "hero", [button("section", "vastaanotto")], 1),
    ("section-fragment", "hero", [button("section", "#tietoa")], 1),
    ("url-mailto", "hero", [button("url", "mailto:a@example.fi")], 1),
    ("url-tel", "hero", [button("url", "tel:+358401234567")], 1),
    ("contact-with-href", "hero", [button("contact", "https://example.fi")], 1),
    ("email-no-at", "hero", [button("email", "javascript:alert(1)")], 1),
    ("email-no-at-plain", "hero", [button("email", "ei-osoite")], 1),
    ("email-blank", "hero", [button("email", "   ")], 1),
    ("url-blank", "hero", [button("url", " \t ")], 1),
    ("link-blank", "hero", [{"type": "link", "text": "x", "href": " "}], 1),
    ("section-blank", "hero", [button("section", " ")], 1),
    # A picture whose image is not a str, and other non-text values.
    ("picture-image-int", "hero", [{"type": "picture", "image": 7, "alt": ""}], 1),
    ("picture-image-null", "hero", [
        {"type": "picture", "image": None, "alt": ""}], 1),
    ("heading-not-text", "hero", [{"type": "heading", "text": 7}], 1),
    ("list-item-not-text", "hero", [{"type": "list", "items": ["a", 1]}], 1),
    ("list-not-a-list", "hero", [{"type": "list", "items": "a"}], 1),
]


@pytest.mark.parametrize(
    "kind, blocks, position",
    [case[1:] for case in REFUSED],
    ids=[case[0] for case in REFUSED],
)
def test_blocks_validator_refuses(app, logged_in_admin, kind, blocks, position):
    before = row_of(app, kind)["draft"]

    response = put_blocks(logged_in_admin, app, kind, blocks)

    assert response.status_code == 400, response.get_data(as_text=True)
    errors = response.get_json()["errors"]
    assert list(errors) == ["blocks"]
    assert errors["blocks"].startswith(f"lohko {position}: "), errors
    assert row_of(app, kind)["draft"] == before


@pytest.mark.parametrize("value", ["", "null", {}, 0, False])
def test_a_blocks_value_that_is_neither_a_list_nor_null_is_refused(
    app, logged_in_admin, value
):
    response = put_blocks(logged_in_admin, app, "hero", value)

    assert response.status_code == 400
    assert list(response.get_json()["errors"]) == ["blocks"]


def test_a_payload_without_blocks_is_refused_as_missing(app, logged_in_admin):
    payload = copy.deepcopy(SEED_BY_KIND["hero"])
    del payload["blocks"]
    response = logged_in_admin.put(
        f"/api/sections/{row_of(app, 'hero')['id']}/draft",
        json=payload,
        headers=JSON_ACCEPT,
    )
    assert response.status_code == 400
    assert response.get_json()["errors"] == {"blocks": "kenttä puuttuu"}


# --- what is kept ------------------------------------------------------------

# One block of every type, each with its keys in BLOCK_TYPES' order, and one
# button per target.
EVERY_TYPE = [
    {"type": "field", "name": "section_label"},
    {"type": "heading", "text": "Tervetuloa – ääkköset"},
    {"type": "text", "text": "Hei <strong>sinä</strong>"},
    button("contact", ""),
    button("section", "vastaanottoajat"),
    button("phone", "040 123 4567"),
    button("email", "nimi@example.fi"),
    button("url", "https://example.fi/polku?x=1"),
    {"type": "link", "text": "Linkki", "href": "#palvelut"},
    {"type": "link", "text": "Soita", "href": "tel:+358401234567"},
    {"type": "picture", "image": "", "alt": "Kuvateksti"},
    {"type": "list", "items": ["Yksi", "Kaksi"]},
    {"type": "phone", "text": "040 123 4567"},
    {"type": "email", "text": "nimi@example.fi"},
    {"type": "field", "name": "facts"},
]


def test_every_type_and_every_target_is_kept_byte_for_byte(app, logged_in_admin):
    """A valid list stores as sent, and saving the stored text again moves
    no byte and no badge — the no-op save the badge depends on."""
    assert {block["type"] for block in EVERY_TYPE} == set(BLOCK_TYPES)
    assert {
        block["target"] for block in EVERY_TYPE if block["type"] == "button"
    } == set(BUTTON_TARGETS)

    first = put_blocks(logged_in_admin, app, "tietoa", EVERY_TYPE)
    assert first.status_code == 200, first.get_data(as_text=True)
    stored = row_of(app, "tietoa")["draft"]
    expected = copy.deepcopy(SEED_BY_KIND["tietoa"])
    expected["blocks"] = EVERY_TYPE
    assert stored == json.dumps(expected, ensure_ascii=False)

    again = logged_in_admin.put(
        f"/api/sections/{row_of(app, 'tietoa')['id']}/draft",
        data=stored.encode("utf-8"),
        content_type="application/json",
        headers=JSON_ACCEPT,
    )
    assert again.status_code == 200
    assert row_of(app, "tietoa")["draft"] == stored
    assert again.get_json()["badge"] == first.get_json()["badge"]


def test_block_keys_are_stored_in_declared_order_whatever_the_wire_says(
    app, logged_in_admin
):
    reversed_button = {"href": "", "target": "contact", "text": "Ota yhteyttä",
                       "type": "button"}
    response = put_blocks(logged_in_admin, app, "hero", [reversed_button])
    assert response.status_code == 200

    draft = row_of(app, "hero")["draft"]
    # LLM-COP-128's text_align is the one key declared after blocks.
    assert draft.endswith(
        '"blocks": [{"type": "button", "text": "Ota yhteyttä",'
        ' "target": "contact", "href": ""}], "text_align": ""}'
    )
    assert list(stored_blocks(app, "hero")[0]) == ["type", *BLOCK_TYPES["button"]]


def test_null_is_accepted_and_a_no_op_save_keeps_the_seeded_bytes(
    app, logged_in_admin
):
    seeded = row_of(app, "hero")
    assert json.loads(seeded["draft"])["blocks"] is None

    response = put_blocks(logged_in_admin, app, "hero", None)

    assert response.status_code == 200
    assert row_of(app, "hero")["draft"] == seeded["draft"]
    assert response.get_json()["badge"] == badge(
        seeded["state"], seeded["draft"], seeded["published"]
    )


def test_rich_block_text_is_sanitized(app, logged_in_admin):
    response = put_blocks(logged_in_admin, app, "hero", [
        {"type": "text", "text": '<p>Hei <script>alert(1)</script><b>a</b>'
                                 '<a href="javascript:x">b</a></p>'},
    ])
    assert response.status_code == 200
    assert stored_blocks(app, "hero") == [
        {"type": "text", "text": "Hei <strong>a</strong>b"},
    ]


def test_hrefs_are_stored_as_they_were_checked(app, logged_in_admin):
    """_safe_href's rule, kept for buttons and links: what was checked is
    what is stored — control characters gone, the ends stripped."""
    response = put_blocks(logged_in_admin, app, "hero", [
        button("url", " https://exa\tmple.fi/\x00 "),
        button("email", "nimi@exa\x01mple.fi "),
        {"type": "link", "text": "x", "href": "\thttps://example.fi "},
    ])
    assert response.status_code == 200, response.get_data(as_text=True)
    assert [block["href"] for block in stored_blocks(app, "hero")] == [
        "https://example.fi/",
        "nimi@example.fi",
        "https://example.fi",
    ]


def test_an_empty_href_is_kept_as_not_set_yet(app, logged_in_admin):
    """The owner's answer on this card: a link, and a section, email or url
    button, whose href is "" saves normally and is kept as "" — the block is
    not drawn until it is filled (LLM-COP-106). A malformed non-empty href is
    still refused (test_blocks_validator_refuses)."""
    blocks = [
        {"type": "link", "text": "Linkki", "href": ""},
        button("section", ""),
        button("email", ""),
        button("url", ""),
    ]
    response = put_blocks(logged_in_admin, app, "hero", blocks)
    assert response.status_code == 200, response.get_data(as_text=True)
    expected = copy.deepcopy(SEED_BY_KIND["hero"])
    expected["blocks"] = blocks
    assert row_of(app, "hero")["draft"] == json.dumps(
        expected, ensure_ascii=False
    )


def test_the_muokkaa_bootstrap_carries_the_block_vocabulary(logged_in_admin):
    """The panel (LLM-COP-107) reads block_types, elements and default_order
    from the /muokkaa bootstrap, where edit.js reads it (script#bootstrap);
    each is app/blocks.py's value after a JSON round trip, and a button's
    targets travel as its target's choices."""
    html = logged_in_admin.get("/muokkaa").get_data(as_text=True)
    marker = '<script id="bootstrap" type="application/json">'
    start = html.index(marker) + len(marker)
    bootstrap = json.loads(html[start : html.index("</script>", start)])

    def round_trip(value):
        return json.loads(json.dumps(value))

    assert bootstrap["block_types"] == round_trip(BLOCK_TYPES)
    assert bootstrap["elements"] == round_trip(ELEMENTS)
    assert bootstrap["default_order"] == round_trip(DEFAULT_ORDER)
    assert bootstrap["block_types"]["button"]["target"]["choices"] == list(
        BUTTON_TARGETS
    )


def test_a_deleted_element_keeps_its_own_text(app, logged_in_admin):
    """Q2: deleting a built-in element removes only its field block; its key
    and text stay, so re-inserting the block brings it back unchanged."""
    without = [
        {"type": "field", "name": name}
        for name in DEFAULT_ORDER["tietoa"]
        if name != "nostolause"
    ]
    response = put_blocks(logged_in_admin, app, "tietoa", without)
    assert response.status_code == 200

    draft = json.loads(row_of(app, "tietoa")["draft"])
    assert draft["blocks"] == without
    assert draft["nostolause"] == SEED_BY_KIND["tietoa"]["nostolause"]
    assert draft["hidden"] == []

    back = without + [{"type": "field", "name": "nostolause"}]
    assert put_blocks(logged_in_admin, app, "tietoa", back).status_code == 200
    assert stored_blocks(app, "tietoa") == back


def test_an_empty_list_is_kept_and_is_not_null(app, logged_in_admin):
    assert put_blocks(logged_in_admin, app, "sijainti", []).status_code == 200
    assert stored_blocks(app, "sijainti") == []


def test_forty_blocks_and_fifty_items_are_the_caps_not_one_under(
    app, logged_in_admin
):
    blocks = [heading("x" * 120)] * 38 + [
        {"type": "list", "items": ["x"] * 50},
        button("contact", "", "x" * 60),
    ]
    assert put_blocks(logged_in_admin, app, "palvelut", blocks).status_code == 200


# --- the declaration ---------------------------------------------------------


def test_blocks_closes_every_kind_unlabelled():
    """Appended last on every kind when it landed — LLM-COP-128's text_align
    is the one key declared after it since — and without a FIELD_LABELS
    entry, so the generated form (app/static/section-form.js) never draws
    it."""
    for kind in FIELDS:
        assert list(FIELDS[kind])[-2:] == ["blocks", "text_align"], kind
        assert FIELDS[kind]["blocks"] == {"type": "blocks"}, kind
        assert "blocks" not in FIELD_LABELS[kind], kind


def test_elements_are_hideable_without_the_header_button_plus_the_notice():
    assert set(ELEMENTS) == set(FIELDS)
    for kind, names in HIDEABLE.items():
        expected = [name for name in names if name != "header_contact"]
        if kind == "yhteydenotto":
            expected.append("notice")
        assert list(ELEMENTS[kind]) == expected, kind


PICTURE_KINDS = {
    "hero": "portrait",
    "tietoa": "image",
    "palvelut": "image",
    "vastaanottoajat": "image",
    "sijainti": "image",
}


@pytest.mark.parametrize("kind", sorted(FIELDS))
def test_picture_is_an_element(app, logged_in_admin, kind):
    """LLM-COP-154 acceptance 1: the hero's portrait and each band's image
    are field blocks of their own kind and of no other, stored as sent, and
    once per list like any element. Planted defects this catches: ELEMENTS
    left without the pictures (every accept below 400s); `image` added to
    tietoa alone (the other three bands 400)."""
    own = PICTURE_KINDS.get(kind)
    for name in ("portrait", "image"):
        block = {"type": "field", "name": name}
        response = put_blocks(logged_in_admin, app, kind, [block])
        if name == own:
            assert response.status_code == 200, (kind, response.get_data(as_text=True))
            assert stored_blocks(app, kind) == [block]
            assert name in ELEMENTS[kind] and name in HIDEABLE[kind]
        else:
            assert response.status_code == 400, (kind, name)
            assert name not in ELEMENTS[kind]
    if own:
        twice = put_blocks(logged_in_admin, app, kind, [
            {"type": "field", "name": own}, heading(), {"type": "field", "name": own},
        ])
        assert twice.status_code == 400
        assert twice.get_json()["errors"]["blocks"].startswith("lohko 3: ")


def test_default_order_holds_every_element_once():
    assert set(DEFAULT_ORDER) == set(FIELDS)
    for kind, order in DEFAULT_ORDER.items():
        assert len(order) == len(set(order)), kind
        assert set(order) == set(ELEMENTS[kind]), kind


# The list elements and the notice carry no data-field in page.html; each is
# found by the class of the one element that draws it.
_MARKERS = {
    "portrait": "portrait",
    "fact-cards": "facts",
    "about-facts": "facts",
    "service-cards": "services",
    "hours": "days",
    "contact-notice": "notice",
}
_TOKEN = re.compile(
    r'data-field="([^"]+)"|class="(' + "|".join(_MARKERS) + r')"'
)


def test_default_order_matches_templates(app):
    """DEFAULT_ORDER[kind] is the order page.html's built-in macro draws the
    kind's elements in, read off the served page of a seeded install with
    every section shown and the availability notice on. A band's `image` is
    exempt by name: Perus draws no band picture (LLM-COP-154), so the
    template holds nothing to read its place off."""
    edit_published_payload(
        app, "yhteydenotto",
        lambda p: p.update(notice_on="on", notice_text="Lomalla"),
    )
    conn = database.connect(app.config["DATABASE"])
    try:
        conn.execute("UPDATE sections SET state = 'published'")
        conn.commit()
    finally:
        conn.close()
    html = app.test_client().get("/").get_data(as_text=True)

    drawn = {}
    for match in re.finditer(
        r'<section [^>]*data-kind="([a-z]+)">(.*?)</section>', html, re.DOTALL
    ):
        kind, body = match.groups()
        drawn[kind] = tuple(
            field or _MARKERS[marker]
            for field, marker in _TOKEN.findall(body)
        )
    assert set(drawn) == set(FIELDS)
    for kind in FIELDS:
        assert drawn[kind] == tuple(
            name for name in DEFAULT_ORDER[kind] if name != "image"
        ), kind
    assert DEFAULT_ORDER["hero"][0] == "portrait"


# --- blank and seeded payloads -----------------------------------------------


def test_blank_payload_blocks_is_null():
    for kind in FIELDS:
        assert blank_payload(kind)["blocks"] is None, kind


def test_fresh_seed_is_blank_where_it_was(app, logged_in_admin):
    """The seed's blocks are the blank value, and a section added and
    published blank still reads as blank: the add route stores null and
    showing it is refused, as before this key existed."""
    for kind, payload in SEED_SECTIONS:
        assert payload["blocks"] == blank_payload(kind)["blocks"], kind
        # LLM-COP-128's text_align is the one key seeded after it.
        assert list(payload)[-2:] == ["blocks", "text_align"], kind

    delete_section(app, "sijainti")
    added = logged_in_admin.post(
        "/api/sections", json={"kind": "sijainti"}, headers=JSON_ACCEPT
    )
    assert added.status_code == 201, added.get_data(as_text=True)
    assert added.get_json()["payload"]["blocks"] is None
    assert logged_in_admin.post(
        "/api/publish", headers=JSON_ACCEPT
    ).status_code == 200

    shown = logged_in_admin.post(
        f"/api/sections/{added.get_json()['id']}/state",
        json={"state": "published"},
        headers=JSON_ACCEPT,
    )
    assert shown.status_code == 409
    assert shown.get_json()["error"] == "osion sisältö on tyhjä"


# --- pictures ----------------------------------------------------------------


def test_picture_block_digest_is_kept(app, logged_in_admin):
    """An upload named only in a picture block survives collection, and goes
    once the block does — so the first half is not vacuous."""
    digest = upload_aged(app, logged_in_admin, VALID_PNG)
    response = put_blocks(logged_in_admin, app, "palvelut", [
        {"type": "picture", "image": digest, "alt": "Vastaanotto"},
    ])
    assert response.status_code == 200

    assert digest not in collect(app)
    assert digest in digests_in_store(app)

    assert put_blocks(logged_in_admin, app, "palvelut", None).status_code == 200
    assert digest not in digests_in_store(app)
