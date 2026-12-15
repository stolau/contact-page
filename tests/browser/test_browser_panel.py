"""The side edit panel's state machine, driven in a real browser
(LLM-COP-15) — app/static/edit.js over /muokkaa.

The panel's three interesting behaviours are all timing: a debounce that
must fire, a Peruuta that must restore the last SAVED payload rather than
the last rendered one, and a section switch that must flush a pending
write against the section it was typed into. The last is a shipped
defect — a save race that lost a keystroke while the badge said saved.

No test here sleeps. Time is page.clock's throughout: frozen, so nothing
fires by accident, and advanced explicitly where a timer is the subject.
"""

import json
import re

import pytest

from app import db as database
from app.images import MESSAGES
from app.seed import SEED_SECTIONS
from tests.browser.conftest import (
    V2_STYLESHEET,
    hero_draft,
    hero_row,
    png_bytes,
    set_hero_draft_style,
)
from tests.conftest import assert_absent_from_app, edit_published_payload, section_rows

# Any instant; only its stillness matters.
FROZEN = "2026-01-01T09:00:00"


def freeze_clock(page):
    """Stop the page's clock dead, so no timer fires on its own.

    install() ALONE does not do this, which is easy to assume and wrong:
    the fake timers it installs still advance with real time, so a
    two-second debounce still fires two seconds later. Measured, in this
    worktree, before this helper existed. pause_at() is what actually
    stops the clock; fast_forward() still works against a stopped one,
    which is what makes "nothing yet" and "now" both assertable below.
    """
    page.clock.install(time=FROZEN)
    page.clock.pause_at(time=FROZEN)


def panel_input(page, label):
    """The control under one labelled field of the open section's form."""
    return (
        page.locator(".section-form .field")
        .filter(has=page.locator(".field-label", has_text=label))
        .locator("input, textarea")
        .first
    )


def test_autosave_saves_the_draft_after_the_shared_debounce(page, expect, live_app):
    """createAutosave.DELAY is 2000 ms (autosave.js:56) and nothing else
    in the panel writes on a timer, so this is the debounce itself.

    Ordering: goto, THEN freeze, then edit, then fast_forward. Freezing
    after arrival is safe because the timer is armed at EDIT time, not
    load time, so no timer this test cares about exists yet; freezing
    before navigation would additionally stop the page's own load-time
    timers for no benefit. "00:03" is MM:SS — three seconds, past the
    two-second debounce, and fast_forward fires due timers at most once,
    which is exactly right for a single debounce.

    The freeze is what makes the first assertion mean anything: on a live
    clock "not saved yet" is a claim about how fast this test ran.
    """
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    panel_input(page, "Yläotsikko").fill("AUTOSAVE")
    # Nothing has fired yet: the edit alone must not save.
    expect(page.locator(".draft-saved-note")).to_be_hidden()

    page.clock.fast_forward("00:03")
    expect(page.locator(".draft-saved-note")).to_be_visible()
    assert hero_draft(live_app)["kicker"] == "AUTOSAVE"


def test_peruuta_restores_the_last_saved_draft(page, expect, live_app):
    """Peruuta is `draft = deepCopy(lastSaved)` (edit.js:244) — the last
    payload the SERVER accepted, not the last one rendered. Drop that one
    line and the form rebuilds from the edited draft, so the note appears
    and nothing is actually restored.

    The clock is frozen, so the pending autosave cannot fire and quietly
    redefine "last saved" mid-test. That is a removed race, not a wait.
    """
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    original = panel_input(page, "Yläotsikko").input_value()
    panel_input(page, "Yläotsikko").fill("EI SAA JÄÄDÄ")

    page.click(".peruuta-button")
    expect(page.locator(".peruuta-note")).to_be_visible()
    expect(page.locator(".draft-saved-note")).to_be_hidden()
    # buildForm() replaces the control, so this re-resolves deliberately.
    expect(panel_input(page, "Yläotsikko")).to_have_value(original)


def test_switching_sections_flushes_the_pending_save_to_the_right_section(
    page, expect, live_app
):
    """openSection's first statement is autosave.flush() (edit.js:200),
    and it is first for a reason: `current`, `draft` and `lastSaved` are
    all rebound on the next three lines, so a timer that survived the
    switch resolves its section at fire time and writes the NEW section's
    untouched payload — the hero keystroke is lost while the badge says
    saved.

    Two assertions, and both are needed. The response URL names the
    symptom ("wrote the wrong section") and the database proves the
    keystroke survived. The URL alone would not catch a dropped flush if
    it only asked whether a PUT happened, because one still does — just
    against the wrong id. The database alone catches it but reports it as
    a missing keystroke, which is one inference away from the cause.

    The clock choreography is what makes this a test of flush() rather
    than a race against the debounce. Frozen, the 2 s timer cannot fire
    on its own before the click, so on a correct build the ONLY thing
    that can produce a PUT is flush(). Advancing it inside the response
    wait then gives a broken build its own rope: with flush() gone the
    surviving timer fires after `current` and `draft` have been rebound
    and writes to the new section, and the failure says so by id instead
    of merely timing out.
    """
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    panel_input(page, "Yläotsikko").fill("LENNOSSA")
    with page.expect_response("**/api/sections/*/draft") as flushed:
        page.locator(".muut-osiot-list li").first.click()
        page.clock.fast_forward("00:03")

    hero_id = hero_row(live_app)["id"]
    assert flushed.value.url.endswith(f"/api/sections/{hero_id}/draft"), (
        flushed.value.url
    )
    expect(page.locator(".section-name")).to_have_text("Tietoa minusta")
    assert hero_draft(live_app)["kicker"] == "LENNOSSA"


def test_switching_sections_shows_the_new_name_and_position(page, expect, live_app):
    """The panel is one document that repaints, so which section is open
    is only visible in the browser. The total comes from the seeded rows,
    because /muokkaa loads them with include_hidden=True (app/edit.py:36) —
    it is a live count, not the constant 6, so it is read from
    SEED_SECTIONS rather than typed (LLM-COP-36).

    The first pair restates edit.html, which server-renders "Aloitusosio"
    and the position line; it is here as the before, not as the claim. The
    claim is the pair AFTER the click, which nothing but edit.js:205-207
    can paint — and the click itself needs a .muut-osiot-list the server
    ships empty, so an unbooted panel cannot even reach it. Measured:
    with edit.js neutered the test fails.
    """
    page.goto(f"{live_app.base_url}/muokkaa")

    expect(page.locator(".section-name")).to_have_text("Aloitusosio")
    expect(page.locator(".section-position")).to_have_text(
        f"Osio 1 / {len(SEED_SECTIONS)}"
    )

    page.locator(".muut-osiot-list li").first.click()

    expect(page.locator(".section-name")).to_have_text("Tietoa minusta")
    expect(page.locator(".section-position")).to_have_text(
        f"Osio 2 / {len(SEED_SECTIONS)}"
    )


# --- the Ulkoasu tab and the site-wide style (LLM-COP-22) -------------------
#
# The style is a field on the HERO payload whose control sits outside the
# section form, so it can be written while some OTHER section is open — a
# write path no other panel control has. These four tests are the only place
# it is exercised end to end: the tab actually showing its body, the write
# actually landing in the store, the mark actually following what is stored
# rather than what was clicked, and the drafted skin actually reaching the
# preview iframe and then the public page.
#
# NOTHING HERE ASSERTS V2'S APPEARANCE. The claim is always the stylesheet
# link or the stored value; tests/test_page_v2.py owns V2's markup and
# tests/browser/test_browser_v2_direct_edit.py owns its behaviour.


def open_a_section_that_is_not_the_hero(page, expect):
    """Open the first row of Muut osiot, so the hero is NOT the open section.

    That is the branch worth testing: with the hero open the style is just
    another field of the in-memory draft, but from here setStyle has to find
    the hero, copy ITS payload and write it — the path that can silently write
    the wrong section, or write nothing.
    """
    page.locator(".muut-osiot-list li").first.click()
    expect(page.locator(".section-name")).to_have_text("Tietoa minusta")


def test_the_ulkoasu_tab_opens_and_its_choice_saves_the_hero_draft_from_another_section(
    page, expect, live_app
):
    """The tab, the body swap and the write, from a non-hero section.

    Four things are asserted and each can fail alone: the Sisältö body hides
    and the Ulkoasu body shows (the tab wiring), no option is marked before a
    choice (the seeded "" reaching the page raw), the option gains .active
    after the write (the mark following hero.payload, which advances only on a
    successful PUT), and the DATABASE holds "v1" (the write landed on the hero
    row while a different section was open).

    The store read is the one that cannot be faked by the UI: a build that
    marked the option and wrote nothing passes the first three.
    """
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_a_section_that_is_not_the_hero(page, expect)

    page.click('.panel-tab[data-tab="ulkoasu"]')
    expect(page.locator('.panel-body[data-panel="sisalto"]')).to_be_hidden()
    expect(page.locator('.panel-body[data-panel="ulkoasu"]')).to_be_visible()

    # Nothing chosen yet: the seeded style is "", which is not one of the
    # offered values, so no option wears the mark.
    expect(page.locator(".tyyli-option.active")).to_have_count(0)
    assert hero_draft(live_app)["style"] == ""

    with page.expect_response("**/api/sections/*/draft") as written:
        page.click('.tyyli-option[data-style="v1"]')

    hero_id = hero_row(live_app)["id"]
    assert written.value.url.endswith(f"/api/sections/{hero_id}/draft"), (
        written.value.url
    )
    expect(page.locator('.tyyli-option[data-style="v1"].active')).to_have_count(1)
    assert hero_draft(live_app)["style"] == "v1"
    # The section that was open was not written over.
    assert hero_draft(live_app)["title"], "the hero payload was not truncated"


def test_a_dropped_style_write_leaves_the_choice_unmarked(
    page, expect, live_app
):
    """The mark follows the STORE, never the click — the hero-not-open rule.

    With the hero not open, the mark is read from hero.payload, and edit.js
    refreshes that only on a successful PUT. So a write that never completes
    must leave the option exactly as it was: unmarked, with "" still stored.
    A build that marked optimistically here — the obvious way to write this
    control, and the wrong one — tells the owner their site changed skin when
    it did not, and keeps telling them until they reload.

    An abort, not a timing window: route.abort() (the shipped idiom at
    tests/browser/test_browser_direct_edit.py) makes the failure deterministic
    rather than a race this test would sometimes lose.

    The second half is what makes the first half mean something. Without it,
    "nothing was marked and nothing was stored" is also true of a page where
    the button does nothing at all — so the route is removed and the same
    click is made again, and both flip.
    """
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_a_section_that_is_not_the_hero(page, expect)
    page.click('.panel-tab[data-tab="ulkoasu"]')

    page.route("**/api/sections/*/draft", lambda route: route.abort())
    with page.expect_event("requestfailed"):
        page.click('.tyyli-option[data-style="v1"]')

    expect(page.locator(".tyyli-option.active")).to_have_count(0)
    assert hero_draft(live_app)["style"] == ""

    page.unroute("**/api/sections/*/draft")
    with page.expect_response("**/api/sections/*/draft"):
        page.click('.tyyli-option[data-style="v1"]')

    expect(page.locator('.tyyli-option[data-style="v1"].active')).to_have_count(1)
    assert hero_draft(live_app)["style"] == "v1"


def test_the_preview_pane_shows_the_drafted_skin_and_julkaise_takes_it_public(
    page, expect, live_app
):
    """Draft -> preview -> publish, in a real browser, end to end.

    The preview pane is an iframe of /muokkaa/esikatselu (edit.html), so this
    is the only place the drafted skin is seen the way the owner sees it:
    inside the pane, while the public page still serves the published one.
    Julkaise is then the real button and the real POST /api/publish.

    WHY THE STYLE IS PLANTED BEFORE THE PAGE LOADS, stated because an earlier
    draft of this test claimed otherwise: with the draft already written there
    is no putDraft in flight when Julkaise is clicked, so this does NOT
    demonstrate julkaise waiting on a style write. It demonstrates the cycle —
    a drafted style previews, does not leak to the public page, and publishes.
    That is what it is for, and the claim is kept to it.

    The public page is a SECOND tab rather than a navigation away and back,
    so the panel is never reloaded and the publish is the only thing that can
    move it.
    """
    set_hero_draft_style(live_app, "v2")
    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    expect(public.locator(V2_STYLESHEET)).to_have_count(0)

    page.goto(f"{live_app.base_url}/muokkaa")
    # The pane follows the DRAFT: a preview that ignored the drafted skin
    # would show the owner a page they are not about to publish.
    expect(
        page.frame_locator(".preview").locator(V2_STYLESHEET)
    ).to_have_count(1)
    # ...and the public page has not moved.
    public.reload()
    expect(public.locator(V2_STYLESHEET)).to_have_count(0)

    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    public.reload()
    expect(public.locator(V2_STYLESHEET)).to_have_count(1)
    public.close()


def test_the_real_direct_edit_route_serves_the_v2_skin_when_the_draft_says_so(
    page, expect, live_app
):
    """/muokkaa/sivu, asked whether direct-edit.js BOOTS on the served skin.

    tests/test_style_selection.py already asserts server-side that this route
    selects page_v2.html and links style-v2.css. This test earns its seconds
    for the one thing that check cannot show: .direct-tallenna actually
    coming up over V2.

    tests/browser/test_browser_v2_direct_edit.py's eight tests now reach this
    same URL (LLM-COP-24 deleted the test-local harness route they used). What
    the harness gave them was that it named page_v2.html literally and could
    not fall back; an unknown style resolves to V1 by design, so a subtly
    wrong selection would serve them V1 and they would type into V1's
    bindings and pass. Their fixture asserts the served document is V2 before
    yielding, which is that property restored on the real URL.
    """
    set_hero_draft_style(live_app, "v2")

    page.goto(f"{live_app.base_url}/muokkaa/sivu")

    expect(page.locator(V2_STYLESHEET)).to_have_count(1)
    expect(page.locator(".direct-tallenna")).to_be_visible()


# --- the owner's whole cycle, on the real control (LLM-COP-24) -------------


def style_bytes(app):
    """Every row's (draft, published), keyed by kind.

    previous_published is deliberately NOT in here, and leaving it out is a
    measured decision rather than a convenience: publish_dirty sets
    previous_published = published on every publish (app/sections.py), so
    after v1 -> v2 -> v1 the hero's previous_published legitimately holds the
    v2 payload. A whole-row comparison goes red on CORRECT code — measured,
    on the hero, on this tree. The two columns that must not move are these.
    """
    return {
        row["kind"]: (row["draft"], row["published"])
        for row in section_rows(app)
    }


def row_badges(page, base_url):
    """The badges as the OWNER sees them, off /muokkaa/osiot's own document.

    A second tab, so the panel under test is never reloaded and the publish
    stays the only thing that can move anything.
    """
    rows = page.context.new_page()
    rows.goto(f"{base_url}/muokkaa/osiot")
    badges = rows.locator(".row-status-badge").all_text_contents()
    rows.close()
    return badges


def test_choosing_kuvallinen_publishing_and_going_back_moves_nothing(
    page, expect, live_app
):
    """The artifact's reviewer checklist, driven end to end on the real
    control: a site with all six kinds published renders all six under V2,
    and switching V1 -> V2 -> V1 leaves every payload and every badge where
    it found them.

    WHAT IS NEW HERE versus the draft/preview/publish test above, which
    already runs a v2 cycle: that one PLANTS the style in the store, because
    when it was written no control existed to click. This one clicks
    .tyyli-option[data-style="v2"] — a button that exists only because
    LLM-COP-24 appended a tuple to STYLE_CHOICES — and then reads the public
    page the owner would send a client to.

    WHY THE BASELINE IS CUT AFTER THE FIRST Perus + Julkaise, not at the
    seed. app/seed.py stores style "" rather than "v1", so the first v1 write
    is a real content change: it dirties the hero, flips its badge to
    Luonnos, and moves its bytes. All of that is correct. Comparing the end
    of the round trip against the SEED would therefore fail on a correct
    build. The round trip this test is about starts once a style has actually
    been chosen and published.

    THE PREMISE IS ASSERTED, NOT ASSUMED. The claim is "a site with ALL SIX
    kinds published renders all six", and the comparison further down is
    drawn == published — both sides read from the same store. So on a site
    with five kinds published the comparison is still true and this test
    still passes, while the claim it is quoted for has quietly stopped being
    proven. Measured: hide sijainti before this line and every assertion
    below stays green. Naming the six here is what makes the quantity part
    of the claim rather than a property of whatever the seed happens to do.
    """
    premise = sorted(
        row["kind"] for row in section_rows(live_app) if row["state"] == "published"
    )
    assert premise == [
        "hero",
        "palvelut",
        "sijainti",
        "tietoa",
        "vastaanottoajat",
        "yhteydenotto",
    ], f"this test is quoted for ALL SIX kinds; this site publishes {premise}"

    page.goto(f"{live_app.base_url}/muokkaa")
    page.click('.panel-tab[data-tab="ulkoasu"]')

    with page.expect_response("**/api/sections/*/draft"):
        page.click('.tyyli-option[data-style="v1"]')
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    baseline = style_bytes(live_app)
    baseline_badges = row_badges(page, live_app.base_url)
    assert baseline_badges, "no rows on /muokkaa/osiot to compare"

    # The real control, which only exists now that V2 is offered.
    with page.expect_response("**/api/sections/*/draft"):
        page.click('.tyyli-option[data-style="v2"]')
    expect(
        page.locator('.tyyli-option[data-style="v2"].active')
    ).to_have_count(1)
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    # ...and the public page really is V2, with nothing published missing
    # from it. A second tab, so the panel is never reloaded.
    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    expect(public.locator(V2_STYLESHEET)).to_have_count(1)

    published_kinds = sorted(
        row["kind"] for row in section_rows(live_app) if row["state"] == "published"
    )
    drawn = public.eval_on_selector_all(
        "main section[data-kind]",
        "els => els.map(el => el.getAttribute('data-kind'))",
    )
    assert sorted(drawn) == published_kinds, (sorted(drawn), published_kinds)
    # Present in the markup is not the promise; the promise is that nothing
    # published disappears from the PAGE.
    collapsed = public.eval_on_selector_all(
        "main section[data-kind]",
        """els => els.filter(el => {
            const box = el.getBoundingClientRect();
            return box.width === 0 || box.height === 0;
        }).map(el => el.getAttribute('data-kind'))""",
    )
    assert collapsed == [], collapsed
    public.close()

    with page.expect_response("**/api/sections/*/draft"):
        page.click('.tyyli-option[data-style="v1"]')
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    assert style_bytes(live_app) == baseline
    assert row_badges(page, live_app.base_url) == baseline_badges


