"""In-place editing over the V2 template, driven in a real Chrome
(LLM-COP-23).

THE HAZARD THIS FILE EXISTS FOR, in LLM-COP-18's own words: "the direct
in-place editor binds to `data-section` attributes rendered into the
public template, so V2's template must carry the same bindings or
in-place editing silently stops working on V2 — a defect shape this
project has already shipped once (LLM-COP-6's focus-steal)."

tests/test_page_v2.py fences the markup: the two templates render the
same set of (section id, field name) pairs. That is necessary and it is
not sufficient. An attribute present in the document proves nothing about
whether direct-edit.js bound it, whether the element can be focused,
whether something in V2's stylesheet sits on top of it, or whether the
value reaches the store. Those are browser questions and this is where
they are asked.

WHY THE FIXTURE GUARDS AGAINST A FALLBACK. Until LLM-COP-24 there was no
URL that served V2, so this file registered a test-local route that named
page_v2.html literally. V2 is selectable now and these tests reach the
product's own /muokkaa/sivu instead — which costs something the harness
did not: an unknown style resolves to V1 BY DESIGN (app/styles.py), so a
subtly wrong selection would serve this file V1, every sweep below would
type into V1's bindings, and all of it would pass while proving nothing
about V2. The harness could not fall back; a real URL can. So the fixture
asserts the served document IS V2 before any test runs — the stylesheet
link and a class page.html contains zero times — and that assertion is
what replaces the property the harness provided.

NO SAMPLE COPY IS ASSERTED. Every value typed below is compared against
what the page itself shows, never against a literal: the seven V2
documents assert three strings in total and the rest of that page is the
owner's data.
"""

import json
import re

import pytest

from app import db as database
from app.fields import SECTION_NAMES
from tests.browser.conftest import (
    V2_STYLESHEET,
    drafts_by_kind,
    grip_of,
    ids_by_kind,
    mark_document,
    png_bytes,
    press_and_move,
    reloaded,
    section_writes,
    seed_tietoa_blocks,
    set_hero_draft_style,
    stored_names,
)
from tests.browser.conftest import (
    band as drawn_band,
)
from tests.conftest import (
    assert_absent_from_app,
    edit_published_payload,
    section_rows,
    set_section_state,
)

# Only page_v2.html emits this class — measured, eleven times there and
# zero times in page.html — so it is what tells a served V2 apart from a
# fallback to V1 that would otherwise look like a healthy page.
V2_ONLY_CLASS = ".v2-hero"


@pytest.fixture
def v2_page(page, live_app):
    """conftest.py's signed-in page, landed on the REAL /muokkaa/sivu with
    the drafted style set to v2 — and NOT yielded until the document that
    came back is actually V2.

    The guard is the point. /muokkaa/sivu renders whatever the drafted
    style resolves to, and resolve_style turns anything it does not know
    into "v1" rather than raising, because a stored style must never be
    able to 500 a page. That is right for the product and it is a trap for
    this file: a fixture that planted a value the renderer did not know
    would hand every test below a V1 document, and every one of them would
    pass against V1's bindings. Measured: resolve_style("banana") is "v1",
    and page.html contains v2-hero zero times.
    """
    set_hero_draft_style(live_app, "v2")
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    assert page.locator(V2_STYLESHEET).count() == 1, (
        "/muokkaa/sivu did not serve the V2 skin — the drafted style fell "
        "back to V1, and every test in this file would have passed against "
        "V1's bindings"
    )
    assert page.locator(V2_ONLY_CLASS).count() > 0, (
        f"the served document links style-v2.css but carries no "
        f"{V2_ONLY_CLASS}"
    )
    return page


def drafts(app):
    """Every section's draft payload, straight from the app's own DB file."""
    conn = database.connect(app.config["DATABASE"])
    try:
        return {
            str(row["id"]): json.loads(row["draft"])
            for row in conn.execute("SELECT id, draft FROM sections")
        }
    finally:
        conn.close()


def activate(page, field):
    """Put the caret in one bound field and return its locator.

    focus(), not click(). Direct edit mode's own chrome is two FIXED bars
    plus a toolbar that floats over whichever field is active, so a
    synthetic click at an element's centre is intercepted by the chrome
    for any field that happens to scroll under it — which is a fact about
    the harness, not about the product, and it makes a whole-page sweep
    impossible to write with click().

    Nothing is lost: direct-edit.js activates on the `focus` event
    (:315-317), so focus is the real entry point, and the click path has
    its own test — test_clicking_a_bound_button_on_v2_edits_it_and_leaves
    _the_dialog_shut, which is where the pointer behaviour belongs.
    """
    locator = page.locator(
        f'[data-section="{field["sid"]}"][data-field="{field["name"]}"]'
    )
    locator.focus()
    return locator


def bound_fields(page):
    """Every [data-field] the browser can actually reach: its section id,
    its section's kind, its field name, whether the schema calls it rich,
    and whether it is laid out at this viewport.

    Read out of the live DOM, not out of a list here — a list would be the
    same restatement of app/templates/page_v2.html that would go stale at
    exactly the moment a field stops being bound.
    """
    return page.evaluate(
        """() => {
            const boot = JSON.parse(
                document.getElementById('direct-bootstrap').textContent
            );
            const kinds = {};
            boot.sections.forEach(s => { kinds[s.id] = s.kind; });
            return Array.from(document.querySelectorAll('[data-field]')).map(el => {
                const sid = el.getAttribute('data-section');
                const name = el.getAttribute('data-field');
                const d = (boot.fields[kinds[sid]] || {})[name];
                return {
                    sid: sid,
                    kind: kinds[sid],
                    name: name,
                    rich: !!d && d.type === 'rich',
                    known: !!d,
                    shown: !!el.offsetParent || el.getClientRects().length > 0,
                    editable: el.isContentEditable
                };
            });
        }"""
    )


def test_every_rule_in_the_v2_stylesheet_actually_parses(v2_page, live_app):
    """A real CSS parser, asked whether it kept every rule in the file.

    This caught a shipped defect while this artifact was being built: one
    missing ")" on the second url() of .v2-trees' background-image made
    the parser swallow EVERY rule after it — the hero card, the bands, the
    portrait, the contact card, the footer and the dialogs, ninety rules,
    silently. A stylesheet does not fail loudly; it just stops applying,
    and the page still renders, so nothing else in this suite would have
    said a word.

    Reimplementing a CSS parser here to check for balance would only prove
    that reimplementation right. So the browser's own parser is asked, and
    the assertion is that no selector present in the source text is
    missing from the parsed sheet.
    """
    missing = v2_page.evaluate(
        """async (base) => {
            const css = await (
                await fetch(base + '/static/style-v2.css')
            ).text();
            const norm = s => s.trim()
                               .replace(/\\s*,\\s*/g, ', ')
                               .replace(/\\s+/g, ' ');

            const sheet = new CSSStyleSheet();
            await sheet.replace(css);
            const parsed = new Set();
            const walk = rules => {
                for (const rule of rules) {
                    if (rule.selectorText) parsed.add(norm(rule.selectorText));
                    if (rule.cssRules) walk(rule.cssRules);
                }
            };
            walk(sheet.cssRules);

            // Every selector in the SOURCE, read by scanning to each '{'.
            // Not a per-line regex: a selector list wrapped across lines
            // would report its own continuation as missing, which is a
            // false alarm, and a fence that cries wolf gets deleted.
            const stripped = css.replace(/\\/\\*[\\s\\S]*?\\*\\//g, '');
            const wanted = [];
            let buffer = '';
            for (const ch of stripped) {
                if (ch === '{') {
                    const selector = buffer.trim();
                    if (selector && !selector.startsWith('@')) {
                        wanted.push(norm(selector));
                    }
                    buffer = '';
                } else if (ch === '}') {
                    buffer = '';
                } else {
                    buffer += ch;
                }
            }
            return wanted.filter(sel => !parsed.has(sel));
        }""",
        live_app.base_url,
    )
    assert missing == [], (
        "these rules are in app/static/style-v2.css but the browser's CSS "
        f"parser dropped them: {missing}"
    )


