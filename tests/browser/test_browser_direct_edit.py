"""Direct in-place edit mode, driven in a real browser (LLM-COP-15) —
app/static/direct-edit.js over /muokkaa/sivu.

Four of this project's shipped defects lived in this file and none of
them is reachable without real layout, real event dispatch and a real
network: a contact dialog that stole focus and killed editing with its
backdrop; a sticky header clipped until "Ota yhteyttä" hit-tested to the
exit-edit button; and two dropped-connection paths that produced an
unhandled rejection and a silently no-op publish.

tests/test_direct_edit_css.py fences two of those by asserting CSS
literals, which is a real fence but a narrow one: it fails when the rule
is deleted and passes for every other way of breaking the same layout.
Test 2 below is the one that reads the rendered box.
"""

import json
import re

from app import db as database
from app.fields import SECTION_NAMES
from tests.browser.conftest import (
    band,
    drafts_by_kind,
    grip_of,
    ids_by_kind,
    mark_document,
    press_and_move,
    reloaded,
    section_writes,
    seed_tietoa_blocks,
    stored_names,
    write_draft,
)
from tests.conftest import section_rows, set_section_state

# The one heading the direct-edit tests type into: hero.title, cap 60
# (app/fields.py), seeded "Nimi tähän" — ten characters, so one keystroke
# reads 11 / 60.
HEADING = ".main-heading"


def hero_draft(app):
    """The hero row's draft payload, straight from the app's own DB file
    — the store, not a route's opinion of the store."""
    row = next(row for row in section_rows(app) if row["kind"] == "hero")
    return json.loads(row["draft"])


def open_direct_edit(page, live_app):
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    return page


def test_clicking_a_bound_button_edits_it_and_leaves_the_dialog_shut(
    page, expect, live_app
):
    """hero.contact_label is rendered as the page's own .cta-contact
    button, which on the public page opens the contact dialog. In edit
    mode that click must mean "edit me" and nothing else.

    The rule is one CAPTURE-phase listener on the document
    (direct-edit.js:346-355): contact_dialog.html registers its own
    listener on the element first, and listeners on one node run in
    registration order whatever their capture flag, so only an ancestor
    capturing can beat it. Flip that `true` to `false` and the dialog
    opens.

    .contact-panel, not .contact-dialog, carries the assertion:
    .contact-dialog has no layout rule of its own and its only child is
    position: fixed, so it is a zero-box wrapper that reports itself
    hidden with the dialog wide open. The hidden attribute is asserted
    separately, on the wrapper that actually carries it.

    The tag is asserted VISIBLE as well as worded. It ships `hidden` in
    direct_edit_chrome.html and activate() unhides it, so to_have_text
    alone reads the textContent of a box nobody can see: with
    `tag.hidden = false` deleted this assertion still passed. Measured.
    """
    open_direct_edit(page, live_app)
    # Scoped to the hero. Since USR-COP-1 the contact card's button carries
    # .cta-contact too, so a bare selector is a two-match non-strict click
    # that lands on the hero by document order alone.
    page.click(".hero .cta-contact")

    expect(page.locator(".direct-field-tag")).to_be_visible()
    expect(page.locator(".direct-field-tag")).to_have_text("PAINIKE 1")
    expect(page.locator(".contact-panel")).to_be_hidden()
    expect(page.locator(".contact-dialog")).to_have_attribute("hidden", "")


def test_header_contact_hit_tests_to_itself_when_scrolled(page, expect, live_app):
    """The sticky public header versus the fixed edit top bar, read off
    the rendered document rather than off the stylesheet.

    .site-header is `position: sticky; top: 0` with no z-index anywhere in
    style.css, so it loses to .direct-topbar's z-index: 30 and, once
    scrolled, is clipped until the centre of "Ota yhteyttä" resolves to
    BUTTON.direct-poistu — an owner aiming at the contact button is
    thrown out of edit mode instead. direct-edit.css:128 pins the header
    below the bar; direct-edit.css:111-127 is the app's own account of the
    defect.

    This asks the browser the question the owner's mouse asks. It fails
    for ANY way of breaking that layout — a taller top bar, a changed
    offset, a lost z-index — where the CSS test's `== "65px"` fails only
    when that one literal changes.
    """
    open_direct_edit(page, live_app)
    reading = page.evaluate(
        """() => {
            window.scrollTo(0, 600);
            const button = document.querySelector('.header-contact');
            const box = button.getBoundingClientRect();
            const hit = document.elementFromPoint(
                box.left + box.width / 2, box.top + box.height / 2
            );
            return {
                scrolled: window.scrollY,
                hit: hit ? (hit.className || '') + '|' + hit.tagName : 'null'
            };
        }"""
    )
    # A page that did not scroll would pass the hit test for the wrong
    # reason: unscrolled, the header is not yet under the bar.
    assert reading["scrolled"] > 0, reading
    assert "header-contact" in reading["hit"], reading["hit"]