# --- the portrait and its alt text, on the owner's own path (LLM-COP-25) ---

# Words no template could have produced: asserted absent from app/ inside the
# test, so an alt attribute that matched would have to have come from what was
# typed. Deliberately ordinary Finnish prose, which is what an owner writes.
PORTRAIT_ALT = "Vaaleahiuksinen henkilö sinisessä paidassa, rajattu olkapäistä"
RENAMED_KICKER = "TÄLLAISTA TYÖ ON KANSSANI"


def portrait_is_loaded(page, selector):
    """True once the browser has DECODED the picture at `selector`.

    naturalWidth, not the attribute: `src` and `alt` in the markup are what
    the server sent, and a broken reference — a digest with no bytes behind
    it, a serving route that 404s, a Content-Type the browser refuses —
    leaves both attributes exactly as they are while the page shows nothing.
    An alt attribute with no image behind it is not accessible alternative
    text; it is a description of a picture that is not there.
    """
    page.wait_for_function(
        """selector => {
            const el = document.querySelector(selector);
            return !!el && el.complete && el.naturalWidth > 0;
        }""",
        arg=selector,
    )
    return True


def test_the_owner_uploads_a_portrait_types_its_alt_text_and_both_go_public(
    page, expect, live_app, tmp_path
):
    """The whole of LLM-COP-25's group-1 claim, on the path the OWNER walks.

    This is the answer to "can the owner actually set it", and nothing here
    is short-cut. The picture goes in through the real .vaihda-input, whose
    change handler (app/static/edit.js) performs the real POST /api/kuvat and
    then the real draft save. The alt text is TYPED into the panel row
    labelled Muotokuvan tekstivastine — the row exists only because the key
    carries a FIELD_LABELS entry, and it is the only editor the value has,
    since an alt attribute is not a text node the in-place editor can reach.
    Julkaise is the real button and the real POST /api/publish. The public
    page is then read in a second tab, so the panel is never reloaded and the
    publish is the only thing that can have moved it.

    Nothing in tests/browser/ uploaded a file before this test, so the
    control had never been driven in a browser at all: every earlier proof
    that /api/kuvat works goes through the Python test client, which builds
    the multipart body itself rather than letting Chrome build it.

    THE TWO ASSERTIONS AT THE END ARE ONE CLAIM. The alt attribute says the
    words reached the markup; naturalWidth says the picture reached the
    screen. Either alone is satisfied by a broken build — an alt on an image
    that never loads, or an image with no description — and the feature is
    the pair.

    The clock is frozen so the 2 s autosave debounce is a thing this test
    advances deliberately rather than a race it runs against.
    """
    assert_absent_from_app(PORTRAIT_ALT)
    picture = tmp_path / "muotokuva.png"
    picture.write_bytes(png_bytes())

    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    # The upload row is hero-only and hidden for every other section
    # (edit.js), so its visibility here is part of the claim that this is
    # the owner's real path rather than a control reached by selector alone.
    expect(page.locator(".muotokuva-row")).to_be_visible()

    # setPortrait saves immediately rather than on the debounce, so the draft
    # PUT is what says the upload came back and was written — one wait for
    # both, and a failure to upload times out here rather than three
    # assertions later.
    # BOTH selectors are scoped to .muotokuva-row since LLM-COP-30 put a
    # second picture row in this panel. .vaihda-input now matches twice, and
    # page-level selector methods are NOT strict in Playwright — set_input_files
    # would silently take whichever row came first in the DOM and upload into
    # the wrong field, failing as what reads like a product bug. The error
    # element does not collide (the other row's is .taustakuva-error) but is
    # scoped anyway, so this resolves to one element by the selector rather
    # than by a naming convention stated nowhere in this file.
    with page.expect_response("**/api/sections/*/draft"):
        page.set_input_files(".muotokuva-row .vaihda-input", str(picture))
    expect(page.locator(".muotokuva-row .muotokuva-error")).to_be_hidden()

    stored = hero_draft(live_app)["portrait"]
    assert len(stored) == 64, f"portrait is not a digest: {stored!r}"

    # The alt text, typed into the panel's own row.
    panel_input(page, "Muotokuvan tekstivastine").fill(PORTRAIT_ALT)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")
    assert hero_draft(live_app)["portrait_alt"] == PORTRAIT_ALT

    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    image = public.locator("img.portrait-image")
    expect(image).to_have_attribute("alt", PORTRAIT_ALT)
    assert portrait_is_loaded(public, "img.portrait-image")
    assert image.get_attribute("src") == f"/kuvat/{stored}"
    public.close()


# --- the hero's two pictures, on the owner's own path (LLM-COP-30) ---------

# The second alt text. Ordinary Finnish prose describing a LANDSCAPE, so the
# two strings could not be swapped without the swap reading as nonsense —
# and asserted absent from app/ inside the test, so an attribute that matched
# had to have come from what was typed.
BACKGROUND_ALT = "Vastaanottohuone aamuvalossa, leveä näkymä ikkunasta"

# The third (LLM-COP-28), belonging to the Tietoa band's OWN picture rather
# than to either hero field. A third distinct subject for the same reason the
# second is a landscape: three strings that could be swapped without reading
# as nonsense would let a build pair the right alt with the wrong src and
# still pass.
SECTION_ALT = "Työpöytä ja avoin muistikirja, kuvattu ylhäältä"


def section_draft(app, kind):
    """One section's DRAFT payload from the live app's own store.

    hero_draft's sibling for the kinds that are not the hero. LLM-COP-28 put
    a picture on four of them, so "which payload did the row write into" is a
    question this layer now has to be able to ask of a section other than the
    hero — and asking it of the store rather than of the panel is what makes
    the answer independent of the code that wrote it.
    """
    row = next(r for r in section_rows(app) if r["kind"] == kind)
    return json.loads(row["draft"])


def test_the_owner_sets_two_different_hero_pictures_and_both_go_public(
    page, expect, live_app, tmp_path
):
    """THE ARTIFACT'S OWN COMPLAINT, executable: the owner supplies TWO
    pictures and the published V2 page shows two.

    Before LLM-COP-30 the panel had one picture control and page_v2.html
    painted that one reference twice — the full-bleed hero photograph and the
    tietoa band's circle were the same image, and no owner could make them
    differ. Every other test of this change asks part of that question of a
    template, a payload or a column. This one asks the whole of it of a real
    Chrome, on the path the owner actually walks, and the sentence it makes
    executable is the last assertion: the two rendered srcs are not equal.

    NOTHING IS SHORT-CUT. Both files go in through the real .vaihda-input,
    whose change handler performs the real POST /api/kuvat and the real draft
    save. Both alt texts are TYPED into the panel's own generated rows. The
    skin is chosen with the real .tyyli-option, Julkaise is the real button
    and the real POST /api/publish, and the public page is read in a SECOND
    TAB so the panel is never reloaded and the publish is the only thing that
    can have moved it.

    THE TWO PICTURES ARE VISIBLY DIFFERENT — different sizes AND different
    colours, so they are different bytes and therefore different digests.
    /api/kuvat dedupes by content, so two identical PNGs would answer one ref
    and this test could not tell the two bands apart at all; the colours are
    what make the screenshots below legible as a fix rather than as a
    coincidence.

    EACH IMAGE IS ASSERTED AS A TRIPLE — src, alt and naturalWidth. src and
    alt together are what make the two references distinguishable: a build
    that fed the hero from portrait again puts the right alt beside the wrong
    picture and fails a named line rather than an arithmetic one.
    naturalWidth is the third, because an alt attribute on an image that
    never loaded describes nothing (portrait_is_loaded, above).

    The clock is frozen so the 2 s autosave debounce is a thing this test
    advances deliberately rather than a race it runs against.
    """
    assert_absent_from_app(PORTRAIT_ALT)
    assert_absent_from_app(BACKGROUND_ALT)
    assert_absent_from_app(SECTION_ALT)
    portrait_file = tmp_path / "muotokuva.png"
    portrait_file.write_bytes(png_bytes(64, 64, (0x2E, 0x6F, 0x9E)))
    background_file = tmp_path / "taustakuva.png"
    background_file.write_bytes(png_bytes(96, 48, (0xC8, 0x78, 0x3C)))
    # A third, for the Tietoa band's own picture (LLM-COP-28). A third size
    # AND a third colour, because /api/kuvat dedupes by content: two
    # identical PNGs answer one ref, and this test's whole arithmetic is that
    # three uploads give three digests.
    section_file = tmp_path / "osiokuva.png"
    section_file.write_bytes(png_bytes(72, 56, (0x4C, 0x8B, 0x5A)))
    assert (
        len(
            {
                portrait_file.read_bytes(),
                background_file.read_bytes(),
                section_file.read_bytes(),
            }
        )
        == 3
    )

    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    # V2 first, through the real control: the hero band this whole artifact
    # is about exists only on that skin, so nothing below would be about it
    # otherwise. Choosing the style is a write, not a preference.
    page.click('.panel-tab[data-tab="ulkoasu"]')
    with page.expect_response("**/api/sections/*/draft"):
        page.click('.tyyli-option[data-style="v2"]')
    page.click('.panel-tab[data-tab="sisalto"]')

    # Two picture rows, both visible on the hero. The background row's Poista
    # is hidden while the field is empty — the same hidden-attribute rule the
    # portrait row has always followed, asked of the new row so "it renders"
    # is not mistaken for "it is wired".
    portrait_row = page.locator('.kuva-row[data-field="portrait"]')
    background_row = page.locator('.kuva-row[data-field="background"]')
    # KEPT, AND LOAD-BEARING FOR A DECISION SINCE LLM-COP-28. V2 is the open
    # skin here, chosen through the real control above, and page_v2.html no
    # longer draws hero.portrait at all — the tietoa band reads its own
    # tietoa.image now. The Muotokuva row stays visible on that skin anyway,
    # deliberately: DEFAULT_STYLE is "v1", so an owner who switches back
    # tomorrow must find their photograph already there, and a hidden row
    # would leave a stored digest REFERENCED (app/images.py counts it) with
    # no control anywhere in the product able to clear it. This line is where
    # that decision is falsifiable.
    expect(portrait_row).to_be_visible()
    expect(background_row).to_be_visible()
    expect(background_row.locator(".poista-button")).to_be_hidden()

    # The rows belong to the hero and must leave with it. Asserted here
    # because edit.js has always SET .hidden on the picture row while
    # .muotokuva-row's author-origin `display: flex` beat the UA sheet's
    # [hidden] { display: none } by origin, so the row was drawn on every
    # section until LLM-COP-30 added .kuva-row[hidden]. Both rows are
    # asserted still ATTACHED as well as not visible: to_be_hidden passes
    # for an element that is not in the document at all, so the count is
    # what makes "hidden" mean hidden rather than "never rendered".
    #
    # THREE rows since LLM-COP-28, not two, and this number is a deliberate
    # load-bearing edit rather than a re-baseline: the generic section
    # picture row (.osiokuva-row) is the third, and it is exactly the row
    # that must be VISIBLE on Tietoa while these two are hidden. Bumping the
    # count without asserting that would have turned this line from a guard
    # into a tally.
    open_a_section_that_is_not_the_hero(page, expect)
    expect(page.locator(".kuva-row")).to_have_count(3)
    expect(portrait_row).to_be_hidden()
    expect(background_row).to_be_hidden()
    expect(page.locator(".osiokuva-row")).to_be_visible()

    # Muut osiot lists every section except the open one, in order, so with
    # Tietoa open the hero is its FIRST row.
    page.locator(".muut-osiot-list li").first.click()
    expect(page.locator(".section-name")).to_have_text("Aloitusosio")
    expect(portrait_row).to_be_visible()
    expect(background_row).to_be_visible()

    # --- the portrait: the person -----------------------------------------
    #
    # Scoped to its row. .vaihda-input matches TWICE in this document now,
    # and page-level selector methods are not strict in Playwright, so an
    # unscoped call would silently take whichever row came first in the DOM.
    with page.expect_response("**/api/sections/*/draft"):
        page.set_input_files(".muotokuva-row .vaihda-input", str(portrait_file))
    expect(page.locator(".muotokuva-row .muotokuva-error")).to_be_hidden()

    panel_input(page, "Muotokuvan tekstivastine").fill(PORTRAIT_ALT)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")

    # --- the background: the photograph behind the hero card --------------
    #
    # Reached by data-field rather than by position, so a reordering of the
    # two rows in edit.html cannot make this test upload into the other one.
    with page.expect_response("**/api/sections/*/draft"):
        page.set_input_files(
            '.kuva-row[data-field="background"] .vaihda-input',
            str(background_file),
        )
    expect(page.locator(".taustakuva-row .taustakuva-error")).to_be_hidden()
    expect(background_row.locator(".poista-button")).to_be_visible()

    panel_input(page, "Taustakuvan tekstivastine").fill(BACKGROUND_ALT)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")

    # TWO REFERENCES, AND THEY DIFFER. This is the claim the panel had no way
    # of making before this change: one control could only ever store one.
    stored = hero_draft(live_app)
    portrait_ref = stored["portrait"]
    background_ref = stored["background"]
    for name, ref in (("portrait", portrait_ref), ("background", background_ref)):
        assert len(ref) == 64, f"{name} is not a digest: {ref!r}"
        assert set(ref) <= set("0123456789abcdef"), f"{name}: {ref!r}"
    assert portrait_ref != background_ref, (
        "both rows stored the same digest, so the panel still has one picture"
    )
    assert stored["portrait_alt"] == PORTRAIT_ALT
    assert stored["background_alt"] == BACKGROUND_ALT

    # The panel with both rows populated, for a person who would rather look
    # than read. tmp_path and nothing else: this test names no absolute path
    # and nothing outside the repository, so it passes on any machine.
    #
    # Scrolled back to the picture rows first: fill() left the panel at its
    # last text row, and a screenshot named "kaksi riviä" that does not show
    # the two rows is a picture of nothing.
    portrait_row.scroll_into_view_if_needed()
    page.screenshot(
        path=str(tmp_path / "cop30-paneeli-kaksi-riviä.png"), full_page=True
    )

    # --- the band's own picture (LLM-COP-28) ------------------------------
    #
    # A THIRD picture, and it is what the V2 circle draws now. Until this
    # artifact that circle was fed hero.portrait, hoisted across the section
    # boundary by the template; the band that draws a picture is the section
    # that STORES it now, so the picture goes in through the generic
    # .osiokuva-row with TIETOA open — a different section's panel, a
    # different row, a different payload.
    #
    # Scoped to the row for the reason the two above are, and one step
    # sharper: .vaihda-input matches THREE times in this document now.
    open_a_section_that_is_not_the_hero(page, expect)
    expect(page.locator(".osiokuva-row")).to_be_visible()
    with page.expect_response("**/api/sections/*/draft"):
        page.set_input_files(".osiokuva-row .vaihda-input", str(section_file))
    expect(page.locator(".osiokuva-row .osiokuva-error")).to_be_hidden()

    panel_input(page, "Kuvan tekstivastine").fill(SECTION_ALT)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")

    tietoa = section_draft(live_app, "tietoa")
    section_ref = tietoa["image"]
    assert len(section_ref) == 64, f"image is not a digest: {section_ref!r}"
    assert set(section_ref) <= set("0123456789abcdef"), section_ref
    assert tietoa["image_alt"] == SECTION_ALT
    # THREE references, all different, across TWO sections. The hero row
    # still wrote the hero's own field — that is Decision 3's evidence that
    # the control still works on the skin that no longer draws it.
    assert len({portrait_ref, background_ref, section_ref}) == 3

    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    # The skin first, or nothing below is about V2.
    expect(public.locator(V2_STYLESHEET)).to_have_count(1)

    # The circle is fed by tietoa.image since LLM-COP-28, NOT by
    # hero.portrait. The locator stays strict — expect() fails on two
    # matches rather than taking the first — and it resolves to one element
    # because exactly one band carries a picture in this scenario: tietoa.
    # Any future scenario here that wants two media bands has to scope by
    # section[data-kind="…"] first.
    expected = {
        "img.v2-hero-image": (background_ref, BACKGROUND_ALT),
        ".v2-band-media img.portrait-image": (section_ref, SECTION_ALT),
    }
    rendered = {}
    for selector, (expected_ref, expected_alt) in expected.items():
        image = public.locator(selector)
        expect(image).to_have_attribute("alt", expected_alt)
        assert portrait_is_loaded(public, selector), selector
        rendered[selector] = image.get_attribute("src")
        assert rendered[selector] == f"/kuvat/{expected_ref}", selector

    # The author's sentence, executable: two pictures, not one drawn twice.
    assert len(set(rendered.values())) == 2, rendered

    # And the hero portrait — stored, still edited from a row that is
    # visible on this skin — reaches this document nowhere. Decision 3 as an
    # assertion in a real browser rather than as prose.
    served = public.content()
    assert portrait_ref not in served
    assert PORTRAIT_ALT not in served

    public.screenshot(
        path=str(tmp_path / "cop30-julkinen-v2.png"), full_page=True
    )
    public.close()


def test_a_renamed_section_label_reaches_the_public_page(
    page, expect, live_app
):
    """Group 3's claim in a real browser: the owner renames a kicker in the
    panel and the new words are what a visitor reads.

    tests/test_page.py proves the same thing server-side against strings
    absent from app/. This adds the part a rendered document cannot show —
    that the row is reachable and typeable in the panel of a section that is
    NOT the hero (openSection rebuilds the form per kind), and that the value
    survives the debounce, the publish and the round trip to the public page.

    Palvelut, deliberately: its kicker is drawn by the shared prose_band
    macro under V2 and by its own line under V1, and it is one of the three
    criteria this change demoted on the spec.
    """
    assert_absent_from_app(RENAMED_KICKER)

    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    # The other-sections list is how an owner reaches a non-hero panel. The
    # rows carry no kind attribute, so they are found the way the owner finds
    # them: by the name printed on them (SECTION_NAMES in app/fields.py).
    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text="Palvelut")
    ).first.click()
    expect(page.locator(".section-name")).to_have_text("Palvelut")

    panel_input(page, "Osion otsikko").fill(RENAMED_KICKER)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    expect(
        public.locator('section[data-kind="palvelut"] .section-kicker')
    ).to_have_text(RENAMED_KICKER)
    # The nav link that points at this section is NOT renameable: it comes
    # from NAV_LABELS, which stays product chrome. Asserted so the known
    # divergence is recorded by a test rather than discovered in a
    # screenshot — and so a later unit that wires the nav to section_label
    # trips this line instead of four spec criteria.
    expect(public.locator("nav")).to_contain_text("Palvelut")
    public.close()


