"""Fixtures for the browser layer (LLM-COP-15): a real Chrome, the real
Flask app on a real HTTP port, and a logged-in page at a fixed viewport.

NOTHING here imports playwright at module level, and neither does any
other file in this directory — test_browser_gate.py asserts that with an
ast scan. The reason is the gate's own shape: a checkout without the
package must still COLLECT, so that test_playwright_is_installed can run
and fail with the pip line. A module-level import turns that honest
failure into a collection error that names an import, not a remedy.

Every fixture is function-scoped except `browser`: one Chrome process for
the session, a fresh context, a fresh app and a fresh database file per
test. Sharing the process is the whole cost saving; sharing anything else
would let one test's state decide another's result.
"""

import json
import struct
import threading
import zlib
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from app import create_app, messages
from app import db as database
from tests.browser.chrome import NO_CHROME, chrome_path
from tests.conftest import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    create_admin,
    section_rows,
)

# Fixed, so a layout assertion means the same thing on every machine.
# Direct edit mode's two fixed bars and the sticky public header only
# overlap the way they overlap at a stated size.
VIEWPORT = {"width": 1280, "height": 900}

# The auto-retry budget for every expect() in this layer. Generous
# enough for a real page load, short enough that a hung assertion fails
# the gate rather than stalling it.
EXPECT_TIMEOUT_MS = 5000

# The link only page_v2.html emits. The selector, not the class, because a
# stylesheet link is what a browser would actually have to fetch.
V2_STYLESHEET = 'link[href*="style-v2.css"]'

# The directory the `browser` marker means. Compared against an item's
# parents rather than its immediate parent, so a suite filed in a
# subdirectory here is marked rather than sitting there looking covered —
# the same rule tests/test_js_suite.py:22-24 states for its own rglob.
BROWSER_DIR = Path(__file__).parent.resolve()


def pytest_collection_modifyitems(config, items):
    """Every test under this directory carries the `browser` marker.

    By path, not by a pytestmark line per module: a marker that must be
    remembered is a marker that will be forgotten, and the 32 tests in
    test_browser_colors.py arrived in the base commit itself. Registered in
    pytest.ini; tests/test_browser_marker.py fails if the two sets drift.
    """
    for item in items:
        if BROWSER_DIR in Path(item.path).resolve().parents:
            item.add_marker(pytest.mark.browser)


@pytest.fixture(autouse=True)
def _rate_limiter_isolation():
    """No POST /api/messages window state leaks between browser tests.

    app.messages._rate_windows is a module-level dict keyed on
    request.remote_addr, and `live_app` serves IN-PROCESS on loopback — so
    every test in this directory is the same client, 127.0.0.1, sharing one
    budget of RATE_LIMIT arrivals per RATE_WINDOW. Without this the sixth
    real submission anywhere in the layer is answered 429, and WHICH test
    that lands on depends on collection order. The same seam
    tests/test_messages.py:52-65 uses, for the same reason.
    """
    messages.reset_rate_limiter()
    yield
    messages.reset_rate_limiter()


# --- the hero row, shared by every module that asks about the style --------
#
# The style is a value on the HERO payload (LLM-COP-22), so more than one
# module in this directory has to read and plant it. These live here rather
# than in one of them because LLM-COP-24 gave the second module a real need
# for them: it stopped rendering page_v2.html through a route of its own and
# now reaches the product's URL by drafting the style, the same way
# test_browser_panel.py already did.


def hero_row(app):
    return next(row for row in section_rows(app) if row["kind"] == "hero")


def hero_draft(app):
    return json.loads(hero_row(app)["draft"])


def set_hero_draft_style(app, style):
    """Plant a style in the hero's DRAFT column of the live app's own store.

    A direct UPDATE of one column, deliberately: tests/conftest.py's
    edit_published_payload writes draft AND published, which cannot express
    "drafted but not published" — the state the preview-versus-public test is
    entirely about, and the state /muokkaa/sivu reads.
    """
    conn = database.connect(app.config["DATABASE"])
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