def test_typing_updates_the_change_count_and_the_field_counter(page, expect, live_app):
    """The floating chrome is computed in the browser and nowhere else:
    the counter's "11 / 60" and the publish bar's change count are the
    two strings tests/test_direct_edit.py names as browser-only and
    asserts only the bootstrap they are derived from.

    .direct-counter is asserted VISIBLE, not merely worded. Both the
    counter and the change badge ship `hidden` in
    direct_edit_chrome.html and are unhidden by updateCounter /
    updateChanges; to_have_text reads textContent, which a `hidden`
    element still has. With `counter.hidden = false` deleted the
    "11 / 60" assertion still passed. Measured. The badge already had its
    to_be_visible; the counter did not.
    """
    open_direct_edit(page, live_app)
    page.click(HEADING)
    page.keyboard.type("!")

    expect(page.locator(".direct-counter")).to_be_visible()
    expect(page.locator(".direct-counter-value")).to_have_text("11 / 60")
    expect(page.locator(".direct-changes")).to_be_visible()
    expect(page.locator(".direct-changes-count")).to_have_text("1")


def test_tallenna_luonnos_stores_exactly_what_the_page_shows(page, expect, live_app):
    """Round trip through the real PUT to the real database.

    The assertion compares the store against the element's own text
    rather than against an assumed literal, on purpose: click() drops the
    caret wherever it lands, so the typed character's position is a
    browser decision and any literal here would be asserting the caret's
    behaviour by accident. What must hold is that the store and the page
    agree.

    The wait is state: a successful save rebaselines lastSaved, so the
    change badge going hidden IS the save landing (direct-edit.js:114-119).
    """
    open_direct_edit(page, live_app)
    page.click(HEADING)
    page.keyboard.type("X")
    expect(page.locator(".direct-changes-count")).to_have_text("1")

    page.click(".direct-tallenna")
    expect(page.locator(".direct-changes")).to_be_hidden()

    assert hero_draft(live_app)["title"] == page.locator(HEADING).text_content()


def test_direct_edit_rich_field_stores_an_empty_line_as_one_break(
    page, expect, live_app
):
    """LLM-COP-135: a rich field edited in place goes through the same
    serialize as the panel (direct-edit.js bindRich, editor.getHTML()), so
    Enter, Enter, "X" at the end of the hero's Ingressi stores two breaks
    before the X, not three. Plant: the old serialize."""
    open_direct_edit(page, live_app)
    before = hero_draft(live_app)["ingress"]
    field = page.locator('[data-field="ingress"]:visible')
    field.click()
    page.keyboard.press("Control+End")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    page.keyboard.type("X")
    expect(page.locator(".direct-changes-count")).to_have_text("1")

    page.click(".direct-tallenna")
    expect(page.locator(".direct-changes")).to_be_hidden()

    assert hero_draft(live_app)["ingress"] == before + "<br><br>X"


def test_a_dropped_save_connection_says_yhteysvirhe(page, expect, live_app):
    """A dropped connection, produced for real by aborting the route.

    The label matters more than the note appearing. direct-edit.js hangs
    this handler on the fetch ALONE (:467-476), so "yhteysvirhe" is
    honest by construction — only a request that never completed can
    reach it. Gut that handler and the outer safety net at :477 still
    paints a note, but an unattributed one, so asserting the bare
    "tallennus epäonnistui" would pass on the broken version too.
    """
    open_direct_edit(page, live_app)
    page.click(HEADING)
    page.keyboard.type("X")
    expect(page.locator(".direct-changes-count")).to_have_text("1")

    page.route("**/api/sections/*/draft", lambda route: route.abort())
    page.click(".direct-tallenna")

    expect(page.locator(".direct-errors")).to_be_visible()
    expect(page.locator(".direct-errors")).to_contain_text(
        "tallennus epäonnistui (yhteysvirhe)"
    )


def test_a_dropped_publish_connection_says_yhteysvirhe_and_stays_put(
    page, expect, live_app
):
    """The publish fetch needs its own rejection handler
    (direct-edit.js:544-551): with nothing dirty, saveDrafts resolves
    ok === true without issuing a request at all, so the save-side
    handlers are never involved and this is the only thing between a
    dropped connection and a click that visibly does nothing.

    The page must also stay where it is — a successful publish reloads,
    and reloading on a failure would hand the owner a clean page and an
    empty badge while the public site still shows the old copy. A marker
    on window is what proves that: a reload would take it with it.
    """
    open_direct_edit(page, live_app)
    page.evaluate("window.__cop15_not_reloaded = true")

    page.route("**/api/publish", lambda route: route.abort())
    page.click(".direct-julkaise")

    expect(page.locator(".direct-errors")).to_be_visible()
    expect(page.locator(".direct-errors")).to_contain_text(
        "julkaisu epäonnistui (yhteysvirhe)"
    )
    assert page.evaluate("window.__cop15_not_reloaded") is True