# --- USR-COP-4: the availability notice, in a real browser ------------------

NOTICE_SENTENCE = "Ajanvaraus on tauolla kesäkuun ajan"


def yhteydenotto_draft(app):
    """The contact section's drafted payload, out of the app's own store."""
    row = next(r for r in section_rows(app) if r["kind"] == "yhteydenotto")
    return json.loads(row["draft"])


def test_the_owner_writes_a_notice_switches_it_on_and_off_and_keeps_the_text(
    page, expect, live_app
):
    """The whole feature in one owner's hands, and the half no server-side
    test can show.

    tests/test_page.py and tests/test_page_v2.py prove that the resolver
    decides and that "off" means absent from the served bytes. What they
    cannot show is that an owner can reach any of it: that the toggle is a
    real control in the panel, that ticking it writes without touching the
    text, and — the assertion this feature exists for — that after switching
    the notice OFF the sentence is still sitting in the Ilmoitusteksti box,
    ready to switch back on. One field where empty means off would pass every
    server-side test in this repo and fail that last line.

    The hidden-with-the-hero assertion at the top is not decoration. edit.js
    sets .hidden on this row for every non-yhteydenotto section, but
    .ilmoitus-row declares `display: flex`, and an author-origin display
    beats the UA sheet's [hidden] { display: none } by origin — which is
    exactly how the portrait row leaked into every section until LLM-COP-30
    added .kuva-row[hidden]. This row's companion rule is asserted here so
    that defect cannot ship a second time. ATTACHED as well as not visible,
    for the reason the picture-row test states: to_be_hidden passes for an
    element that is not in the document at all.
    """
    assert_absent_from_app(NOTICE_SENTENCE)

    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    # The hero is the section the panel opens on, so this is the [hidden]
    # check in the state cp-main-edit's own screenshots were captured in.
    expect(page.locator(".section-name")).to_have_text("Aloitusosio")
    expect(page.locator(".ilmoitus-row")).to_have_count(1)
    expect(page.locator(".ilmoitus-row")).to_be_hidden()

    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text="Yhteydenottolomake")
    ).first.click()
    expect(page.locator(".section-name")).to_have_text("Yhteydenottolomake")
    expect(page.locator(".ilmoitus-row")).to_be_visible()
    # Nothing is ticked before the owner ticks it: the seed stores "" for
    # notice_on, and what the box shows is what is STORED — the same rule the
    # style mark and the colour swatches follow.
    expect(page.locator(".ilmoitus-toggle")).not_to_be_checked()

    # The text first, through its own row — since LLM-COP-107 the block
    # list's Teksti Ilmoitus row, which edits notice_text.
    panel_input(page, "Ilmoitus").fill(NOTICE_SENTENCE)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")

    # Typing the text alone must not publish a notice: the flag is still "".
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")
    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    expect(public.locator(".contact-notice")).to_have_count(0)

    # Now the toggle. A click IS the write here — no debounce — so the
    # response is awaited on the click itself.
    with page.expect_response("**/api/sections/*/draft"):
        page.click(".ilmoitus-toggle")
    expect(page.locator(".ilmoitus-toggle")).to_be_checked()
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    public.reload()
    expect(public.locator(".contact-notice")).to_have_text(NOTICE_SENTENCE)

    # And off again, WITHOUT touching Ilmoitusteksti.
    with page.expect_response("**/api/sections/*/draft"):
        page.click(".ilmoitus-toggle")
    expect(page.locator(".ilmoitus-toggle")).not_to_be_checked()
    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")

    public.reload()
    # Gone from the page, and gone from the BYTES — not merely invisible.
    # This is the assertion an always-emitted `hidden` paragraph would fail,
    # and the reason the render is conditional at all.
    expect(public.locator(".contact-notice")).to_have_count(0)
    assert NOTICE_SENTENCE not in public.content()
    public.close()

    # THE LINE THE FEATURE IS FOR: the owner's sentence is still in the box.
    expect(panel_input(page, "Ilmoitus")).to_have_value(NOTICE_SENTENCE)

    # And it survives leaving the section and coming back, which is where a
    # value held only in an unsaved DOM node would be lost.
    page.locator(".muut-osiot-list li").first.click()
    expect(page.locator(".ilmoitus-row")).to_be_hidden()
    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text="Yhteydenottolomake")
    ).first.click()
    expect(panel_input(page, "Ilmoitus")).to_have_value(NOTICE_SENTENCE)
    expect(page.locator(".ilmoitus-toggle")).not_to_be_checked()


def test_peruuta_puts_the_notice_box_back_to_what_is_stored(page, expect, live_app):
    """The toggle is the fourth writer of `draft`, so Peruuta owes it the
    same refresh it already pays refreshImageRows and the style mark.

    The route is what makes the tick optimistic: the click writes
    draft.notice_on = "on" and saves at once, the PUT never lands, so
    lastSaved still holds the seeded "". Peruuta then restores that draft
    and the box must follow it down. Without refreshNoticeRow() in the
    Peruuta handler the box stays ticked over a store that says off — the
    panel promises a notice every later save writes away, and it heals
    only by leaving the section and coming back.

    An abort rather than a rejected payload, for the reason the style test
    gives: it makes the failed write deterministic instead of a race.
    """
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text="Yhteydenottolomake")
    ).first.click()
    expect(page.locator(".section-name")).to_have_text("Yhteydenottolomake")
    expect(page.locator(".ilmoitus-toggle")).not_to_be_checked()

    page.route("**/api/sections/*/draft", lambda route: route.abort())
    with page.expect_event("requestfailed"):
        page.click(".ilmoitus-toggle")
    # The click itself ticks the box — that much is the browser's own doing.
    expect(page.locator(".ilmoitus-toggle")).to_be_checked()
    assert yhteydenotto_draft(live_app)["notice_on"] == ""
    page.unroute("**/api/sections/*/draft")

    page.click(".peruuta-button")
    expect(page.locator(".peruuta-note")).to_be_visible()
    expect(page.locator(".ilmoitus-toggle")).not_to_be_checked()

    # And the second half, so "unticked" is not merely true of a panel whose
    # toggle never moves: the same click, with the write allowed through.
    with page.expect_response("**/api/sections/*/draft"):
        page.click(".ilmoitus-toggle")
    expect(page.locator(".ilmoitus-toggle")).to_be_checked()
    assert yhteydenotto_draft(live_app)["notice_on"] == "on"
    page.click(".peruuta-button")
    expect(page.locator(".ilmoitus-toggle")).to_be_checked()


# --- the section picture row and its shape (LLM-COP-28) --------------------


def computed(locator, prop, pseudo=None):
    """One CSS property as the BROWSER computed it, not as a file declares it.

    The whole reason this test is in this directory. A server test can read a
    stylesheet and a rendered class attribute and still be wrong about both
    of the things that matter here: whether a row with [hidden] is actually
    drawn, and what border-radius a .portrait ends up with once the cascade
    has run. Four incidents in this project have been exactly that collision
    — an author-origin `display` beating the UA sheet's [hidden] rule — and
    none of them was findable from markup.
    """
    return locator.evaluate(
        "(el, a) => getComputedStyle(el, a.pseudo).getPropertyValue(a.name)",
        {"name": prop, "pseudo": pseudo},
    )


def test_the_section_picture_and_shape_rows_belong_to_the_kinds_that_declare_them(
    page, expect, live_app, tmp_path
):
    """The panel's newest two rows, asked of a real browser: which sections
    show them, and what the shape they store actually does to the page.

    FIVE CLAIMS, and each fails on its own line.

    1. VISIBILITY IS PER-FIELD NOW, not per-section. Until this artifact
       edit.js applied ONE boolean to every picture row — `section.kind !==
       "hero"` — which was right only while the hero was the only kind with a
       picture. It asks the SCHEMA now: does the open section's kind declare
       this row's field? So on the hero the two hero rows show and the
       section row does not, and on Tietoa the reverse. Both directions are
       asserted, in one rendering each, because a rule that showed everything
       would satisfy either half alone.

    2. HIDDEN MEANS HIDDEN, NOT ABSENT. `expect(...).to_be_hidden()` passes
       for an element that is not in the document at all, so the row count is
       what makes the claim mean something: three .kuva-rows exist on both
       sections and their visibility is what changes. This is the assertion
       that would have caught the shipped defect .kuva-row had once — edit.js
       set `hidden` while an author-origin `display: flex` beat the UA
       sheet's `[hidden] { display: none }` by origin, so the row was drawn on
       every section and no server test could see it.

    3. THE SHAPE ROW IS NOT A .kuva-row and gets the same treatment anyway.
       It has no uploader and no error element, and .kuva-row is both
       edit.js's picture-row loop and this suite's scoping handle, so it
       carries its own classes and its own toggle — and therefore its own
       `[hidden]` rule, which is the line that has been forgotten four times.

    4. THE CLICK IS THE WRITE. Neliö saves at once rather than on the
       debounce, so the stored draft is read straight after the response
       without advancing the clock. The neighbouring keys are asserted
       untouched, and so is the WHOLE HERO PAYLOAD: the row belongs to the
       section it is visible for, so a write that reached the hero would be
       the "which section is open" bug this design exists to avoid.

    5. THE SHAPE REACHES THE PAGE, and this is asserted from COMPUTED STYLE
       in the preview frame rather than from the class attribute. A class
       named `square` with no rule behind it is a picture that is still
       round, and markup cannot tell the two apart.

       The comparison is TEMPORAL — 50% before the click, 0px after, the same
       element — rather than two .portrait elements side by side. That is
       deliberate: a second band carrying a picture would give
       `.v2-band-media img.portrait-image` two matches, and Playwright's
       expect() is STRICT, so the sibling test in this file that reads that
       locator would break for a reason having nothing to do with its
       subject. One element observed twice needs no second band at all.

    V2 is chosen through the real Ulkoasu control first, because the band
    that draws this picture exists only on that skin.
    """
    section_file = tmp_path / "osiokuva.png"
    section_file.write_bytes(png_bytes(72, 56, (0x4C, 0x8B, 0x5A)))

    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    page.click('.panel-tab[data-tab="ulkoasu"]')
    with page.expect_response("**/api/sections/*/draft"):
        page.click('.tyyli-option[data-style="v2"]')
    page.click('.panel-tab[data-tab="sisalto"]')
    expect(
        page.frame_locator(".preview").locator(V2_STYLESHEET)
    ).to_have_count(1)

    portrait_row = page.locator(".muotokuva-row")
    background_row = page.locator(".taustakuva-row")
    section_row = page.locator(".osiokuva-row")
    shape_row = page.locator(".muoto-row")

    # --- claim 1a and 2: the hero -----------------------------------------
    expect(page.locator(".kuva-row")).to_have_count(3)
    expect(shape_row).to_have_count(1)
    expect(portrait_row).to_be_visible()
    expect(background_row).to_be_visible()
    expect(section_row).to_be_hidden()
    expect(shape_row).to_be_hidden()

    # --- claim 1b and 3: Tietoa -------------------------------------------
    open_a_section_that_is_not_the_hero(page, expect)
    expect(page.locator(".kuva-row")).to_have_count(3)
    expect(portrait_row).to_be_hidden()
    expect(background_row).to_be_hidden()
    expect(section_row).to_be_visible()
    expect(shape_row).to_be_visible()
    # The row is drawn as a row, not collapsed to nothing by the [hidden]
    # rule that was just lifted. Read from computed style for the reason
    # `computed` gives.
    assert computed(shape_row, "display") == "flex"

    # Nothing is stored yet, and "" IS the circle — so the row marks Pyöreä
    # rather than marking neither. The mark shows the RESOLVER's answer, not
    # the raw stored value, which is a deliberate divergence from the Ulkoasu
    # tab's style list (where "" is a third, meaningful state).
    circle_option = page.locator('.muoto-option[data-shape="circle"]')
    square_option = page.locator('.muoto-option[data-shape="square"]')
    expect(circle_option).to_have_class(re.compile(r"\bactive\b"))
    expect(square_option).not_to_have_class(re.compile(r"\bactive\b"))

    # --- the picture, through the row's own scoped input ------------------
    #
    # .vaihda-input matches THREE times in this document, and page-level
    # selector methods are not strict in Playwright, so an unscoped call
    # would silently upload into whichever row came first in the DOM.
    with page.expect_response("**/api/sections/*/draft"):
        page.set_input_files(".osiokuva-row .vaihda-input", str(section_file))
    expect(page.locator(".osiokuva-row .osiokuva-error")).to_be_hidden()

    stored = section_draft(live_app, "tietoa")
    assert len(stored["image"]) == 64, stored["image"]
    assert set(stored["image"]) <= set("0123456789abcdef"), stored["image"]
    assert stored["image_shape"] == ""

    # --- claim 5, first half: the circle the "" shape resolves to ---------
    portrait = page.frame_locator(".preview").locator(".portrait")
    expect(portrait).to_have_class(re.compile(r"\bcircle\b"))
    expect(portrait).to_have_class(re.compile(r"\bhas-image\b"))
    before = computed(portrait, "border-radius")
    assert "50%" in before, before

    # --- claim 4: the click is the write ----------------------------------
    with page.expect_response("**/api/sections/*/draft"):
        square_option.click()
    expect(square_option).to_have_class(re.compile(r"\bactive\b"))
    expect(circle_option).not_to_have_class(re.compile(r"\bactive\b"))

    after_click = section_draft(live_app, "tietoa")
    assert after_click["image_shape"] == "square"
    # The neighbours are untouched: the shape write is one key.
    assert after_click["image"] == stored["image"]
    assert after_click["image_alt"] == stored["image_alt"] == ""

    # The HERO is untouched, whole. The row belongs to the section it is
    # visible for, so `draft` is always that section's payload and none of
    # setHeroValue's "which section is open" branching is needed — this is
    # where that claim is falsifiable.
    hero = hero_draft(live_app)
    assert hero["portrait"] == ""
    assert hero["background"] == ""
    for key in ("image", "image_alt", "image_shape"):
        assert key not in hero, key

    # --- claim 5, second half: the same element, now square ---------------
    expect(portrait).to_have_class(re.compile(r"\bsquare\b"))
    expect(portrait).not_to_have_class(re.compile(r"\bcircle\b"))
    after = computed(portrait, "border-radius")
    assert after == "0px", after
    assert after != before

    # 0, not a soft radius: the design says "Square", and an invented corner
    # radius would be an invented design.
    #
    # The dashed inner ring is the ::before pseudo-element, and it has to
    # follow the outer edge or the picture reads as a circle inside a square.
    # A pseudo-element has no node, so no locator and no markup assertion can
    # reach it at all — getComputedStyle's second argument is the only way to
    # ask, which is the sharpest example in this file of why the claim is
    # made in a browser.
    ring = computed(portrait, "border-radius", "::before")
    assert ring == "0px", ring

    page.screenshot(
        path=str(tmp_path / "cop28-paneeli-kuvan-muoto.png"), full_page=True
    )


# --- LLM-COP-50: the contact-form switch, in a real browser -----------------


def test_form_switch_writes_only_off_or_empty(page, expect, live_app):
    """Näytä viestilomake, directly under Näytä ilmoitus: hidden outside the
    Yhteydenottolomake section, visible in it, checked by default (the form
    is on), and a click is the write. Unchecking stores draft form_off
    "off", checking stores "" — the seed's value — and nothing else, because
    app/notice.py turns the form off only for the exact "off". Publishing the
    off state takes the openers off the public page.

    Hidden with the hero open is asserted on an ATTACHED row, for the reason
    the notice test gives: .viestilomake-row declares `display: flex`, which
    beats the UA sheet's [hidden] rule unless its own companion is there.

    Planted defect this catches: the toggle writing "on" for checked."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    expect(page.locator(".section-name")).to_have_text("Aloitusosio")
    expect(page.locator(".viestilomake-row")).to_have_count(1)
    expect(page.locator(".viestilomake-row")).to_be_hidden()

    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text="Yhteydenottolomake")
    ).first.click()
    expect(page.locator(".section-name")).to_have_text("Yhteydenottolomake")
    expect(page.locator(".viestilomake-row")).to_be_visible()
    expect(page.locator(".viestilomake-row")).to_have_text("Näytä viestilomake")
    expect(page.locator(".viestilomake-toggle")).to_be_checked()
    # Directly under the notice toggle, as the accepted design draws it.
    assert page.evaluate(
        "document.querySelector('.ilmoitus-row').nextElementSibling"
        ".classList.contains('viestilomake-row')"
    )
    assert yhteydenotto_draft(live_app)["form_off"] == ""

    with page.expect_response("**/api/sections/*/draft"):
        page.click(".viestilomake-toggle")
    expect(page.locator(".viestilomake-toggle")).not_to_be_checked()
    assert yhteydenotto_draft(live_app)["form_off"] == "off"

    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")
    public = page.context.new_page()
    public.goto(f"{live_app.base_url}/")
    expect(public.locator(".contact-phone")).to_have_count(1)
    expect(public.locator(".header-contact")).to_have_count(0)
    expect(public.locator(".cta-contact")).to_have_count(0)
    expect(public.locator(".contact-dialog")).to_have_count(0)

    # What the box shows is what is STORED: leaving and coming back keeps it
    # unchecked.
    page.locator(".muut-osiot-list li").first.click()
    expect(page.locator(".viestilomake-row")).to_be_hidden()
    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text="Yhteydenottolomake")
    ).first.click()
    expect(page.locator(".viestilomake-toggle")).not_to_be_checked()

    # Back on writes "", never "on".
    with page.expect_response("**/api/sections/*/draft"):
        page.click(".viestilomake-toggle")
    expect(page.locator(".viestilomake-toggle")).to_be_checked()
    assert yhteydenotto_draft(live_app)["form_off"] == ""

    with page.expect_response("**/api/publish"):
        page.click(".julkaise-button")
    public.reload()
    expect(public.locator(".header-contact")).to_have_count(1)
    expect(public.locator(".cta-contact")).to_have_count(2)
    public.close()


# --- LLM-COP-80: a show/hide switch on each element row ---------------------


def field_row(page, label):
    """One labelled row of the open section's form, whole."""
    return page.locator(".section-form .field").filter(
        has=page.locator(".field-label", has_text=re.compile(f"^{re.escape(label)}$"))
    )


