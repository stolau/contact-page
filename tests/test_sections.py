"""Plan step 4 — app/sections.py: the badge mapping and visible_sections."""

import json

from app.sections import (
    badge,
    contact_dialog_copy,
    initials,
    site_chrome,
    visible_sections,
)
from app.seed import SEED_SECTIONS


def test_badge_hidden_wins_over_everything():
    assert badge("hidden", '{"a": 1}', '{"a": 1}') == "Piilotettu"


def test_badge_hidden_with_dirty_draft_is_still_piilotettu():
    assert badge("hidden", '{"a": 2}', '{"a": 1}') == "Piilotettu"


def test_badge_new_section_default_is_piilotettu():
    # A new section defaults to state=hidden with nothing published yet.
    assert badge("hidden", None, None) == "Piilotettu"


def test_badge_published_and_clean_draft_is_julkaistu():
    assert badge("published", '{"a": 1}', '{"a": 1}') == "Julkaistu"


def test_badge_published_with_dirty_draft_is_luonnos():
    assert badge("published", '{"a": 2}', '{"a": 1}') == "Luonnos"


def test_badge_published_state_with_nothing_published_is_luonnos():
    assert badge("published", '{"a": 1}', None) == "Luonnos"


def test_visible_sections_orders_by_position_and_skips_hidden(conn):
    rows = [
        ("tietoa", 2, "published", json.dumps({"nostolause": "b"})),
        ("hero", 1, "published", json.dumps({"title": "a"})),
        ("sijainti", 3, "hidden", json.dumps({"address": "x"})),
    ]
    for kind, position, state, published in rows:
        conn.execute(
            "INSERT INTO sections (kind, position, state, draft, published,"
            " previous_published) VALUES (?, ?, ?, ?, ?, NULL)",
            (kind, position, state, published, published),
        )
    conn.commit()

    visible = visible_sections(conn)
    assert [s["kind"] for s in visible] == ["hero", "tietoa"]
    assert visible[0]["payload"] == {"title": "a"}
    assert visible[1]["payload"] == {"nostolause": "b"}


# --- site chrome (LLM-COP-10) ------------------------------------------------


def test_initials_takes_the_first_letter_of_the_first_two_words():
    assert initials("Yrityksen nimi") == "YN"
    assert initials("yksi kaksi kolme") == "YK"


def test_initials_of_a_blank_brand_is_empty_not_an_error():
    # A hero row can hold an empty brand, and the avatar must not explode.
    assert initials("") == ""
    assert initials("   ") == ""


def _seeded(conn):
    from app.seed import seed_if_empty

    seed_if_empty(conn)
    return conn


def test_site_chrome_reads_the_stored_hero_payload(conn):
    chrome = site_chrome(_seeded(conn))
    hero = dict(SEED_SECTIONS)["hero"]
    assert chrome["site_brand"] == hero["brand"]
    assert chrome["site_title"] == hero["page_title"]
    assert chrome["site_footer"] == hero["footer"]
    assert chrome["site_initials"] == initials(hero["brand"])


def test_site_chrome_still_reads_a_hidden_hero(conn):
    """The header and the browser title must not blank out because the owner
    hid the Aloitusosio, so the row is read by kind and not through
    visible_sections."""
    _seeded(conn)
    conn.execute("UPDATE sections SET state = 'hidden' WHERE kind = 'hero'")
    conn.commit()
    assert site_chrome(conn)["site_brand"] == dict(SEED_SECTIONS)["hero"]["brand"]