def test_an_in_place_save_keeps_the_switched_off_list(page, expect, live_app):
    """LLM-COP-80 acceptance 7, the browser half: with the kicker switched
    off in the draft, direct edit shows no kicker (absent, the owner's answer
    1), and an in-place save of the heading stores the heading AND keeps the
    `hidden` list and the kicker's text. direct-edit.js saves the whole
    payload it was handed; the planted defect this catches is it rebuilding
    the payload from the bound fields only."""
    conn = database.connect(live_app.config["DATABASE"])
    try:
        row = conn.execute(
            "SELECT id, draft FROM sections WHERE kind = 'hero'"
        ).fetchone()
        payload = json.loads(row["draft"])
        kicker = payload["kicker"]
        payload["hidden"] = ["kicker"]
        conn.execute(
            "UPDATE sections SET draft = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), row["id"]),
        )
        conn.commit()
    finally:
        conn.close()

    open_direct_edit(page, live_app)
    expect(page.locator(".kicker")).to_have_count(0)
    page.click(HEADING)
    page.keyboard.type("X")
    expect(page.locator(".direct-changes-count")).to_have_text("1")
    page.click(".direct-tallenna")
    expect(page.locator(".direct-changes")).to_be_hidden()

    draft = hero_draft(live_app)
    assert draft["title"] == page.locator(HEADING).text_content()
    assert draft["hidden"] == ["kicker"]
    assert draft["kicker"] == kicker


# --- LLM-COP-127: moving elements and sections on the page ------------------
#
# The drag in app/static/direct-edit.js, driven with a real pointer over the
# real page: what is drawn while an element or a section is held, what is
# written when it is let go, and what the server draws after the reload.
# Every write is read off the requests the page sends and off the store;
# the one place a request is held back (the queue test) holds a real
# request and then lets it through to the real server.

# Tall enough that the bands a test moves between are all on screen at
# once, so no pointer move strays into the edge that scrolls the page.
TALL = {"width": 1280, "height": 1500}


def open_page(page, live_app):
    page.goto(f"{live_app.base_url}/muokkaa/sivu")
    return section_writes(page)


def computed(locator, prop):
    return locator.evaluate(f"node => getComputedStyle(node).{prop}")


def paths(writes):
    return [(method, path) for method, path, _body in writes]


def panel_rows(page, live_app, expect, name):
    """The side panel's rows for one section, by their data-block word."""
    page.goto(f"{live_app.base_url}/muokkaa")
    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text=name)
    ).first.click()
    expect(page.locator(".section-name")).to_have_text(name)
    return page.locator(".block-list > .block-row").evaluate_all(
        "rows => rows.map(row => row.dataset.block)"
    )