def test_switch_writes_declaration_order(page, expect, live_app):
    """LLM-COP-80 acceptance 8 (e2e), cp-main-edit as LLM-COP-82's accepted
    design draws it: each element row carries a switch reading Näkyy while
    shown and Piilossa while off, the row's text box keeps its text, and
    toggling Painike 2 THEN Yläotsikko stores `hidden` in HIDEABLE order,
    not click order. Aloitusosio ends in one switch-only row for the header
    button. Off then on again stores [] and the badge is back to Julkaistu.
    The wizard, which draws the same form, draws no switch. Planted defect
    this catches: the switch pushing names in click order."""
    # The page fixture lands on the first-run wizard: it draws the shared
    # form and must draw no switch.
    expect(page.locator(".wizard-panel .field").first).to_be_visible()
    expect(page.locator(".field-switch")).to_have_count(0)

    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    expect(page.locator(".section-name")).to_have_text("Aloitusosio")

    kicker = field_row(page, "Yläotsikko")
    # The Painike 2 row is headed by its own text since LLM-COP-107.
    services = field_row(page, "Lue palveluista")
    expect(kicker.locator(".field-switch")).to_have_attribute("aria-checked", "true")
    expect(kicker.locator(".field-switch")).to_have_text("Näkyy")
    original = kicker.locator("input[type=text]").input_value()

    services.locator(".field-switch").click()
    kicker.locator(".field-switch").click()
    expect(kicker.locator(".field-switch")).to_have_text("Piilossa")
    expect(kicker.locator(".field-switch")).to_have_attribute("aria-checked", "false")
    expect(kicker.locator("input[type=text]")).to_have_value(original)
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")
    draft = hero_draft(live_app)
    assert draft["hidden"] == ["kicker", "services_label"]
    assert draft["kicker"] == original
    # The preview follows the draft.
    preview = page.frame_locator(".preview")
    expect(preview.locator(".kicker")).to_have_count(0)
    expect(preview.locator(".cta-services")).to_have_count(0)
    expect(preview.locator(".main-heading")).to_have_count(1)

    # One switch-only row for the header button, at the foot, no text box.
    header = page.locator(".section-form .switch-row")
    expect(header).to_have_count(1)
    expect(header.locator(".field-label")).to_have_text(
        "Yläpalkin Ota yhteyttä -painike"
    )
    expect(header.locator("input[type=text], textarea")).to_have_count(0)
    # At the foot of Muut asetukset since LLM-COP-107, the form's last part.
    assert page.evaluate(
        "document.querySelector('.section-form').lastElementChild"
        ".lastElementChild.classList.contains('switch-row')"
    )
    # A list is one element with one switch; no picture row has one.
    expect(field_row(page, "Faktakortit").locator(".field-switch")).to_have_count(1)
    # Switched off, its items are drawn dashed like every other off row
    # (LLM-COP-82's list-off design), not by the later .list-row rule.
    facts = field_row(page, "Faktakortit")
    facts.locator(".field-switch").click()
    expect(facts.locator(".field-switch")).to_have_text("Piilossa")
    assert computed(
        facts.locator(".list-row textarea").first, "border-top-style"
    ) == "dashed"
    facts.locator(".field-switch").click()
    expect(facts.locator(".field-switch")).to_have_text("Näkyy")
    expect(page.locator(".kuva-row .field-switch")).to_have_count(0)

    kicker.locator(".field-switch").click()
    services.locator(".field-switch").click()
    expect(kicker.locator(".field-switch")).to_have_text("Näkyy")
    with page.expect_response("**/api/sections/*/draft"):
        page.clock.fast_forward("00:03")
    assert hero_draft(live_app)["hidden"] == []
    # A switch is no list operation, so the block list stays unwritten
    # (LLM-COP-107) and the section is back to what is published.
    assert hero_draft(live_app)["blocks"] is None
    assert row_badges(page, live_app.base_url)[0] == "Julkaistu"


# --- LLM-COP-84: the split band's two layout rows ---------------------------


def choose_style(page, expect, style):
    """Pick a style through the real Ulkoasu control and come back to
    Sisältö, waiting on the hero's draft write."""
    page.click('.panel-tab[data-tab="ulkoasu"]')
    with page.expect_response("**/api/sections/*/draft"):
        page.click(f'.tyyli-option[data-style="{style}"]')
    page.click('.panel-tab[data-tab="sisalto"]')
    expect(page.locator('.panel-body[data-panel="sisalto"]')).to_be_visible()


def layout_option(page, field, value):
    return page.locator(
        f'.asettelu-row[data-field="{field}"] .asettelu-option[data-layout="{value}"]'
    )


def test_layout_buttons_write_draft(page, expect, live_app):
    """The two rows, on Kuvallinen: absent on Aloitusosio, shown on Tietoa
    with today's look marked, and a press is the write — into the OPEN
    section's draft, at once — after which the preview's band moves.

    The row on the hero is asserted hidden with the count beside it, the
    reason the picture-row test gives: to_be_hidden passes for an element
    that is not in the document at all.

    Planted defect this catches: the press writing the hero's draft."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    choose_style(page, expect, "v2")

    rows = page.locator(".asettelu-row")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_be_hidden()
    expect(rows.nth(1)).to_be_hidden()

    open_a_section_that_is_not_the_hero(page, expect)
    expect(rows.nth(0)).to_be_visible()
    expect(rows.nth(1)).to_be_visible()
    assert computed(rows.nth(0), "display") == "flex"
    expect(page.locator(".asettelu-note").nth(0)).to_be_hidden()
    expect(layout_option(page, "layout_desktop", "")).to_have_class(
        re.compile(r"\bactive\b")
    )
    expect(layout_option(page, "layout_phone", "")).to_have_class(
        re.compile(r"\bactive\b")
    )

    band = page.frame_locator(".preview").locator("#tietoa")
    expect(band).to_have_class(re.compile(r"\bv2-band-media-left\b"))

    with page.expect_response("**/api/sections/*/draft") as written:
        layout_option(page, "layout_desktop", "right").click()
    tietoa_id = next(
        r["id"] for r in section_rows(live_app) if r["kind"] == "tietoa"
    )
    assert written.value.url.endswith(f"/api/sections/{tietoa_id}/draft")
    expect(layout_option(page, "layout_desktop", "right")).to_have_class(
        re.compile(r"\bactive\b")
    )
    assert section_draft(live_app, "tietoa")["layout_desktop"] == "right"
    assert "layout_desktop" not in hero_draft(live_app)
    expect(band).to_have_class(re.compile(r"\bv2-band-media-right\b"))

    with page.expect_response("**/api/sections/*/draft"):
        layout_option(page, "layout_phone", "tabs").click()
    stored = section_draft(live_app, "tietoa")
    assert stored["layout_phone"] == "tabs"
    assert stored["layout_desktop"] == "right"
    assert "layout_phone" not in hero_draft(live_app)


def test_layout_rows_greyed_on_perus(page, expect, live_app):
    """On Perus — the seed's "" resolves to it — both rows are drawn,
    disabled, with "(vain Kuvallinen)" after their titles, and a press
    writes nothing. Choosing Kuvallinen in the Ulkoasu tab makes them live
    at once, from the hero's DRAFT, without a reload.

    "Writes nothing" is read from the store after a later write has landed
    — the Kuvallinen choice — so a stray layout PUT sent before it would
    have landed too.

    Planted defect this catches: the style read from `active_style`
    rendered at load instead of the hero's draft."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_a_section_that_is_not_the_hero(page, expect)

    options = page.locator(".asettelu-option")
    expect(options).to_have_count(6)
    for index in range(6):
        expect(options.nth(index)).to_be_disabled()
    notes = page.locator(".asettelu-note")
    expect(notes.nth(0)).to_be_visible()
    expect(notes.nth(1)).to_be_visible()
    expect(page.locator(".asettelu-row").nth(0)).to_contain_text(
        "Asettelu, tietokone (vain Kuvallinen)"
    )

    layout_option(page, "layout_desktop", "right").click(force=True)
    layout_option(page, "layout_phone", "tabs").click(force=True)

    choose_style(page, expect, "v2")
    stored = section_draft(live_app, "tietoa")
    assert stored["layout_desktop"] == ""
    assert stored["layout_phone"] == ""

    for index in range(6):
        expect(options.nth(index)).to_be_enabled()
    expect(notes.nth(0)).to_be_hidden()
    expect(notes.nth(1)).to_be_hidden()
    with page.expect_response("**/api/sections/*/draft"):
        layout_option(page, "layout_desktop", "right").click()
    assert section_draft(live_app, "tietoa")["layout_desktop"] == "right"


# --- LLM-COP-107: each section's blocks as rows ------------------------------
#
# The block list (app/static/blocks-panel.js) over the same autosaving
# whole-payload PUT. A row is `.block-row[data-block=<element or type>]`; its
# index in the stored list is data-index. Every write here waits on the PUT
# the frozen clock's debounce fires, then reads the store.


def block_row(page, name):
    return page.locator(f'.block-list .block-row[data-block="{name}"]')


def open_named_section(page, expect, name):
    page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text=name)
    ).first.click()
    expect(page.locator(".section-name")).to_have_text(name)


def autosave_now(page):
    with page.expect_response("**/api/sections/*/draft") as response:
        page.clock.fast_forward("00:03")
    return response.value


def add_after(page, name, type_word):
    """Press the + Lisää right under one row and choose a type."""
    pill = block_row(page, name).locator(
        "xpath=following-sibling::div[contains(@class,'block-add-line')][1]"
    )
    pill.locator(".block-add").click()
    page.locator(".block-menu .block-menu-type", has_text=type_word).first.click()


def stored_names(blocks):
    return [b["name"] if b["type"] == "field" else b["type"] for b in blocks]


def test_panel_delete_removes_element_from_preview(page, expect, live_app):
    """LLM-COP-107: Poista on the hero's Painike Ota yhteyttä row takes the
    element off the page; its text stays in the draft (Q2). Plant: remove
    clearing the element key."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    row = block_row(page, "contact_label")
    expect(row.locator(".block-head")).to_contain_text("Painike")
    expect(row.locator(".field-label")).to_have_text("Ota yhteyttä")
    row.locator(".block-delete").click()
    expect(row).to_have_count(0)
    autosave_now(page)
    draft = hero_draft(live_app)
    assert "contact_label" not in stored_names(draft["blocks"])
    assert draft["contact_label"] == "Ota yhteyttä"
    preview = page.frame_locator(".preview")
    expect(preview.locator('[data-field="contact_label"]')).to_have_count(0)
    expect(preview.locator('[data-field="services_label"]')).to_have_count(1)


def test_panel_add_phone_block_at_position(page, expect, live_app):
    """LLM-COP-107: + Lisää under the hero title, Puhelin, a number; the
    stored list has the phone at index 2 and the preview draws it between
    the title and the subtitle. Plant: insert appending at the end. The
    portrait is first since LLM-COP-154, so the phone is at index 3."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    add_after(page, "title", "Puhelin")
    phone = block_row(page, "phone")
    expect(phone).to_have_attribute("data-index", "3")
    phone.locator("input[type=text]").fill("040 123 4567")
    autosave_now(page)
    blocks = hero_draft(live_app)["blocks"]
    assert blocks[3] == {"type": "phone", "text": "040 123 4567"}
    assert stored_names(blocks)[:5] == ["portrait", "kicker", "title", "phone", "subtitle"]
    preview = page.frame_locator(".preview")
    expect(preview.locator(".block-phone")).to_contain_text("040 123 4567")
    order = preview.locator("body").evaluate(
        """() => {
            const t = document.querySelector('[data-field="title"]');
            const p = document.querySelector('.block-phone');
            const s = document.querySelector('[data-field="subtitle"]');
            return [!!(t.compareDocumentPosition(p) & 4),
                    !!(p.compareDocumentPosition(s) & 4)];
        }"""
    )
    assert order == [True, True]


def test_panel_move_up_down(page, expect, live_app):
    """LLM-COP-107: Ylös on the last row moves it above its neighbour in the
    store and the preview; Ylös on the first row and Alas on the last are
    disabled. Plant: the move button left enabled at the edge. The first
    row is the portrait's since LLM-COP-154."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    expect(block_row(page, "portrait").locator(".block-up")).to_be_disabled()
    expect(block_row(page, "kicker").locator(".block-up")).to_be_enabled()
    expect(block_row(page, "credentials").locator(".block-down")).to_be_disabled()
    expect(block_row(page, "credentials").locator(".block-up")).to_be_enabled()
    block_row(page, "credentials").locator(".block-up").click()
    autosave_now(page)
    names = stored_names(hero_draft(live_app)["blocks"])
    assert names[-2:] == ["credentials", "services_label"]
    # The row that is last now has Alas disabled, the moved one not.
    expect(block_row(page, "services_label").locator(".block-down")).to_be_disabled()
    expect(block_row(page, "credentials").locator(".block-down")).to_be_enabled()
    preview = page.frame_locator(".preview")
    assert preview.locator("body").evaluate(
        """() => !!(document.querySelector('[data-field="credentials"]')
                .compareDocumentPosition(
                    document.querySelector('[data-field="services_label"]')) & 4)"""
    )


def test_add_menu_types_then_poistetut(page, expect, live_app):
    """LLM-COP-107: the menu shows the eight types in Q1's order; after Poista
    on Painike Ota yhteyttä, Poistetut lists it, and choosing it brings the
    row back with its text and the preview shows it again. Plants: the menu
    built from the block types only; Poistetut built from every element."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    page.locator(".block-add").first.click()
    menu = page.locator(".block-menu")
    expect(menu.locator(".block-menu-type")).to_have_text([
        "Otsikko", "Teksti", "Painike", "Linkki",
        "Kuva", "Lista", "Puhelin", "Sähköposti",
    ])
    expect(menu.locator(".block-menu-heading")).to_have_count(0)
    page.locator(".block-add.open").click()
    expect(menu).to_have_count(0)

    block_row(page, "contact_label").locator(".block-delete").click()
    autosave_now(page)
    expect(page.frame_locator(".preview").locator('[data-field="contact_label"]')).to_have_count(0)
    page.locator(".block-add").first.click()
    expect(menu.locator(".block-menu-heading")).to_have_text("Poistetut")
    expect(menu.locator(".block-menu-restore")).to_have_count(1)
    restore = menu.locator(".block-menu-restore")
    expect(restore).to_contain_text("Painike · Ota yhteyttä")
    expect(restore).to_contain_text("palautuu tekstineen")
    restore.click()
    row = block_row(page, "contact_label")
    expect(row).to_have_attribute("data-index", "1")
    expect(row.locator("input[type=text]")).to_have_value("Ota yhteyttä")
    autosave_now(page)
    assert "contact_label" in stored_names(hero_draft(live_app)["blocks"])
    expect(page.frame_locator(".preview").locator('[data-field="contact_label"]')).to_have_text("Ota yhteyttä")


def test_panel_button_target_section(page, expect, live_app):
    """LLM-COP-107: a Painike with Kohde Osio, section Vastaanottoajat,
    stores the section's key and the preview links to its anchor. Plant: the
    panel storing the anchor id instead of the section key."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    add_after(page, "title", "Painike")
    row = block_row(page, "button")
    row.locator("input[type=text]").first.fill("Ajat")
    row.locator('.block-target[data-target="section"]').click()
    expect(row.locator('.block-target[data-target="section"]')).to_have_attribute("aria-pressed", "true")
    row.locator(".block-section-select").select_option(label="Vastaanottoajat")
    autosave_now(page)
    blocks = hero_draft(live_app)["blocks"]
    assert blocks[3] == {
        "type": "button", "text": "Ajat", "target": "section", "href": "vastaanottoajat",
    }
    expect(page.frame_locator(".preview").locator("a.block-button")).to_have_attribute(
        "href", "#vastaanotto"
    )


def test_section_label_row_pinned(page, expect, live_app):
    """LLM-COP-107 (Tietoa minusta): the Otsikko Osion otsikko row is first,
    has no Ylös/Alas and no + Lisää above it; Poista and the eye work.
    Plant: the label row given move buttons."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_named_section(page, expect, "Tietoa minusta")
    first = page.locator(".block-list > .block-row").first
    expect(first).to_have_attribute("data-block", "section_label")
    expect(first.locator(".block-head")).to_contain_text("Otsikko")
    expect(first.locator(".field-label")).to_have_text("Osion otsikko")
    expect(first.locator(".block-up, .block-down")).to_have_count(0)
    expect(
        first.locator("xpath=preceding-sibling::div[contains(@class,'block-add-line')]")
    ).to_have_count(0)
    # The row after it is the first movable one.
    expect(block_row(page, "nostolause").locator(".block-up")).to_be_disabled()
    first.locator(".field-switch").click()
    expect(first.locator(".field-switch")).to_have_text("Piilossa")
    autosave_now(page)
    assert section_draft(live_app, "tietoa")["hidden"] == ["section_label"]
    block_row(page, "section_label").locator(".block-delete").click()
    expect(block_row(page, "section_label")).to_have_count(0)
    autosave_now(page)
    assert "section_label" not in stored_names(section_draft(live_app, "tietoa")["blocks"])