# --- a real picture, for the tests that upload one (LLM-COP-25) ------------
#
# A genuine PNG built byte by byte, not a fixture arranged to pass and not a
# file checked into the tree: /api/kuvat reads the BYTES and refuses anything
# whose header does not say PNG or JPEG, and a browser will only report
# naturalWidth > 0 for something it can actually decode. Both of those are
# claims this builder has to satisfy honestly.
#
# Duplicated from tests/test_images.py's builder rather than shared, which is
# that file's own stated convention for exactly this — it says the duplication
# with tests/test_imagecheck.py is deliberate, so that each module stands
# alone. This directory imports nothing from the Python suite's test modules.


def _png_chunk(kind, payload):
    crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)


def png_bytes(width=48, height=48, colour=(0x2E, 0x6F, 0x9E)):
    """A real, decodable PNG of the given size."""
    raw = b"".join(b"\x00" + bytes(colour) * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(
            b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
        )
        + _png_chunk(b"IDAT", zlib.compress(raw))
        + _png_chunk(b"IEND", b"")
    )


@pytest.fixture(scope="session")
def browser():
    """One real Google Chrome for the session, launched by absolute path.

    executable_path, never channel=: channel hands resolution back to
    Playwright, and then tests/browser/chrome.py is no longer the only
    thing that decides which browser runs — which is what the
    missing-browser demo depends on. The bundled Chromium is not used at
    all (it is not even downloaded here), so `playwright install` is not
    part of this project's setup.
    """
    from playwright.sync_api import sync_playwright

    path = chrome_path()
    if path is None:
        # fail, never skip: a skip here is the false assurance this whole
        # layer exists to remove, the same rule test_node_is_installed
        # holds to for Node.
        pytest.fail(NO_CHROME)
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(executable_path=path)
        yield instance
        instance.close()


@pytest.fixture
def live_app(tmp_path):
    """The real app, seeded and migrated into its own temp instance
    directory, served on a real loopback port by a real HTTP server.

    Port 0, so parallel worktrees and repeat runs never collide. The
    bound port is read back off the server and hung on the app as
    `base_url`, which is what the tests navigate to.
    """
    app = create_app(instance_path=str(tmp_path / "instance"))
    create_admin(app)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    app.base_url = f"http://127.0.0.1:{server.server_port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield app
    # shutdown() stops serve_forever's loop; werkzeug's own
    # BaseWSGIServer.serve_forever then closes the listening socket in a
    # finally (werkzeug/serving.py:818-824), so the socket is released
    # even without the next line. That finally runs on the SERVING
    # thread, though, and shutdown() returns as soon as the loop stops —
    # so the explicit close is what releases the port on this thread
    # rather than whenever that one is next scheduled. server_close is
    # idempotent, so the two never fight.
    #
    # Measured either way: two full in-process runs of this directory
    # leak zero sockets and zero threads, with and without the explicit
    # call. The claim that dropping it leaks one bound socket per test
    # does not reproduce against werkzeug, and is not why it is here.
    server.shutdown()
    server.server_close()
    thread.join(timeout=10)


@pytest.fixture
def page(browser, live_app):
    """A page in a fresh context, signed in through the real login form.

    The login is the app's own POST /yllapito/kirjaudu, not a planted
    cookie: a fixture that mints its own session would stop being a test
    of the product the moment auth changed. On a first-run database the
    app redirects a successful login to the wizard (app/wizard.py), so
    this lands on /yllapito/alustus and tests wanting another screen
    navigate there themselves.
    """
    context = browser.new_context(viewport=VIEWPORT)
    open_page = context.new_page()
    open_page.goto(f"{live_app.base_url}/yllapito")
    open_page.fill("input[name=kayttajatunnus]", ADMIN_USERNAME)
    open_page.fill("input[name=salasana]", ADMIN_PASSWORD)
    open_page.click(".login-submit")
    # A state wait, not a time one: the redirect target IS the assertion
    # that the login landed.
    open_page.wait_for_url(f"{live_app.base_url}/yllapito/alustus")
    yield open_page
    context.close()