def test_page_drag_reorders_within_section(page, expect, live_app):
    """LLM-COP-127 acceptance 3 (V1): the third drawn element of Tietoa,
    dragged by its grip above the first, is one draft write; after the
    reload the page draws the new order and the side panel's rows agree.
    Then the other way: the first dragged down below the second.

    While held: the grip showed on hover and not before, the place left is
    a dashed gap, the insertion line is drawn, and the ghost sits beside
    the point rather than on it.

    Plant: the drop index off by one when moving down."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    tietoa = band(page, "tietoa")
    phone = tietoa.locator('[data-block="3"]')
    expect(phone).to_have_class(re.compile("block-phone"))

    # Hidden until hovered, and the hidden attribute really hides one whose
    # element is not laid out at this width (the phone-only ingress).
    phone_grip = tietoa.locator('.direct-grip[aria-label="Siirrä: Puhelin"]')
    assert computed(phone_grip, "opacity") == "0"
    expect(page.locator('.direct-grip[aria-label="Siirrä: Ingressi (mobiili)"]')).to_be_hidden()
    grip = grip_of(page, phone)
    assert computed(grip, "opacity") == "1"

    first = tietoa.locator('[data-block="1"]').bounding_box()
    point = (first["x"] + 60, first["y"] + 4)
    # Just above the next element is where it already is: no line there.
    after = tietoa.locator('[data-block="4"]').bounding_box()
    press_and_move(page, grip, after["x"] + 20, after["y"] + 2)
    expect(page.locator(".direct-ghost")).to_be_visible()
    expect(page.locator(".direct-insert-line")).to_be_hidden()
    page.mouse.move(*point, steps=8)
    expect(page.locator(".direct-insert-line")).to_be_visible()
    assert computed(page.locator(".direct-insert-line"), "backgroundColor") != "rgba(0, 0, 0, 0)"
    assert computed(phone, "outlineStyle") == "dashed"
    ghost = page.locator(".direct-ghost").bounding_box()
    assert ghost["x"] > point[0] and ghost["y"] > point[1], ghost
    with page.expect_navigation():
        page.mouse.up()

    assert paths(writes) == [("PUT", f"api/sections/{ids['tietoa']}/draft")]
    assert stored_names(drafts_by_kind(live_app)["tietoa"]["blocks"]) == [
        "section_label", "phone", "nostolause", "leipäteksti", "link",
    ]
    tietoa = band(page, "tietoa")
    expect(tietoa.locator('[data-block="1"]')).to_have_class(re.compile("block-phone"))

    # Down: the first (the phone now) to the gap after the second.
    writes = section_writes(page)
    grip = grip_of(page, tietoa.locator('[data-block="1"]'))
    third = tietoa.locator('[data-block="3"]').bounding_box()
    press_and_move(page, grip, third["x"] + 60, third["y"] + 4)
    with page.expect_navigation():
        page.mouse.up()
    assert paths(writes) == [("PUT", f"api/sections/{ids['tietoa']}/draft")]
    assert stored_names(drafts_by_kind(live_app)["tietoa"]["blocks"]) == [
        "section_label", "nostolause", "phone", "leipäteksti", "link",
    ]
    expect(band(page, "tietoa").locator('[data-block="2"]')).to_have_class(
        re.compile("block-phone")
    )
    assert panel_rows(page, live_app, expect, "Tietoa minusta") == [
        "section_label", "nostolause", "phone", "leipäteksti", "link",
    ]


def test_page_drag_never_starts_from_text(page, live_app):
    """LLM-COP-127 acceptance 4: a press and drag inside the hero title
    selects text and moves nothing — only the grip starts a drag.
    Plant: pointerdown bound on the element instead of the grip."""
    writes = open_page(page, live_app)
    mark_document(page)
    title = page.locator(HEADING)
    box = title.bounding_box()
    middle = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + 3, middle)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] - 3, middle, steps=10)
    page.mouse.up()
    page.wait_for_timeout(400)
    assert page.evaluate("() => window.getSelection().toString()") != ""
    assert page.locator(".direct-ghost").count() == 0
    assert writes == []
    assert not reloaded(page)
    assert drafts_by_kind(live_app)["hero"].get("blocks") is None


def test_added_block_moves_to_other_section_in_one_request(page, expect, live_app):
    """LLM-COP-127 acceptance 5: Tietoa's added phone block dropped on the
    Palvelut band is exactly one PUT /api/sections/drafts naming both ids
    and no /draft PUT; after the reload the block is last in Palvelut.
    While held, Palvelut is outlined with "Siirrä tänne".
    Plant: the move saved through saveDrafts(), one PUT per section."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    grip = grip_of(page, band(page, "tietoa").locator('[data-block="3"]'))
    palvelut = band(page, "palvelut")
    box = palvelut.bounding_box()
    press_and_move(page, grip, box["x"] + box["width"] / 2, box["y"] + 60)
    expect(palvelut).to_have_class(re.compile("direct-drop-target"))
    assert computed(palvelut, "outlineStyle") == "solid"
    expect(page.locator(".direct-drop-pill")).to_have_text("Siirrä tänne")
    with page.expect_navigation():
        page.mouse.up()

    assert paths(writes) == [("PUT", "api/sections/drafts")]
    assert {entry["id"] for entry in writes[0][2]["drafts"]} == {
        ids["tietoa"], ids["palvelut"],
    }
    stored = drafts_by_kind(live_app)
    assert stored_names(stored["tietoa"]["blocks"]) == [
        "section_label", "nostolause", "leipäteksti", "link",
    ]
    assert stored["palvelut"]["blocks"][-1] == {"type": "phone", "text": "040 123 4567"}
    assert stored_names(stored["palvelut"]["blocks"])[:-1] == [
        "section_label", "image", "services", "more_label",
    ]
    expect(band(page, "palvelut").locator(".block-phone")).to_have_count(1)
    expect(band(page, "tietoa").locator(".block-phone")).to_have_count(0)


def test_builtin_element_cannot_cross(page, expect, live_app):
    """LLM-COP-127 acceptance 6: the hero's Ota yhteyttä, a built-in
    element, held over the Tietoa band dims that band and says why; the
    release writes nothing.
    Plant: a drop target that skips the `type !== "field"` check."""
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    mark_document(page)
    grip = grip_of(page, page.locator(".hero .cta-contact"))
    tietoa = band(page, "tietoa")
    box = tietoa.bounding_box()
    press_and_move(page, grip, box["x"] + box["width"] / 2, box["y"] + 40)
    expect(tietoa).to_have_class(re.compile("direct-drop-refused"))
    assert float(computed(tietoa, "opacity")) < 1
    expect(page.locator(".direct-refused-note")).to_contain_text(
        "Vain uudet lohkot voi siirtää toiseen osioon"
    )
    expect(page.locator(".direct-ghost.direct-ghost-refused .direct-ghost-mark")).to_be_visible()
    expect(page.locator(".direct-drop-pill")).to_have_count(0)
    page.mouse.up()
    page.wait_for_timeout(400)
    assert writes == []
    assert not reloaded(page)
    expect(page.locator(".direct-refused-note")).to_have_count(0)
    assert drafts_by_kind(live_app)["hero"].get("blocks") is None