def test_muut_asetukset_keeps_every_other_editor(page, expect, live_app):
    """LLM-COP-107 (Yhteydenottolomake in block mode): the dialog texts,
    Näytä ilmoitus and Näytä viestilomake are under Muut asetukset and each
    still saves. Plants: section-form called with the block rows only
    (labelled non-elements lost); the flag rows hidden in block mode."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_named_section(page, expect, "Yhteydenottolomake")
    # Into block mode first: one edit of a row materializes the list.
    block_row(page, "caveat").locator(".block-up").click()
    autosave_now(page)
    assert isinstance(yhteydenotto_draft(live_app)["blocks"], list)

    muut = page.locator(".muut-asetukset-fields")
    expect(page.locator(".muut-asetukset-title")).to_have_text("Muut asetukset")
    for label in ("Nimikentän otsikko", "Sähköpostikentän otsikko",
                  "Viestikentän otsikko", "Kiitosviesti"):
        expect(muut.locator(".field-label", has_text=label)).to_have_count(1)
    # Nothing a block row edits is drawn twice.
    expect(muut.locator(".field-label", has_text="Puhelinnumero")).to_have_count(0)
    muut.locator(".field").filter(
        has=page.locator(".field-label", has_text="Nimikentän otsikko")
    ).locator("input").fill("Koko nimi")
    autosave_now(page)
    assert yhteydenotto_draft(live_app)["name_label"] == "Koko nimi"

    for row in (".ilmoitus-row", ".viestilomake-row"):
        expect(page.locator(row)).to_be_visible()
        # Below the heading, as the design's Muut asetukset draws them.
        assert page.locator(".muut-asetukset-title").evaluate(
            "(h, sel) => !!(h.compareDocumentPosition(document.querySelector(sel)) & 4)",
            row,
        )
    with page.expect_response("**/api/sections/*/draft"):
        page.click(".ilmoitus-toggle")
    assert yhteydenotto_draft(live_app)["notice_on"] == "on"
    with page.expect_response("**/api/sections/*/draft"):
        page.click(".viestilomake-toggle")
    assert yhteydenotto_draft(live_app)["form_off"] == "off"
    # Form off: the contact button's row stays in the panel.
    expect(block_row(page, "send_label")).to_have_count(1)


def test_untouched_section_saves_nothing(page, expect, live_app):
    """LLM-COP-107: opening and leaving a section writes no PUT and its badge
    stays Julkaistu; the untouched note is shown. A text edit saves and
    leaves `blocks` null; the first list operation writes the list and the
    note goes. Plants: materializing on open; materializing on a row's own
    edit."""
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    note = page.locator(".blocks-untouched-note")
    expect(note).to_have_text(
        "Muokkaamaton osio: rivit ovat nykyiset kentät nykyisessä järjestyksessä."
    )
    open_named_section(page, expect, "Palvelut")
    expect(note).to_be_visible()
    open_named_section(page, expect, "Aloitusosio")
    page.clock.fast_forward("00:05")
    # A round trip as the barrier: a PUT the panel had started would be on
    # the wire before this request is.
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert puts == []
    assert hero_draft(live_app)["blocks"] is None
    assert row_badges(page, live_app.base_url)[0] == "Julkaistu"

    panel_input(page, "Yläotsikko").fill("ENSIMMÄINEN")
    autosave_now(page)
    assert hero_draft(live_app)["kicker"] == "ENSIMMÄINEN"
    assert hero_draft(live_app)["blocks"] is None
    expect(note).to_be_visible()

    block_row(page, "kicker").locator(".block-down").click()
    expect(note).to_have_count(0)
    autosave_now(page)
    assert stored_names(hero_draft(live_app)["blocks"])[:3] == ["portrait", "title", "kicker"]


def test_wizard_has_no_block_rows(page, expect, live_app):
    """LLM-COP-107: the first-run wizard draws no block row, menu or Muut
    asetukset. Plant: section-form.js drawing block rows when `switches` is
    empty."""
    expect(page.locator(".wizard-panel .field").first).to_be_visible()
    expect(page.locator(".block-row")).to_have_count(0)
    expect(page.locator(".block-add")).to_have_count(0)
    expect(page.locator(".muut-asetukset-title")).to_have_count(0)
    expect(page.locator(".block-type")).to_have_count(0)


def test_inserted_link_without_address_saves_quietly(page, expect, live_app):
    """LLM-COP-107, the owner's decision of 2026-12-13: a Linkki with text
    and no address saves (200, href ""), the row is not marked, the chip is
    not shown, the row says lisää osoite and the preview has no link; an
    address takes the hint away and draws the link. The same for a Painike
    with Kohde Osio before a section is chosen. Plants: the panel holding
    back the save (or marking the row) while the href is empty; the Osio
    target defaulting to the first section instead of ""."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    add_after(page, "title", "Linkki")
    # Not marked as inserted, before any save could clear a mark.
    expect(block_row(page, "link")).not_to_have_class(re.compile("block-row-error"))
    # The insert's own save first, so the text below travels in a PUT of
    # its own: a panel holding back edits while the href is empty would
    # never send it.
    autosave_now(page)
    link = block_row(page, "link")
    link.locator("input[type=text]").first.fill("Ajanvaraus")
    # Not marked while it waits for the save either.
    expect(link).not_to_have_class(re.compile("block-row-error"))
    response = autosave_now(page)
    assert response.status == 200
    assert hero_draft(live_app)["blocks"][3] == {
        "type": "link", "text": "Ajanvaraus", "href": "",
    }
    expect(link).not_to_have_class(re.compile("block-row-error"))
    expect(link.locator(".block-error-text")).to_have_count(0)
    expect(page.locator(".save-failed-note")).to_be_hidden()
    expect(link.locator(".block-hint")).to_have_text("lisää osoite")
    preview = page.frame_locator(".preview")
    expect(preview.locator(".block-link")).to_have_count(0)
    link.locator("input[placeholder='https://']").fill("https://example.fi")
    expect(link.locator(".block-hint")).to_have_count(0)
    autosave_now(page)
    expect(preview.locator(".block-link")).to_have_attribute("href", "https://example.fi")

    add_after(page, "link", "Painike")
    button = block_row(page, "button")
    button.locator("input[type=text]").first.fill("Ajat")
    button.locator('.block-target[data-target="section"]').click()
    expect(button.locator(".block-section-select")).to_have_value("")
    expect(button.locator(".block-hint")).to_have_text("lisää osoite")
    response = autosave_now(page)
    assert response.status == 200
    assert hero_draft(live_app)["blocks"][4] == {
        "type": "button", "text": "Ajat", "target": "section", "href": "",
    }
    expect(page.locator(".save-failed-note")).to_be_hidden()
    expect(preview.locator(".block-button")).to_have_count(0)


def test_server_refusal_marks_the_block(page, expect, live_app):
    """LLM-COP-107: a 400 naming block 3 — a Sähköposti button whose address
    has no @ — marks that row with Palvelin hylkäsi lohkon: and the footer
    chip reads Tallennus epäonnistui; a good address clears both. Plant:
    the error shown only in the global chip."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    add_after(page, "title", "Painike")
    row = block_row(page, "button")
    row.locator("input[type=text]").first.fill("Kirjoita")
    row.locator('.block-target[data-target="email"]').click()
    row.locator("input[placeholder='nimi@esimerkki.fi']").fill("ei-osoite")
    response = autosave_now(page)
    assert response.status == 400
    assert response.json()["errors"]["blocks"].startswith("lohko 4:")
    expect(row).to_have_class(re.compile("block-row-error"))
    expect(row.locator(".block-error-text")).to_have_text(
        re.compile(r"^Palvelin hylkäsi lohkon: .+\.$")
    )
    expect(page.locator(".save-failed-note")).to_be_visible()
    expect(page.locator(".save-failed-note")).to_have_text("Tallennus epäonnistui")
    expect(block_row(page, "title")).not_to_have_class(re.compile("block-row-error"))
    assert computed(row, "border-top-color") == "rgb(179, 38, 30)"

    row.locator("input[placeholder='nimi@esimerkki.fi']").fill("anna@example.fi")
    assert autosave_now(page).status == 200
    expect(row.locator(".block-error-text")).to_have_count(0)
    expect(page.locator(".save-failed-note")).to_be_hidden()


def test_block_list_styles(page, expect, live_app):
    """LLM-COP-107: the rules the block list's states stand on, as the
    browser computes them — a boxed row, the pressed pill filled, the chosen
    Kohde filled, the quiet hint muted with no border, the file input never
    drawn. Plants: each rule removed from edit.css."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    row = block_row(page, "kicker")
    assert computed(row, "border-top-style") == "solid"
    pill = page.locator(".block-add").first
    assert computed(pill, "border-top-style") == "dashed"
    pill.click()
    assert computed(pill, "background-color") == "rgb(34, 51, 59)"
    assert computed(pill, "color") == "rgb(255, 255, 255)"
    assert computed(page.locator(".block-menu-types"), "display") == "grid"
    page.locator(".block-menu-type", has_text="Painike").click()
    button = block_row(page, "button")
    pressed = button.locator('.block-target[aria-pressed="true"]')
    assert computed(pressed, "background-color") == "rgb(34, 51, 59)"
    assert computed(pressed, "color") == "rgb(255, 255, 255)"
    button.locator('.block-target[data-target="url"]').click()
    hint = button.locator(".block-hint")
    assert computed(hint, "color") == "rgb(95, 108, 114)"
    assert computed(hint, "border-top-style") == "none"
    add_after(page, "button", "Kuva")
    picture = block_row(page, "picture")
    assert computed(picture.locator(".block-picture-input"), "display") == "none"
    assert computed(page.locator(".save-failed-note"), "display") == "none"


def test_refusal_after_a_switch_marks_no_row_of_the_new_section(page, expect, live_app):
    """LLM-COP-107: a refused save that settles after the owner has opened
    another section marks no row there (its index is the old section's);
    the chip still says the save failed. Plant: showErrors without the
    open-section guard."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    add_after(page, "title", "Painike")
    row = block_row(page, "button")
    row.locator("input[type=text]").first.fill("Kirjoita")
    row.locator('.block-target[data-target="email"]').click()
    row.locator("input[placeholder='nimi@esimerkki.fi']").fill("ei-osoite")
    # The switch flushes the hero's pending save; its 400 lands after.
    with page.expect_response("**/api/sections/*/draft") as response:
        open_named_section(page, expect, "Tietoa minusta")
    assert response.value.status == 400
    expect(page.locator(".save-failed-note")).to_be_visible()
    expect(page.locator(".block-row-error")).to_have_count(0)
    expect(page.locator(".block-error-text")).to_have_count(0)


# ---- LLM-COP-120: drag a block row, or move it to another section ----
#
# A row is dragged by its grip with the real mouse (pointer events). A move
# within a section goes through the debounced autosave; a move to another
# section is one PUT /api/sections/drafts, saved at once.


def centre(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def sisalto_body(page):
    return page.locator('.panel-body[data-panel="sisalto"]')


def muut_osiot_row(page, name):
    return page.locator(".muut-osiot-list li").filter(
        has=page.locator(".muut-osiot-name", has_text=name)
    )


def press_grip(page, name):
    """Scroll the row's grip into view and hold the mouse down on it."""
    grip = block_row(page, name).locator(".block-grip")
    grip.scroll_into_view_if_needed()
    x, y = centre(grip)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 4, y + 8, steps=3)
    return x


def drag_onto_section(page, x, name):
    """With a drag held, hold the pointer at the panel's foot until the
    Muut osiot row is in view (the panel scrolls itself), then go onto it."""
    target = muut_osiot_row(page, name)
    foot = sisalto_body(page).bounding_box()
    bottom = foot["y"] + foot["height"]
    for _ in range(200):
        box = target.bounding_box()
        if box and box["y"] + box["height"] < bottom - 60:
            break
        page.mouse.move(x, bottom - 8, steps=2)
    box = target.bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.4, box["y"] + box["height"] / 2, steps=5)
    return target


def added_link(page, expect, text):
    """A Linkki added under the hero's last row, its text typed and saved."""
    add_after(page, "credentials", "Linkki")
    block_row(page, "link").locator("input[type=text]").first.fill(text)
    autosave_now(page)


def test_drag_reorders_and_autosaves(page, expect, live_app):
    """LLM-COP-120: a drag-select inside a text row moves nothing; the
    Alaotsikko row dragged by its grip above the first row shows the
    insertion line and the dashed gap while held, and the autosave's PUT
    carries the new order; Ylös / Alas move it back. Plant: the drag started
    from the whole row instead of the grip."""
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)

    # A text selection inside a row is not a drag.
    box = block_row(page, "kicker").locator("input[type=text]").bounding_box()
    page.mouse.move(box["x"] + 8, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + 8, box["y"] + 260, steps=8)
    expect(page.locator(".block-insert-line")).to_have_count(0)
    page.mouse.up()
    page.clock.fast_forward("00:05")
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert puts == []
    assert hero_draft(live_app)["blocks"] is None

    sisalto_body(page).evaluate("body => { body.scrollTop = 0; }")
    x = press_grip(page, "subtitle")
    kicker = block_row(page, "kicker").bounding_box()
    page.mouse.move(x + 20, kicker["y"] + 6, steps=6)
    line = page.locator(".block-list .block-insert-line")
    expect(line).to_be_visible()
    gap = block_row(page, "subtitle")
    expect(gap).to_have_class(re.compile("block-row-dragging"))
    assert computed(gap, "border-top-style") == "dashed"
    assert computed(line, "background-color") == "rgb(163, 64, 31)"
    expect(page.locator(".block-ghost")).to_contain_text("Teksti")
    page.mouse.up()
    expect(line).to_have_count(0)
    expect(page.locator(".block-ghost")).to_have_count(0)

    response = autosave_now(page)
    assert response.request.method == "PUT"
    # The portrait stays first (LLM-COP-154): the drop was above the kicker.
    assert stored_names(json.loads(response.request.post_data)["blocks"])[:4] == [
        "portrait", "subtitle", "kicker", "title",
    ]
    assert stored_names(hero_draft(live_app)["blocks"])[:4] == [
        "portrait", "subtitle", "kicker", "title",
    ]

    block_row(page, "kicker").locator(".block-up").click()
    block_row(page, "title").locator(".block-up").click()
    autosave_now(page)
    assert stored_names(hero_draft(live_app)["blocks"])[:4] == [
        "portrait", "kicker", "title", "subtitle",
    ]


def test_drop_on_other_section_writes_both_in_one_request(page, expect, live_app):
    """LLM-COP-120: an added Linkki dragged over the Palvelut row shows that
    row outlined with Siirrä tänne; the release sends one PUT
    /api/sections/drafts carrying both sections and no /draft PUT; the
    block is last in Palvelut and gone from the hero. Plant: two single
    PUTs."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)

    x = press_grip(page, "link")
    target = drag_onto_section(page, x, "Palvelut")
    expect(target).to_have_class(re.compile("muut-osiot-drop"))
    expect(target.locator(".muut-osiot-drop-pill")).to_have_text("Siirrä tänne")
    assert computed(target, "outline-style") == "solid"
    pill = target.locator(".muut-osiot-drop-pill")
    assert computed(pill, "background-color") == "rgb(163, 64, 31)"
    assert computed(pill, "color") == "rgb(255, 255, 255)"
    # The ghost sits clear of the row, so its name and pill stay readable.
    ghost = page.locator(".block-ghost").bounding_box()
    row = target.bounding_box()
    assert ghost["y"] + ghost["height"] <= row["y"], (ghost, row)
    with page.expect_response("**/api/sections/drafts") as moved:
        page.mouse.up()
    assert moved.value.status == 200
    body = json.loads(moved.value.request.post_data)
    hero_id = hero_row(live_app)["id"]
    palvelut_id = next(r["id"] for r in section_rows(live_app) if r["kind"] == "palvelut")
    assert [d["id"] for d in body["drafts"]] == [hero_id, palvelut_id]
    assert puts == [f"{live_app.base_url}/api/sections/drafts"]

    assert "link" not in stored_names(hero_draft(live_app)["blocks"])
    blocks = section_draft(live_app, "palvelut")["blocks"]
    assert stored_names(blocks) == ["section_label", "image", "services", "more_label", "link"]
    assert blocks[-1] == {"type": "link", "text": "Ajanvaraus", "href": ""}
    expect(block_row(page, "link")).to_have_count(0)
    expect(muut_osiot_row(page, "Palvelut").locator(".muut-osiot-badge")).to_have_text("Luonnos")
    expect(page.locator(".muut-osiot-drop")).to_have_count(0)


def test_move_refused_restores_both(page, expect, live_app):
    """LLM-COP-120: Palvelut already holds the most blocks a section may
    (40, app/blocks.py MAX_BLOCKS), so the move's one request is refused
    with 400: the Linkki is still in its row, nothing is stored in either
    section, and Tallennus epäonnistui shows. Plant: the local draft
    changed before the answer."""
    palvelut = next(r for r in section_rows(live_app) if r["kind"] == "palvelut")
    payload = json.loads(palvelut["draft"])
    payload["blocks"] = [{"type": "heading", "text": f"Otsikko {n}"} for n in range(40)]
    conn = database.connect(live_app.config["DATABASE"])
    try:
        conn.execute(
            "UPDATE sections SET draft = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), palvelut["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    before = hero_draft(live_app)

    x = press_grip(page, "link")
    drag_onto_section(page, x, "Palvelut")
    with page.expect_response("**/api/sections/drafts") as moved:
        page.mouse.up()
    assert moved.value.status == 400
    expect(page.locator(".save-failed-note")).to_be_visible()
    expect(page.locator(".save-failed-note")).to_have_text("Tallennus epäonnistui")
    expect(block_row(page, "link")).to_have_count(1)
    expect(block_row(page, "link").locator("input[type=text]").first).to_have_value("Ajanvaraus")
    assert hero_draft(live_app) == before
    assert len(section_draft(live_app, "palvelut")["blocks"]) == 40
    # The next autosave still carries the link: it never left the draft.
    block_row(page, "link").locator("input[type=text]").first.fill("Ajanvaraus 2")
    autosave_now(page)
    assert hero_draft(live_app)["blocks"][-1]["text"] == "Ajanvaraus 2"


def test_untouched_sections_stay_null(page, expect, live_app):
    """LLM-COP-120: after a move from the hero to Palvelut, every other
    section's `blocks` is still null. Plant: every section materialized on
    load."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    block_row(page, "link").locator(".block-siirra").click()
    with page.expect_response("**/api/sections/drafts") as moved:
        page.locator(".block-move-target", has_text="Palvelut").click()
    assert moved.value.status == 200
    for row in section_rows(live_app):
        blocks = json.loads(row["draft"])["blocks"]
        if row["kind"] in ("hero", "palvelut"):
            assert isinstance(blocks, list), row["kind"]
        else:
            assert blocks is None, row["kind"]


