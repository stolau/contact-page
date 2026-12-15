"""Direct edit mode (LLM-COP-6): /muokkaa/sivu — the real page, rendered
from the drafts, with editing chrome over it and every bound scalar field
carrying its section id and field name as data attributes.

There is no write route here on purpose. Direct mode saves through the
same PUT /api/sections/<id>/draft and POST /api/publish the side panel
uses (app/edit.py), so one route validates, one sanitizer runs, and the
two editors cannot drift apart. A drag on the page (LLM-COP-127) writes
through the panel's routes too: PUT /api/sections/drafts when two or more
sections change, and PUT /api/sections/order (app/sectionlist.py) for a
section moved by its handle.

The identity in the top bar is the *account* — admin_user.username, one
row (app/__init__.py refuses a second) — not page copy: hero.title is a
field this very mode edits, so deriving the label from it would rename
the owner as they type their own heading.
"""

from flask import Blueprint, current_app, render_template

from . import auth
from . import db as database
from .blocks import DEFAULT_ORDER, ELEMENTS
from .fields import ANCHORS, FIELD_LABELS, FIELDS, NAV_LABELS, SECTION_NAMES
from .sections import contact_dialog_copy, draft_sections, site_chrome
from .styles import template_for

bp = Blueprint("direct_edit", __name__)


def _connect():
    return database.connect(current_app.config["DATABASE"])


@bp.route("/muokkaa/sivu")
@auth.require_admin
def sivu():
    """Direct edit mode over the draft page."""
    conn = _connect()
    try:
        # Hidden sections excluded, the same call the draft preview makes:
        # direct mode edits what the page shows, nothing invisible.
        sections = draft_sections(conn)
        # Every section id in page order, hidden ones too: PUT
        # /api/sections/order takes the whole order or nothing, so a
        # section dragged by its handle (LLM-COP-127) is placed into this
        # list, never into the visible ones alone.
        order = [
            section["id"]
            for section in draft_sections(conn, include_hidden=True)
        ]
        owner = conn.execute("SELECT username FROM admin_user").fetchone()
        chrome = site_chrome(conn, "draft")
        dialog_copy = contact_dialog_copy(conn, "draft")
    finally:
        conn.close()
    bootstrap = {
        "sections": sections,
        "fields": FIELDS,
        "field_labels": FIELD_LABELS,
        "section_names": SECTION_NAMES,
        "anchors": ANCHORS,
        # For the drag on the page (LLM-COP-127): the whole order above,
        # and from app/blocks.py the element names a field block may name
        # and each kind's built-in order, which an untouched (null) section
        # becomes on its first move — the panel's own vocabulary.
        "order": order,
        "elements": ELEMENTS,
        "default_order": DEFAULT_ORDER,
    }
    return render_template(
        # The DRAFT style, the same column the content comes from: direct
        # mode edits the drafted page, skin included (LLM-COP-22).
        template_for(chrome["site_style"]),
        sections=sections,
        nav_labels=NAV_LABELS,
        anchors=ANCHORS,
        direct_edit=True,
        owner_name=owner["username"] if owner is not None else "",
        section_names=SECTION_NAMES,
        bootstrap=bootstrap,
        **chrome,
        **dialog_copy,
    )