def test_drop_saves_unsaved_text_first(page, expect, live_app):
    """LLM-COP-127 acceptance 7: text typed in the hero title and not yet
    saved, then an element moved in Tietoa: both go in one write (two
    sections dirty, so PUT /api/sections/drafts) before the reload, and the
    typed title is in the draft after it.
    Plant: the reload without saving the dirty sections."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    title = page.locator(HEADING)
    title.focus()
    page.keyboard.press("End")
    page.keyboard.type(" ja muuta")
    tietoa = band(page, "tietoa")
    grip = grip_of(page, tietoa.locator('[data-block="3"]'))
    first = tietoa.locator('[data-block="1"]').bounding_box()
    press_and_move(page, grip, first["x"] + 60, first["y"] + 4)
    with page.expect_navigation():
        page.mouse.up()
    assert paths(writes) == [("PUT", "api/sections/drafts")]
    assert {entry["id"] for entry in writes[0][2]["drafts"]} == {ids["hero"], ids["tietoa"]}
    stored = drafts_by_kind(live_app)
    assert stored["hero"]["title"] == "Nimi tähän ja muuta"
    assert stored_names(stored["tietoa"]["blocks"])[1] == "phone"
    expect(page.locator(HEADING)).to_have_text("Nimi tähän ja muuta")


def test_refused_move_changes_nothing(page, expect, live_app):
    """LLM-COP-127 acceptance 8: a move the server refuses (a real 400:
    Palvelut's draft carries a key the schema does not know, so the one
    write naming it is refused whole) reloads nothing; the publish bar
    says what stayed put, the typed text is still in the page and still
    unsaved, and the next Tallenna saves it — the refusal drops no save.
    Plant: the reload before the answer is read."""
    seed_tietoa_blocks(live_app)
    write_draft(live_app, "palvelut", lambda payload: payload.update(vanha="x"))
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    mark_document(page)
    title = page.locator(HEADING)
    title.focus()
    page.keyboard.press("End")
    page.keyboard.type(" ja muuta")
    grip = grip_of(page, band(page, "tietoa").locator('[data-block="3"]'))
    box = band(page, "palvelut").bounding_box()
    press_and_move(page, grip, box["x"] + box["width"] / 2, box["y"] + 60)
    with page.expect_response("**/api/sections/drafts") as answer:
        page.mouse.up()
    assert answer.value.status == 400
    expect(page.locator(".direct-errors")).to_contain_text(
        "Siirto epäonnistui: Puhelin jäi paikalleen"
    )
    page.wait_for_timeout(400)
    assert not reloaded(page)
    expect(page.locator(HEADING)).to_have_text("Nimi tähän ja muuta")
    expect(page.locator(".direct-saving")).to_be_hidden()
    stored = drafts_by_kind(live_app)
    assert stored["hero"]["title"] == "Nimi tähän"
    assert stored_names(stored["tietoa"]["blocks"])[3] == "phone"
    assert stored["palvelut"].get("blocks") is None

    with page.expect_response("**/api/sections/*/draft") as saved:
        page.click(".direct-tallenna")
    assert saved.value.status == 200
    assert paths(writes)[-1] == ("PUT", f"api/sections/{ids_by_kind(live_app)['hero']}/draft")
    assert drafts_by_kind(live_app)["hero"]["title"] == "Nimi tähän ja muuta"
    assert drafts_by_kind(live_app)["tietoa"]["blocks"][3]["type"] == "phone"


def test_move_waits_for_a_save_on_the_wire(page, expect, live_app):
    """A move goes through the page's one save queue: pressed while a
    Tallenna save is still on the wire, its own write is not sent until
    that one is answered, and "Tallennetaan…" shows meanwhile. The held
    request is the real one, let through to the real server.
    Plant: the move's save called directly instead of queued."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    held = []

    def hold_first(route):
        if not held:
            held.append(route)
        else:
            route.continue_()

    page.route("**/api/sections/*/draft", hold_first)
    title = page.locator(HEADING)
    title.focus()
    page.keyboard.press("End")
    page.keyboard.type(" ja muuta")
    page.click(".direct-tallenna")
    tietoa = band(page, "tietoa")
    grip = grip_of(page, tietoa.locator('[data-block="3"]'))
    first = tietoa.locator('[data-block="1"]').bounding_box()
    press_and_move(page, grip, first["x"] + 60, first["y"] + 4)
    page.mouse.up()
    expect(page.locator(".direct-saving")).to_be_visible()
    page.wait_for_timeout(400)
    assert len(held) == 1
    assert paths(writes) == [("PUT", f"api/sections/{ids['hero']}/draft")]
    with page.expect_navigation():
        held[0].continue_()
    assert paths(writes) == [
        ("PUT", f"api/sections/{ids['hero']}/draft"),
        ("PUT", f"api/sections/{ids['tietoa']}/draft"),
    ]
    stored = drafts_by_kind(live_app)
    assert stored["hero"]["title"] == "Nimi tähän ja muuta"
    assert stored_names(stored["tietoa"]["blocks"])[1] == "phone"