def hero_skin(page):
    """What the browser actually paints for the hero fade and the hero card.

    Computed style, read off the live document — not the source text. The
    stylesheet is where these values are written, but a media query, a
    later rule or a shorthand that resets a longhand all decide what the
    element ends up with, and only the browser knows that.
    """
    return page.evaluate(
        """() => {
            const read = selector => {
                const el = document.querySelector(selector);
                if (!el) return null;
                const s = getComputedStyle(el);
                const r = el.getBoundingClientRect();
                return {
                    backgroundImage: s.backgroundImage,
                    backgroundColor: s.backgroundColor,
                    clipPath: s.clipPath,
                    filter: s.filter,
                    borderTopLeftRadius: s.borderTopLeftRadius,
                    width: r.width,
                    height: r.height
                };
            };
            return {
                fade: read('.v2-hero-fade'),
                card: read('.v2-hero-card')
            };
        }"""
    )


def assert_plain_hero(skin, where):
    """The whole of LLM-COP-29, stated once and asked at both widths.

    The fade is a fade: one gradient and no drawn shape, still occupying
    space — its spec region (v2-cp-hero.hero-photo.hero-trees, and
    v2-cp-phone-hero.hero.hero-photo.hero-trees) is is-visible only, so
    restyling satisfies it and vanishing would not.

    The card is a plain card: nothing cut off it, nothing painted over it,
    white, and rounded. clip-path and filter are named because the phone
    rule used to reset them and no longer does — if the desktop rule ever
    gets its clip or its drop-shadow back, the phone width is where that
    now shows up too.
    """
    fade = skin["fade"]
    assert fade is not None, f"{where}: no .v2-hero-fade in the document"
    assert "gradient" in fade["backgroundImage"], (
        f"{where}: the fade paints no gradient: {fade['backgroundImage']!r}"
    )
    assert "url(" not in fade["backgroundImage"], (
        f"{where}: the fade is painting an image layer again — the tree "
        f"SVGs are back: {fade['backgroundImage']!r}"
    )
    assert fade["width"] > 0 and fade["height"] > 0, (
        f"{where}: the fade has no client rect, so its region's only "
        f"criterion (is-visible) is broken: {fade}"
    )

    card = skin["card"]
    assert card is not None, f"{where}: no .v2-hero-card in the document"
    assert card["clipPath"] == "none", (
        f"{where}: the card is clipped again — the torn edge is back: "
        f"{card['clipPath']!r}"
    )
    assert card["backgroundImage"] == "none", (
        f"{where}: the card is painting a layer over its ground — the "
        f"ruled-line texture is back: {card['backgroundImage']!r}"
    )
    assert card["backgroundColor"] == "rgb(255, 255, 255)", (
        f"{where}: the card is not white: {card['backgroundColor']!r}"
    )
    assert card["filter"] == "none", (
        f"{where}: the card carries a filter — the drop-shadow is back: "
        f"{card['filter']!r}"
    )
    assert card["borderTopLeftRadius"] != "0px", (
        f"{where}: the card has square corners: "
        f"{card['borderTopLeftRadius']!r}"
    )


def test_the_hero_is_a_plain_card_over_a_plain_fade_at_both_widths(v2_page):
    """LLM-COP-29, asked of the browser at desktop and at phone.

    Both widths, because the deletions this covers were on both sides of
    the one media query in the file. Desktop lost the two tree-SVG layers
    and the card's ruled lines, clip-path and drop-shadow filter; the
    phone rule then lost `background`, `clip-path: none` and `filter:
    none`, which were only ever undoing what desktop no longer does. That
    last part is the half a source diff cannot check: those three lines
    are dead because the base rule now agrees with them, and the only way
    to know they were dead rather than load-bearing is to read the phone
    width back out of a real browser.

    The viewport is moved rather than a second page opened: 1280 (the
    fixture's own, conftest.py:39) is above the file's single
    @media (max-width: 720px) and 390 is inside it, so one document is
    asked both questions.
    """
    assert_plain_hero(hero_skin(v2_page), "at 1280")

    v2_page.set_viewport_size({"width": 390, "height": 844})
    assert_plain_hero(hero_skin(v2_page), "at 390")


# --- the hazard, asked of the browser ---------------------------------------


def test_direct_edit_binds_every_bound_field_on_v2(v2_page):
    """Attributes in the document are not bindings. direct-edit.js makes
    each one contenteditable at boot (:277-323, via bindPlain/bindRich),
    and an element it skipped — an unknown field name, a kind it has no
    descriptor for — stays a plain, silent, uneditable node.

    So this asks the DOM: is every field the V2 template marked actually
    contenteditable now? That is the question "does in-place editing work
    on V2" reduces to a single assertion.
    """
    fields = bound_fields(v2_page)
    assert fields, "no [data-field] elements in the V2 direct edit document"

    unknown = [f for f in fields if not f["known"]]
    assert not unknown, f"data-field names nothing in the schema: {unknown}"

    unbound = [(f["sid"], f["name"]) for f in fields if not f["editable"]]
    assert not unbound, (
        "in-place editing is dead on V2 for these fields — they carry the "
        f"attributes but direct-edit.js did not bind them: {unbound}"
    )


def test_the_section_name_chips_reach_their_bands_on_v2(v2_page, expect):
    """direct-edit.js finds each band by section[data-kind="..."] and moves
    the chip into it (:62-71). A band missing the attribute keeps no name
    and nothing raises."""
    chips = v2_page.locator(".direct-section-name")
    sections = v2_page.locator("main section[data-kind]")
    assert chips.count() == sections.count() > 0


def test_the_portrait_pill_is_anchored_to_the_portrait_on_v2(v2_page, expect):
    """direct-edit.js anchors the disabled "Vaihda kuva" pill as the
    portrait's next sibling (:75-78) — guarded by `if (portrait)`, so a
    template without .portrait loses the control in silence. V2 moves the
    portrait out of the hero and into the editorial band; the pill has to
    follow it there."""
    anchored = v2_page.evaluate(
        """() => {
            const portrait = document.querySelector('.portrait');
            if (!portrait) return 'no .portrait in the V2 document';
            const next = portrait.nextElementSibling;
            return next && next.classList.contains('direct-portrait-pill')
                ? 'ok' : 'pill not anchored to the portrait';
        }"""
    )
    assert anchored == "ok", anchored