def test_site_chrome_of_a_store_with_no_hero_row_is_empty_not_an_error(conn):
    _seeded(conn)
    conn.execute("DELETE FROM sections WHERE kind = 'hero'")
    conn.commit()
    # A DICT EQUALITY on purpose, and it stays one: it names site_chrome's
    # WHOLE return value, so the next chrome key must extend it deliberately
    # — the same guard tests/test_seed.py's tail assertion is for
    # FIELDS["hero"]. It is also the only test pinning the missing-hero
    # branch of site_style: "" rather than absent, which is what keeps
    # template_for(chrome["site_style"]) from a KeyError.
    assert site_chrome(conn) == {
        "site_brand": "",
        "site_title": "",
        "site_footer": "",
        "site_initials": "",
        "site_style": "",
        # USR-COP-2's sixth key, and the ONE key the two colours add to this
        # dict: color_main and color_accent are INPUTS to site_chrome, read
        # off the hero payload the panel already holds in its bootstrap, not
        # chrome themselves. What the templates need is the rendered
        # override, and "" here is the missing-hero branch doing what it does
        # for every other key — which is also what keeps the <style> block
        # absent rather than empty on a store with no hero row at all.
        "site_colors_css": "",
        # LLM-COP-83: the header's contact button switch. A missing hero
        # row hides nothing, the button shown as it was before the switch.
        "header_contact_shown": True,
    }


def test_site_chrome_reads_the_draft_column_when_asked(conn):
    _seeded(conn)
    row = conn.execute(
        "SELECT id, draft FROM sections WHERE kind = 'hero'"
    ).fetchone()
    payload = json.loads(row["draft"])
    payload["brand"] = "Luonnosnimi"
    conn.execute(
        "UPDATE sections SET draft = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row["id"]),
    )
    conn.commit()
    assert site_chrome(conn, "draft")["site_brand"] == "Luonnosnimi"
    assert site_chrome(conn)["site_brand"] != "Luonnosnimi"


def test_header_flag_per_column(conn):
    """The header's contact button switch is read from the hero payload of
    the column asked for (LLM-COP-83): the draft preview shows the owner's
    unpublished choice, the public page the published one. Planted defect
    this catches: reading the published column for both."""
    _seeded(conn)
    row = conn.execute(
        "SELECT id, draft FROM sections WHERE kind = 'hero'"
    ).fetchone()
    payload = json.loads(row["draft"])
    payload["hidden"] = ["header_contact"]
    conn.execute(
        "UPDATE sections SET draft = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row["id"]),
    )
    conn.commit()
    assert site_chrome(conn, "draft")["header_contact_shown"] is False
    assert site_chrome(conn, "published")["header_contact_shown"] is True
    assert site_chrome(conn)["header_contact_shown"] is True


# --- the contact dialog's copy (USR-COP-1) ----------------------------------


def test_contact_dialog_copy_reads_the_stored_yhteydenotto_payload(conn):
    copy = contact_dialog_copy(_seeded(conn))
    contact = dict(SEED_SECTIONS)["yhteydenotto"]
    assert copy["dialog_name_label"] == contact["name_label"]
    assert copy["dialog_email_label"] == contact["email_label"]
    assert copy["dialog_message_label"] == contact["message_label"]
    assert copy["dialog_thanks"] == contact["thanks"]


def test_contact_dialog_copy_still_reads_a_hidden_yhteydenotto(conn):
    """The dialog is included unconditionally and is opened from the header
    button and both hero CTAs, so hiding the Yhteydenotto section must not
    strip the dialog's labels. Read by kind, never through visible_sections —
    which is why this is the test the whole reader exists for."""
    _seeded(conn)
    conn.execute(
        "UPDATE sections SET state = 'hidden' WHERE kind = 'yhteydenotto'"
    )
    conn.commit()
    contact = dict(SEED_SECTIONS)["yhteydenotto"]
    assert contact["name_label"]
    assert (
        contact_dialog_copy(conn)["dialog_name_label"] == contact["name_label"]
    )


def test_contact_dialog_copy_with_no_yhteydenotto_row_is_empty_not_an_error(
    conn,
):
    _seeded(conn)
    conn.execute("DELETE FROM sections WHERE kind = 'yhteydenotto'")
    conn.commit()
    # A DICT EQUALITY for the same reason site_chrome's is one: it names the
    # WHOLE return value, so a fifth key has to be added here deliberately.
    # A pre-migration or blank row must give "" rather than raise — the
    # template reads all four unconditionally.
    assert contact_dialog_copy(conn) == {
        "dialog_name_label": "",
        "dialog_email_label": "",
        "dialog_message_label": "",
        "dialog_thanks": "",
        # LLM-COP-69: no row is the form on, as it was before the flag.
        "contact_form_off": False,
    }