def visible_kinds(page):
    return page.locator("main section[data-kind]").evaluate_all(
        "bands => bands.map(band => band.dataset.kind)"
    )


def test_section_handle_reorders_live(page, expect, live_app):
    """LLM-COP-127 acceptance 9 (V1), with a hidden section: the Tietoa
    band dragged by its handle above the hero is one PUT
    /api/sections/order with every id, the hidden one in its old slot
    relative to the others, and / shows the new order at once. While held
    the band is dimmed and the line is drawn across the page.
    Plant: only the shown ids sent."""
    set_section_state(live_app, "vastaanottoajat", "hidden")
    before = [row["id"] for row in section_rows(live_app)]
    ids = ids_by_kind(live_app)
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    handle = band(page, "tietoa").locator(".direct-section-handle")
    hero = band(page, "hero").bounding_box()
    press_and_move(page, handle, 400, hero["y"] + 40)
    expect(band(page, "tietoa")).to_have_class(re.compile("direct-section-dragging"))
    assert float(computed(band(page, "tietoa"), "opacity")) < 1
    expect(page.locator(".direct-ghost-section .direct-ghost-name")).to_have_text("Tietoa minusta")
    line = page.locator(".direct-insert-line").bounding_box()
    assert line["width"] >= 1200, line
    with page.expect_navigation():
        page.mouse.up()

    expected = [ids["tietoa"]] + [i for i in before if i != ids["tietoa"]]
    assert writes == [("PUT", "api/sections/order", {"ids": expected})]
    assert [row["id"] for row in section_rows(live_app)] == expected
    page.goto(f"{live_app.base_url}/")
    assert visible_kinds(page) == [
        "tietoa", "hero", "palvelut", "yhteydenotto", "sijainti",
    ]


def test_section_handle_by_keyboard(page, expect, live_app):
    """LLM-COP-127 acceptance 10: the handle is a button; focused, ArrowUp
    moves the section one place, and after the reload the focus is back on
    that section's handle.
    Plant: the handle not a focusable button."""
    ids = ids_by_kind(live_app)
    before = [row["id"] for row in section_rows(live_app)]
    writes = open_page(page, live_app)
    handle = band(page, "tietoa").locator(".direct-section-handle")
    handle.focus()
    assert handle.evaluate("node => node === document.activeElement")
    with page.expect_navigation():
        page.keyboard.press("ArrowUp")
    expected = [ids["tietoa"]] + [i for i in before if i != ids["tietoa"]]
    assert writes == [("PUT", "api/sections/order", {"ids": expected})]
    assert visible_kinds(page)[:2] == ["tietoa", "hero"]
    focused = page.evaluate(
        "() => [document.activeElement.className,"
        " document.activeElement.closest('section').dataset.kind]"
    )
    assert focused == ["direct-section-handle", "tietoa"]


def menu_words(page):
    return page.locator(
        ".direct-grip-menu .direct-grip-menu-item, .direct-grip-menu .direct-grip-menu-title"
    ).evaluate_all("nodes => nodes.map(node => node.textContent)")