def test_typing_into_every_visible_bound_field_registers_a_change(
    v2_page, expect
):
    """One keystroke into each field the viewport actually shows, and the
    publish bar's change count after each one.

    The count is derived per FIELD (direct-edit.js:104-112), so it rising
    by exactly one each time is the proof that the field just typed into
    was a distinct, correctly-attributed binding — not that some other
    element absorbed the text. A field bound to the wrong section id would
    still take a character and would still show a count; it would not
    count up in step.

    THE THREE NEUTRAL KINDS ARE NAMED (LLM-COP-24). palvelut,
    vastaanottoajat and sijainti are the kinds V2 has no design for and
    renders in the neutral prose band, and this sweep is derived from the
    live DOM — so if a band stopped being LAID OUT the sweep would simply
    get shorter and still pass. Nothing else catches that. A missing
    BINDING is caught (tests/test_page_v2.py compares the two templates'
    binding sets), but a band hidden by CSS keeps every attribute in the
    markup: `shown` filters on offsetParent/getClientRects above, and
    test_no_bound_field_on_v2_is_covered_by_something_else early-returns on
    the same condition, so display:none is invisible to both. Naming the
    kinds is what makes "V2 renders all six, explicitly not hidden" a claim
    this file can fail.

    Satisfiable by measurement, not by hope: each of the three binds
    exactly one field on V2 — palvelut.more_label, vastaanottoajat's
    booking_note and sijainti.address — and none of them sits behind a
    viewport class, so all three are laid out at this layer's fixed
    1280x900.
    """
    fields = [f for f in bound_fields(v2_page) if f["shown"]]
    assert len(fields) > 1, fields

    swept = {f["kind"] for f in fields}
    unreached = [
        kind
        for kind in ("palvelut", "vastaanottoajat", "sijainti")
        if kind not in swept
    ]
    assert unreached == [], (
        "V2's neutral bands are published and bound, but this sweep never "
        f"reached them — nothing laid out for: {unreached}"
    )

    for index, field in enumerate(fields, start=1):
        activate(v2_page, field)
        v2_page.keyboard.type("x")
        assert v2_page.locator(".direct-changes-count").text_content() == str(
            index
        ), (
            f"after typing into {field['sid']}.{field['name']} the publish "
            "bar did not count it as its own change"
        )


def test_editing_v2_round_trips_through_the_real_store(
    v2_page, expect, live_app
):
    """Every plain field typed into, saved through the product's own PUT
    /api/sections/<id>/draft, and then read back out of the database file.

    The store is compared against the ELEMENT'S OWN TEXT, never a literal:
    click() drops the caret wherever it lands, so any literal here would be
    asserting the browser's caret behaviour by accident — and, more to the
    point, every one of these values is the owner's copy, which this suite
    does not pin. What must hold is that the page and the store agree.

    Rich fields are excluded from the equality only because their stored
    value is HTML and textContent is not; that they changed at all is
    asserted separately below.
    """
    before = drafts(live_app)
    fields = [f for f in bound_fields(v2_page) if f["shown"]]

    for field in fields:
        activate(v2_page, field)
        v2_page.keyboard.type("X")

    v2_page.click(".direct-tallenna")
    # State, not time: a landed save rebaselines lastSaved and the badge
    # goes hidden (direct-edit.js:114-119).
    expect(v2_page.locator(".direct-changes")).to_be_hidden()

    after = drafts(live_app)
    for field in fields:
        sid, name = field["sid"], field["name"]
        stored = after[sid][name]
        assert stored != before[sid][name], f"{sid}.{name} never reached the store"
        if not field["rich"]:
            shown = v2_page.locator(
                f'[data-section="{sid}"][data-field="{name}"]'
            ).text_content()
            assert stored == shown, f"{sid}.{name}: store {stored!r} page {shown!r}"


def test_clicking_a_bound_button_on_v2_edits_it_and_leaves_the_dialog_shut(
    v2_page, expect
):
    """LLM-COP-6's defect, asked again of the other skin.

    The subject is V2's HERO .cta-contact — a bound field (contact_label)
    that is also a dialog opener, which is the exact collision LLM-COP-6
    shipped once. The rule is a single capture-phase listener on the
    document (direct-edit.js:346-355); with the dialog open its backdrop
    swallows pointer events and editing stops dead.

    It used to point at the contact card's Lähetä. Both skins render TWO
    .cta-contact openers again since USR-COP-1 — the hero's and the card's —
    so the locator below is SCOPED to .v2-hero-card rather than left to
    resolve by document order. Either would reproduce the defect now; the
    hero is the one this test has always been about. The card button's own
    direct-edit behaviour has its own test, in
    tests/browser/test_browser_contact_submit.py.

    .contact-panel carries the visibility assertion, not .contact-dialog:
    the wrapper has no layout rule of its own and reports itself hidden
    with the dialog wide open.
    """
    send = v2_page.locator(".v2-hero-card .cta-contact")
    expect(send).to_be_visible()
    send.click()

    expect(v2_page.locator(".direct-field-tag")).to_be_visible()
    expect(v2_page.locator(".contact-panel")).to_be_hidden()
    expect(v2_page.locator(".contact-dialog")).to_have_attribute("hidden", "")


def test_no_bound_field_on_v2_is_covered_by_something_else(v2_page):
    """The occlusion class of defect LLM-COP-11 fixed once in V1, asked of
    V2's stylesheet — a second stylesheet is a second place for it.

    For every visible bound field the centre of its own box must hit-test
    to that field, or to something inside it. A sticky header, the fixed
    edit bars, the hero card's clip-path or a z-index that lost can each
    put a field under something the owner cannot click through, and none
    of that is visible in the markup.
    """
    covered = v2_page.evaluate(
        """() => {
            const bad = [];
            document.querySelectorAll('[data-field]').forEach(el => {
                if (!el.offsetParent && !el.getClientRects().length) return;
                const box = el.getBoundingClientRect();
                if (box.width === 0 || box.height === 0) {
                    bad.push(el.getAttribute('data-field') + ': zero box');
                    return;
                }
                const y = box.top + box.height / 2;
                if (y < 0 || y > window.innerHeight) return;  // off-screen
                const hit = document.elementFromPoint(box.left + box.width / 2, y);
                if (!hit || !(el === hit || el.contains(hit))) {
                    bad.push(
                        el.getAttribute('data-field') + ': hit ' +
                        (hit ? hit.tagName + '.' + (hit.className || '') : 'null')
                    );
                }
            });
            return bad;
        }"""
    )
    assert covered == [], covered


# --- the same picture, the same words, the OTHER skin (LLM-COP-25) ---------

V2_PORTRAIT_ALT = "Ikkunan edessä seisova henkilö, otettu sivusta, päivänvalossa"
# LLM-COP-30's second description, for the second picture. Deliberately not a
# variant of the first: the test below asserts each alt lands on ITS OWN
# image, so two strings that shared a prefix could pass a mixed-up build.
V2_BACKGROUND_ALT = "Valoisa vastaanottotila ylhäältä kuvattuna, leveä rajaus"
# LLM-COP-28's third, and it belongs to the field V2 STOPPED drawing:
# hero.portrait. A third distinct subject for the same reason the second is
# not a variant of the first — the test below asserts this string is ABSENT
# from the served V2 document, and an absence claim over a string that shares
# a prefix with a present one is worth nothing.
V2_HERO_PORTRAIT_ALT = "Kasvokuva kirjahyllyn edessä, tumma tausta"
V2_RENAMED_KICKER = "NÄIN AUTAN SINUA ETEENPÄIN"


