"""Edit mode (LLM-COP-4) — /muokkaa, /muokkaa/esikatselu, the two draft PUTs
(one section, and PUT /api/sections/drafts for 2-6 at once) and
POST /api/publish, against the real routes and the app's real DB file.

Governing spec cp-main-edit: the shell's contains-text criteria are asserted
byte-exact against the served /muokkaa document, one test per addressed
criterion. The spec states no testids, so nothing here invents data-testid
selectors; is-visible criteria are proven as presence in the served document,
matching tests/test_page.py's convention. The preview-* criteria hold because
/muokkaa/esikatselu renders the same page.html the public page tests already
cover; here the preview is proven to render from *drafts* instead.

Brief reviewer checks covered where the test client can reach them:
editing Pääotsikko changes the preview but not the logged-out public page
until Julkaise; a draft <script> in a rich field is stripped server-side;
the Palvelut payload is a real list (a fourth service round-trips to the
public page). Panel behaviors that exist only in the browser (Peruuta,
the live counter, the generated form) are the run-for-real phase's job —
a test client executes no JavaScript.
"""

import copy
import json
import re
import time
from urllib.parse import urlparse

import pytest

from app import db as database
from app.alignment import TEXT_ALIGN_CHOICES
from app.fields import FIELD_LABELS, FIELDS, HIDEABLE
from app.layouts import LAYOUT_DESKTOP_CHOICES, LAYOUT_PHONE_CHOICES
from app.palette import ROLE_TOKENS
from app.sections import badge, draft_sections
from app.seed import SEED_SECTIONS
from app.styles import STYLE_CHOICES, STYLE_TEMPLATES
from tests.conftest import set_section_state
from tests.test_images import VALID_PNG, collect, digests_in_store, upload_aged

SEED_BY_KIND = dict(SEED_SECTIONS)
JSON_ACCEPT = {"Accept": "application/json"}


def hero_payload():
    return copy.deepcopy(SEED_BY_KIND["hero"])


def section_row(app, kind):
    c = database.connect(app.config["DATABASE"])
    try:
        return c.execute(
            "SELECT * FROM sections WHERE kind = ?", (kind,)
        ).fetchone()
    finally:
        c.close()


def all_rows(app):
    c = database.connect(app.config["DATABASE"])
    try:
        return c.execute("SELECT * FROM sections ORDER BY position").fetchall()
    finally:
        c.close()


def put_draft(admin, app, kind, payload):
    """PUT a draft with the caller's key order ON THE WIRE.

    Build the dict in the order you mean: `json=` would serialise through
    the app's JSON provider (sort_keys True) and put an ALPHABETICAL body
    on the wire whatever the literal says.

    The wire's ensure_ascii is provably irrelevant -- the route re-encodes
    with json.dumps(clean, ensure_ascii=False) at app/edit.py:92 before
    storing -- so no test may claim the wire's encoding matters.
    """
    row = section_row(app, kind)
    return admin.put(
        f"/api/sections/{row['id']}/draft",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
        headers=JSON_ACCEPT,
    )


# --- the gate (auth.require_admin over the edit routes) ----------------------