def test_siirra_menu_moves_by_keyboard(page, expect, live_app):
    """LLM-COP-120: Tab reaches Siirrä on an added row; Enter opens Siirrä
    osioon listing the other sections with their badges and Lohko siirtyy
    osion loppuun.; ArrowDown and Enter move the block last there. Plant:
    the menu not focusable."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    row = block_row(page, "link")
    row.locator("input[type=text]").last.focus()
    # Back from the address box to the row head's buttons: Poista, Alas,
    # Ylös, then Siirrä.
    siirra = row.locator(".block-siirra")
    for _ in range(12):
        if siirra.evaluate("b => document.activeElement === b"):
            break
        page.keyboard.press("Shift+Tab")
    assert siirra.evaluate("b => document.activeElement === b")
    page.keyboard.press("Enter")
    menu = row.locator(".block-move-menu")
    expect(menu.locator(".block-move-title")).to_have_text("Siirrä osioon")
    expect(menu.locator(".block-move-name")).to_have_text([
        "Tietoa minusta", "Palvelut", "Vastaanottoajat", "Yhteydenottolomake", "Sijainti",
    ])
    expect(menu.locator(".block-move-badge").first).to_have_text("Julkaistu")
    expect(menu.locator(".block-move-note")).to_have_text("Lohko siirtyy osion loppuun.")
    expect(siirra).to_have_attribute("aria-expanded", "true")
    assert computed(siirra, "background-color") == "rgb(34, 51, 59)"
    first = menu.locator(".block-move-target").first
    assert first.evaluate("b => document.activeElement === b")
    page.keyboard.press("ArrowDown")
    with page.expect_response("**/api/sections/drafts") as moved:
        page.keyboard.press("Enter")
    assert moved.value.status == 200
    assert section_draft(live_app, "palvelut")["blocks"][-1]["type"] == "link"
    expect(block_row(page, "link")).to_have_count(0)


def test_builtin_row_cannot_cross(page, expect, live_app):
    """LLM-COP-120 (LLM-COP-117 Q1): the Painike Ota yhteyttä row dragged
    onto a Muut osiot row shows that row dimmed with Vain uudet lohkot voi
    siirtää toiseen osioon, the ghost carries the no-entry mark, and the
    release sends nothing; built-in rows have no Siirrä. Plant: the drop
    target accepting any row."""
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    expect(page.locator(".block-list .block-siirra")).to_have_count(0)

    x = press_grip(page, "contact_label")
    target = drag_onto_section(page, x, "Palvelut")
    expect(target).to_have_class(re.compile("muut-osiot-refused"))
    expect(target).not_to_have_class(re.compile("muut-osiot-drop"))
    expect(target.locator(".muut-osiot-refused-note")).to_have_text(
        "⊘Vain uudet lohkot voi siirtää toiseen osioon"
    )
    expect(target.locator(".muut-osiot-drop-pill")).to_have_count(0)
    assert computed(target, "outline-style") == "dashed"
    expect(page.locator(".block-ghost.block-ghost-refused .block-ghost-refused-mark")).to_be_visible()
    page.mouse.up()
    expect(page.locator(".muut-osiot-refused")).to_have_count(0)
    page.clock.fast_forward("00:05")
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert puts == []
    assert hero_draft(live_app)["blocks"] is None
    expect(block_row(page, "contact_label")).to_have_count(1)


def test_empty_section_shows_drop_placeholder(page, expect, live_app):
    """LLM-COP-120: once the last block leaves Vastaanottoajat, opening it
    shows the dashed Pudota lohko tähän box in place of rows, and + Lisää
    still adds. Plant: the placeholder keyed on `blocks === null` instead
    of an empty row list."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_named_section(page, expect, "Vastaanottoajat")
    placeholder = page.locator(".block-list .blocks-drop-placeholder")
    expect(placeholder).to_have_count(0)
    while page.locator(".block-list .block-row").count():
        page.locator(".block-list .block-row .block-delete").first.click()
    autosave_now(page)
    assert section_draft(live_app, "vastaanottoajat")["blocks"] == []
    open_named_section(page, expect, "Aloitusosio")
    open_named_section(page, expect, "Vastaanottoajat")
    expect(placeholder).to_have_text("Pudota lohko tähän")
    assert computed(placeholder, "border-top-style") == "dashed"
    assert computed(placeholder, "color") == "rgb(163, 64, 31)"
    page.locator(".block-list .block-add").click()
    page.locator(".block-menu .block-menu-type", has_text="Otsikko").click()
    expect(placeholder).to_have_count(0)
    expect(block_row(page, "heading")).to_have_count(1)
    autosave_now(page)
    assert section_draft(live_app, "vastaanottoajat")["blocks"] == [
        {"type": "heading", "text": ""}
    ]


def test_long_list_scrolls_while_dragging(page, expect, live_app):
    """LLM-COP-120: with 12+ rows, holding a dragged row near the panel's
    bottom edge raises the panel's scrollTop, and the fade shows at its
    foot. Plant: no edge auto-scroll."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    rows = page.locator(".block-list .block-row")
    assert rows.count() >= 9
    for _ in range(4):
        add_after(page, "credentials", "Otsikko")
    assert rows.count() >= 12
    body = sisalto_body(page)
    body.evaluate("b => { b.scrollTop = 0; }")
    x = press_grip(page, "kicker")
    box = body.bounding_box()
    page.mouse.move(x, box["y"] + box["height"] - 10, steps=4)
    start = body.evaluate("b => b.scrollTop")
    for _ in range(6):
        page.mouse.move(x, box["y"] + box["height"] - 8, steps=2)
    assert body.evaluate("b => b.scrollTop") > start
    expect(body).to_have_class(re.compile("block-autoscroll-down"))
    assert computed(body, "position", "::after") == "sticky"
    # Opaque at the foot: the chevron reads over the rows behind it.
    assert "0.96" in computed(body, "background-image", "::after")
    page.mouse.up()
    expect(body).not_to_have_class(re.compile("block-autoscroll-down"))


def test_saving_note_shows_while_a_write_is_on_the_wire(page, expect, live_app):
    """LLM-COP-120's loading state: while a draft PUT is unanswered the
    footer says Tallennetaan… with its dot; the answer replaces it with
    Luonnos tallennettu. Plant: the note never shown."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    held = []
    page.route("**/api/sections/*/draft", lambda route: held.append(route))
    block_row(page, "subtitle").locator(".block-up").click()
    page.click(".tallenna-button")
    note = page.locator(".saving-note")
    expect(note).to_be_visible()
    expect(note).to_have_text("Tallennetaan…")
    # inline-flex, blockified to flex as an item of the footer's flex row.
    assert computed(note, "display") == "flex"
    assert computed(note, "background-color", "::before") == "rgb(163, 64, 31)"
    expect(page.locator(".draft-saved-note")).to_be_hidden()
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(20)
    held[0].continue_()
    expect(page.locator(".draft-saved-note")).to_be_visible()
    expect(note).to_be_hidden()


def test_drag_and_move_styles(page, expect, live_app):
    """LLM-COP-120: the rules the drag and the Siirrä menu stand on, as the
    browser computes them — the grip, the ghost, the held drag, the hidden
    line over a section, the drop row's badge, the refused row's words, the
    menu. Plants: each rule removed from edit.css."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    assert computed(page.locator(".block-list"), "position") == "relative"
    grip = block_row(page, "subtitle").locator(".block-grip")
    assert computed(grip, "cursor") == "grab"
    assert computed(grip, "touch-action") == "none"
    assert computed(grip, "border-top-style") == "solid"
    added_link(page, expect, "Ajanvaraus")

    x = press_grip(page, "link")
    ghost = page.locator(".block-ghost")
    assert computed(ghost, "position") == "fixed"
    assert computed(ghost, "pointer-events") == "none"
    assert computed(ghost, "display") == "flex"
    assert computed(ghost.locator(".block-ghost-label"), "color") == "rgb(95, 108, 114)"
    assert computed(ghost.locator(".block-ghost-refused-mark"), "display") == "none"
    assert computed(page.locator("body"), "user-select") == "none"
    assert computed(page.locator("body"), "cursor") == "grabbing"
    head = block_row(page, "link").locator(".block-head")
    assert computed(head, "visibility") == "hidden"
    line = page.locator(".block-list .block-insert-line")
    assert computed(line, "position") == "absolute"
    assert computed(line, "background-color", "::before") == "rgb(163, 64, 31)"
    target = drag_onto_section(page, x, "Palvelut")
    expect(target).to_have_class(re.compile("muut-osiot-drop"))
    assert computed(line, "display") == "none"
    assert computed(target, "background-color") == "rgb(251, 239, 234)"
    assert computed(target.locator(".muut-osiot-badge"), "display") == "none"
    assert computed(target.locator(".muut-osiot-chevron"), "display") == "none"
    page.keyboard.press("Escape")
    expect(ghost).to_have_count(0)

    x = press_grip(page, "contact_label")
    target = drag_onto_section(page, x, "Palvelut")
    expect(target).to_have_class(re.compile("muut-osiot-refused"))
    assert computed(target, "flex-wrap") == "wrap"
    note = target.locator(".muut-osiot-refused-note")
    assert computed(note, "color") == "rgb(163, 64, 31)"
    assert computed(note, "flex-basis") == "100%"
    assert computed(note.locator(".muut-osiot-refused-mark"), "margin-right") != "0px"
    assert computed(page.locator(".block-ghost .block-ghost-switch"), "font-weight") == "700"
    page.keyboard.press("Escape")

    block_row(page, "link").locator(".block-siirra").focus()
    page.keyboard.press("Enter")
    menu = page.locator(".block-move-menu")
    assert computed(menu, "border-top-style") == "solid"
    assert computed(menu.locator(".block-move-title"), "text-transform") == "uppercase"
    target = menu.locator(".block-move-target").first
    assert computed(target, "display") == "flex"
    assert computed(target, "outline-style") == "solid"  # focused by the keyboard path
    assert computed(menu.locator(".block-move-target").nth(1), "margin-top") != "0px"
    assert computed(menu.locator(".block-move-name").first, "flex-grow") == "1"
    assert computed(menu.locator(".block-move-badge").first, "color") == "rgb(95, 108, 114)"
    assert computed(menu.locator(".block-move-note"), "color") == "rgb(95, 108, 114)"
    assert computed(page.locator(".saving-note"), "display") == "none"


def test_save_waits_for_a_move_in_flight(page, expect, live_app):
    """LLM-COP-120: a save pressed while a move to another section is
    unanswered is sent only after it, without the moved block — landing
    first, it would put the block back in the hero. Plant: save() not held
    behind the move."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = []
    page.route("**/api/sections/drafts", lambda route: held.append(route))
    puts = []
    page.on("request", lambda r: puts.append(r) if r.method == "PUT" else None)
    block_row(page, "link").locator(".block-siirra").click()
    page.locator(".block-move-target", has_text="Palvelut").click()
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(20)
    assert held, "the move's request was sent"
    page.click(".tallenna-button")
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert [r.url.endswith("/draft") for r in puts] == [False]
    with page.expect_response("**/api/sections/*/draft") as saved:
        held[0].continue_()
    assert "link" not in stored_names(json.loads(saved.value.request.post_data)["blocks"])
    assert "link" not in stored_names(hero_draft(live_app)["blocks"])
    assert section_draft(live_app, "palvelut")["blocks"][-1]["type"] == "link"


def hold_move_behind_a_save(page, to="Palvelut"):
    """Siirrä the hero's Linkki to `to` while a save of the hero is held, so
    the move waits for that save; the move's own request is held too.
    Answers (release the save, the held move requests)."""
    saves = []
    page.route(
        "**/api/sections/*/draft",
        lambda route: route.continue_() if saves else saves.append(route),
    )
    moves = []
    page.route("**/api/sections/drafts", lambda route: moves.append(route))
    block_row(page, "link").locator("input[type=text]").first.fill("Varaa")
    page.click(".tallenna-button")
    for _ in range(250):
        if saves:
            break
        page.wait_for_timeout(20)
    assert saves
    block_row(page, "link").locator(".block-siirra").click()
    page.locator(".block-move-target", has_text=to).click()

    def release_save():
        with page.expect_response("**/api/sections/*/draft"):
            saves[0].continue_()
        for _ in range(250):
            if moves:
                break
            page.wait_for_timeout(20)
        assert moves, "the move's request was sent after the save"

    return release_save, moves


def hold_move(page, to="Palvelut"):
    """Siirrä the hero's Linkki to `to`, with its one request held."""
    held = []
    page.route("**/api/sections/drafts", lambda route: held.append(route))
    block_row(page, "link").locator(".block-siirra").click()
    page.locator(".block-move-target", has_text=to).click()
    for _ in range(250):
        if held:
            break
        page.wait_for_timeout(20)
    assert held, "the move's request was sent"
    return held


def link_count(app):
    """In how many sections' stored drafts the added Linkki is."""
    return sum(
        "link" in stored_names(json.loads(row["draft"])["blocks"] or [])
        for row in section_rows(app)
    )


def test_section_switch_waits_for_a_move(page, expect, live_app):
    """LLM-COP-120 review: opening the move's destination while the move is
    on the wire opens it only after the answer, from the stored list that
    holds the block, so an edit there keeps it. Plant: openSection not
    waiting for the move (the block ends in neither section)."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    muut_osiot_row(page, "Palvelut").click()
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    expect(page.locator(".section-name")).to_have_text("Aloitusosio")
    held[0].continue_()
    expect(page.locator(".section-name")).to_have_text("Palvelut")
    expect(block_row(page, "link")).to_have_count(1)
    block_row(page, "services").locator(".block-down").click()
    autosave_now(page)
    assert stored_names(section_draft(live_app, "palvelut")["blocks"]) == [
        "section_label", "image", "more_label", "services", "link",
    ]
    assert link_count(live_app) == 1


def test_switch_away_during_a_move_keeps_one_copy(page, expect, live_app):
    """LLM-COP-120 review: leaving the hero while the move is on the wire
    and coming back shows the hero without the block, and an edit there
    does not write it back. Plant: openSection not waiting for the move
    (the block lands in both sections)."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    muut_osiot_row(page, "Vastaanottoajat").click()
    # The switch waits: opened now, the hero would come back from a stored
    # copy that still holds the block.
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    expect(page.locator(".section-name")).to_have_text("Aloitusosio")
    held[0].continue_()
    expect(page.locator(".section-name")).to_have_text("Vastaanottoajat")
    open_named_section(page, expect, "Aloitusosio")
    expect(block_row(page, "link")).to_have_count(0)
    block_row(page, "subtitle").locator(".block-up").click()
    autosave_now(page)
    assert "link" not in stored_names(hero_draft(live_app)["blocks"])
    assert link_count(live_app) == 1


def test_second_move_waits_for_the_first(page, expect, live_app):
    """LLM-COP-120 review: while a move waits for the autosave, its row is
    inert, so no second Siirrä can send the block elsewhere — it lands in
    one section. Plant: the moving row left editable (the row takes the
    focus)."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    # Only the first save is held; any later one goes straight through.
    held = []
    page.route(
        "**/api/sections/*/draft",
        lambda route: route.continue_() if held else held.append(route),
    )
    block_row(page, "link").locator("input[type=text]").first.fill("Varaa")
    page.click(".tallenna-button")
    for _ in range(250):
        if held:
            break
        page.wait_for_timeout(20)
    assert held
    block_row(page, "link").locator(".block-siirra").click()
    page.locator(".block-move-target", has_text="Palvelut").click()
    siirra = block_row(page, "link").locator(".block-siirra")
    assert not siirra.evaluate("b => { b.focus(); return document.activeElement === b; }")
    # A press that reaches it anyway (a script, an assistive tool) moves
    # nothing more: the second move waits for the first and finds no block.
    siirra.evaluate("b => b.click()")
    second = page.locator(".block-move-target", has_text="Sijainti")
    if second.count():
        second.evaluate("b => b.click()")
    with page.expect_response("**/api/sections/drafts") as moved:
        held[0].continue_()
    assert moved.value.status == 200
    expect(block_row(page, "link")).to_have_count(0)
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert link_count(live_app) == 1
    assert section_draft(live_app, "palvelut")["blocks"][-1] == {
        "type": "link", "text": "Varaa", "href": "",
    }
    assert section_draft(live_app, "sijainti")["blocks"] is None


def test_julkaise_waits_for_a_move(page, expect, live_app):
    """LLM-COP-120 review: Julkaise pressed while a move is on the wire
    publishes after the answer, so the block goes public in its new
    section. Plant: Julkaise not waiting for the move."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    release_save, held = hold_move_behind_a_save(page)
    sent = []
    page.on("request", lambda r: sent.append(r.url.rsplit("/", 1)[-1]) if r.method == "POST" else None)
    page.click(".julkaise-button")
    release_save()
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert "publish" not in sent
    with page.expect_response("**/api/publish"):
        held[0].continue_()
    palvelut = next(r for r in section_rows(live_app) if r["kind"] == "palvelut")
    assert stored_names(json.loads(palvelut["published"])["blocks"])[-1] == "link"
    assert "link" not in stored_names(json.loads(hero_row(live_app)["published"])["blocks"])


def test_leaving_waits_for_a_move(page, expect, live_app):
    """LLM-COP-120 review: a press in the admin strip while a move is on
    the wire leaves only after the answer. Plant: leaveAfterSave not
    waiting for the move."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    release_save, held = hold_move_behind_a_save(page)
    page.locator(".admin-nav a", has_text="Osiot").click()
    release_save()
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert page.url.endswith("/muokkaa")
    held[0].continue_()
    page.wait_for_url(f"{live_app.base_url}/muokkaa/osiot")
    assert link_count(live_app) == 1


def test_save_after_a_failed_move_still_saves(page, expect, live_app):
    """LLM-COP-120 review: a save pressed while a move is on the wire still
    goes when the move's request fails with no answer. Plant (both guards
    at once, since either alone keeps this green): the chained save run
    only on success, and the failed move request not caught."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    block_row(page, "subtitle").locator(".block-up").click()
    page.click(".tallenna-button")
    with page.expect_response("**/api/sections/*/draft") as saved:
        held[0].abort()
    assert saved.value.status == 200
    assert stored_names(hero_draft(live_app)["blocks"])[:4] == ["portrait", "kicker", "subtitle", "title"]
    assert link_count(live_app) == 1
    expect(block_row(page, "link")).to_have_count(1)