def section_id(app, kind):
    conn = database.connect(app.config["DATABASE"])
    try:
        return conn.execute(
            "SELECT id FROM sections WHERE kind = ?", (kind,)
        ).fetchone()["id"]
    finally:
        conn.close()


def put_draft(page, base_url, sid, payload):
    """PUT one whole payload through the BROWSER's own authenticated session.

    page.request shares the context's cookies, so this is the real route with
    the real session — not a second client minted in Python, which would say
    nothing about the page under test being signed in.
    """
    response = page.request.put(
        f"{base_url}/api/sections/{sid}/draft",
        data=payload,
        headers={"Accept": "application/json"},
    )
    assert response.ok, response.text()


def publish(page, base_url):
    response = page.request.post(
        f"{base_url}/api/publish", headers={"Accept": "application/json"}
    )
    assert response.ok, response.text()


def test_the_two_v2_images_render_their_own_reference_and_alt_text(
    v2_page, expect, live_app
):
    """Gate item 3 for the second skin: uploaded images render with their
    alt text under V2 as well as V1.

    V2 draws TWO stored references, AND THEY COME FROM TWO SECTIONS.

    LLM-COP-30 split them: until then this test asserted the SAME ref and the
    SAME alt on both selectors, because there was one reference painted
    twice. It then asserted a different pair on each — hero.background in the
    full-bleed photograph and hero.portrait in the tietoa band's circle —
    which was the defect turned into its fix, but both values still came out
    of the HERO row, hoisted across the section boundary by a namespace pass
    at the bottom of page_v2.html.

    LLM-COP-28 deletes that hoist. The band that draws a picture is the
    section that STORES it, so the circle reads tietoa.image and
    tietoa.image_alt, and hero.portrait reaches this document nowhere at all.
    Two sections are drafted below where one was, and the last block asserts
    the absence: the hero portrait is planted with a real digest and must not
    appear.

    Each is asserted as a TRIPLE: src, alt AND naturalWidth. src and alt
    together are what make the two references distinguishable — a build that
    fed the hero from portrait again would put the right alt beside the wrong
    picture, or the same picture in both bands, and each of those fails a
    different line below. naturalWidth is the third, since an alt on an image
    that never loaded describes nothing.

    HOW THIS DIFFERS FROM THE V1 PROOF, said plainly rather than left to be
    assumed. The V1 test in tests/browser/test_browser_panel.py drives the
    owner's whole path — the file goes in through the real .vaihda-input and
    the alt text is TYPED into the panel's Muotokuvan tekstivastine row. Here
    both are planted through the real routes on the browser's own
    authenticated session, because there is one panel and that row is already
    proven typeable in it; what is new on this side is the rendering. This
    test's claim is about page_v2.html, not about the editor.

    The v2_page fixture is what makes it a claim about V2 at all: it refuses
    to yield unless the served document really came back as the V2 skin, and
    the public page is checked for the same link before anything is read off
    it.
    """
    assert_absent_from_app(V2_PORTRAIT_ALT)
    assert_absent_from_app(V2_BACKGROUND_ALT)
    assert_absent_from_app(V2_HERO_PORTRAIT_ALT)
    base = live_app.base_url

    def upload_png(name, width, height):
        response = v2_page.request.post(
            f"{base}/api/kuvat",
            multipart={
                "kuva": {
                    "name": name,
                    "mimeType": "image/png",
                    "buffer": png_bytes(width, height),
                }
            },
            headers={"Accept": "application/json"},
        )
        assert response.ok, response.text()
        return response.json()["ref"]

    # Different sizes, so genuinely different bytes and different digests:
    # /api/kuvat dedupes by content, so two identical PNGs would answer one
    # ref and this test could not tell the two bands apart at all.
    ref = upload_png("muotokuva.png", 56, 56)
    background_ref = upload_png("taustakuva.png", 72, 48)
    assert background_ref != ref

    # A third upload for the hero's own portrait. It goes in so that the
    # absence assertion at the end is about a field that HOLDS something: a
    # `not in` over an empty portrait would hold whatever the template did.
    hero_portrait_ref = upload_png("hero-muotokuva.png", 64, 40)
    assert len({ref, background_ref, hero_portrait_ref}) == 3

    hero_sid = section_id(live_app, "hero")
    payload = drafts(live_app)[str(hero_sid)]
    payload["portrait"] = hero_portrait_ref
    payload["portrait_alt"] = V2_HERO_PORTRAIT_ALT
    payload["background"] = background_ref
    payload["background_alt"] = V2_BACKGROUND_ALT
    put_draft(v2_page, base, hero_sid, payload)

    # The circle's picture belongs to TIETOA now, so it is drafted on that
    # section rather than on the hero — which is the whole of LLM-COP-28 in
    # one extra PUT.
    tietoa_sid = section_id(live_app, "tietoa")
    payload = drafts(live_app)[str(tietoa_sid)]
    payload["image"] = ref
    payload["image_alt"] = V2_PORTRAIT_ALT
    put_draft(v2_page, base, tietoa_sid, payload)
    publish(v2_page, base)

    # The public page, which that publish has just made V2: the drafted style
    # the fixture planted went public along with the pictures.
    public = v2_page.context.new_page()
    public.goto(f"{base}/")
    assert public.locator(V2_STYLESHEET).count() == 1, (
        "the public page is not the V2 skin, so nothing below is about V2"
    )

    expected = {
        "img.v2-hero-image": (background_ref, V2_BACKGROUND_ALT),
        ".v2-band-media img.portrait-image": (ref, V2_PORTRAIT_ALT),
    }
    for selector, (expected_ref, expected_alt) in expected.items():
        image = public.locator(selector)
        expect(image).to_have_attribute("alt", expected_alt)
        public.wait_for_function(
            """selector => {
                const el = document.querySelector(selector);
                return !!el && el.complete && el.naturalWidth > 0;
            }""",
            arg=selector,
        )
        assert image.get_attribute("src") == f"/kuvat/{expected_ref}", selector

    # And the hero's own portrait — stored, published and still drawn by V1's
    # hero card — reaches this document nowhere. That is LLM-COP-28's
    # Decision 3 asserted in a real browser rather than argued in prose: a
    # build that kept the namespace hoist fails on the first line, one that
    # hoisted only the alt text fails on the second.
    served = public.content()
    assert hero_portrait_ref not in served
    assert V2_HERO_PORTRAIT_ALT not in served
    public.close()