@pytest.mark.parametrize("path", ["/muokkaa", "/muokkaa/esikatselu"])
def test_anonymous_get_redirects_to_yllapito(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert urlparse(response.headers["Location"]).path == "/yllapito"


def test_anonymous_put_preferring_json_gets_401(client):
    response = client.put(
        "/api/sections/1/draft", json=hero_payload(), headers=JSON_ACCEPT
    )
    assert response.status_code == 401
    assert response.get_json() == {"error": "unauthorized"}


def test_anonymous_publish_preferring_json_gets_401(client):
    response = client.post("/api/publish", headers=JSON_ACCEPT)
    assert response.status_code == 401
    assert response.get_json() == {"error": "unauthorized"}


# --- draft PUT, preview, and Julkaise ----------------------------------------


def test_draft_put_stores_the_draft_without_touching_published(
    logged_in_admin, app
):
    payload = hero_payload()
    payload["title"] = "Muokattu otsikko"
    before = section_row(app, "hero")

    response = put_draft(logged_in_admin, app, "hero", payload)
    assert response.status_code == 200

    after = section_row(app, "hero")
    assert json.loads(after["draft"])["title"] == "Muokattu otsikko"
    assert after["published"] == before["published"]  # byte-identical

    # The logged-out public page still shows the published title
    # (brief reviewer check: only publishes after Julkaise).
    html = app.test_client().get("/").get_data(as_text=True)
    assert "Muokattu otsikko" not in html
    assert SEED_BY_KIND["hero"]["title"] in html


def test_preview_renders_from_the_draft(logged_in_admin, app):
    payload = hero_payload()
    payload["title"] = "Muokattu otsikko"
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200

    html = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert "Muokattu otsikko" in html  # the draft, not the published payload


def test_publish_flips_the_public_page(logged_in_admin, app):
    payload = hero_payload()
    payload["title"] = "Muokattu otsikko"
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200

    response = logged_in_admin.post("/api/publish", headers=JSON_ACCEPT)
    assert response.status_code == 200
    assert response.get_json()["published"] == [section_row(app, "hero")["id"]]

    html = app.test_client().get("/").get_data(as_text=True)
    assert "Muokattu otsikko" in html


def test_publish_touches_exactly_the_dirty_rows(logged_in_admin, app):
    payload = hero_payload()
    payload["title"] = "Muokattu otsikko"
    before = {row["kind"]: tuple(row) for row in all_rows(app)}
    old_published = section_row(app, "hero")["published"]
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200

    ids = logged_in_admin.post(
        "/api/publish", headers=JSON_ACCEPT
    ).get_json()["published"]

    hero = section_row(app, "hero")
    assert ids == [hero["id"]]
    assert hero["published"] == hero["draft"]
    assert hero["previous_published"] == old_published
    for row in all_rows(app):
        if row["kind"] == "hero":
            continue
        # Clean rows byte-identical, previous_published untouched.
        assert tuple(row) == before[row["kind"]]
        assert row["previous_published"] is None


def test_noop_put_of_the_seeded_hero_payload_stays_julkaistu(
    logged_in_admin, app
):
    # Two claims, each with its own falsifier (LLM-COP-16):
    # (a) ORDER. The payload is put on the wire ALPHABETISED -- deliberately
    #     not FIELDS["hero"]'s order. validate_payload rebuilds `clean` by
    #     iterating the schema (app/sanitize.py:168, returned at :196), so
    #     storage is byte-identical and the badge stays Julkaistu. A
    #     validate_payload that kept the wire's order would flip it to
    #     Luonnos. put_draft sends the literal's order, so this is real.
    # (b) ENCODING. The seed holds "ä" and "·", and the route re-encodes
    #     with ensure_ascii=False (app/edit.py:92) to match the seed's own
    #     dump (app/seed.py:118). A route that escaped where the seed does
    #     not would rewrite the stored bytes. The WIRE's encoding is NOT
    #     what is guarded here -- the route re-encodes, so it cannot matter.
    payload = hero_payload()
    payload = {name: payload[name] for name in sorted(payload)}
    assert list(payload) != list(FIELDS["hero"])
    assert "ä" in payload["ingress"]
    before = section_row(app, "hero")
    assert before["draft"] == before["published"]

    response = put_draft(logged_in_admin, app, "hero", payload)
    assert response.status_code == 200
    assert response.get_json()["badge"] == "Julkaistu"

    after = section_row(app, "hero")
    assert after["draft"] == before["draft"]  # byte-identical no-op

    # And Julkaise publishes nothing.
    ids = logged_in_admin.post(
        "/api/publish", headers=JSON_ACCEPT
    ).get_json()["published"]
    assert ids == []


def test_put_response_carries_saved_at_and_the_sections_badge(
    logged_in_admin, app
):
    payload = hero_payload()
    payload["title"] = "Muokattu otsikko"
    body = put_draft(logged_in_admin, app, "hero", payload).get_json()

    assert abs(body["saved_at"] - int(time.time())) < 5
    row = section_row(app, "hero")
    # The badge follows app.sections.badge over the real stored row.
    assert body["badge"] == badge(
        row["state"], row["draft"], row["published"]
    )
    assert body["badge"] == "Luonnos"


def test_put_badge_for_a_hidden_section_is_piilotettu(logged_in_admin, app):
    set_section_state(app, "tietoa", "hidden")
    body = put_draft(
        logged_in_admin, app, "tietoa", copy.deepcopy(SEED_BY_KIND["tietoa"])
    ).get_json()
    assert body["badge"] == "Piilotettu"


# --- validation and sanitization at the seam ---------------------------------


def test_oversized_title_answers_400_and_writes_nothing(logged_in_admin, app):
    payload = hero_payload()
    payload["title"] = "x" * 61
    before = section_row(app, "hero")

    response = put_draft(logged_in_admin, app, "hero", payload)

    assert response.status_code == 400
    assert "title" in response.get_json()["errors"]
    after = section_row(app, "hero")
    assert tuple(after) == tuple(before)  # nothing written


def test_put_script_in_rich_field_is_stripped_from_draft_and_preview(
    logged_in_admin, app
):
    # Brief hazard: sanitize on write, so the preview never renders
    # unsanitized HTML into the admin's own session.
    payload = hero_payload()
    payload["ingress"] = "Eheä<script>alert(1)</script> <b>sisältö</b>"
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200

    stored = json.loads(section_row(app, "hero")["draft"])
    assert stored["ingress"] == "Eheä <strong>sisältö</strong>"

    html = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert "alert(1)" not in html
    assert "Eheä <strong>sisältö</strong>" in html


def test_render_rich_sanitizes_a_script_already_published(app):
    # Defense in depth: a <script> forced straight into the published
    # payload (bypassing the write path) still never reaches the page.
    from tests.conftest import edit_published_payload

    def poison(payload):
        payload["ingress"] = "Eheä<script>alert(9)</script> sisältö"

    edit_published_payload(app, "hero", poison)
    html = app.test_client().get("/").get_data(as_text=True)
    assert "alert(9)" not in html
    assert "Eheä sisältö" in html


def test_palvelut_edits_a_real_list_not_a_fixed_three(logged_in_admin, app):
    # Brief reviewer check: the Palvelut payload is a list — a fourth
    # service round-trips through draft and Julkaise to the public page.
    payload = copy.deepcopy(SEED_BY_KIND["palvelut"])
    payload["services"].append("Neljäs palvelu")
    assert len(payload["services"]) == 4
    assert (
        put_draft(logged_in_admin, app, "palvelut", payload).status_code
        == 200
    )
    assert (
        logged_in_admin.post("/api/publish", headers=JSON_ACCEPT).status_code
        == 200
    )

    html = app.test_client().get("/").get_data(as_text=True)
    assert "Neljäs palvelu" in html
    # cp-service-card.service-title: each use states its own contents.
    assert SEED_BY_KIND["palvelut"]["services"][0] in html


def test_unknown_section_id_is_404(logged_in_admin):
    response = logged_in_admin.put(
        "/api/sections/999/draft", json=hero_payload(), headers=JSON_ACCEPT
    )
    assert response.status_code == 404


# --- draft_sections and hidden rows ------------------------------------------


def test_draft_sections_excludes_hidden_rows_by_default(app):
    set_section_state(app, "tietoa", "hidden")
    c = database.connect(app.config["DATABASE"])
    try:
        kinds = [s["kind"] for s in draft_sections(c)]
        assert "tietoa" not in kinds
        with_hidden = draft_sections(c, include_hidden=True)
        assert "tietoa" in [s["kind"] for s in with_hidden]
        hidden = next(s for s in with_hidden if s["kind"] == "tietoa")
        assert hidden["badge"] == "Piilotettu"
    finally:
        c.close()


def test_publish_dirty_publishes_only_the_dirty_row(conn):
    # Step 2 criterion (a), on hand-planted rows: of three rows only the
    # dirty one changes; its previous_published holds the old text; the
    # clean rows' published is byte-identical before and after.
    from app.sections import publish_dirty

    rows = [
        ("hero", 1, '{"title": "a"}', '{"title": "a"}'),
        ("tietoa", 2, '{"nostolause": "uusi"}', '{"nostolause": "vanha"}'),
        ("sijainti", 3, '{"address": "x"}', '{"address": "x"}'),
    ]
    for kind, position, draft, published in rows:
        conn.execute(
            "INSERT INTO sections (kind, position, state, draft, published,"
            " previous_published) VALUES (?, ?, 'published', ?, ?, NULL)",
            (kind, position, draft, published),
        )
    conn.commit()

    dirty_id = conn.execute(
        "SELECT id FROM sections WHERE kind = 'tietoa'"
    ).fetchone()["id"]
    assert publish_dirty(conn) == [dirty_id]

    stored = {
        row["kind"]: row
        for row in conn.execute("SELECT * FROM sections").fetchall()
    }
    assert stored["tietoa"]["published"] == '{"nostolause": "uusi"}'
    assert stored["tietoa"]["previous_published"] == '{"nostolause": "vanha"}'
    for kind, _position, _draft, published in rows:
        if kind == "tietoa":
            continue
        assert stored[kind]["published"] == published
        assert stored[kind]["previous_published"] is None

    # Publishing again is a no-op: nothing is dirty any more.
    assert publish_dirty(conn) == []


def bootstrap_json(html):
    """The panel controller's JSON bootstrap, parsed out of the /muokkaa
    document exactly where edit.js reads it (script#bootstrap)."""
    marker = '<script id="bootstrap" type="application/json">'
    start = html.index(marker) + len(marker)
    return json.loads(html[start : html.index("</script>", start)])


def test_hidden_section_is_absent_from_preview_but_editable(
    logged_in_admin, app
):
    set_section_state(app, "tietoa", "hidden")
    preview = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert SEED_BY_KIND["tietoa"]["nostolause"] not in preview

    # ... while the panel bootstrap still carries it, badge Piilotettu.
    shell = logged_in_admin.get("/muokkaa").get_data(as_text=True)
    sections = bootstrap_json(shell)["sections"]
    tietoa = next(s for s in sections if s["kind"] == "tietoa")
    assert tietoa["payload"]["nostolause"] == SEED_BY_KIND["tietoa"][
        "nostolause"
    ]
    assert tietoa["badge"] == "Piilotettu"


# --- field order end to end (LLM-COP-9) --------------------------------------


def test_bootstrap_fields_keep_declaration_order(logged_in_admin):
    """The served bootstrap lists every kind's fields in app/fields.py
    declaration order, not alphabetically.

    This pins the *input* to section-form.js:227, which draws
    `(only || Object.keys(fields[kind]))` — edit.js passes no `only`, so
    the panel's draw order IS the shipped JSON's key order, and an
    alphabetised bootstrap silently reorders the form (the owner met
    Painike 1 before Yläotsikko, Pääotsikko last). Jinja's |tojson passes
    the environment's json.dumps_kwargs policy explicitly, so only that
    policy — never app.json.sort_keys, which DefaultJSONProvider merely
    setdefaults — decides this order; create_app sets it.

    pytest cannot see the *rendered* order: this suite executes no
    JavaScript. The browser check is what pins the output; this pins what
    the browser is handed.
    """
    html = logged_in_admin.get("/muokkaa").get_data(as_text=True)
    boot = bootstrap_json(html)
    assert list(boot["fields"]) == list(FIELDS)  # the kinds, too
    for kind in FIELDS:
        assert list(boot["fields"][kind]) == list(FIELDS[kind]), kind


def test_bootstrap_carries_hideable(logged_in_admin):
    """The panel learns which elements it may offer to switch off from the
    one declaration in app/fields.py (LLM-COP-83), kinds and order
    included. Planted defect this catches: the key left out of the
    bootstrap."""
    boot = bootstrap_json(logged_in_admin.get("/muokkaa").get_data(as_text=True))
    assert boot["hideable"] == {kind: list(names) for kind, names in HIDEABLE.items()}
    assert list(boot["hideable"]) == list(HIDEABLE)


def test_hidden_round_trips_draft_route(logged_in_admin, app):
    """A draft PUT carrying `hidden: ["title"]` stores the list as sent and
    leaves the title's own text where it was: switching an element off
    keeps its text (LLM-COP-83). Planted defect this catches: a sanitizer
    that drops or empties the list on the way in."""
    payload = hero_payload()
    payload["hidden"] = ["title"]

    response = put_draft(logged_in_admin, app, "hero", payload)
    assert response.status_code == 200

    draft = json.loads(section_row(app, "hero")["draft"])
    assert draft["hidden"] == ["title"]
    assert draft["title"] == SEED_BY_KIND["hero"]["title"]
    assert list(draft) == list(FIELDS["hero"])


def test_panel_receives_layout_choices(logged_in_admin, app):
    """GET /muokkaa hands edit.html both layout vocabularies from
    app/layouts.py (LLM-COP-89), the way it hands it SHAPE_CHOICES, so the
    panel's PC and phone rows draw one button per choice. The rows
    themselves are LLM-COP-84's; this pins what the template receives and
    that each row draws one button per choice with its data value.
    Planted defects this catches: `layouts_phone=` omitted; a row's buttons
    drawn without data-layout."""
    from flask import template_rendered

    seen = []

    def record(sender, template, context, **extra):
        if template.name == "edit.html":
            seen.append(context)

    template_rendered.connect(record, app)
    try:
        response = logged_in_admin.get("/muokkaa")
        assert response.status_code == 200
    finally:
        template_rendered.disconnect(record, app)
    assert len(seen) == 1
    assert seen[0]["layouts_desktop"] == LAYOUT_DESKTOP_CHOICES
    assert seen[0]["layouts_phone"] == LAYOUT_PHONE_CHOICES

    # And the rows draw them (LLM-COP-84): one button per choice, in order,
    # carrying its value in data-layout and its label as its text, inside
    # the row whose data-field names the key it writes. The "" choice is a
    # button too — it is Automaattinen and Allekkain, not an absence.
    page = response.get_data(as_text=True)
    for field, choices in (
        ("layout_desktop", LAYOUT_DESKTOP_CHOICES),
        ("layout_phone", LAYOUT_PHONE_CHOICES),
    ):
        row = re.search(
            rf'<div class="asettelu-row" data-field="{field}" hidden>(.*?)</div>',
            page,
            re.DOTALL,
        )
        assert row, field
        buttons = re.findall(
            r'<button type="button" class="asettelu-option"'
            r' data-layout="([^"]*)">([^<]*)</button>',
            row.group(1),
        )
        assert buttons == list(choices), (field, buttons)


def test_layout_round_trips_draft_route(logged_in_admin, app):
    """A draft PUT carrying `layout_desktop: "right"` and `layout_phone:
    "tabs"` stores both as sent, in FIELDS' key order (LLM-COP-89).
    Planted defect this catches: a sanitizer that drops the key."""
    payload = copy.deepcopy(SEED_BY_KIND["palvelut"])
    payload["layout_desktop"] = "right"
    payload["layout_phone"] = "tabs"

    response = put_draft(logged_in_admin, app, "palvelut", payload)
    assert response.status_code == 200

    draft = json.loads(section_row(app, "palvelut")["draft"])
    assert draft["layout_desktop"] == "right"
    assert draft["layout_phone"] == "tabs"
    assert list(draft) == list(FIELDS["palvelut"])


def test_bootstrap_ships_alignment_choices(logged_in_admin, app):
    """GET /muokkaa hands edit.html TEXT_ALIGN_CHOICES from app/alignment.py
    (LLM-COP-128) as `text_aligns`, the way it hands it the layout
    vocabularies, and the bootstrap's schema carries the key on every kind,
    so the panel's row (LLM-COP-129) renders whatever the module names.
    Planted defects this catches: `text_aligns=` omitted, or bound to a
    literal list rather than the module's."""
    from flask import template_rendered

    seen = []

    def record(sender, template, context, **extra):
        if template.name == "edit.html":
            seen.append(context)

    template_rendered.connect(record, app)
    try:
        response = logged_in_admin.get("/muokkaa")
        assert response.status_code == 200
    finally:
        template_rendered.disconnect(record, app)
    assert len(seen) == 1
    assert seen[0]["text_aligns"] is TEXT_ALIGN_CHOICES

    boot = bootstrap_json(response.get_data(as_text=True))
    for kind in FIELDS:
        assert boot["fields"][kind]["text_align"] == {"type": "plain"}, kind
        assert "text_align" not in boot["field_labels"][kind], kind


def test_panel_draws_alignment_row(logged_in_admin, app):
    """LLM-COP-129: the Tekstin tasaus row sits directly under Asettelu,
    puhelin, inside Muut asetukset, and draws one button per choice of
    TEXT_ALIGN_CHOICES, in order, carrying its value in data-align and its
    label as its text — the "" choice included, which is Oletus. Planted
    defect this catches: the row's buttons drawn from a literal list."""
    page = logged_in_admin.get("/muokkaa").get_data(as_text=True)
    row = re.search(
        r'<div class="tasaus-row" data-field="text_align" hidden>(.*?)</div>',
        page,
        re.DOTALL,
    )
    assert row
    assert re.search(r'<span class="tasaus-text">Tekstin tasaus</span>', row.group(1))
    buttons = re.findall(
        r'<button type="button" class="tasaus-option"'
        r' data-align="([^"]*)">([^<]*)</button>',
        row.group(1),
    )
    assert buttons == TEXT_ALIGN_CHOICES
    assert page.index("Muut asetukset") < page.index('data-field="layout_phone"') < row.start()
    # Directly under: nothing but whitespace and the row's own comment
    # between the phone layout row's end and this one.
    between = page[page.index('data-field="layout_phone"'):row.start()]
    assert between.count("<div") == 0 and between.count("</div>") == 1, between


@pytest.mark.parametrize("kind", ["hero", "yhteydenotto", "sijainti"])
def test_draft_put_round_trips_alignment(logged_in_admin, app, kind):
    """A draft PUT carrying each choice stores it verbatim, in FIELDS' key
    order (LLM-COP-128); an unknown string is stored too — the field is
    `plain` — but the registered `text_align` filter renders it as "".
    Planted defect this catches: no FIELDS entry, so the PUT 400s on an
    undeclared key."""
    stored = []
    for value in [value for value, _label in TEXT_ALIGN_CHOICES] + ["diagonal"]:
        payload = copy.deepcopy(SEED_BY_KIND[kind])
        payload["text_align"] = value

        response = put_draft(logged_in_admin, app, kind, payload)
        assert response.status_code == 200, (kind, value)

        draft = json.loads(section_row(app, kind)["draft"])
        assert draft["text_align"] == value, (kind, value)
        assert list(draft) == list(FIELDS[kind]), (kind, value)
        stored.append(draft)

    render = app.jinja_env.from_string("[{{ p.text_align|text_align }}]")
    assert [render.render(p=p) for p in stored] == [
        "[]",
        "[left]",
        "[center]",
        "[right]",
        "[justify]",
        "[]",
    ]


def test_panel_draw_order_for_hero_matches_the_mockup(logged_in_admin):
    """The hero panel's fields, in the order the browser draws them.

    This encodes section-form.js's draw rule in Python — Object.keys of
    the bootstrapped schema (:227), minus every field with no
    FIELD_LABELS entry, which `if (!labelFor(name)) return;` (:230) skips
    (hero.portrait: the Muotokuva row stands for it). It therefore
    CANNOT notice that JS file changing its rule; the live browser check
    covers that. What it does prove is that the served data, run through
    today's rule, yields the reading order cp-main-edit's panel shows.
    """
    boot = bootstrap_json(logged_in_admin.get("/muokkaa").get_data(as_text=True))
    labels = boot["field_labels"]["hero"]
    drawn = [labels[name] for name in boot["fields"]["hero"] if labels.get(name)]
    assert drawn == [
        "Yläotsikko",
        "Pääotsikko",
        "Alaotsikko",
        "Ingressi",
        "Ingressi (mobiili)",
        "Faktakortit",
        "Yritystiedot",
        "Painike 1",
        "Painike 2",
        # The three site-chrome rows (LLM-COP-10), drawn last because the
        # keys are appended last in FIELDS["hero"]. Their presence here IS
        # the "the admin can set the brand, page title and footer" proof at
        # the panel: the form is generated from FIELDS + FIELD_LABELS, so a
        # labelled key is a drawn input.
        "Sivuston nimi",
        "Selaimen otsikko",
        "Alatunniste",
        # The alt-text row (LLM-COP-25), and it is here for two reasons.
        #
        # Its PRESENCE is the evidence that the owner has a way to set the
        # alt text at all. The whole argument for hero.portrait_alt is that a
        # screen reader gets nothing from the portrait today because no field
        # exists; the value renders as an <img> alt attribute, so there is no
        # text node for the in-place editor to make contenteditable and this
        # generated form is its ONLY editor. A labelled key is a drawn input,
        # so this entry is that input.
        #
        # Its POSITION is a price, not an accident. portrait_alt is hero
        # CONTENT, so it belongs beside the Muotokuva row that owns the
        # picture — but the panel draws in FIELDS order and any position but
        # last rewrites every stored hero payload on the owner's first save
        # and flips every hero badge (app/fields.py's ordering rule). So the
        # alt-text row lands under the site-footer row instead, far from the
        # picture. Pinned here deliberately, so the reason sits beside the
        # fact; moving it is a panel-layout change, never a FIELDS reorder.
        #
        # RENAMED by LLM-COP-30, from "Kuvan tekstivastine". There are two
        # pictures now, and a row called "the image's alt text" sitting next
        # to "Taustakuvan tekstivastine" would not say which image it meant.
        "Muotokuvan tekstivastine",
        # LLM-COP-30 added TWO keys and exactly ONE row, which is the thing
        # this list is asked to pin. hero.background carries no FIELD_LABELS
        # entry — it names an image slot and the panel's Taustakuva row is
        # its control — so `if (!labelFor(name)) return;` skips it and it is
        # never drawn, the hero.portrait precedent. Only its alt text draws,
        # for the same reason portrait_alt does and in the same last
        # position, at the same price.
        "Taustakuvan tekstivastine",
    ]
    assert FIELD_LABELS["hero"].get("portrait") is None  # why it is absent
    # The assertion that PINS the one-row claim above rather than leaving it
    # to arithmetic: background is declared and deliberately unlabelled, so a
    # label added to it would draw a fourteenth row and fail the list.
    assert FIELD_LABELS["hero"].get("background") is None


def test_draft_put_of_a_reordered_payload_is_byte_identical(
    logged_in_admin, app
):
    """A whole-payload save whose keys arrive in a different order stores
    byte-identical text and keeps the badge Julkaistu.

    The panel writes the payload whole, and nothing guarantees a client's
    key order; validate_payload rebuilds `clean` by iterating
    FIELDS[kind] (app/sanitize.py:168), so app/edit.py:92's json.dumps
    output is stable. Without that, a save that changed nothing would rewrite
    the stored text in a new key order, and badge() in app/sections.py —
    a raw *text* comparison of draft against published — would flip
    Julkaistu to Luonnos and mark an untouched section dirty for publish.

    WHY EXPLICIT BYTES, NOT json=: Flask's test client serialises `json=`
    through the app's own JSON provider, whose sort_keys is still True
    (deliberately: it is a different path from Jinja's |tojson policy).
    So `json=` would put an ALPHABETICAL body on the wire whatever order
    the dict literal has, the reordering this test exists to exercise
    would never reach the route, and the test would pass without proving
    anything. Do not "simplify" this back to json=. put_draft (LLM-COP-16)
    now sends the literal's order too, but this test builds its own bytes
    so it can assert the wire order before sending them.
    """
    before = section_row(app, "hero")
    stored = json.loads(before["draft"])
    assert list(stored) == list(FIELDS["hero"])  # the seed's own convention

    reversed_payload = dict(reversed(list(stored.items())))
    body = json.dumps(reversed_payload, ensure_ascii=False)
    assert list(json.loads(body)) == list(reversed(list(FIELDS["hero"])))

    response = logged_in_admin.put(
        f"/api/sections/{before['id']}/draft",
        data=body.encode("utf-8"),
        content_type="application/json",
        headers=JSON_ACCEPT,
    )
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.get_json()["badge"] == "Julkaistu"

    after = section_row(app, "hero")
    assert after["draft"] == before["draft"]  # byte-identical
    assert after["draft"] == after["published"]


# --- the /muokkaa shell (spec cp-main-edit, contains-text byte-exact) --------


@pytest.fixture
def muokkaa_html(logged_in_admin):
    response = logged_in_admin.get("/muokkaa")
    assert response.status_code == 200
    return response.get_data(as_text=True)


SHELL_TEXT_CRITERIA = [
    ("cp-main-edit.edit-topbar.topbar-mode", "Muokkaustila"),
    ("cp-main-edit.edit-topbar.topbar-page", "Etusivu"),
    ("cp-main-edit.edit-topbar.viewport-toggle", "Työpöytä"),
    ("cp-main-edit.edit-topbar.viewport-toggle", "Mobiili"),
    ("cp-main-edit.edit-topbar.esikatsele-button", "Esikatsele"),
    ("cp-main-edit.edit-topbar.julkaise-button", "Julkaise"),
    ("cp-main-edit.editor-panel.panel-tabs", "Sisältö"),
    ("cp-main-edit.editor-panel.panel-tabs", "Ulkoasu"),
    ("cp-main-edit.editor-panel.panel-tabs", "SEO"),
    ("cp-main-edit.editor-panel.panel-section-title.section-name",
     "Aloitusosio"),
    ("cp-main-edit.editor-panel.panel-muotokuva.panel-muotokuva-text",
     "Muotokuva"),
    ("cp-main-edit.editor-panel.panel-muotokuva.panel-muotokuva-text",
     "Pyöreä rajaus"),
    ("cp-main-edit.editor-panel.panel-muotokuva.panel-vaihda", "Vaihda"),
    ("cp-main-edit.editor-panel.muut-osiot", "Muut osiot"),
    ("cp-main-edit.editor-panel.panel-footer.draft-saved-note",
     "Luonnos tallennettu"),
    ("cp-main-edit.editor-panel.panel-footer.panel-peruuta", "Peruuta"),
    ("cp-main-edit.editor-panel.panel-footer.panel-tallenna", "Tallenna"),
]


@pytest.mark.parametrize(
    "address,expected",
    [pytest.param(a, e, id=f"{a}:{e}") for a, e in SHELL_TEXT_CRITERIA],
)
def test_muokkaa_shell_contains_text(muokkaa_html, address, expected):
    assert expected in muokkaa_html, f"{address}: {expected!r} not in /muokkaa"


def test_muokkaa_shows_the_section_position_over_the_real_count(muokkaa_html):
    # cp-main-edit...section-position: the spec's own note calls the count
    # data, and app/templates/edit.html renders it as sections|length. The
    # count used to be typed here as 6, which is only what a fresh seed
    # happens to hold — LLM-COP-36: seed the expectation from the seeded rows
    # instead, so adding a section moves the test with the product rather
    # than turning it red. "Osio" and the " / " separator are the template's
    # own chrome, which no owner can edit, so they stay byte-exact.
    assert f"Osio 1 / {len(SEED_SECTIONS)}" in muokkaa_html


# --- the Ulkoasu tab (LLM-COP-22) -------------------------------------------
#
# The served half only. Whether clicking the tab shows the body, and whether
# clicking an option writes the hero draft, are browser questions and
# tests/browser/test_browser_panel.py asks them in a real Chrome.
#
# The spec's own note on cp-main-edit.editor-panel.panel-tabs says "Ulkoasu
# and SEO contents are shown by no mockup", so the body below is governed by
# no acceptance criterion. The three panel-tabs contains-text criteria in
# SHELL_TEXT_CRITERIA above are unchanged and still green.


def test_the_ulkoasu_tab_is_no_longer_disabled(muokkaa_html):
    """Ulkoasu is reachable; SEO is still not.

    Asserted as an ordered pair over the tab strip rather than by counting
    `disabled` in the document, because the count is true of a page that
    enabled the wrong tab. SEO is in here as the control: it is what proves
    the assertion can distinguish the two, so "no tab is disabled any more"
    fails instead of passing.
    """
    start = muokkaa_html.index('<nav class="panel-tabs">')
    tabs = muokkaa_html[start : muokkaa_html.index("</nav>", start)]

    ulkoasu = tabs[tabs.index("Ulkoasu") - 120 : tabs.index("Ulkoasu")]
    assert "disabled" not in ulkoasu, ulkoasu
    assert 'data-tab="ulkoasu"' in ulkoasu

    seo = tabs[tabs.index("SEO") - 120 : tabs.index("SEO")]
    assert "disabled" in seo, seo


def test_the_ulkoasu_body_offers_exactly_the_declared_styles(muokkaa_html):
    """The body is drawn from STYLE_CHOICES, not written into the template.

    Both the values and the labels are compared to the constant, so adding a
    style to app/styles.py is the whole change (LLM-COP-24 appends one tuple)
    and a hand-written option in the template shows up here as an extra.
    """
    start = muokkaa_html.index('<div class="panel-body" data-panel="ulkoasu"')
    body = muokkaa_html[start : muokkaa_html.index("</div>", start)]

    assert re.findall(r'data-style="([^"]*)"', body) == [
        value for value, _label in STYLE_CHOICES
    ]
    for _value, label in STYLE_CHOICES:
        assert f">{label}</button>" in body, label
    # hidden, so the Sisältö body is what the owner sees on arrival.
    # .panel-body sets no display (app/static/edit.css), so the UA rule wins
    # unaided — which is why the attribute alone is the whole mechanism.
    assert "hidden" in muokkaa_html[start : start + 60]


def test_the_panel_offers_only_styles_the_renderer_can_resolve(muokkaa_html):
    """The menu is a subset of the renderer's table, and V2 is now in it.

    STYLE_TEMPLATES is the renderer's table; STYLE_CHOICES is the panel's
    menu. They stay two constants because shipping a template must not ship
    the menu entry with it, unreviewed — that reason outlives the gap this
    test used to assert.

    STATED AS THE HONEST COST: after LLM-COP-24 the two constants are
    extensionally identical, so the subset check below can no longer
    distinguish them on today's data. It is a fence for the NEXT template,
    not a live distinction, and "resolvable but unoffered" has stopped being
    expressible here. What still bites is an offered value with no template,
    which is a KeyError on the public page — and
    tests/test_style_selection.py's
    test_every_offered_style_renders_a_whole_page is the stronger form of the
    same rule, quantified over the menu.
    """
    offered = [value for value, _ in STYLE_CHOICES]
    assert set(offered) <= set(STYLE_TEMPLATES)
    # A duplicate value would render two buttons wearing the same
    # data-style, and the browser suite locates that attribute strictly.
    assert len(offered) == len(set(offered)), offered
    # ...and V2 is genuinely present in the served menu, not merely present
    # in the constant.
    assert 'data-style="v2"' in muokkaa_html


def test_no_style_option_is_marked_active_before_one_is_chosen(logged_in_admin):
    """The server half of the rule that makes the write observable.

    active_style is the RAW drafted style, deliberately NOT run through
    resolve_style. resolve_style("") is "v1", so resolving here would mark
    Perus active on a fresh install — before anything was ever written — and
    the owner's first click would change nothing on screen. That is the exact
    failure that would make the browser tests below unable to see the write.

    Three states, and the third is the one a subset check would miss: a stored
    style the panel does not OFFER marks nothing, because the mark says "this
    is what is stored", not "this is what you may pick".
    """
    def options(html):
        start = html.index('<div class="panel-body" data-panel="ulkoasu"')
        body = html[start : html.index("</div>", start)]
        return re.findall(r'class="tyyli-option([^"]*)" data-style="([^"]*)"', body)

    fresh = options(logged_in_admin.get("/muokkaa").get_data(as_text=True))
    assert fresh == [("", "v1"), ("", "v2")], fresh  # seeded "" — nothing marked

    def draft_style(style):
        conn = database.connect(
            logged_in_admin.application.config["DATABASE"]
        )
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
        return options(logged_in_admin.get("/muokkaa").get_data(as_text=True))

    assert draft_style("v1") == [(" active", "v1"), ("", "v2")]
    # A stored style the panel does not OFFER: still nothing marked. "banana"
    # rather than "v2" since LLM-COP-24 — v2 is offered now, so it can no
    # longer play this part, and "a style the renderer resolves but the panel
    # does not offer" has stopped being a state that exists. What must survive
    # is the weaker, still-true rule: the mark says "this is what is STORED",
    # not "this is what you may pick", so an unofferable value marks nothing.
    # Marking Perus here would tell the owner they had chosen something they
    # had not.
    assert draft_style("banana") == [("", "v1"), ("", "v2")]
    # ...and the DRAFT column is the one it reads: publishing is not required
    # for the mark to move, and the published column is still "".
    assert draft_style("") == [("", "v1"), ("", "v2")]


def test_the_ulkoasu_body_wears_its_own_heading_class(muokkaa_html):
    """The Ulkoasu heading is .tyyli-title, never a second .section-name.

    Not cosmetic. .section-name names the OPEN SECTION and the browser suite
    locates it strictly (tests/browser/test_browser_panel.py asserts its
    text), so a second element wearing that class fails every one of those
    tests with a strict-mode violation — measured, when the body first carried
    one. This is the guard that keeps the fix from being undone by somebody
    mirroring the Sisältö body's markup.
    """
    assert 'class="tyyli-title"' in muokkaa_html
    assert muokkaa_html.count('class="section-name"') == 1


def test_the_ulkoasu_body_serves_both_colour_controls(muokkaa_html):
    """The two colour rows (USR-COP-2) are inside the Ulkoasu BODY, not a
    fourth tab, and each is a native colour input.

    THE TAB STRIP IS A SPEC CRITERION, and that is why the location is
    asserted rather than assumed: cp-main-edit.editor-panel.panel-tabs AC2
    says item-count 3, so a colour control shipped as a fourth tab would
    contradict a criterion on the server. The Ulkoasu body's contents are
    addressed by no region at all, which is what makes this the one place the
    control can go — reported as a spec delta, never fixed by editing a spec.

    type="color" is asserted because it carries the security argument: a
    native colour input can emit nothing but #rrggbb, which is why the panel
    cannot originate the hostile values app/palette.py's whitelist rejects on
    the READ path. Turn it into a text box and that argument is gone with no
    other test noticing.

    And .tyyli-title is still the ONLY one, for the reason the test above
    gives: a second element wearing a class the browser suite locates
    strictly fails it with a strict-mode violation rather than an assertion.
    """
    start = muokkaa_html.index('<div class="panel-body" data-panel="ulkoasu"')
    body = muokkaa_html[start : muokkaa_html.index("</aside>", start)]
    for role in ("main", "accent"):
        assert (
            f'type="color" class="vari-input" id="vari-{role}"'
            f' data-color="{role}"' in body
        ), role
        assert f'class="button secondary vari-reset" data-color="{role}"' in (
            body
        ), role
    assert body.count('class="vari-input"') == 2
    assert body.count('class="tyyli-title"') == 1
    assert muokkaa_html.count('class="tyyli-title"') == 1


def test_the_colour_swatches_show_the_skin_s_own_colours_by_default(
    logged_in_admin,
):
    """value= is the SKIN's colour, never black, and never the OWNER's.

    An <input type="color"> has no empty state: with no value attribute it
    renders #000000, which would tell an owner who has chosen nothing that
    their header was black. So the server renders the skin's own literals —
    ROLE_TOKENS', the same constants app/palette.py derives from, so there is
    one copy of them and this test fails if a second appears.

    Both skins are asserted, because the value is resolve_style'd: switching
    the drafted style must move the swatch, and a server that rendered V1's
    literals whatever the skin would leave a V2 owner looking at V1's green.
    """
    def swatches(style):
        conn = database.connect(
            logged_in_admin.application.config["DATABASE"]
        )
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
        html = logged_in_admin.get("/muokkaa").get_data(as_text=True)
        return re.findall(
            r'data-color="(\w+)" data-default="(#[0-9a-f]{6})"'
            r' value="(#[0-9a-f]{6})"',
            html,
        )

    # "" is not a style the panel marks, but it IS a style the renderer
    # resolves — to v1 — so the swatch shows v1's colours.
    assert swatches("") == [
        ("main", ROLE_TOKENS["v1"]["default_main"],
         ROLE_TOKENS["v1"]["default_main"]),
        ("accent", ROLE_TOKENS["v1"]["default_accent"],
         ROLE_TOKENS["v1"]["default_accent"]),
    ]
    assert swatches("v2") == [
        ("main", ROLE_TOKENS["v2"]["default_main"],
         ROLE_TOKENS["v2"]["default_main"]),
        ("accent", ROLE_TOKENS["v2"]["default_accent"],
         ROLE_TOKENS["v2"]["default_accent"]),
    ]
    # The two skins really differ, so the assertions above are not both true
    # of a server that ignores the style.
    assert (
        ROLE_TOKENS["v1"]["default_main"] != ROLE_TOKENS["v2"]["default_main"]
    )


# --- LLM-COP-50: the contact-form switch, saved as a draft -------------------


def test_draft_off_changes_preview_not_public(logged_in_admin, app):
    """The panel's switch saves form_off into the DRAFT through the same PUT
    every field uses. Until Julkaise the public page keeps its form and the
    preview shows the page without it; Julkaise carries the switch to the
    public page like any other field. Planted defect this catches:
    render_page reading the draft column for the switch."""
    payload = copy.deepcopy(SEED_BY_KIND["yhteydenotto"])
    payload["form_off"] = "off"
    assert put_draft(logged_in_admin, app, "yhteydenotto", payload).status_code == 200

    public = app.test_client().get("/").get_data(as_text=True)
    assert "header-contact" in public
    assert "cta-contact" in public
    assert "contact-dialog" in public

    preview = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert "preview.js" in preview  # the real preview, not an error page
    for trace in ("header-contact", "cta-contact", "contact-dialog"):
        assert trace not in preview, trace

    response = logged_in_admin.post("/api/publish", headers=JSON_ACCEPT)
    assert response.status_code == 200
    published = app.test_client().get("/").get_data(as_text=True)
    for trace in ("header-contact", "cta-contact", "contact-dialog"):
        assert trace not in published, trace


# --- LLM-COP-80: a switched-off element is a draft like any field -----------


def test_draft_hidden_changes_preview_not_public(logged_in_admin, app):
    """LLM-COP-80 acceptance 6 (integration): a switch is saved as a draft.
    The preview (/muokkaa/esikatselu) loses the element at once, the public
    page keeps it until Julkaise, and Julkaise makes it public. Planted
    defect this catches: render_page reading the draft column."""
    sid = section_row(app, "hero")["id"]
    title = f'data-section="{sid}" data-field="title"'
    assert title in logged_in_admin.get("/").get_data(as_text=True)

    payload = hero_payload()
    payload["hidden"] = ["title"]
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200

    preview = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert title not in preview
    assert title in logged_in_admin.get("/").get_data(as_text=True)

    assert logged_in_admin.post(
        "/api/publish", headers=JSON_ACCEPT
    ).status_code == 200
    assert title not in logged_in_admin.get("/").get_data(as_text=True)


def test_text_kept_when_hidden(logged_in_admin, app):
    """LLM-COP-80 acceptance 2 (integration): switching an element off and
    on again through the draft route leaves its stored text as it was, and
    the preview renders byte-exact what it rendered before. The panel's own
    half (its switch never touching the text box) is the browser test
    test_switch_writes_declaration_order."""
    before = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)

    payload = hero_payload()
    payload["hidden"] = ["subtitle"]
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200
    hidden = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert 'data-field="subtitle"' not in hidden
    draft = json.loads(section_row(app, "hero")["draft"])
    assert draft["subtitle"] == SEED_BY_KIND["hero"]["subtitle"]

    payload["hidden"] = []
    assert put_draft(logged_in_admin, app, "hero", payload).status_code == 200
    after = logged_in_admin.get("/muokkaa/esikatselu").get_data(as_text=True)
    assert after == before
    assert json.loads(section_row(app, "hero")["draft"]) == SEED_BY_KIND["hero"]