def test_drop_over_the_footer_moves_nothing(page, expect, live_app):
    """LLM-COP-120 review: a Muut osiot row scrolled under the footer is not
    a drop target — released over the footer, the drag writes nothing.
    Plant: sectionAt hit-testing rows outside the panel's visible area."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    body = sisalto_body(page)
    x = press_grip(page, "link")
    box = body.bounding_box()
    bottom = box["y"] + box["height"]
    row = page.locator(".muut-osiot-list li").first
    for _ in range(300):
        if row.bounding_box()["y"] < bottom + 20:
            break
        page.mouse.move(x, bottom - 6, steps=1)
    under = row.bounding_box()
    y = max(under["y"] + under["height"] / 2, bottom + 8)
    assert y > bottom
    page.mouse.move(x, y, steps=2)
    expect(page.locator(".muut-osiot-drop")).to_have_count(0)
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    page.mouse.up()
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert not any(u.endswith("/api/sections/drafts") for u in puts)
    assert link_count(live_app) == 1


def test_ulkoasu_write_waits_for_a_move_into_the_hero(page, expect, live_app):
    """LLM-COP-120 review: a style chosen while a block is on its way into
    the hero from another section is written after the move, onto the hero
    that holds the block. Plant: setHeroValue not waiting for the move."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_named_section(page, expect, "Palvelut")
    add_after(page, "more_label", "Linkki")
    block_row(page, "link").locator("input[type=text]").first.fill("Ajanvaraus")
    autosave_now(page)
    release_save, held = hold_move_behind_a_save(page, to="Aloitusosio")
    page.click('.panel-tab[data-tab="ulkoasu"]')
    hero_puts = []
    hero_id = hero_row(live_app)["id"]
    page.on(
        "request",
        lambda r: hero_puts.append(r.url)
        if r.method == "PUT" and r.url.endswith(f"/api/sections/{hero_id}/draft")
        else None,
    )
    page.click('.tyyli-option[data-style="v1"]')
    release_save()
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert hero_puts == []
    with page.expect_response(f"**/api/sections/{hero_id}/draft"):
        held[0].continue_()
    hero = hero_draft(live_app)
    assert hero["style"] == "v1"
    assert stored_names(hero["blocks"])[-1] == "link"
    assert link_count(live_app) == 1


def wait_for(page, items):
    for _ in range(250):
        if items:
            return
        page.wait_for_timeout(20)
    raise AssertionError("nothing arrived")


def test_julkaise_waits_for_the_save_a_move_held_back(page, expect, live_app):
    """LLM-COP-120 review 2 (r2_c): a hero edit saved while the move is on
    the wire, then Julkaise: the publish waits for that save too, so the
    page goes public in the order the owner left it. Plant: writesSettled
    waiting for the move only."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    block_row(page, "subtitle").locator(".block-up").click()
    page.click(".tallenna-button")
    saves = []
    page.route("**/api/sections/*/draft", lambda route: saves.append(route))
    posts = []
    page.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
    page.click(".julkaise-button")
    held[0].continue_()
    wait_for(page, saves)
    assert page.evaluate("() => fetch('/muokkaa/esikatselu').then(r => r.status)") == 200
    assert not any(u.endswith("/api/publish") for u in posts)
    with page.expect_response("**/api/publish"):
        saves[0].continue_()
    published = stored_names(json.loads(hero_row(live_app)["published"])["blocks"])
    assert published == stored_names(hero_draft(live_app)["blocks"])
    assert published[:4] == ["portrait", "kicker", "subtitle", "title"]
    assert "link" not in published


def test_leaving_waits_for_the_save_a_move_held_back(page, expect, live_app):
    """LLM-COP-120 review 2 (r2_d): a hero edit saved while the move is on
    the wire, then Osiot in the admin strip: the page leaves once both have
    landed, instead of doing nothing. Plant: writesSettled waiting for the
    move only."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    block_row(page, "subtitle").locator(".block-up").click()
    page.click(".tallenna-button")
    page.locator(".admin-nav a", has_text="Osiot").click()
    held[0].continue_()
    page.wait_for_url(f"{live_app.base_url}/muokkaa/osiot")
    assert stored_names(hero_draft(live_app)["blocks"])[:4] == ["portrait", "kicker", "subtitle", "title"]
    assert link_count(live_app) == 1


def test_moving_block_takes_no_edit_until_the_answer(page, expect, live_app):
    """LLM-COP-120 review 2 (r2_e): while its move is on the wire the
    block's row is dimmed and inert, so nothing can be typed into a copy
    that is about to leave; a refused move gives the row back editable.
    Plant: the moving row left editable (the row takes the focus)."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    row = block_row(page, "link")
    expect(row).to_have_class(re.compile("block-row-moving"))
    assert computed(row, "opacity") == "0.55"
    field = row.locator("input[type=text]").first
    assert not field.evaluate("i => { i.focus(); return document.activeElement === i; }")
    with page.expect_response("**/api/sections/drafts"):
        held[0].continue_()
    expect(block_row(page, "link")).to_have_count(0)
    assert section_draft(live_app, "palvelut")["blocks"][-1]["text"] == "Ajanvaraus"
    assert link_count(live_app) == 1

    # Refused: the row comes back, editable.
    open_named_section(page, expect, "Palvelut")
    page.unroute("**/api/sections/drafts")
    page.route("**/api/sections/drafts", lambda route: route.abort())
    block_row(page, "link").locator(".block-siirra").click()
    page.locator(".block-move-target", has_text="Sijainti").click()
    expect(page.locator(".save-failed-note")).to_be_visible()
    back = block_row(page, "link")
    expect(back).not_to_have_class(re.compile("block-row-moving"))
    back.locator("input[type=text]").first.fill("Muutettu")
    autosave_now(page)
    assert section_draft(live_app, "palvelut")["blocks"][-1]["text"] == "Muutettu"


def type_into_subtitle(page):
    field = block_row(page, "subtitle").locator("input[type=text]").first
    field.click()
    page.keyboard.press("End")
    page.keyboard.type("A")
    return field


def test_refused_move_keeps_the_focus_in_another_row(page, expect, live_app):
    """LLM-COP-120 review 3 (r3_a): typing in another row while a move is
    on the wire goes on into the same field after the refusal redraws the
    list. Plant: the focus not put back after a redraw."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    field = type_into_subtitle(page)
    held[0].abort()
    expect(page.locator(".save-failed-note")).to_be_visible()
    expect(block_row(page, "link")).not_to_have_class(re.compile("block-row-moving"))
    page.keyboard.type("BC")
    assert field.input_value().endswith("ABC")
    assert field.evaluate("i => document.activeElement === i")


def test_successful_move_keeps_the_focus_in_another_row(page, expect, live_app):
    """LLM-COP-120 review 3 (r3_b): typing in another row while a move is
    on the wire goes on into the same field, at the same caret, after the
    answer redraws the list without the moved block. Plant: the focus not
    put back after a redraw."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    held = hold_move(page)
    field = type_into_subtitle(page)
    page.keyboard.press("Home")
    with page.expect_response("**/api/sections/drafts"):
        held[0].continue_()
    expect(block_row(page, "link")).to_have_count(0)
    page.keyboard.type("BC")
    value = field.input_value()
    assert value.startswith("BC") and value.endswith("A"), value
    autosave_now(page)
    assert hero_draft(live_app)["subtitle"] == value


def test_successful_move_keeps_the_caret_in_a_rich_text_field(page, expect, live_app):
    """LLM-COP-120 review 4 (r4_a): typing at the end of a Teksti block's
    rich-text field while a move is on the wire goes on at the same place
    after the answer redraws the list. Plant: the rich-text caret not put
    back (the focus lands at the field's start)."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    add_after(page, "link", "Teksti")
    editor = block_row(page, "text").locator(".rich-editor")
    editor.click()
    page.keyboard.type("Hello world")
    autosave_now(page)
    held = hold_move(page)
    editor.click()
    page.keyboard.press("End")
    page.keyboard.type("X")
    with page.expect_response("**/api/sections/drafts"):
        held[0].continue_()
    expect(block_row(page, "link")).to_have_count(0)
    page.keyboard.type("YZ")
    assert block_row(page, "text").locator(".rich-editor").inner_text().strip() == "Hello worldXYZ"


def rich_text_row(page, expect, live_app, keys):
    """A Teksti block under an added Linkki, its field typed by `keys` and
    saved; answers the field."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    added_link(page, expect, "Ajanvaraus")
    add_after(page, "link", "Teksti")
    editor = block_row(page, "text").locator(".rich-editor")
    editor.click()
    keys()
    autosave_now(page)
    return editor


def test_move_keeps_a_rich_text_caret_at_the_start_of_a_line(page, expect, live_app):
    """LLM-COP-120 review 5 (r5_d): a caret at the start of the second line
    of a rich-text field stays there across the move's redraw. Plant: a
    line break counted as no character (the caret lands at the end of the
    line above)."""
    def keys():
        page.keyboard.type("ab")
        page.keyboard.press("Enter")
        page.keyboard.type("cd")

    editor = rich_text_row(page, expect, live_app, keys)
    held = hold_move(page)
    editor.click()
    page.keyboard.press("Control+End")
    page.keyboard.press("Home")
    with page.expect_response("**/api/sections/drafts"):
        held[0].continue_()
    expect(block_row(page, "link")).to_have_count(0)
    page.keyboard.type("X")
    assert block_row(page, "text").locator(".rich-editor").inner_text().split() == ["ab", "Xcd"]


def test_move_keeps_a_rich_text_caret_on_an_empty_new_line(page, expect, live_app):
    """LLM-COP-120 review 5 (r5_e): a caret on the empty line Enter just
    opened stays there across the move's redraw. Plant: a line break
    counted as no character."""
    def keys():
        page.keyboard.type("ab")

    editor = rich_text_row(page, expect, live_app, keys)
    held = hold_move(page)
    editor.click()
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    with page.expect_response("**/api/sections/drafts"):
        held[0].continue_()
    expect(block_row(page, "link")).to_have_count(0)
    page.keyboard.type("X")
    assert block_row(page, "text").locator(".rich-editor").inner_text().split() == ["ab", "X"]


def text_block(blocks):
    return next(block for block in blocks if block["type"] == "text")


def test_an_empty_line_is_stored_as_one_break(page, expect, live_app):
    """LLM-COP-135: "ab", Enter, Enter, "X" in a Teksti block is stored as
    ab<br><br>X, and the field drawn again from it after a reload shows X
    on line 3, not 4. This is the test that reads the shape Chrome really
    hands serialize (an empty line is <div><br></div>). Plant: the old
    serialize, which kept the empty line's placeholder br as well as the
    break between lines (ab<br><br><br>X)."""
    def keys():
        page.keyboard.type("ab")
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        page.keyboard.type("X")

    rich_text_row(page, expect, live_app, keys)
    assert text_block(hero_draft(live_app)["blocks"])["text"] == "ab<br><br>X"
    page.reload()
    editor = block_row(page, "text").locator(".rich-editor")
    expect(editor).to_have_count(1)
    assert editor.inner_text().split("\n") == ["ab", "", "X"]


def test_move_keeps_a_rich_text_caret_after_an_empty_line(page, expect, live_app):
    """LLM-COP-135: a caret at the start of the line under an empty line
    stays there across the move's redraw. Plant: the caret count still
    counting the empty line's placeholder br (the caret lands one unit
    late, after the c)."""
    def keys():
        page.keyboard.type("ab")
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        page.keyboard.type("cd")

    editor = rich_text_row(page, expect, live_app, keys)
    held = hold_move(page)
    editor.click()
    page.keyboard.press("Control+End")
    page.keyboard.press("Home")
    with page.expect_response("**/api/sections/drafts"):
        held[0].continue_()
    expect(block_row(page, "link")).to_have_count(0)
    page.keyboard.type("X")
    lines = block_row(page, "text").locator(".rich-editor").inner_text().split("\n")
    assert lines == ["ab", "", "Xcd"]


def test_an_empty_line_typed_in_bold_is_stored_as_one_break(page, expect, live_app):
    """LLM-COP-135 review 1: with bold on, Chrome holds an empty line open
    with <div><b><br></b></div>, the placeholder inside the bold. "ab",
    Enter, Enter, "X" in bold still stores two breaks before the X, and the
    field drawn again after a reload shows X on line 3. Plant: the line's
    end not passed into the bold (the placeholder kept, X on line 4)."""
    def keys():
        page.keyboard.press("Control+b")
        page.keyboard.type("ab")
        page.keyboard.press("Enter")
        page.keyboard.press("Enter")
        page.keyboard.type("X")

    rich_text_row(page, expect, live_app, keys)
    stored = text_block(hero_draft(live_app)["blocks"])["text"]
    assert stored.count("<br>") == 2, stored
    assert "<strong>" in stored, stored
    page.reload()
    editor = block_row(page, "text").locator(".rich-editor")
    expect(editor).to_have_count(1)
    assert editor.inner_text().split("\n") == ["ab", "", "X"]


def test_picture_block_upload_stores_its_reference(page, expect, live_app):
    """LLM-COP-116 (covers LLM-COP-107): a picture block's upload writes the
    stored reference onto that block — `block.image = result.ref;` then
    `edited();` (blocks-panel.js), through edit.js uploadImage answering
    {ref}. The row names the picked file and the preview draws the picture.
    A refused upload shows the server's message in the row and writes
    nothing: the block keeps the image it had, "" on a fresh row and the
    digest after a good upload. The save right after the upload is the
    upload's own, with no other edit, so a dropped edited() has nothing to
    ride on. Plants: the image assignment dropped; edited() dropped;
    uploadImage answering {ref: data.digest}. The hero's portrait is first
    since LLM-COP-154, so the block is at index 3."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    add_after(page, "title", "Kuva")
    row = block_row(page, "picture")
    expect(row).to_have_attribute("data-index", "3")
    autosave_now(page)
    assert hero_draft(live_app)["blocks"][3]["type"] == "picture"
    assert hero_draft(live_app)["blocks"][3]["image"] == ""

    picker = row.locator(".block-picture-input")
    not_an_image = {
        "name": "muistio.txt", "mimeType": "text/plain", "buffer": b"ei kuva\n",
    }
    with page.expect_response("**/api/kuvat") as refused:
        picker.set_input_files(not_an_image)
    assert refused.value.status == 415
    expect(row.locator(".block-picture-error")).to_have_text(MESSAGES["format"])
    expect(row.locator(".block-picture-name")).to_have_text("Ei kuvaa")

    with page.expect_response("**/api/kuvat") as uploaded:
        picker.set_input_files(
            {"name": "vastaanotto.png", "mimeType": "image/png", "buffer": png_bytes()}
        )
    assert uploaded.value.status == 200
    digest = uploaded.value.json()["ref"]
    assert re.fullmatch(r"[0-9a-f]{64}", digest), digest
    expect(row.locator(".block-picture-name")).to_have_text("vastaanotto.png")
    expect(row.locator(".block-picture-error")).to_have_text("")
    autosave_now(page)
    assert hero_draft(live_app)["blocks"][3]["image"] == digest
    expect(
        page.frame_locator(".preview").locator("img.block-picture")
    ).to_have_attribute("src", re.compile(digest))

    # A second refusal leaves the stored picture alone; the alt text's
    # save carries the block as the panel holds it.
    with page.expect_response("**/api/kuvat") as refused:
        picker.set_input_files(not_an_image)
    expect(row.locator(".block-picture-error")).to_have_text(MESSAGES["format"])
    expect(row.locator(".block-picture-name")).to_have_text("vastaanotto.png")
    row.locator("input[type=text]").fill("Vastaanottohuone")
    autosave_now(page)
    block = hero_draft(live_app)["blocks"][3]
    assert block["image"] == digest
    assert block["alt"] == "Vastaanottohuone"


# The input types whose presence decides implicit submission: a form with
# exactly one of them, and no submit button, submits on Enter in it.
IMPLICIT_SUBMIT_COUNT = """() => [...document.querySelectorAll('.section-form input')]
    .filter(i => ['text', 'search', 'url', 'tel', 'email', 'password', 'date',
                  'month', 'week', 'time', 'datetime-local', 'number'].includes(i.type))
    .length"""