def test_a_renamed_section_label_reaches_the_public_v2_page(
    v2_page, expect, live_app
):
    """Gate item 3's other half for the second skin.

    Two bands, not one, because V2 draws its labels through two different
    constructs: the tietoa macro's own <p> and the prose_band macro shared by
    palvelut, vastaanottoajat and sijainti. A rename that reached one and not
    the other is exactly the half-done edit worth catching here, and V1
    cannot see it — V1 has no prose_band.
    """
    assert_absent_from_app(V2_RENAMED_KICKER)
    base = live_app.base_url

    for kind in ("tietoa", "palvelut"):
        sid = section_id(live_app, kind)
        payload = drafts(live_app)[str(sid)]
        payload["section_label"] = V2_RENAMED_KICKER
        put_draft(v2_page, base, sid, payload)
    publish(v2_page, base)

    public = v2_page.context.new_page()
    public.goto(f"{base}/")
    assert public.locator(V2_STYLESHEET).count() == 1
    for kind in ("tietoa", "palvelut"):
        expect(
            public.locator(f'section[data-kind="{kind}"] .section-kicker')
        ).to_have_text(V2_RENAMED_KICKER)
    # ...and the words the template used to own left the page with them.
    content = public.content()
    assert "NÄIN TYÖSKENTELEN" not in content
    assert "PALVELUT" not in content
    public.close()


# --- LLM-COP-84: both halves of a switched band stay editable ---------------


def test_direct_edit_binds_every_field_in_both_halves(page, live_app, expect):
    """Välilehdet on tietoa and on a palvelut that has a picture: the two
    halves become role="tabpanel", and everything bound inside them is
    still bound — contenteditable, and counted as its own change when typed
    into. The switch moves a `hidden` attribute only, so on the PC width
    both panels are laid out, and at 390 the Teksti panel, shown first,
    holds every bound element of the copy.

    The halves are the band's existing columns rather than new wrappers, so
    a binding lost here would be the switch's markup displacing an element,
    which is what this guards.

    Planted defect this catches: the switch selecting Kuva first, which
    leaves no bound element of the copy laid out at 390."""
    set_hero_draft_style(live_app, "v2")
    edit_published_payload(
        live_app, "tietoa", lambda p: p.update(layout_phone="tabs")
    )
    edit_published_payload(
        live_app,
        "palvelut",
        lambda p: p.update(image="e" * 64, layout_phone="tabs"),
    )
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    assert page.locator(V2_STYLESHEET).count() == 1

    in_panels = """() => Array.from(
        document.querySelectorAll('[role="tabpanel"] [data-field]')
    ).map(el => ({
        sid: el.getAttribute('data-section'),
        name: el.getAttribute('data-field'),
        panel: el.closest('[role="tabpanel"]').id,
        shown: el.getClientRects().length > 0,
        editable: el.isContentEditable
    }))"""
    fields = page.evaluate(in_panels)
    panels = {f["panel"] for f in fields}
    assert panels == {"tietoa-teksti", "palvelut-teksti"}, panels
    assert page.locator('[role="tabpanel"]').count() == 4

    not_bound = [f for f in fields if not f["editable"] or not f["shown"]]
    assert not_bound == [], not_bound
    for index, field in enumerate(fields, start=1):
        activate(page, field)
        page.keyboard.type("x")
        assert page.locator(".direct-changes-count").text_content() == str(
            index
        ), field

    page.set_viewport_size({"width": 390, "height": 844})
    # The switch answers the width change asynchronously; reading before it
    # has would measure the PC layout a second time.
    for band in ("tietoa", "palvelut"):
        expect(page.locator(f"#{band} .v2-band-tabs")).not_to_have_attribute(
            "hidden", ""
        )
    at_phone = page.evaluate(in_panels)
    assert [(f["sid"], f["name"]) for f in at_phone] == [
        (f["sid"], f["name"]) for f in fields
    ]
    hidden_away = [f for f in at_phone if not f["shown"] or not f["editable"]]
    assert hidden_away == [], hidden_away


# --- LLM-COP-127: moving elements and sections on the V2 page ---------------
#
# The same questions test_browser_direct_edit.py asks of V1, asked of V2's
# own markup: its split bands, its hero card and its alternating sides.
# The rows are seeded before the page is opened again, so the fixture's V2
# guard still stands for the document every test drives.

TALL = {"width": 1280, "height": 1500}


def reopen(page, live_app):
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    assert page.locator(V2_ONLY_CLASS).count() > 0
    return section_writes(page)


def drawn_kinds(page):
    return page.locator("main section[data-kind]").evaluate_all(
        "bands => bands.map(band => band.dataset.kind)"
    )


def test_page_drag_reorders_within_section_on_v2(v2_page, expect, live_app):
    """LLM-COP-127 acceptance 3 (V2): in V2's Tietoa band the third drawn
    element, dragged by its grip above the first, is one draft write, and
    after the reload the band draws the new order.
    Plant: the grip not drawn on a V2 field host."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    v2_page.set_viewport_size(TALL)
    writes = reopen(v2_page, live_app)
    tietoa = drawn_band(v2_page, "tietoa")
    phone = tietoa.locator('[data-block="3"]')
    expect(phone).to_have_class(re.compile("v2-block-phone"))
    # A built-in field host has its grip on V2 too.
    grip_of(v2_page, tietoa.locator('[data-field="nostolause"]'))
    grip = grip_of(v2_page, phone)
    first = tietoa.locator('[data-block="1"]').bounding_box()
    press_and_move(v2_page, grip, first["x"] + 60, first["y"] + 4)
    expect(v2_page.locator(".direct-insert-line")).to_be_visible()
    with v2_page.expect_navigation():
        v2_page.mouse.up()
    assert [(m, p) for m, p, _ in writes] == [("PUT", f"api/sections/{ids['tietoa']}/draft")]
    assert stored_names(drafts_by_kind(live_app)["tietoa"]["blocks"]) == [
        "section_label", "phone", "nostolause", "leipäteksti", "link",
    ]
    expect(drawn_band(v2_page, "tietoa").locator('[data-block="1"]')).to_have_class(
        re.compile("v2-block-phone")
    )


def test_section_handle_reorders_live_on_v2(v2_page, expect, live_app):
    """LLM-COP-127 acceptance 9 (V2), with a hidden section: Tietoa dragged
    by its handle below Palvelut is one PUT /api/sections/order with every
    id, the hidden one in its slot, and / draws the new order at once.
    Downwards here, where V1's test goes up: V2's hero is as tall as the
    window, so its middle and Tietoa's handle are never on screen together.
    Plant: only the shown ids sent."""
    set_section_state(live_app, "sijainti", "hidden")
    before = [row["id"] for row in section_rows(live_app)]
    ids = ids_by_kind(live_app)
    v2_page.set_viewport_size(TALL)
    writes = reopen(v2_page, live_app)
    tietoa = drawn_band(v2_page, "tietoa")
    tietoa.evaluate("node => window.scrollTo(0, node.getBoundingClientRect().top + window.scrollY - 160)")
    handle = tietoa.locator(".direct-section-handle")
    palvelut = drawn_band(v2_page, "palvelut").bounding_box()
    press_and_move(v2_page, handle, 400, palvelut["y"] + palvelut["height"] / 2 + 40)
    expect(tietoa).to_have_class(re.compile("direct-section-dragging"))
    expect(v2_page.locator(".direct-ghost-section .direct-ghost-name")).to_have_text("Tietoa minusta")
    with v2_page.expect_navigation():
        v2_page.mouse.up()
    rest = [i for i in before if i != ids["tietoa"]]
    at = rest.index(ids["vastaanottoajat"])
    expected = rest[:at] + [ids["tietoa"]] + rest[at:]
    assert expected[-1] == ids["sijainti"]
    assert writes == [("PUT", "api/sections/order", {"ids": expected})]
    # The public page is V1 (the V2 choice is only drafted); its order moved.
    v2_page.goto(f"{live_app.base_url}/")
    assert drawn_kinds(v2_page) == [
        "hero", "palvelut", "tietoa", "vastaanottoajat", "yhteydenotto",
    ]


def test_grip_menu_by_keyboard_on_v2(v2_page, expect, live_app):
    """LLM-COP-127 acceptance 11 (V2): an added block's menu offers the
    other sections under "Siirrä osioon", and choosing one moves it last
    there in one PUT /api/sections/drafts; a built-in element's has none.
    Plant: the section list drawn for every grip."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    writes = reopen(v2_page, live_app)
    tietoa = drawn_band(v2_page, "tietoa")
    builtin = tietoa.locator('.direct-grip[aria-label="Siirrä: Nostolause"]')
    builtin.focus()
    v2_page.keyboard.press("Enter")
    words = v2_page.locator(".direct-grip-menu .direct-grip-menu-item, .direct-grip-menu-title")
    expect(words).to_have_text(["Ylös", "Alas"])
    v2_page.keyboard.press("Escape")

    tietoa.locator('.direct-grip[aria-label="Siirrä: Puhelin"]').focus()
    v2_page.keyboard.press("Enter")
    others = [SECTION_NAMES[k] for k in drawn_kinds(v2_page) if k != "tietoa"]
    expect(words).to_have_text(["Ylös", "Alas", "Siirrä osioon"] + others)
    v2_page.locator(".direct-grip-menu-item", has_text="Aloitusosio").focus()
    with v2_page.expect_navigation():
        v2_page.keyboard.press("Enter")
    assert [(m, p) for m, p, _ in writes] == [("PUT", "api/sections/drafts")]
    assert {e["id"] for e in writes[0][2]["drafts"]} == {ids["tietoa"], ids["hero"]}
    assert drafts_by_kind(live_app)["hero"]["blocks"][-1]["type"] == "phone"
    expect(drawn_band(v2_page, "hero").locator(".v2-block-phone")).to_have_count(1)