# --- LLM-COP-119: several sections' drafts in one write ----------------------


def put_drafts(admin, body):
    """PUT /api/sections/drafts with the caller's key order on the wire (see
    put_draft above for why not json=)."""
    return admin.put(
        "/api/sections/drafts",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        content_type="application/json",
        headers=JSON_ACCEPT,
    )


def seeded(kind, **changes):
    payload = copy.deepcopy(SEED_BY_KIND[kind])
    payload.update(changes)
    return payload


def entry(app, kind, payload):
    return {"id": section_row(app, kind)["id"], "payload": payload}


def audit_events(app):
    c = database.connect(app.config["DATABASE"])
    try:
        return [
            row["event"]
            for row in c.execute("SELECT event FROM audit_log ORDER BY id")
        ]
    finally:
        c.close()


def test_put_drafts_writes_both_or_neither(logged_in_admin, app):
    """A valid first entry is not written when the second is refused: every
    payload is validated before the first UPDATE."""
    hero_id = section_row(app, "hero")["id"]
    tietoa_id = section_row(app, "tietoa")["id"]
    before = [tuple(row) for row in all_rows(app)]

    response = put_drafts(logged_in_admin, {"drafts": [
        entry(app, "hero", seeded("hero", title="Siirretty otsikko")),
        entry(app, "tietoa", seeded("tietoa", facts="ei lista")),
    ]})

    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert list(errors) == [str(tietoa_id)]
    assert str(hero_id) not in errors
    assert [tuple(row) for row in all_rows(app)] == before

    # And the same pair, both valid, lands both.
    response = put_drafts(logged_in_admin, {"drafts": [
        entry(app, "hero", seeded("hero", title="Siirretty otsikko")),
        entry(app, "tietoa", seeded("tietoa", nostolause="Uusi otsikko")),
    ]})
    assert response.status_code == 200, response.get_data(as_text=True)
    assert json.loads(section_row(app, "hero")["draft"])["title"] == (
        "Siirretty otsikko"
    )
    assert json.loads(section_row(app, "tietoa")["draft"])["nostolause"] == (
        "Uusi otsikko"
    )
    assert audit_events(app)[-1] == (
        f"drafts saved sections={hero_id},{tietoa_id}"
    )


