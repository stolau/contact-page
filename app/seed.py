"""The shipped placeholder content, written on first run.

This is a generic contact page: every word below is the owner's to replace
from the admin panel. The copy is deliberately unfilled-looking so that an
owner who deploys and does nothing ships a template, not somebody's
identity. It names no person, no place and no register.

The vastaanottoajat and yhteydenotto blocks are generic already and are kept
byte-exact. Mind the trap characters —
they are the spec's own, not ASCII look-alikes; copy, never retype:
en dash – in "45–90 min" and "Ma–To", thin spaces
around the en dash in "9.00 – 16.00".

Since LLM-COP-20 reshaped tietoa.facts into {label, value} pairs, the en-dash
anchor lives in tietoa.facts[3]["value"], which is exactly "45–90 min" rather
than embedded in a longer string — the split moved the caption "Tapaamiset"
into the label beside it, so the trap character is now the whole value.
"""

import json

SEED_SECTIONS = [
    (
        "hero",
        {
            "kicker": "AMMATTINIMIKE · PAIKKAKUNTA · LISÄTIETO",
            "title": "Nimi tähän",
            "subtitle": "Ammattinimike · lisätieto",
            "ingress": (
                "Kerro tässä lyhyesti, kenelle palvelusi on ja mitä teet. "
                "Korvaa tämä teksti omalla esittelylläsi."
            ),
            "ingress_mobile": (
                "Kerro lyhyesti, kenelle palvelusi on ja mitä teet."
            ),
            "facts": [
                {"label": "KOULUTUS", "value": "Täydennä koulutus\nja tutkinnot"},
                {"label": "KOKEMUS", "value": "Täydennä työkokemus"},
                {"label": "OSAAMINEN", "value": "Täydennä osaamisalueet"},
                {"label": "ASIAKKAAT", "value": "Täydennä asiakasryhmät"},
            ],
            "credentials": (
                "Yritysmuoto · Y-tunnus · Rekisteritiedot · Suomi · English"
            ),
            "contact_label": "Ota yhteyttä",
            "services_label": "Lue palveluista",
            "portrait": "",
            "brand": "Yrityksen nimi",
            "page_title": "Yrityksen nimi",
            "footer": "© 2026 Yrityksen nimi",
            # No style chosen (LLM-COP-22). "" rather than "v1": blank_payload
            # gives "" for every plain field and app/sectionlist.py compares a
            # published payload to blank_payload(kind) BY VALUE, so seeding
            # "v1" would quietly drop the BLANK_PUBLISHED refusal from a blank
            # hero's Näytä osio. app/styles.py resolves "" to the default.
            "style": "",
            # The seed ships no picture (portrait is "" above), so there is
            # nothing to describe. Alt text for a picture that does not exist
            # would be an invented description.
            "portrait_alt": "",
            # The V2 hero photograph (LLM-COP-30), and the same reasoning
            # twice over: the seed ships no picture here either, so both the
            # reference and its description are "".
            "background": "",
            "background_alt": "",
            # The owner's two colours (USR-COP-2). "" is "no colour chosen",
            # which app/palette.py reads as "skin default" and renders as no
            # <style> block at all — so a fresh install serves exactly the
            # bytes it served before this key existed.
            #
            # And "" is MECHANICALLY required here, not merely tidy, for the
            # same reason style states above: app/sectionlist.py compares a
            # published payload to blank_payload(kind) BY VALUE, and
            # blank_payload gives "" for every plain field, so seeding either
            # skin's real literal would quietly drop the BLANK_PUBLISHED
            # refusal from a blank hero's Näytä osio.
            "color_main": "",
            "color_accent": "",
            # The switched-off elements (LLM-COP-83): none. [] is what
            # blank_payload gives a list, so app/sectionlist.py's
            # by-value comparison behaves as for every other key, and a
            # fresh install draws every element it drew before.
            "hidden": [],
            # The section's blocks (LLM-COP-105): null, the built-in layout
            # (app/blocks.py) — what blank_payload gives, so
            # app/sectionlist.py's by-value comparison behaves as for every
            # other key, and the page draws what it drew before.
            "blocks": None,
            # The text alignment (LLM-COP-128): "", Oletus, today's look
            # (app/alignment.py) — what blank_payload gives, so
            # app/sectionlist.py's by-value comparison behaves as for every
            # other key.
            "text_align": "",
        },
    ),
    (
        "tietoa",
        {
            "nostolause": (
                "Kirjoita tähän lyhyt esittely: kuka olet, mitä teet ja "
                "miten työskentelet."
            ),
            "leipäteksti": (
                "Kerro tarkemmin palveluistasi ja siitä, miten yhteistyö "
                "etenee. Korvaa tämä esimerkkiteksti omalla sisällölläsi."
            ),
            # LLM-COP-20. The labels are the mockup's three (Koulutus,
            # Kokemus, Osaaminen); the fourth pair is the shipped
            # "Tapaamiset 45–90 min" split at the seam it always had, which
            # is this reshape applied to existing content rather than a
            # fourth fact invented for it.
            # Both these labels and hero.facts' above name the same three
            # things, but they must never collide as STRINGS. Both blocks
            # render on the same page, and test_fact_card_count_follows_the_data
            # drops one hero card and asserts that card's label and value are
            # absent from the WHOLE page — so a tietoa copy of either would
            # make that test FAIL, not merely weaken it. Two separate things
            # keep them apart, and both are load-bearing:
            #   - the VALUES are worded differently from hero's "Täydennä
            #     koulutus…/työkokemus/osaamisalueet" (no substring overlap
            #     in either direction);
            #   - the LABELS differ by case — hero's are uppercase
            #     (KOULUTUS), these are title-case (Koulutus), because the
            #     public fact cards shout and the Tietoa fact line does not.
            # Keep them distinct on both counts.
            "facts": [
                {"label": "Koulutus", "value": "Täydennä tutkintosi"},
                {"label": "Kokemus", "value": "Täydennä työhistoriasi"},
                {"label": "Osaaminen", "value": "Täydennä erityisosaamisesi"},
                {"label": "Tapaamiset", "value": "45–90 min"},
            ],
            # LLM-COP-25: the kicker page.html used to own. Seeded with the
            # literal it rendered, so a fresh install looks unchanged.
            "section_label": "NÄIN TYÖSKENTELEN",
            # The band's own picture (LLM-COP-28), and all three empty. The
            # seed ships no picture — hero.portrait is "" above and this is
            # the same answer for the same reason — so there is nothing to
            # describe, and alt text for a picture that does not exist would
            # be an invented description.
            #
            # image_shape is "" rather than "circle", and that is MECHANICAL
            # rather than tidy, the same point style and the two colours make
            # above: app/sectionlist.py compares a published payload to
            # blank_payload(kind) BY VALUE and blank_payload gives "" for
            # every plain field, so seeding the real literal would quietly
            # drop the BLANK_PUBLISHED refusal from a blank section's Näytä
            # osio. app/shapes.py resolves "" to the circle, which is the
            # crop the shipped stylesheet already drew.
            "image": "",
            "image_alt": "",
            "image_shape": "",
            "hidden": [],
            # The split layout (LLM-COP-89): "" on both, today's alternation
            # on PC and today's stack on a phone (app/layouts.py). "" for the
            # reason image_shape is "" above: blank_payload equality.
            "layout_desktop": "",
            "layout_phone": "",
            "blocks": None,
            "text_align": "",
        },
    ),
    (
        "palvelut",
        {
            "services": [
                "Ensimmäinen palvelu",
                "Toinen palvelu",
                "Kolmas palvelu",
            ],
            # Was "Kaikki kuusi palvelua" — a hard-coded count of six against
            # a seed that ships three. Same defect class as LLM-COP-8.
            "more_label": "Kaikki palvelut",
            "section_label": "PALVELUT",
            # The band's own picture (LLM-COP-28) — see tietoa above for the
            # reasoning; all three empty on every kind that grew one.
            "image": "",
            "image_alt": "",
            "image_shape": "",
            "hidden": [],
            "layout_desktop": "",
            "layout_phone": "",
            "blocks": None,
            "text_align": "",
        },
    ),
    (
        "vastaanottoajat",
        {
            "days": [
                {"label": "Ma–To", "hours": "9.00 – 16.00"},
                {"label": "Pe", "hours": "Etävastaanotto"},
            ],
            "booking_note": (
                "Verkossa ei ole varausjärjestelmää – "
                "kerro lomakkeella, mitä etsit."
            ),
            "section_label": "VASTAANOTTOAJAT",
            # The band's own picture (LLM-COP-28) — see tietoa.
            "image": "",
            "image_alt": "",
            "image_shape": "",
            "hidden": [],
            "layout_desktop": "",
            "layout_phone": "",
            "blocks": None,
            "text_align": "",
        },
    ),
    (
        "yhteydenotto",
        {
            "name_label": "Nimi",
            "email_label": "Sähköposti",
            "message_label": "Mitä etsit?",
            # The card's button OPENS THE DIALOG and sends nothing
            # (USR-COP-1 deleted the on-page form), so a new site is seeded
            # with what it does (USR-COP-4). Migration 12 carries the same
            # rename into every existing store, but only where the stored
            # value is still this exact old default.
            "send_label": "Ota yhteyttä",
            "thanks": "Kiitos yhteydenotosta! Palaan asiaan mahdollisimman pian.",
            "section_label": "YHTEYDENOTTO",
            # The contact card's four fields (LLM-COP-25), instructive
            # placeholders in the shape sijainti.address already ships. NO
            # plausible-looking phone number is seeded: a placeholder that
            # reads as a real number is one somebody ships by accident.
            "phone": "Lisää puhelinnumero",
            "email": "Lisää sähköpostiosoite",
            "body": (
                "Kerro tässä lyhyesti, miten sinuun saa parhaiten yhteyden "
                "ja milloin vastaat."
            ),
            "caveat": "Älä lähetä arkaluonteisia tietoja lomakkeella.",
            # The availability notice (USR-COP-4), BOTH EMPTY. A fresh site
            # announces nothing about appointments — it has no appointments
            # to announce — and no placeholder sentence about availability
            # can be seeded without it reading as a real claim the moment
            # the site is published. Empty also keeps blank_payload equality
            # in app/sectionlist.py behaving as it does for every other key.
            "notice_text": "",
            "notice_on": "",
            # The contact-form switch (LLM-COP-69): "" is on, as it always
            # was; only "off" turns the visitor form off.
            "form_off": "",
            "hidden": [],
            "blocks": None,
            "text_align": "",
        },
    ),
    (
        "sijainti",
        {
            "address": "Lisää käyntiosoite ja saapumisohjeet tähän.",
            "section_label": "SIJAINTI",
            # The band's own picture (LLM-COP-28) — see tietoa.
            "image": "",
            "image_alt": "",
            "image_shape": "",
            "hidden": [],
            "layout_desktop": "",
            "layout_phone": "",
            "blocks": None,
            "text_align": "",
        },
    ),
]


def seed_if_empty(conn):
    """If the sections table is empty, insert the six kinds in page order,
    all published, draft == published so every badge reads Julkaistu."""
    (count,) = conn.execute("SELECT COUNT(*) FROM sections").fetchone()
    if count:
        return
    for position, (kind, payload) in enumerate(SEED_SECTIONS, start=1):
        text = json.dumps(payload, ensure_ascii=False)
        conn.execute(
            "INSERT INTO sections (kind, position, state, draft, published,"
            " previous_published) VALUES (?, ?, 'published', ?, ?, NULL)",
            (kind, position, text, text),
        )
    conn.commit()