def test_untouched_list_moves_on_the_page_on_v2(v2_page, expect, live_app):
    """LLM-COP-127 review 1 (V2): the untouched Palvelut band's service list
    has a grip and moves below Linkkiteksti in one draft write.
    Plant: the page not reading data-element."""
    ids = ids_by_kind(live_app)
    v2_page.set_viewport_size(TALL)
    writes = reopen(v2_page, live_app)
    palvelut = drawn_band(v2_page, "palvelut")
    grip = grip_of(v2_page, palvelut.locator('[data-element="services"]'))
    link = palvelut.locator('[data-field="more_label"]').bounding_box()
    press_and_move(v2_page, grip, link["x"] + 20, link["y"] + link["height"] + 6)
    with v2_page.expect_navigation():
        v2_page.mouse.up()
    assert [(m, p) for m, p, _ in writes] == [("PUT", f"api/sections/{ids['palvelut']}/draft")]
    # The picture keeps its slot after the label (LLM-COP-154).
    assert stored_names(drafts_by_kind(live_app)["palvelut"]["blocks"]) == [
        "section_label", "image", "more_label", "services",
    ]


def contact_drawn(page):
    """The untouched or edited contact card's movable elements, as the page
    draws them, by field name."""
    return drawn_band(page, "yhteydenotto").locator(
        "[data-field]:not([data-field='section_label']), [data-element]"
    ).evaluate_all(
        "nodes => nodes.map(n => n.dataset.field || n.dataset.element)"
    )


def test_untouched_contact_card_moves_as_drawn_on_v2(v2_page, expect, live_app):
    """LLM-COP-127 review 1: V2's built-in contact card draws the caveat
    and its button before phone and email, unlike the kind's DEFAULT_ORDER.
    In the untouched card, Ylös on Puhelinnumero puts it directly above the
    element drawn before it; then Huomautus dragged below the last element
    lands there. The page after each reload draws what was asked.
    Plant: the first list made from DEFAULT_ORDER, not the drawn order."""
    v2_page.set_viewport_size(TALL)
    reopen(v2_page, live_app)
    before = contact_drawn(v2_page)
    at = before.index("phone")
    assert at > 0 and before[at - 1] != "body", before
    expected = before[: at - 1] + ["phone", before[at - 1]] + before[at + 1 :]
    drawn_band(v2_page, "yhteydenotto").locator(
        '.direct-grip[aria-label="Siirrä: Puhelinnumero"]'
    ).focus()
    v2_page.keyboard.press("Enter")
    with v2_page.expect_navigation():
        v2_page.keyboard.press("Enter")
    assert contact_drawn(v2_page) == expected

    card = drawn_band(v2_page, "yhteydenotto")
    grip = grip_of(v2_page, card.locator('[data-field="caveat"]'))
    last = card.locator(f'[data-field="{expected[-1]}"]').bounding_box()
    press_and_move(v2_page, grip, last["x"] + 10, last["y"] + last["height"] + 4)
    expect(v2_page.locator(".direct-insert-line")).to_be_visible()
    with v2_page.expect_navigation():
        v2_page.mouse.up()
    assert contact_drawn(v2_page) == [n for n in expected if n != "caveat"] + ["caveat"]


@pytest.mark.parametrize("case", ["plain", "notice on", "phone off"])
def test_untouched_contact_card_gap_follows_the_column_on_v2(
    v2_page, expect, live_app, case
):
    """LLM-COP-127 review 2: V2's untouched contact card is two columns —
    the text on the left, the button, phone and email on the right — so a
    gap is read in the column under the point, not in HTML order.
    Esittelyteksti dragged between Puhelinnumero and Sähköpostiosoite lands
    there, with the line drawn where the point is; with the notice shown the
    same; with the phone switched off, dropped just below
    Sähköpostiosoite it lands last.
    Plant: the rows grouped in HTML order, with no columns."""
    from app.notice import NOTICE_ON
    from tests.browser.conftest import write_draft

    if case == "notice on":
        write_draft(live_app, "yhteydenotto", lambda p: p.update(
            notice_on=NOTICE_ON, notice_text="Lomalla heinäkuun."))
    if case == "phone off":
        write_draft(live_app, "yhteydenotto", lambda p: p.update(hidden=["phone"]))
    v2_page.set_viewport_size(TALL)
    reopen(v2_page, live_app)
    before = contact_drawn(v2_page)
    card = drawn_band(v2_page, "yhteydenotto")
    grip = grip_of(v2_page, card.locator('[data-field="body"]'))
    email = card.locator('[data-field="email"]').bounding_box()
    if case == "phone off":
        point = (email["x"] + 20, email["y"] + email["height"] + 4)
        expected = [n for n in before if n != "body"] + ["body"]
    else:
        phone = card.locator('[data-field="phone"]').bounding_box()
        point = (email["x"] + 20, (phone["y"] + phone["height"] + email["y"]) / 2)
        rest = [n for n in before if n != "body"]
        at = rest.index("email")
        expected = rest[:at] + ["body"] + rest[at:]
    press_and_move(v2_page, grip, *point)
    line = v2_page.locator(".direct-insert-line")
    expect(line).to_be_visible()
    box = line.bounding_box()
    assert abs(box["y"] - point[1]) < 16, (box, point)
    with v2_page.expect_navigation():
        v2_page.mouse.up()
    # An edited card draws the notice without a data-field (it is not edited
    # in place), so it is read off its own class.
    assert contact_drawn(v2_page) == [n for n in expected if n != "notice"]
    if case == "notice on":
        assert expected[0] == "notice"
        assert drawn_band(v2_page, "yhteydenotto").locator(".v2-contact-notice").count() == 1