def test_put_drafts_matches_single_route_bytes(logged_in_admin, app):
    """The same payload stores the same text and answers the same badge
    through either route — one serializer, ensure_ascii=False."""
    hero_id = str(section_row(app, "hero")["id"])
    for payload in (
        seeded("hero"),  # a no-op save: stays Julkaistu
        seeded("hero", title="Hyvää päivää, Äiti"),  # a change: Luonnos
    ):
        single = put_draft(logged_in_admin, app, "hero", payload)
        assert single.status_code == 200
        single_text = section_row(app, "hero")["draft"]
        # Move the column off that text, so the batch has to write it again.
        assert put_draft(
            logged_in_admin, app, "hero", seeded("hero", title="Väli")
        ).status_code == 200
        assert section_row(app, "hero")["draft"] != single_text

        batch = put_drafts(logged_in_admin, {"drafts": [
            entry(app, "hero", payload),
            entry(app, "tietoa", seeded("tietoa")),
        ]})

        assert batch.status_code == 200, batch.get_data(as_text=True)
        assert section_row(app, "hero")["draft"] == single_text
        answered = batch.get_json()["sections"][hero_id]
        assert answered["badge"] == single.get_json()["badge"]
        assert isinstance(answered["saved_at"], int)


SHAPE_REFUSALS = [
    # (case id, body builder, the error the route must answer)
    ("not-a-dict", lambda e: [e("hero"), e("tietoa")], "malformed"),
    ("drafts-not-a-list", lambda e: {"drafts": e("hero")}, "malformed"),
    ("drafts-missing", lambda e: {"draft": [e("hero"), e("tietoa")]},
     "malformed"),
    ("entry-not-a-dict", lambda e: {"drafts": [e("hero"), "tietoa"]},
     "malformed"),
    ("entry-without-payload",
     lambda e: {"drafts": [e("hero"), {"id": e("tietoa")["id"]}]},
     "malformed"),
    ("id-a-string",
     lambda e: {"drafts": [e("hero"), {**e("tietoa"),
                                       "id": str(e("tietoa")["id"])}]},
     "malformed"),
    ("id-a-bool", lambda e: {"drafts": [e("hero"), {**e("tietoa"), "id": True}]},
     "malformed"),
    ("empty-list", lambda e: {"drafts": []}, "count"),
    ("one-entry", lambda e: {"drafts": [e("hero")]}, "count"),
    ("seven-entries",
     lambda e: {"drafts": [e("hero")] + [
         {"id": 1000 + n, "payload": {}} for n in range(6)]},
     "count"),
    ("repeated-id", lambda e: {"drafts": [e("hero"), e("hero")]}, "repeated"),
]