@pytest.fixture
def expect():
    """playwright's expect, with this layer's timeout already set.

    Handed back as the callable itself rather than wrapped: expect is a
    singleton function, so `expect(locator).to_be_visible()` in a test
    body keeps its auto-retrying semantics untouched. Nothing in
    tests/conftest.py is named expect, so this shadows nothing.
    """
    from playwright.sync_api import expect as playwright_expect

    playwright_expect.set_options(timeout=EXPECT_TIMEOUT_MS)
    return playwright_expect


# --- the drag on the page (LLM-COP-127), shared by both looks' modules ------
#
# test_browser_direct_edit.py drives it on V1 and test_browser_v2_direct_edit.py
# on V2, over the same seeded rows and the same pointer moves, so the two
# looks are asked the same questions.


def drafts_by_kind(app):
    """Every section's draft payload by kind, from the app's own DB file."""
    return {row["kind"]: json.loads(row["draft"]) for row in section_rows(app)}


def ids_by_kind(app):
    return {row["kind"]: row["id"] for row in section_rows(app)}


def write_draft(app, kind, change):
    """Change one section's DRAFT in the store, as set_hero_draft_style
    does: `change` mutates the parsed payload."""
    conn = database.connect(app.config["DATABASE"])
    try:
        row = conn.execute(
            "SELECT id, draft FROM sections WHERE kind = ?", (kind,)
        ).fetchone()
        payload = json.loads(row["draft"])
        change(payload)
        conn.execute(
            "UPDATE sections SET draft = ? WHERE id = ?",
            (json.dumps(payload, ensure_ascii=False), row["id"]),
        )
        conn.commit()
    finally:
        conn.close()


# Tietoa as a block list: its built-in elements and two blocks added with
# + Lisää, a phone and a link — the drawn order the tests move through.
TIETOA_BLOCKS = [
    {"type": "field", "name": "section_label"},
    {"type": "field", "name": "nostolause"},
    {"type": "field", "name": "leipäteksti"},
    {"type": "phone", "text": "040 123 4567"},
    {"type": "link", "text": "Ajanvaraus", "href": "https://example.fi/ajanvaraus"},
]


def seed_tietoa_blocks(app):
    def change(payload):
        payload["blocks"] = json.loads(json.dumps(TIETOA_BLOCKS))

    write_draft(app, "tietoa", change)


def stored_names(blocks):
    return [b["name"] if b["type"] == "field" else b["type"] for b in blocks]


def section_writes(page):
    """Every write the page sends under /api/sections, as (method, path,
    body) in the order sent — appended to as the page runs."""
    writes = []

    def record(request):
        if request.method in ("PUT", "POST") and "/api/sections" in request.url:
            body = request.post_data
            writes.append(
                (request.method, request.url.split("://", 1)[1].split("/", 1)[1],
                 json.loads(body) if body else None)
            )

    page.on("request", record)
    return writes


def band(page, kind):
    return page.locator(f'main section[data-kind="{kind}"]')


def grip_of(page, element):
    """Hover an element and hand back the grip that shows for it."""
    element.evaluate("node => node.scrollIntoView({block: 'center'})")
    element.hover()
    grip = page.locator(".direct-grip.direct-grip-shown")
    grip.wait_for(state="visible")
    return grip


def press_and_move(page, handle, x, y, steps=12):
    """Press on a grip or a handle and move the pointer to (x, y) — held,
    not released, so the caller can read the page mid-drag."""
    box = handle.bounding_box()
    start_x = box["x"] + box["width"] / 2
    start_y = box["y"] + box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 8, start_y + 8, steps=2)
    page.mouse.move(x, y, steps=steps)


def mark_document(page):
    """A flag on this document's window: gone after a reload."""
    page.evaluate("() => { window.__notReloaded = true; }")


def reloaded(page):
    return page.evaluate("() => window.__notReloaded !== true")