def _set_yhteydenotto_column(conn, column, edit):
    row = conn.execute(
        f"SELECT id, {column} AS payload FROM sections"
        " WHERE kind = 'yhteydenotto'"
    ).fetchone()
    payload = json.loads(row["payload"])
    edit(payload)
    conn.execute(
        f"UPDATE sections SET {column} = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row["id"]),
    )
    conn.commit()


def test_contact_dialog_copy_reads_form_off_per_column(conn):
    """LLM-COP-69: contact_form_off is read from the column asked for, so a
    draft "off" is seen by the editor's draft call and NOT by the default
    (published) call POST /api/messages makes. A missing key is the form on,
    never a raise. Planted defect this catches: the default column reading
    draft."""
    _seeded(conn)
    _set_yhteydenotto_column(
        conn, "draft", lambda p: p.__setitem__("form_off", "off")
    )
    _set_yhteydenotto_column(
        conn, "published", lambda p: p.__setitem__("form_off", "")
    )
    assert contact_dialog_copy(conn)["contact_form_off"] is False
    assert contact_dialog_copy(conn, "draft")["contact_form_off"] is True

    _set_yhteydenotto_column(conn, "published", lambda p: p.pop("form_off"))
    assert contact_dialog_copy(conn)["contact_form_off"] is False


# --- the site-wide style (LLM-COP-22) ---------------------------------------


def _set_hero_style(conn, style, column="published"):
    row = conn.execute(
        "SELECT id, draft, published FROM sections WHERE kind = 'hero'"
    ).fetchone()
    payload = json.loads(row[column])
    payload["style"] = style
    conn.execute(
        f"UPDATE sections SET {column} = ? WHERE id = ?",
        (json.dumps(payload, ensure_ascii=False), row["id"]),
    )
    conn.commit()


def test_site_chrome_reports_the_stored_style(conn):
    """The RAW stored value, passed through untouched.

    "banana" rather than "v2" on purpose: site_chrome must not resolve, filter
    or validate the style — app/styles.py does that at the render call, and
    the panel needs the raw value to tell "" (nothing chosen) apart from a
    style it does not offer. A site_chrome that resolved would mark Perus
    active on a fresh install and make the owner's first click invisible.
    """
    _seeded(conn)
    assert site_chrome(conn)["site_style"] == ""  # seeded: nothing chosen

    _set_hero_style(conn, "banana")
    assert site_chrome(conn)["site_style"] == "banana"


def test_site_chrome_reads_the_style_from_the_requested_column(conn):
    """Draft and published are separate answers, which is the whole reason the
    style needs no route plumbing: the preview asks for "draft" and the public
    page asks for "published", and the same function serves both."""
    _seeded(conn)
    _set_hero_style(conn, "v2", "draft")

    assert site_chrome(conn, "draft")["site_style"] == "v2"
    assert site_chrome(conn)["site_style"] == ""


def test_site_chrome_returns_only_flat_scalars(conn):
    """Every value is a str, and site_style is not special.

    app/sections.py says the chrome is flat on purpose — the public templates
    bind these names directly and app/__init__.py splats them into the render
    context, so a nested dict would arrive as an unusable name in a template
    nobody would notice was broken until the page rendered it. This is the
    guard for the NEXT key, not this one.
    """
    _seeded(conn)
    _set_hero_style(conn, "v2")
    chrome = site_chrome(conn)

    assert chrome  # not vacuously true over an empty dict
    for name, value in chrome.items():
        # LLM-COP-83's header_contact_shown is a bool, contact_dialog_copy's
        # contact_form_off precedent: still a flat scalar, never a dict.
        assert isinstance(value, (str, bool)), (name, type(value).__name__)