@pytest.mark.parametrize(
    "build, expected",
    [case[1:] for case in SHAPE_REFUSALS],
    ids=[case[0] for case in SHAPE_REFUSALS],
)
def test_put_drafts_refuses_shape(logged_in_admin, app, build, expected):
    """Each malformed batch answers 400 with its reason and writes nothing.
    The entries' payloads are valid changes, so a dropped check would write."""
    from app.edit import DRAFTS_COUNT, DRAFTS_MALFORMED, DRAFTS_REPEATED

    messages = {
        "malformed": DRAFTS_MALFORMED,
        "count": DRAFTS_COUNT,
        "repeated": DRAFTS_REPEATED,
    }

    def e(kind):
        return entry(app, kind, seeded(kind, **(
            {"title": "Muutettu"} if kind == "hero" else {"nostolause": "Muutettu"}
        )))

    before = [tuple(row) for row in all_rows(app)]

    response = put_drafts(logged_in_admin, build(e))

    assert response.status_code == 400
    assert response.get_json() == {"error": messages[expected]}
    assert [tuple(row) for row in all_rows(app)] == before


def test_put_drafts_accepts_all_six_sections(logged_in_admin, app):
    """The batch's upper bound is inclusive: one changed entry for each of the
    six seeded sections is written, so a narrowed DRAFTS_MAX would refuse it."""
    changes = {
        "hero": ("title", "Kuusi kerralla"),
        "tietoa": ("section_label", "TIETOA UUSI"),
        "palvelut": ("section_label", "PALVELUT UUSI"),
        "vastaanottoajat": ("section_label", "AJAT UUSI"),
        "yhteydenotto": ("section_label", "YHTEYS UUSI"),
        "sijainti": ("section_label", "SIJAINTI UUSI"),
    }
    assert set(changes) == set(SEED_BY_KIND)
    ids = {str(section_row(app, kind)["id"]) for kind in changes}

    response = put_drafts(logged_in_admin, {"drafts": [
        entry(app, kind, seeded(kind, **{field: value}))
        for kind, (field, value) in changes.items()
    ]})

    assert response.status_code == 200, response.get_data(as_text=True)
    assert set(response.get_json()["sections"]) == ids
    for kind, (field, value) in changes.items():
        assert json.loads(section_row(app, kind)["draft"])[field] == value