def test_untouched_hero_stays_one_column_on_v2(v2_page, expect, live_app):
    """LLM-COP-127 review 3: V2's hero card is centred and its elements are
    reordered by CSS `order`, so one of them can start above the one before
    it in HTML without sitting in another column. The gap must still be read
    in one column: at 1280 the title is drawn above the kicker that comes
    before it in HTML, and the credentials held over the top of the hero's
    Ota yhteyttä (a point inside the kicker's width) draw the line there,
    within a few pixels of the point.
    Plant: a new column for every element that starts above the one before
    it, whatever its left edge."""
    hero = drawn_band(v2_page, "hero")
    contact = hero.locator('[data-field="contact_label"]')
    contact.evaluate("node => node.scrollIntoView({block: 'center'})")
    title = hero.locator('[data-field="title"]').bounding_box()
    kicker = hero.locator('[data-field="kicker"]').bounding_box()
    assert title["y"] < kicker["y"], (title, kicker)
    grip = grip_of(v2_page, hero.locator('[data-field="credentials"]'))
    box = contact.bounding_box()
    point = (box["x"] + 8, box["y"] + 3)
    assert kicker["x"] <= point[0] <= kicker["x"] + kicker["width"]
    press_and_move(v2_page, grip, *point)
    line = v2_page.locator(".direct-insert-line")
    expect(line).to_be_visible()
    drawn = line.bounding_box()
    assert abs(drawn["y"] - box["y"]) < 8, (drawn, box)
    v2_page.keyboard.press("Escape")
    v2_page.mouse.up()


# --- LLM-COP-140: an untouched V2 hero moves in the order it is drawn ------
#
# style-v2.css draws the untouched hero's title above its kicker, and on a
# phone its facts above its intro, with CSS `order`; HTML keeps the kicker
# and the intro first. Every order below is read off the boxes, never off
# HTML.

DESK = {"width": 1280, "height": 900}
PHONE = {"width": 390, "height": 844}
HERO_AT_1280 = [
    "title", "kicker", "subtitle", "ingress", "facts",
    "contact_label", "services_label", "credentials",
]
HERO_AT_390 = [
    "kicker", "title", "subtitle", "facts", "ingress_mobile",
    "contact_label", "services_label", "credentials",
]


def hero_drawn(page):
    """The hero's shown movable elements by name, in the order the page
    draws them: by box top, side by side by left. An edited hero draws its
    facts without data-element, so they are read off their own class."""
    return drawn_band(page, "hero").locator(
        "[data-field]:not([data-field='section_label']), [data-element], .v2-fact-cards"
    ).evaluate_all(
        """nodes => {
            const seen = new Set();
            return nodes
                .filter(n => n.getClientRects().length > 0)
                .map(n => ({name: n.dataset.field || n.dataset.element || 'facts',
                            box: n.getBoundingClientRect()}))
                .filter(item => !seen.has(item.name) && seen.add(item.name))
                .sort((a, b) => Math.abs(a.box.top - b.box.top) > 4
                    ? a.box.top - b.box.top : a.box.left - b.box.left)
                .map(item => item.name);
        }"""
    )


def drag_credentials(page, expect, over):
    """Drag the hero's credentials to the top part of `over` (title or
    facts), check the line is drawn at that element's top edge, and drop.
    The page is scrolled first so both ends of the drag are in sight and
    clear of the bars, where a held pointer scrolls the page."""
    hero = drawn_band(page, "hero")
    target = hero.locator(f'[data-field="{over}"], [data-element="{over}"]').first
    top = page.locator(".direct-topbar").bounding_box()
    page.evaluate("y => window.scrollBy(0, y)", target.bounding_box()["y"] - top["y"] - top["height"] - 70)
    credentials = hero.locator('[data-field="credentials"]')
    bottom = page.locator(".direct-publishbar").bounding_box()["y"]
    assert credentials.bounding_box()["y"] < bottom - 80, credentials.bounding_box()
    credentials.hover()
    grip = page.locator(".direct-grip.direct-grip-shown")
    grip.wait_for(state="visible")
    box = target.bounding_box()
    point = (box["x"] + box["width"] / 2, box["y"] + min(6, box["height"] / 4))
    press_and_move(page, grip, *point)
    line = page.locator(".direct-insert-line")
    expect(line).to_be_visible()
    drawn = line.bounding_box()
    edge = target.bounding_box()["y"]
    assert abs(drawn["y"] - edge) < 8, (drawn, edge)
    with page.expect_navigation():
        page.mouse.up()


@pytest.mark.parametrize("case", ["1280-over-title", "390-below-subtitle", "1280-then-390"])
def test_untouched_hero_gap_follows_the_drawn_order_on_v2(v2_page, expect, live_app, case):
    """LLM-COP-140: in an untouched V2 hero the drag's line sits where the
    point is, and the drop lands there. At 1280 the credentials dragged over
    the top of the title go above the title, the kicker staying under it;
    at 390 dragged just below the subtitle they go above the facts, the
    intro staying under the facts; opened at 1280 and narrowed to 390, the
    same as at 390.
    Plant: each column of the drawn-order helper left in HTML order (the
    line ~94 px off at the kicker, ~200 px at the intro)."""
    v2_page.set_viewport_size(PHONE if case.startswith("390") else DESK)
    reopen(v2_page, live_app)
    if case == "1280-over-title":
        assert hero_drawn(v2_page) == HERO_AT_1280
        drag_credentials(v2_page, expect, "title")
        assert hero_drawn(v2_page) == [
            "credentials", "title", "kicker", "subtitle", "ingress", "facts",
            "contact_label", "services_label",
        ]
        return
    if case == "1280-then-390":
        v2_page.set_viewport_size(PHONE)
    assert hero_drawn(v2_page) == HERO_AT_390
    drag_credentials(v2_page, expect, "facts")
    assert hero_drawn(v2_page) == [
        "kicker", "title", "subtitle", "credentials", "facts", "ingress_mobile",
        "contact_label", "services_label",
    ]