def test_enter_in_the_only_text_box_keeps_the_edit(page, expect, live_app):
    """LLM-COP-116 (covers LLM-COP-107): the section form's submit listener
    (edit.js, `event.preventDefault();`) is what keeps Enter from reloading
    /muokkaa once a section is emptied down to one text box — the case the
    comment above it names. Sijainti with its two rows deleted leaves only
    Muut asetukset's Kuvan tekstivastine; the count is asserted so a later
    field cannot quietly turn this into a two-box form that never submits.
    A window marker set before the key press must survive it, and the
    pending autosave must still land. Plant: the submit listener removed."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    open_named_section(page, expect, "Sijainti")
    block_row(page, "section_label").locator(".block-delete").click()
    block_row(page, "address").locator(".block-delete").click()
    # The picture's row too (LLM-COP-154); its alt text stays a Muut
    # asetukset field.
    block_row(page, "image").locator(".block-delete").click()
    expect(page.locator(".block-list .block-row")).to_have_count(0)
    assert page.evaluate(IMPLICIT_SUBMIT_COUNT) == 1
    expect(page.locator(".section-form button[type=submit]")).to_have_count(0)

    navigations = []
    page.on(
        "framenavigated",
        lambda frame: navigations.append(frame.url) if frame == page.main_frame else None,
    )
    page.evaluate("() => { window.__enterMarker = 'sama sivu'; }")
    box = panel_input(page, "Kuvan tekstivastine")
    box.fill("Vastaanoton ovi")
    box.press("Enter")
    assert navigations == []
    assert page.evaluate("() => window.__enterMarker") == "sama sivu"

    autosave_now(page)
    assert navigations == []
    draft = section_draft(live_app, "sijainti")
    assert draft["image_alt"] == "Vastaanoton ovi"
    assert stored_names(draft["blocks"]) == []


# --- LLM-COP-129: the section's text alignment -------------------------------


ALIGN_LABELS = ["Oletus", "Vasen", "Keskitetty", "Oikea", "Tasattu"]


def align_option(page, value):
    return page.locator(f'.tasaus-row .tasaus-option[data-align="{value}"]')


def test_alignment_row_marks_and_saves(page, expect, live_app):
    """The Tekstin tasaus row, on Perus (the seed's style): shown for every
    kind with its five choices in order and Oletus marked, ENABLED while
    both layout rows are disabled; a press on Tasattu marks it alone, writes
    `text_align: "justify"` into the OPEN section's draft at once, and the
    preview reloads with that section justified.

    Planted defect this catches: the row disabled on Perus, by copying
    refreshLayoutRows' `option.disabled = perus`."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    row = page.locator(".tasaus-row")
    options = row.locator(".tasaus-option")
    names = [page.locator(".section-name").inner_text()] + [
        name.strip() for name in page.locator(".muut-osiot-name").all_inner_texts()
    ]
    assert len(names) == 6, names
    for name in names:
        if page.locator(".section-name").inner_text() != name:
            open_named_section(page, expect, name)
        expect(row).to_be_visible()
        assert computed(row, "display") == "flex"
        expect(row.locator(".tasaus-text")).to_have_text("Tekstin tasaus")
        expect(options).to_have_text(ALIGN_LABELS)
        expect(align_option(page, "")).to_have_class(re.compile(r"\bactive\b"))
        for index in range(5):
            expect(options.nth(index)).to_be_enabled()
    # The five share one line, as the accepted pictures draw them, and the
    # row's [hidden] companion really hides it (an author `display: flex`
    # beats the UA sheet's [hidden] otherwise).
    tops = options.evaluate_all(
        "els => els.map(e => Math.round(e.getBoundingClientRect().top))"
    )
    assert len(set(tops)) == 1, tops
    row.evaluate("r => { r.hidden = true; }")
    assert computed(row, "display") == "none"
    row.evaluate("r => { r.hidden = false; }")

    open_named_section(page, expect, "Tietoa minusta")
    expect(page.locator(".asettelu-option").first).to_be_disabled()
    with page.expect_response("**/api/sections/*/draft") as written:
        align_option(page, "justify").click()
    tietoa_id = next(r["id"] for r in section_rows(live_app) if r["kind"] == "tietoa")
    assert written.value.url.endswith(f"/api/sections/{tietoa_id}/draft")
    assert section_draft(live_app, "tietoa")["text_align"] == "justify"
    assert hero_draft(live_app)["text_align"] == ""
    expect(row.locator(".tasaus-option.active")).to_have_count(1)
    expect(align_option(page, "justify")).to_have_class(re.compile(r"\bactive\b"))
    # The filled mark is the accepted design's, and its ground is new.
    assert computed(align_option(page, "justify"), "background-color") == "rgb(34, 51, 59)"
    assert computed(align_option(page, "justify"), "color") == "rgb(255, 255, 255)"

    band = page.frame_locator(".preview").locator("#tietoa")
    expect(band).to_have_class(re.compile(r"\balign-justify\b"))
    assert computed(band.locator(".about-body"), "text-align") == "justify"


def aligned_page(browser, live_app, width, height=900):
    context = browser.new_context(viewport={"width": width, "height": height})
    view = context.new_page()
    view.goto(f"{live_app.base_url}/")
    return context, view


BUTTON_BLOCKS = [
    {"type": "button", "text": "Varaa aika", "target": "contact", "href": ""},
    {"type": "button", "text": "Lue lisää", "target": "url", "href": "https://example.fi/"},
]
# Per look: the hero's ingress (PC, phone), its card or section, its
# built-in button row, a blocks hero's button row, a fact card.
LOOKS = {
    "v1": (".hero .intro.desktop-only", ".hero .intro.phone-only", ".hero",
           ".hero > .cta-row", ".hero .blocks .cta-row", ".hero .fact-card"),
    "v2": (".v2-hero-intro.desktop-only", ".v2-hero-intro.phone-only",
           ".v2-hero-card", ".v2-hero-card > .v2-cta-row",
           ".v2-hero-card .v2-block-cta-row", ".v2-hero-card .fact-card"),
}


@pytest.mark.parametrize("look", ["v1", "v2"])
def test_alignment_drawn_per_device(browser, live_app, look):
    """The hero's choice as the browser draws it, at 1440 and at 390.
    Tasattu: the ingress justified on a PC and set left on a phone.
    Keskitetty: the text centred on a phone too (Kuvallinen's phone card is
    left under Oletus). Oikea: the built-in button row and a blocks hero's
    row both at the right edge, and a fact card's text still left.
    Vasen and Oletus: a blocks hero's row at the left edge and centred.

    Planted defects this catches: the Oikea button-row rule missing the
    added row — its `.blocks .cta-row` / `.v2-block-cta-row` argument
    dropped, so on Perus it also loses to `.hero .blocks .cta-row` (that
    argument, not the `section` prefix, is what lifts the rule to 0,3,1;
    the rule written without the prefix alone still wins, in both looks);
    a fact card inheriting
    the choice (its own `text-align: left` removed); the hero list's own
    `text-align: center` dropped (it inherits the choice); the Vasen margins rule
    dropped (a blocks hero's rule line stays centred); the Vasen row rule's
    `.blocks .cta-row` / `.v2-block-cta-row` argument dropped (a blocks
    hero's row stays centred)."""
    ingress_pc, ingress_phone, text_box, row, blocks_row, fact = LOOKS[look]
    edit_published_payload(live_app, "hero", lambda p: p.update(style=look))

    def ask(value, width, selector, prop):
        edit_published_payload(live_app, "hero", lambda p: p.update(text_align=value))
        context, view = aligned_page(browser, live_app, width)
        try:
            return computed(view.locator(selector).first, prop)
        finally:
            context.close()

    def row_at(value, selector, edge):
        edit_published_payload(live_app, "hero", lambda p: p.update(text_align=value))
        context, view = aligned_page(browser, live_app, 1440)
        try:
            assert_row_at_edge(view, selector, edge, (value, selector))
        finally:
            context.close()

    assert ask("", 390, text_box, "text-align") == ("center" if look == "v1" else "left")
    assert ask("justify", 1440, ingress_pc, "text-align") == "justify"
    assert ask("justify", 390, ingress_phone, "text-align") == "left"
    assert ask("center", 390, text_box, "text-align") == "center"
    row_at("right", row, "right")
    assert ask("right", 1440, fact, "text-align") == "left"

    edit_published_payload(
        live_app, "hero",
        lambda p: p.update(blocks=[{"type": "field", "name": "title"}] + BUTTON_BLOCKS
                           + [{"type": "list", "items": ["Lapset", "Aikuiset"]}]),
    )
    if look == "v1":
        # The hero's list keeps its own centring under every choice: its
        # text-align is its own, never the hero's inherited one.
        assert ask("right", 1440, ".hero .block-list", "text-align") == "center"
        assert ask("left", 1440, ".hero .block-list", "text-align") == "center"
    row_at("", blocks_row, "center")
    row_at("right", blocks_row, "right")
    row_at("left", blocks_row, "left")
    if look == "v2":
        # A blocks hero's rule line is centred by its own margins; Vasen
        # takes it to the column's left edge.
        edit_published_payload(live_app, "hero", lambda p: p.update(text_align="left"))
        context, view = aligned_page(browser, live_app, 1440)
        try:
            assert_at_edge(box(view, ".v2-blocks .v2-hero-rule"),
                           box(view, ".v2-hero-card .v2-blocks"), "left", "rule")
        finally:
            context.close()


EDGES = {"left": "left", "center": "center", "right": "right", "justify": "left"}
PALVELUT_BLOCKS = [
    {"type": "field", "name": "section_label"},
    {"type": "heading", "text": "Mitä teen"},
    {"type": "text", "text": "<p>Puheen ja kielen arviointi.</p>"},
    {"type": "link", "text": "Hinnasto", "href": "https://example.fi/"},
] + BUTTON_BLOCKS + [
    {"type": "picture", "image": "d" * 64, "alt": "Kuva"},
    {"type": "field", "name": "services"},
    {"type": "list", "items": ["Lapset", "Aikuiset"]},
]
CONTACT_BLOCKS = [{"type": "field", "name": n} for n in ("section_label", "body", "caveat")]
HOURS_BLOCKS = [{"type": "field", "name": n} for n in ("section_label", "days", "booking_note")]
# Per look: (the hero's heading, the hero box that follows the edge, the box
# it sits in; the added heading, link, button row and the link's column).
MOVES = {
    "v1": (".hero .main-heading", ".hero .portrait", ".hero",
           "#palvelut .block-heading", "#palvelut .block-link",
           "#palvelut .cta-row", "#palvelut .blocks"),
    "v2": (".v2-hero-title", ".v2-hero-rule", ".v2-hero-card",
           "#palvelut .v2-block-heading", "#palvelut .v2-block-link",
           "#palvelut .v2-block-cta-row", "#palvelut .v2-blocks"),
}


def box(view, selector, pseudo=None):
    """The border box of SELECTOR's first match and its content box, in px."""
    return view.locator(selector).first.evaluate(
        """(el) => {
          const r = el.getBoundingClientRect(), s = getComputedStyle(el);
          const n = (v) => parseFloat(s[v]) || 0;
          return {left: r.left, right: r.right,
                  innerLeft: r.left + n('borderLeftWidth') + n('paddingLeft'),
                  innerRight: r.right - n('borderRightWidth') - n('paddingRight')};
        }"""
    )


def items_box(view, selector):
    """The span of SELECTOR's drawn children: the leftmost left and the
    rightmost right of their border boxes, in px."""
    return view.locator(selector).first.evaluate(
        """(el) => {
          const rs = [...el.children].map((c) => c.getBoundingClientRect())
            .filter((r) => r.width > 0);
          return {left: Math.min(...rs.map((r) => r.left)),
                  right: Math.max(...rs.map((r) => r.right))};
        }"""
    )


def parent_box(view, selector):
    """box() of the element SELECTOR's first match sits in."""
    return view.locator(selector).first.evaluate(
        """(el) => {
          const p = el.parentElement;
          const r = p.getBoundingClientRect(), s = getComputedStyle(p);
          const n = (v) => parseFloat(s[v]) || 0;
          return {left: r.left, right: r.right,
                  innerLeft: r.left + n('borderLeftWidth') + n('paddingLeft'),
                  innerRight: r.right - n('borderRightWidth') - n('paddingRight')};
        }"""
    )


def assert_row_at_edge(view, selector, edge, what):
    """A row's items sit at EDGE of the box the row sits in. Measured, not
    read off `justify-content`: Chrome 158 serialises the computed
    flex-start / flex-end as flow-start / flow-end where Chrome 142 keeps
    the keyword, so only the drawn place is the same question in both."""
    assert_at_edge(items_box(view, selector), parent_box(view, selector), edge, what)


def assert_at_edge(inner, outer, edge, what):
    if edge == "left":
        assert abs(inner["left"] - outer["innerLeft"]) < 2, (what, inner, outer)
    elif edge == "right":
        assert abs(inner["right"] - outer["innerRight"]) < 2, (what, inner, outer)
    else:
        middle = (outer["innerLeft"] + outer["innerRight"]) / 2
        assert abs((inner["left"] + inner["right"]) / 2 - middle) < 2, (what, inner, outer)


@pytest.mark.parametrize("look", ["v1", "v2"])
def test_alignment_moves_text_and_boxes(browser, live_app, look):
    """Each of the four choices at 1440, on the hero and on an edited
    Palvelut: the headings take the edge (Tasattu's as Vasen), the hero's
    box that follows the text — the portrait on Perus, the rule line on
    Kuvallinen — and an added link go to the same edge, and the hero's
    button row and an added one are justified to it. On Kuvallinen the Tietoa label's rule follows
    the label, and a prose band centred or set right spans both columns.

    Planted defects this catches, one per rule family: the section's
    text-align rule for Keskitetty dropped; the hero's box margins for Oikea
    dropped (the V2 card's align-items for Oikea); the Keskitetty button-row
    rule dropped; the label rule's Oikea margin dropped; the prose band's
    span dropped; on Perus the blocks column's text left out of the Oikea
    rule, or .contact-copy left out of the margins rule, or the hours and
    pictures moved with the text (the column moved as one box); the lists
    moved with the text (`ul` dropped from the kept children); the edited
    contact card left out of the margins rules; on Kuvallinen the fact row left
    out of the Keskitetty row rule."""
    heading, hero_box, hero, added_heading, link, row, column = MOVES[look]
    edit_published_payload(live_app, "hero", lambda p: p.update(style=look))
    edit_published_payload(live_app, "palvelut", lambda p: p.update(blocks=PALVELUT_BLOCKS))
    edit_published_payload(live_app, "vastaanottoajat", lambda p: p.update(blocks=HOURS_BLOCKS))
    for value, edge in EDGES.items():
        for kind in ("hero", "tietoa", "palvelut", "vastaanottoajat", "yhteydenotto"):
            edit_published_payload(live_app, kind, lambda p, v=value: p.update(text_align=v))
        context, view = aligned_page(browser, live_app, 1440)
        try:
            for selector in (heading, added_heading):
                assert computed(view.locator(selector).first, "text-align") == edge, (value, selector)
            assert_at_edge(box(view, hero_box), box(view, hero), edge, (value, hero_box))
            assert_at_edge(box(view, link), box(view, column), edge, (value, link))
            for selector in (row, LOOKS[look][3]):
                assert_row_at_edge(view, selector, edge, (value, selector))
            if look == "v1":
                # Below the hero the boxes the texts sit in go with them:
                # the blocks column and the contact copy, each to its
                # section's edge.
                for inner, outer in (("#palvelut .blocks", "#palvelut"),
                                     ("#palvelut .block-heading", "#palvelut"),
                                     ("[data-kind=vastaanottoajat] .booking-note",
                                      "[data-kind=vastaanottoajat]"),
                                     ("#yhteydenotto .contact-copy", "#yhteydenotto")):
                    assert_at_edge(box(view, inner), box(view, outer), edge, (value, inner))
                # ... while the opening hours and a picture in a blocks
                # column keep the place and width Oletus gives them: at the
                # column's left, 30rem and 44rem wide (Q3).
                for kept, outer, width in (
                    ("[data-kind=vastaanottoajat] .hours", "[data-kind=vastaanottoajat]", 480),
                    ("#palvelut .block-picture", "#palvelut", 704),
                    ("#palvelut .service-cards", "#palvelut", 704),
                    ("#palvelut .block-list", "#palvelut", 704),
                ):
                    held, around = box(view, kept), box(view, outer)
                    assert abs(held["left"] - around["innerLeft"]) < 2, (value, kept, held)
                    assert abs(held["right"] - held["left"] - width) < 2, (value, kept, held)
            if look == "v2":
                assert_row_at_edge(view, "#tietoa .v2-fact-row", edge, (value, "fact row"))
                label = view.locator("#tietoa .v2-section-label")
                after_left = float(computed(label, "margin-left", "::after")[:-2])
                after_right = float(computed(label, "margin-right", "::after")[:-2])
                if edge == "left":
                    assert after_left == 0, value
                elif edge == "right":
                    assert after_left > 0 and after_right == 0, value
                else:
                    assert after_left > 0 and abs(after_left - after_right) < 2, value
                spans = abs(box(view, "#palvelut .v2-section-label")["right"]
                            - box(view, "#palvelut")["innerRight"]) < 2
                assert spans == (value in ("center", "right")), value
        finally:
            context.close()
    if look == "v1":
        # An edited contact section's dark card is a box the texts sit in,
        # and it goes to the edge as one box.
        edit_published_payload(live_app, "yhteydenotto", lambda p: p.update(blocks=CONTACT_BLOCKS))
        for value, edge in EDGES.items():
            edit_published_payload(live_app, "yhteydenotto", lambda p, v=value: p.update(text_align=v))
            context, view = aligned_page(browser, live_app, 1440)
            try:
                assert_at_edge(box(view, "#yhteydenotto .block-card"), box(view, "#yhteydenotto"),
                               edge, (value, "block-card"))
            finally:
                context.close()


def test_alignment_keeps_the_phone_card_stretched(browser, live_app):
    """Kuvallinen on a phone, Keskitetty and Oikea: the hero card's text
    takes the edge but its content stays stretched, so the stacked buttons
    keep the card's width. Planted defect this catches: the 720px block's
    stretch rule dropped (the buttons shrink to their labels)."""
    edit_published_payload(live_app, "hero", lambda p: p.update(style="v2"))
    for value in ("center", "right"):
        edit_published_payload(live_app, "hero", lambda p, v=value: p.update(text_align=v))
        context, view = aligned_page(browser, live_app, 390, 844)
        try:
            card = view.locator(".v2-hero-card")
            assert computed(card, "align-items") == "stretch", value
            assert computed(card, "text-align") == value
            button = box(view, ".v2-cta-row .button")
            inner = box(view, ".v2-hero-card")
            assert abs(button["left"] - inner["innerLeft"]) < 2, value
            assert abs(button["right"] - inner["innerRight"]) < 2, value
        finally:
            context.close()


def test_peruuta_puts_the_alignment_mark_back(page, expect, live_app):
    """setAlign marks optimistically, so Peruuta owes the row the refresh
    it pays the layout rows: a press whose write never lands, then Peruuta,
    and the mark is back on Oletus, what the store holds. The abort is the
    notice test's, for its reason. Planted defect this catches: no
    refreshAlignRow() in the Peruuta handler."""
    page.goto(f"{live_app.base_url}/muokkaa")
    freeze_clock(page)
    page.route("**/api/sections/*/draft", lambda route: route.abort())
    with page.expect_event("requestfailed"):
        align_option(page, "right").click()
    expect(align_option(page, "right")).to_have_class(re.compile(r"\bactive\b"))
    assert hero_draft(live_app)["text_align"] == ""
    page.unroute("**/api/sections/*/draft")
    page.click(".peruuta-button")
    expect(page.locator(".peruuta-note")).to_be_visible()
    expect(align_option(page, "")).to_have_class(re.compile(r"\bactive\b"))
    expect(page.locator(".tasaus-row .tasaus-option.active")).to_have_count(1)


@pytest.mark.parametrize("width", [1440, 390])
def test_alignment_keeps_lists_in_a_prose_band(browser, live_app, width):
    """Kuvallinen, picture-less prose bands centred and set right: the
    label and the text span both columns, but the service list and the
    opening hours keep the box Oletus gives them (LLM-COP-121, Q3).
    Planted defect this catches: the kept-width rule dropped (the list
    widens to the whole band); the cap left outside a PC-only media
    query (at 390 the band is one column and the cap shrinks the list);
    the opening hours' row given the fact row's justify-content (the
    `:not(.v2-hours-row)` dropped)."""
    edit_published_payload(live_app, "hero", lambda p: p.update(style="v2"))
    kept = ("#palvelut .v2-service-list", "[data-kind=vastaanottoajat] .v2-hours-row")
    boxes = {}
    for value in ("", "center", "right"):
        for kind in ("palvelut", "vastaanottoajat"):
            edit_published_payload(live_app, kind, lambda p, v=value: p.update(text_align=v))
        context, view = aligned_page(browser, live_app, width, 900 if width > 720 else 844)
        try:
            boxes[value] = {s: box(view, s) for s in kept}
            boxes[value]["label"] = box(view, "#palvelut .v2-section-label")
            boxes[value]["hours lines"] = items_box(
                view, "[data-kind=vastaanottoajat] .v2-hours-row")
        finally:
            context.close()
    for value in ("center", "right"):
        for selector in kept:
            for side in ("left", "right"):
                assert abs(boxes[value][selector][side] - boxes[""][selector][side]) < 2, (value, selector, side)
        for side in ("left", "right"):
            assert abs(boxes[value]["hours lines"][side] - boxes[""]["hours lines"][side]) < 2, (value, side)
        if width > 720:
            assert boxes[value]["label"]["right"] > boxes[""]["label"]["right"] + 100, value