def test_put_drafts_refuses_an_unknown_id_writing_nothing(logged_in_admin, app):
    before = [tuple(row) for row in all_rows(app)]

    response = put_drafts(logged_in_admin, {"drafts": [
        entry(app, "hero", seeded("hero", title="Muutettu")),
        {"id": 999, "payload": seeded("tietoa")},
    ]})

    assert response.status_code == 404
    assert response.get_json() == {"error": "not found", "id": 999}
    assert [tuple(row) for row in all_rows(app)] == before


def test_put_drafts_keeps_moved_picture(logged_in_admin, app):
    """A picture block moved from one section to another: its digest is
    named by the destination when the write collects, so it survives — and
    goes once nothing names it, so the first half is not vacuous."""
    digest = upload_aged(app, logged_in_admin, VALID_PNG)
    picture = {"type": "picture", "image": digest, "alt": "Vastaanotto"}
    assert put_draft(
        logged_in_admin, app, "palvelut", seeded("palvelut", blocks=[picture])
    ).status_code == 200
    assert digest not in collect(app)

    response = put_drafts(logged_in_admin, {"drafts": [
        entry(app, "palvelut", seeded("palvelut")),
        entry(app, "tietoa", seeded("tietoa", blocks=[picture])),
    ]})

    assert response.status_code == 200, response.get_data(as_text=True)
    assert json.loads(section_row(app, "palvelut")["draft"])["blocks"] is None
    assert json.loads(section_row(app, "tietoa")["draft"])["blocks"] == [
        picture
    ]
    assert digest in digests_in_store(app)
    assert digest not in collect(app)

    assert put_draft(
        logged_in_admin, app, "tietoa", seeded("tietoa")
    ).status_code == 200
    assert digest not in digests_in_store(app)


def test_put_drafts_is_admin_only(client, app):
    """The pinned sweep is tests/test_auth.py GATED_PATHS; this is the
    anonymous fetch's answer, as for its sibling above."""
    before = [tuple(row) for row in all_rows(app)]
    response = client.put(
        "/api/sections/drafts",
        json={"drafts": [entry(app, "hero", seeded("hero", title="x")),
                         entry(app, "tietoa", seeded("tietoa"))]},
        headers=JSON_ACCEPT,
    )
    assert response.status_code == 401
    assert response.get_json() == {"error": "unauthorized"}
    assert [tuple(row) for row in all_rows(app)] == before