@pytest.mark.parametrize(
    "size, moved, expected",
    [
        pytest.param(DESK, "kicker", [
            "kicker", "title", "subtitle", "ingress", "facts",
            "contact_label", "services_label", "credentials",
        ], id="1280-kicker-up"),
        pytest.param(DESK, "credentials", [
            "title", "kicker", "subtitle", "ingress", "facts",
            "contact_label", "credentials", "services_label",
        ], id="1280-credentials-up"),
        pytest.param(PHONE, "ingress_mobile", [
            "kicker", "title", "subtitle", "ingress_mobile", "facts",
            "contact_label", "services_label", "credentials",
        ], id="390-intro-up"),
    ],
)
def test_untouched_hero_menu_steps_in_drawn_order_on_v2(
    v2_page, expect, live_app, size, moved, expected
):
    """LLM-COP-140: the grip menu's Ylös steps over the element drawn
    above, and every element not moved keeps its drawn place. At 1280 Ylös
    on Yläotsikko (drawn under the title) is on and puts it above the
    title; Ylös on the credentials puts them above Palvelut; at 390 Ylös on
    the phone intro puts it above the facts.
    Plants: the menu's elements taken in HTML order; the first list built
    in HTML order."""
    v2_page.set_viewport_size(size)
    reopen(v2_page, live_app)
    assert hero_drawn(v2_page) == (HERO_AT_390 if size == PHONE else HERO_AT_1280)
    hero = drawn_band(v2_page, "hero")
    grip = grip_of(v2_page, hero.locator(f'[data-field="{moved}"]'))
    grip.focus()
    v2_page.keyboard.press("Enter")
    up = v2_page.locator(".direct-grip-menu-item", has_text="Ylös")
    expect(up).to_be_enabled()
    with v2_page.expect_navigation():
        up.click()
    assert hero_drawn(v2_page) == expected


@pytest.mark.parametrize("case", ["move-390-view-1280", "move-1280-view-390"])
def test_untouched_hero_first_move_keeps_the_moving_screens_order_on_v2(
    v2_page, expect, live_app, case
):
    """LLM-COP-140 Q1: the first move keeps the drawn order of the screen
    it is made on, whatever width the page was opened at. Opened at 1280,
    narrowed to 390 and moved there, the page at 1280 then draws the
    phone's kicker above the title; opened at 390, widened and moved at
    1280, the page at 390 draws the computer's title above the kicker and
    intro above the facts.
    Plant: the first list read once, at the width the page was opened at."""
    first, moving = (DESK, PHONE) if case == "move-390-view-1280" else (PHONE, DESK)
    v2_page.set_viewport_size(first)
    reopen(v2_page, live_app)
    v2_page.set_viewport_size(moving)
    drag_credentials(v2_page, expect, "facts" if moving == PHONE else "title")
    v2_page.set_viewport_size(first)
    reopen(v2_page, live_app)
    if case == "move-390-view-1280":
        assert hero_drawn(v2_page) == [
            "kicker", "title", "subtitle", "ingress", "credentials", "facts",
            "contact_label", "services_label",
        ]
    else:
        assert hero_drawn(v2_page) == [
            "credentials", "title", "kicker", "subtitle", "ingress_mobile", "facts",
            "contact_label", "services_label",
        ]


# --- LLM-COP-144: a drop beside the other width's hidden intro moves nothing
#
# The intro the current width does not draw keeps its own slot in the list,
# between two drawn elements, so the gap just past it is not a move. Hidden
# at 390 is the computer's intro (ingress), at 1280 the phone's
# (ingress_mobile).


def api_requests(page):
    """Every request the page sends under /api/, as (method, url)."""
    sent = []
    page.on("request", lambda request: "/api/" in request.url and sent.append(
        (request.method, request.url)
    ))
    return sent


def drop_onto_the_top_of(page, expect, moved, over):
    """Drag `moved` by its grip to the top part of `over`, check no line is
    drawn there, release, and hand back what the page sent meanwhile. The
    page is scrolled first so both ends are in sight and clear of the bars."""
    hero = drawn_band(page, "hero")
    target = hero.locator(
        f'[data-field="{over}"], [data-element="{over}"]'
        + (", .v2-fact-cards" if over == "facts" else "")
    ).first
    top = page.locator(".direct-topbar").bounding_box()
    page.evaluate("y => window.scrollBy(0, y)", target.bounding_box()["y"] - top["y"] - top["height"] - 120)
    hero.locator(f'[data-field="{moved}"]').hover()
    grip = page.locator(".direct-grip.direct-grip-shown")
    grip.wait_for(state="visible")
    box = target.bounding_box()
    sent = api_requests(page)
    mark_document(page)
    press_and_move(page, grip, box["x"] + box["width"] / 2, box["y"] + min(6, box["height"] / 4))
    expect(page.locator(".direct-ghost")).to_be_visible()
    expect(page.locator(".direct-insert-line")).to_be_hidden()
    page.mouse.up()
    page.wait_for_timeout(400)
    assert not reloaded(page)
    return sent


@pytest.mark.parametrize("case", ["390-subtitle-onto-facts", "1280-intro-onto-facts"])
def test_untouched_hero_drop_beside_the_other_widths_intro_writes_nothing_on_v2(
    v2_page, expect, live_app, case
):
    """LLM-COP-144: in an untouched V2 hero, at 390 the subtitle dragged
    onto the top of the facts (the hidden computer intro between them), and
    at 1280 the intro dragged onto the top of the facts (the hidden phone
    intro between them), would leave the drawn order as it is: no line,
    no request, and the page draws the same at both widths after.
    Plant: trackBlock's no-move test back to the two indices either side."""
    size, moved = (PHONE, "subtitle") if case.startswith("390") else (DESK, "ingress")
    v2_page.set_viewport_size(size)
    reopen(v2_page, live_app)
    sent = drop_onto_the_top_of(v2_page, expect, moved, "facts")
    assert sent == []
    assert not isinstance(drafts_by_kind(live_app)["hero"].get("blocks"), list)
    v2_page.set_viewport_size(PHONE)
    reopen(v2_page, live_app)
    assert hero_drawn(v2_page) == HERO_AT_390
    v2_page.set_viewport_size(DESK)
    reopen(v2_page, live_app)
    assert hero_drawn(v2_page) == HERO_AT_1280


def test_edited_hero_drop_beside_a_hidden_block_writes_nothing_on_v2(v2_page, expect, live_app):
    """LLM-COP-144: a hero that already has its list keeps both intro
    blocks, one not drawn. Made a list by one real move (Ylös on the
    credentials at 390), then at 390 the subtitle dragged onto the top of
    the facts, the hidden computer intro's block between them: no line, no
    request, the list and both widths' drawing as they were.
    Plant: the shown-order test applied only to an untouched section."""
    v2_page.set_viewport_size(PHONE)
    reopen(v2_page, live_app)
    grip = grip_of(v2_page, drawn_band(v2_page, "hero").locator('[data-field="credentials"]'))
    grip.focus()
    v2_page.keyboard.press("Enter")
    with v2_page.expect_navigation():
        v2_page.locator(".direct-grip-menu-item", has_text="Ylös").click()
    listed = stored_names(drafts_by_kind(live_app)["hero"]["blocks"])
    assert listed.index("subtitle") + 2 == listed.index("facts"), listed
    at_390 = hero_drawn(v2_page)
    v2_page.set_viewport_size(DESK)
    reopen(v2_page, live_app)
    at_1280 = hero_drawn(v2_page)
    v2_page.set_viewport_size(PHONE)
    reopen(v2_page, live_app)

    sent = drop_onto_the_top_of(v2_page, expect, "subtitle", "facts")
    assert sent == []
    assert stored_names(drafts_by_kind(live_app)["hero"]["blocks"]) == listed
    reopen(v2_page, live_app)
    assert hero_drawn(v2_page) == at_390
    v2_page.set_viewport_size(DESK)
    reopen(v2_page, live_app)
    assert hero_drawn(v2_page) == at_1280