def test_grip_menu_by_keyboard(page, expect, live_app):
    """LLM-COP-127 acceptance 11 (V1): an added block's grip, focused and
    pressed with Enter, opens Ylös, Alas and, under "Siirrä osioon", the
    other sections by name; choosing Palvelut moves the block last there in
    one PUT /api/sections/drafts, and the focus lands on its grip after the
    reload. A built-in element's menu has no "Siirrä osioon", and Escape
    gives the focus back to its grip.
    Plant: the section list drawn for every grip."""
    seed_tietoa_blocks(live_app)
    ids = ids_by_kind(live_app)
    writes = open_page(page, live_app)
    tietoa = band(page, "tietoa")

    builtin = tietoa.locator('.direct-grip[aria-label="Siirrä: Nostolause"]')
    builtin.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".direct-grip-menu")).to_be_visible()
    assert menu_words(page) == ["Ylös", "Alas"]
    expect(page.locator(".direct-grip-menu-item", has_text="Ylös")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(page.locator(".direct-grip-menu")).to_have_count(0)
    assert builtin.evaluate("node => node === document.activeElement")

    grip = tietoa.locator('.direct-grip[aria-label="Siirrä: Puhelin"]')
    grip.focus()
    page.keyboard.press("Enter")
    # The focus is in the menu now; the grip stays shown beside it.
    assert computed(grip, "opacity") == "1"
    others = [SECTION_NAMES[k] for k in visible_kinds(page) if k != "tietoa"]
    assert menu_words(page) == ["Ylös", "Alas", "Siirrä osioon"] + others
    for _ in range(10):
        if page.evaluate("() => document.activeElement.textContent") == "Palvelut":
            break
        page.keyboard.press("ArrowDown")
    with page.expect_navigation():
        page.keyboard.press("Enter")
    assert paths(writes) == [("PUT", "api/sections/drafts")]
    assert {e["id"] for e in writes[0][2]["drafts"]} == {ids["tietoa"], ids["palvelut"]}
    assert drafts_by_kind(live_app)["palvelut"]["blocks"][-1]["type"] == "phone"
    focused = page.evaluate(
        "() => [document.activeElement.getAttribute('aria-label'),"
        " document.activeElement.closest('section').dataset.kind]"
    )
    assert focused == ["Siirrä: Puhelin", "palvelut"]


def test_empty_section_shows_drop_zone(page, expect, live_app):
    """LLM-COP-127 acceptance 12: Palvelut draws no element (its list holds
    only its label). While an added block is held, it shows "Pudota lohko
    tähän" inside it; over it the band is outlined, with no "Siirrä
    tänne"; let go there, the block lands in Palvelut.
    Plant: the drop targets computed from the drawn elements only."""
    seed_tietoa_blocks(live_app)
    write_draft(
        live_app, "palvelut",
        lambda payload: payload.update(blocks=[{"type": "field", "name": "section_label"}]),
    )
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    grip = grip_of(page, band(page, "tietoa").locator('[data-block="3"]'))
    gripbox = grip.bounding_box()
    press_and_move(page, grip, gripbox["x"] + 30, gripbox["y"] + 30, steps=3)
    zone = page.locator(".direct-drop-zone")
    expect(zone).to_have_text("Pudota lohko tähän")
    palvelut = band(page, "palvelut")
    # The band grows to hold the zone, however little it draws.
    assert computed(palvelut, "minHeight") != "0px"
    box = palvelut.bounding_box()
    inside = zone.bounding_box()
    assert box["y"] <= inside["y"] and inside["y"] + inside["height"] <= box["y"] + box["height"]
    page.mouse.move(inside["x"] + inside["width"] / 2, inside["y"] + inside["height"] / 2, steps=8)
    expect(palvelut).to_have_class(re.compile("direct-drop-target"))
    expect(page.locator(".direct-drop-pill")).to_have_count(0)
    with page.expect_navigation():
        page.mouse.up()
    assert paths(writes) == [("PUT", "api/sections/drafts")]
    assert stored_names(drafts_by_kind(live_app)["palvelut"]["blocks"]) == [
        "section_label", "phone",
    ]


def test_long_page_scrolls_while_dragging(page, expect, live_app):
    """LLM-COP-127 acceptance 13: a grip held near the publish bar scrolls
    the page down, and the strip that says so shows.
    Plant: no edge autoscroll."""
    seed_tietoa_blocks(live_app)
    open_page(page, live_app)
    grip = grip_of(page, band(page, "tietoa").locator('[data-block="3"]'))
    before = page.evaluate("() => window.scrollY")
    bar = page.locator(".direct-publishbar").bounding_box()
    press_and_move(page, grip, 640, bar["y"] - 12)
    page.wait_for_timeout(600)
    assert page.evaluate("() => window.scrollY") > before + 40
    expect(page.locator(".direct-autoscroll")).to_be_visible()
    page.keyboard.press("Escape")
    page.mouse.up()
    expect(page.locator(".direct-autoscroll")).to_have_count(0)


def test_untouched_list_moves_on_the_page(page, expect, live_app):
    """LLM-COP-127 review 1 (V1): in a section never edited, the built-in
    list has a grip too. Palvelut's service cards carry data-element in
    direct mode only, are outlined like an editable element, and dragged
    below Linkkiteksti they land there: one draft write, the list made in
    the order the page draws it.
    Plant: the page not reading data-element."""
    ids = ids_by_kind(live_app)
    page.set_viewport_size(TALL)
    writes = open_page(page, live_app)
    palvelut = band(page, "palvelut")
    services = palvelut.locator('[data-element="services"]')
    assert computed(services, "outlineStyle") == "dashed"
    grip = grip_of(page, services)
    expect(grip).to_have_attribute("aria-label", "Siirrä: Palvelut")
    link = palvelut.locator('[data-field="more_label"]').bounding_box()
    press_and_move(page, grip, link["x"] + 20, link["y"] + link["height"] + 6)
    with page.expect_navigation():
        page.mouse.up()
    assert paths(writes) == [("PUT", f"api/sections/{ids['palvelut']}/draft")]
    # The picture keeps its slot after the label (LLM-COP-154).
    assert stored_names(drafts_by_kind(live_app)["palvelut"]["blocks"]) == [
        "section_label", "image", "more_label", "services",
    ]
    order = band(page, "palvelut").locator("[data-block]").evaluate_all(
        "nodes => nodes.map(node => node.className)"
    )
    assert order == ["all-services", "service-cards"], order


def test_switched_off_element_keeps_its_slot(page, expect, live_app):
    """LLM-COP-127 review 2, note 1: an untouched section's first move
    writes its list with a switched-off element in its own slot, so the day
    it is switched back on it reappears where it was, not at the end. The
    hero's subtitle is off; Ylös on Yritystiedot writes the list with the
    subtitle still third.
    Plant: the drawn elements packed first, the undrawn ones after."""
    write_draft(live_app, "hero", lambda payload: payload.update(hidden=["subtitle"]))
    writes = open_page(page, live_app)
    page.locator('.hero .direct-grip[aria-label="Siirrä: Yritystiedot"]').focus()
    page.keyboard.press("Enter")
    with page.expect_navigation():
        page.keyboard.press("Enter")
    assert len(writes) == 1
    # The portrait keeps its slot too, first (LLM-COP-154): it is not a
    # text element and is not dragged on the page.
    assert stored_names(drafts_by_kind(live_app)["hero"]["blocks"]) == [
        "portrait", "kicker", "title", "subtitle", "ingress", "ingress_mobile",
        "facts", "contact_label", "credentials", "services_label",
    ]


def test_move_keeps_portrait_block(page, expect, live_app):
    """LLM-COP-154 acceptance 10 (V1): on an edited hero whose list holds
    the portrait between the title and the subtitle, Ylös on the subtitle's
    grip (above the title, the drawn element before it) writes one list
    with the portrait still in it, every other block kept. The portrait is
    drawn and has no grip of its own.
    Plant: the written list rebuilt from the drawn entries only."""
    order = ["kicker", "title", "portrait", "subtitle", "credentials"]
    write_draft(live_app, "hero", lambda payload: payload.update(
        blocks=[{"type": "field", "name": name} for name in order]
    ))
    writes = open_page(page, live_app)
    hero = band(page, "hero")
    expect(hero.locator(".portrait")).to_have_count(1)
    expect(hero.locator(".portrait[data-block]")).to_have_count(0)
    expect(hero.locator('.direct-grip[aria-label="Siirrä: portrait"]')).to_have_count(0)
    hero.locator('.direct-grip[aria-label="Siirrä: Alaotsikko"]').focus()
    page.keyboard.press("Enter")
    with page.expect_navigation():
        page.keyboard.press("Enter")
    assert len(writes) == 1
    assert stored_names(drafts_by_kind(live_app)["hero"]["blocks"]) == [
        "kicker", "subtitle", "title", "portrait", "credentials",
    ]


def test_untouched_hero_drop_beside_the_other_widths_intro_writes_nothing(
    page, expect, live_app
):
    """LLM-COP-144 (V1): at 390 the computer intro is not drawn but keeps
    its slot between the subtitle and the phone intro. The subtitle dragged
    onto the top of the phone intro would stay where it is drawn: no line,
    no request, and the page at 390 and 1280 draws the hero as before.
    Plant: trackBlock's no-move test back to the two indices either side."""
    def hero_shown():
        return band(page, "hero").locator(
            "[data-field]:not([data-field='section_label']), [data-element]"
        ).evaluate_all(
            "nodes => nodes.filter(n => n.getClientRects().length > 0)"
            ".map(n => n.dataset.field || n.dataset.element)"
        )

    page.set_viewport_size({"width": 1280, "height": 900})
    open_page(page, live_app)
    at_1280 = hero_shown()
    page.set_viewport_size({"width": 390, "height": 844})
    open_page(page, live_app)
    at_390 = hero_shown()
    assert at_390.index("subtitle") + 1 == at_390.index("ingress_mobile"), at_390
    hero = band(page, "hero")
    intro = hero.locator('[data-field="ingress_mobile"]')
    grip = grip_of(page, hero.locator('[data-field="subtitle"]'))
    box = intro.bounding_box()
    sent = []
    page.on("request", lambda request: "/api/" in request.url and sent.append(request.url))
    mark_document(page)
    press_and_move(page, grip, box["x"] + box["width"] / 2, box["y"] + min(6, box["height"] / 4))
    expect(page.locator(".direct-ghost")).to_be_visible()
    expect(page.locator(".direct-insert-line")).to_be_hidden()
    page.mouse.up()
    page.wait_for_timeout(400)
    assert not reloaded(page)
    assert sent == []
    assert not isinstance(drafts_by_kind(live_app)["hero"].get("blocks"), list)
    open_page(page, live_app)
    assert hero_shown() == at_390
    page.set_viewport_size({"width": 1280, "height": 900})
    open_page(page, live_app)
    assert hero_shown() == at_1280
