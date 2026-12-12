"""Section state: the badge mapping, the section loaders, and publish."""

import json

from .notice import contact_form_off, shown
from .palette import palette_css
from .styles import resolve_style


def badge(state, draft, published):
    """The admin-panel badge for a section row.

    Piilotettu wins over everything; a published section whose draft equals
    its published payload is Julkaistu; anything else (a dirty draft, or a
    published state with nothing published yet) is Luonnos.
    """
    if state == "hidden":
        return "Piilotettu"
    if state == "published" and published is not None and draft == published:
        return "Julkaistu"
    return "Luonnos"


def visible_sections(conn):
    """The published sections in page order, payload = parsed published JSON."""
    rows = conn.execute(
        "SELECT id, kind, position, published FROM sections"
        " WHERE state = 'published' ORDER BY position"
    ).fetchall()
    return [
        {
            "id": row["id"],
            "kind": row["kind"],
            "payload": json.loads(row["published"]) if row["published"] else {},
        }
        for row in rows
    ]


def draft_sections(conn, include_hidden=False):
    """The sections in page order, payload = parsed draft JSON.

    Hidden rows are excluded by default, mirroring visible_sections'
    visibility rule, so the draft preview hides what the public page
    hides; include_hidden=True keeps them for the edit panel, where a
    hidden section stays editable.
    """
    where = "" if include_hidden else " WHERE state != 'hidden'"
    rows = conn.execute(
        "SELECT id, kind, position, state, draft, published FROM sections"
        + where
        + " ORDER BY position"
    ).fetchall()
    return [
        {
            "id": row["id"],
            "kind": row["kind"],
            "state": row["state"],
            "badge": badge(row["state"], row["draft"], row["published"]),
            "payload": json.loads(row["draft"]) if row["draft"] else {},
        }
        for row in rows
    ]


def initials(brand):
    """The avatar's letters: the first letter of each of the first two words,
    upper-cased. An empty brand gives "" rather than an IndexError."""
    return "".join(word[0] for word in brand.split()[:2]).upper()


def site_chrome(conn, column="published"):
    """The page-wide chrome the templates render — brand, browser title and
    footer — plus the avatar initials derived from the brand (LLM-COP-10),
    and the site-wide style the caller picks a template with (LLM-COP-22),
    and the owner's colour override as ready-to-emit CSS (USR-COP-2), and
    whether the header's contact button is switched on (LLM-COP-83).

    Read from the hero row by kind and *ignoring state*, so hiding the
    Aloitusosio does not blank the header and the tab title. A missing row or
    missing keys give empty strings (header_contact_shown: True, the button
    shown): a pre-migration or blank row must not raise.

    Returned as flat scalars, never a dict. page.html is imported as a macro
    module by _section_row.html with a context that binds none of these, and
    there an undefined bare name renders empty while attribute access on one
    raises UndefinedError — which would 500 the section-list routes.
    """
    if column not in ("draft", "published"):
        # `column` is a public parameter interpolated into SQL. Every call site
        # passes a literal today, but a whitelist is what makes that safe by
        # construction rather than by convention.
        raise ValueError(f"unknown column {column!r}")
    row = conn.execute(
        f"SELECT {column} AS payload FROM sections WHERE kind = 'hero'"
    ).fetchone()
    payload = {}
    if row is not None and row["payload"]:
        payload = json.loads(row["payload"])
    brand = payload.get("brand", "")
    return {
        "site_brand": brand,
        "site_title": payload.get("page_title", ""),
        "site_footer": payload.get("footer", ""),
        "site_initials": initials(brand),
        # The RAW stored value, not app/styles.py's resolution of it: the
        # panel marks the active option from it and has to tell "" (nothing
        # chosen) apart from "v1" (chosen). Callers that render a page pass
        # it through template_for; a missing row or key gives "", which
        # resolves to the default rather than raising.
        "site_style": payload.get("style", ""),
        # The owner's colour override, already rendered (USR-COP-2). "" when
        # neither colour is set, which is what makes the <style> block absent
        # rather than empty on a site that has chosen nothing.
        #
        # A FLAT STRING, never a dict of colours, for the reason this
        # docstring gives above: page.html is imported as a macro module by
        # _section_row.html with a context that binds none of these, and
        # attribute access on an unbound name raises UndefinedError there —
        # a 500 on the section-list routes.
        #
        # And the key deliberately does NOT contain the substring
        # "site_style": tests/test_style_selection.py fences page.html's
        # SOURCE TEXT against that substring, so a new context key carrying
        # it would fail a guard that is about something else entirely.
        #
        # The style is resolve_style'd here and NOT above, because the two
        # readers want different things: the panel needs the raw value to
        # tell "" apart from "v1", and the palette needs to know which skin's
        # token vocabulary to write.
        "site_colors_css": palette_css(
            resolve_style(payload.get("style", "")),
            payload.get("color_main", ""),
            payload.get("color_accent", ""),
        ),
        # The header's contact button switch (LLM-COP-83): a bool from the
        # hero payload of THIS column, so the draft preview shows the
        # owner's unpublished choice and the public page the published one.
        # The button sits in the page chrome, not in the hero band, so the
        # templates read it here rather than off the hero section's payload.
        # A missing row or a payload without `hidden` gives True: shown().
        "header_contact_shown": shown(payload, "header_contact"),
    }


def contact_dialog_copy(conn, column="published"):
    """The contact dialog's four owner-set strings, and the contact-form
    switch, flat.

    Read from the yhteydenotto row by kind and *ignoring state*, for the same
    reason site_chrome ignores it: contact_dialog.html is included whatever
    the section's state (only the contact-form switch leaves it out,
    LLM-COP-50) and is opened from the header button, the hero CTA and
    the contact card's button, so hiding the Yhteydenotto section must not
    strip the dialog's labels. A missing row or missing keys give empty
    strings — a pre-migration or blank row must not raise.

    contact_form_off (LLM-COP-69) is a bool, True only when the column's
    form_off is exactly "off" (app/notice.py); a missing row or key is False,
    the form on. POST /api/messages reads it from the published column.

    Returned as flat scalars, never a dict, exactly as site_chrome is: page.html
    is imported as a macro module by _section_row.html with a context that binds
    none of these, and there an undefined bare name renders empty while
    attribute access on one raises UndefinedError — which would 500 the
    section-list routes.
    """
    if column not in ("draft", "published"):
        # `column` is a public parameter interpolated into SQL; the same
        # whitelist site_chrome carries, for the same reason.
        raise ValueError(f"unknown column {column!r}")
    row = conn.execute(
        f"SELECT {column} AS payload FROM sections WHERE kind = 'yhteydenotto'"
    ).fetchone()
    payload = {}
    if row is not None and row["payload"]:
        payload = json.loads(row["payload"])
    return {
        "dialog_name_label": payload.get("name_label", ""),
        "dialog_email_label": payload.get("email_label", ""),
        "dialog_message_label": payload.get("message_label", ""),
        "dialog_thanks": payload.get("thanks", ""),
        "contact_form_off": contact_form_off(payload.get("form_off")),
    }


def publish_dirty(conn):
    """Publish exactly the dirty sections (draft text != published text):
    previous_published takes the old published, published takes the draft.
    Returns the affected section ids in page order."""
    rows = conn.execute(
        "SELECT id, draft, published FROM sections ORDER BY position"
    ).fetchall()
    ids = [row["id"] for row in rows if row["draft"] != row["published"]]
    for section_id in ids:
        conn.execute(
            "UPDATE sections SET previous_published = published,"
            " published = draft WHERE id = ?",
            (section_id,),
        )
    conn.commit()
    return ids
