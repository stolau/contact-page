"""SQLite connection and PRAGMA user_version migrations."""

import json
import sqlite3


def connect(path):
    """Open a connection with row access by column name."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _migration_1(conn):
    conn.execute(
        """
        CREATE TABLE sections (
            id INTEGER PRIMARY KEY,
            kind TEXT NOT NULL,
            position INTEGER NOT NULL,
            state TEXT NOT NULL,
            draft TEXT,
            published TEXT,
            previous_published TEXT
        )
        """
    )


def _migration_2(conn):
    # Auth layer (LLM-COP-2). Every timestamp column below (at, created_at,
    # last_seen_at, expires_at) is an integer Unix epoch in seconds — the one
    # representation shared by app.auth and any test that rewinds a session.
    conn.execute(
        """
        CREATE TABLE admin_user (
            id INTEGER PRIMARY KEY,
            username TEXT NOT NULL,
            password_hash TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE sessions (
            id INTEGER PRIMARY KEY,
            token_hash TEXT NOT NULL UNIQUE,
            created_at INTEGER NOT NULL,
            last_seen_at INTEGER NOT NULL,
            remember INTEGER NOT NULL,
            expires_at INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE audit_log (
            id INTEGER PRIMARY KEY,
            at INTEGER NOT NULL,
            event TEXT NOT NULL
        )
        """
    )


def _migration_3(conn):
    # Contact messages (LLM-COP-3). consented_at and created_at are integer
    # Unix epochs in seconds, the same representation migration 2 uses.
    # body holds the visitor's free description (the "message" field of the
    # dialog); phone is the one optional column.
    conn.execute(
        """
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            body TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            consented_at INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )


def _migration_4(conn):
    # Site chrome becomes stored data (LLM-COP-10): brand, page_title and
    # footer move out of the templates onto the hero payload, so existing rows
    # need the keys or validate_payload's required-key check rejects the first
    # save. The defaults are FROZEN LITERALS on purpose: a migration that
    # imports app.fields or app.seed changes behaviour whenever the schema
    # later changes, which is not a migration. setdefault appends, so a row
    # that already has the keys is untouched and a backfilled row's key order
    # still equals FIELDS["hero"] declaration order — which is what keeps
    # draft == published byte-equal and every badge on Julkaistu.
    # previous_published is backfilled too: /api/sections/<id>/restore copies
    # it verbatim into draft, and a short payload there would 400 the next
    # save.
    defaults = {
        "brand": "Yrityksen nimi",
        "page_title": "Yrityksen nimi",
        "footer": "© 2026 Yrityksen nimi",
    }
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'hero'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row, which is a property of connect() and not of
        # the database file this runs against.
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in defaults.items():
                payload.setdefault(key, value)
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), section_id),
            )


def _migration_5(conn):
    # tietoa.facts becomes a list of {label, value} pairs (LLM-COP-20). The
    # stored list carried no label, so a fact's caption could only ever be a
    # positional guess.
    #
    # Existing entries are wrapped with an EMPTY label ON PURPOSE. This
    # migration knows what POSITION an entry had and nothing whatever about
    # what it MEANS; a positional default would print "Koulutus" over
    # "Käynnit 45–90 min" on the author's own store, which is exactly the lie
    # LLM-COP-5 refused to ship (tests/test_sectionlist.py). The owner fills
    # the labels in, and page.html omits an empty label, so a migrated page
    # shows the same text it showed before.
    #
    # The shape is a FROZEN LITERAL — no import of app.fields — for the
    # reason _migration_4 states: a migration that reads the live schema
    # changes behaviour whenever the schema next changes, which is not a
    # migration. label comes first because that is FIELDS declaration order
    # and _validate_item rebuilds items in it (app/sanitize.py:150).
    #
    # All three columns are rewritten in ONE pass by ONE pure function of
    # the stored text, so draft == published before implies draft ==
    # published after and badge() (app/sections.py:15) cannot flip a
    # Julkaistu row. The converse hazard — a Luonnos row silently becoming
    # Julkaistu — needs two DISTINCT stored texts to collapse to one, and
    # there are exactly two ways that could happen. First, two payloads
    # differing only in JSON formatting: every writer serializes with
    # json.dumps(..., ensure_ascii=False) and default separators
    # (app/seed.py, app/edit.py, app/sectionlist.py, and this module), and
    # restore copies bytes verbatim, so no such pair exists. Second, and
    # only because the already-reshaped branch below rebuilds an item in
    # declared key order, two payloads differing only in a fact item's key
    # ORDER. That pair cannot exist either: every write path runs through
    # validate_payload, and _validate_item already rebuilds every object
    # item as {key: item[key] for key in shape} (app/sanitize.py:150), so
    # a stored item is in declared order before this migration ever sees it.
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'tietoa'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            facts = payload.get("facts")
            if not isinstance(facts, list):
                continue
            reshaped = []
            for fact in facts:
                if isinstance(fact, str):
                    # The only shape any writer in this repo could have
                    # stored under item: "plain". _validate_item admits
                    # nothing but str for a plain item (app/sanitize.py:
                    # 141-144), and every write path to these columns goes
                    # through validate_payload — PUT draft (app/edit.py:92),
                    # POST sections (app/sectionlist.py:290), publish
                    # (app/edit.py:106) — or is a byte-verbatim copy
                    # (restore, app/sectionlist.py:369-374). The seed
                    # (app/seed.py:76-81) writes str too.
                    reshaped.append({"label": "", "value": fact})
                elif isinstance(fact, dict) and set(fact) == {"label", "value"}:
                    # Already reshaped: this row was migrated before, or the
                    # file came from a newer build. Rebuilt in DECLARED key
                    # order so the output is byte-identical either way —
                    # that is what makes this migration idempotent.
                    reshaped.append(
                        {"label": fact["label"], "value": fact["value"]}
                    )
                else:
                    # Unreachable from any writer above. Left ALONE rather
                    # than coerced or raised on, deliberately:
                    #   - coercing would need a string this migration would
                    #     have to invent, and inventing owner text is the
                    #     defect this artifact exists to remove;
                    #   - raising would take the whole site down inside
                    #     create_app (app/__init__.py:52-57), which calls
                    #     migrate() before the app can serve anything, over
                    #     one bad row in one section;
                    #   - validate_payload already rejected such a row
                    #     BEFORE this migration and still rejects it after,
                    #     so the section shows as unsavable in the editor
                    #     either way. This migration neither creates nor
                    #     hides the condition, and a test asserts exactly
                    #     that (test_migration_5_leaves_an_unwritable_item_
                    #     alone_and_does_not_hide_it).
                    reshaped.append(fact)
            payload["facts"] = reshaped
            new_text = json.dumps(payload, ensure_ascii=False)
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )

def _migration_6(conn):
    # Uploaded images (LLM-COP-21). One row per stored file, addressed by
    # the SHA-256 of the bytes we stored, so the same picture uploaded twice
    # is one row and one file.
    #
    # RENUMBERED, and this is no longer hypothetical: this was written as
    # migration 5, LLM-COP-20's tietoa.facts reshape landed on main first and
    # took that number, and moving this function later in MIGRATIONS was the
    # whole of the change. That is what it was shaped for — it reads no row,
    # writes no payload, and nothing depends on it.
    #
    # IF NOT EXISTS is what makes the renumber safe rather than merely
    # tidy, and it is now load-bearing: a developer whose database ran this
    # as 5 before the rebase is stamped at user_version 5, so migrate() runs
    # it again as 6. Without IF NOT EXISTS that is "table uploads already
    # exists" on startup — the app dead in the water on the machine of
    # whoever tested the branch early.
    #
    # created_at is an integer Unix epoch in seconds, the representation
    # migrations 2 and 3 use. byte_size is the length of the bytes we
    # STORED, which for a JPEG carrying an appendix is shorter than the
    # request body — see app/imagecheck.py on canonicalisation. width and
    # height are the dimensions the validator read out of IHDR or SOF and
    # bounded; they make that bound auditable after the fact.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS uploads (
            id           INTEGER PRIMARY KEY,
            digest       TEXT NOT NULL UNIQUE,
            stored_name  TEXT NOT NULL,
            content_type TEXT NOT NULL,
            byte_size    INTEGER NOT NULL,
            width        INTEGER NOT NULL,
            height       INTEGER NOT NULL,
            created_at   INTEGER NOT NULL
        )
        """
    )


def _migration_7(conn):
    # The site-wide style becomes stored data (LLM-COP-22): hero.style names
    # which public template renders the page (app/styles.py). Existing rows
    # have no such key, so without a backfill validate_payload's required-key
    # check rejects the owner's first save — the same hazard _migration_4
    # existed for, and this is that migration's shape applied again.
    #
    # The default is a FROZEN LITERAL and no app.fields or app.seed is
    # imported, for the reason _migration_4 states: a migration that reads
    # the live schema changes behaviour whenever the schema next changes,
    # which is not a migration.
    #
    # "" is "no style chosen" and app/styles.py resolves it to the default
    # template, so an upgraded install serves byte-identical bytes. "v1"
    # would not be equivalent: app/sectionlist.py compares a published
    # payload to blank_payload(kind) by value, and blank_payload gives "" for
    # a plain field.
    #
    # setdefault APPENDS, so a backfilled row's key order still equals
    # FIELDS["hero"] declaration order — style is last there — which is what
    # keeps draft == published byte-equal and every badge where it was. All
    # three columns are rewritten in ONE pass by ONE pure function of the
    # stored text, so draft == published before implies it after and badge()
    # cannot flip. The converse collapse _migration_5 documents cannot arise:
    # appending one key with one constant value is injective on the set of
    # stored texts. previous_published is backfilled too — restore copies it
    # verbatim into draft (app/sectionlist.py), and a short payload there
    # would 400 the next save.
    defaults = {"style": ""}
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'hero'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the key is
            # byte-untouched by construction, not merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_8(conn):
    # The schema round (LLM-COP-25): renameable section labels on the five
    # labelled kinds, the contact card's four fields, and the portrait's alt
    # text. Ten new declared keys, so without a backfill validate_payload's
    # required-key check rejects the owner's first save on every existing
    # row — the hazard _migration_4 and _migration_7 exist for.
    #
    # THE FIRST MIGRATION IN THIS FILE THAT TOUCHES MORE THAN ONE KIND.
    # Every predecessor is WHERE kind = '<one>'. Anything that asserts
    # "migration N touches no other kind" must call its own migration
    # directly rather than migrate(), or it is asserting this one's output
    # instead of its own — three tests in the suite were rescoped for
    # exactly that when this landed.
    #
    # THE RULE THE DEFAULTS FOLLOW: every default is the value that
    # reproduces the page the install rendered a moment before the upgrade.
    # A section label rendered its template literal, so the literal is the
    # default — "" there would blank five kickers on every existing site on
    # deploy. The four contact fields and portrait_alt rendered nothing, so
    # "" is the default; backfilling the seed's instructive copy would make
    # a live published page suddenly read "Lisää puhelinnumero", which is
    # _migration_5's refusal to invent owner text applied here.
    #
    # The defaults are FROZEN LITERALS and no app.fields or app.seed is
    # imported, for the reason _migration_4 states: a migration that reads
    # the live schema changes behaviour whenever the schema next changes,
    # which is not a migration. Each per-kind dict is in FIELDS declaration
    # order, because setdefault APPENDS in iteration order and those two
    # orders being equal is what keeps a backfilled row's key order equal to
    # declaration order — which is what keeps draft == published byte-equal
    # and every badge where it was.
    #
    # All three columns are rewritten in ONE pass by ONE pure function of
    # the stored text, so draft == published before implies it after and
    # badge() cannot flip. The converse collapse _migration_5 documents
    # cannot arise: appending a fixed set of keys with fixed constant values
    # is injective on the set of stored texts. previous_published is
    # backfilled too — restore copies it verbatim into draft
    # (app/sectionlist.py), and a short payload there would 400 the next
    # save. A kind absent from the map below is left entirely alone.
    defaults = {
        "hero": {"portrait_alt": ""},
        "tietoa": {"section_label": "NÄIN TYÖSKENTELEN"},
        "palvelut": {"section_label": "PALVELUT"},
        "vastaanottoajat": {"section_label": "VASTAANOTTOAJAT"},
        "yhteydenotto": {
            "section_label": "YHTEYDENOTTO",
            "phone": "",
            "email": "",
            "body": "",
            "caveat": "",
        },
        "sijainti": {"section_label": "SIJAINTI"},
    }
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published, kind FROM sections"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        kind_defaults = defaults.get(row[4])
        if kind_defaults is None:
            continue
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in kind_defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the keys is
            # byte-untouched by construction, not merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_9(conn):
    # hero.background / hero.background_alt (LLM-COP-30): the V2 skin's
    # full-bleed hero photograph gets its own reference, so the hero band and
    # the portrait circle are two pictures the owner sets independently.
    #
    # THE DEFAULT IS NOT A CONSTANT, and that is the point. _migration_8's
    # rule above: every default is the value that reproduces the page the
    # install rendered a moment before the upgrade. A V2 install rendered its
    # full-bleed photograph FROM hero.portrait, so the value that reproduces
    # that page is the row's own portrait — not "". Backfilling "" would
    # blank the hero photograph of every deployed V2 site on deploy, which is
    # the same class of harm as "" would have been for _migration_8's five
    # section labels.
    #
    # It is copied on V1 rows too, which never render it. Not an oversight:
    # hero.style is a value the owner can change from the panel's Ulkoasu tab
    # at any time, so an owner who switches V1 -> V2 tomorrow must find their
    # photograph already there. A style-conditional copy would hand them an
    # empty hero band on the day they switch. The panel's Taustakuva row
    # shows the reference on every hero whatever the style, so the owner can
    # always clear it.
    #
    # Still a pure function of the stored text, and no app.fields or app.seed
    # is imported — _migration_4's reason. Still injective on the set of
    # stored texts: the output is the input plus two appended keys whose
    # values are copies of keys already in it, so the input is recoverable by
    # dropping the last two; no two distinct inputs collapse, and badge()
    # cannot flip a Luonnos row to Julkaistu. setdefault APPENDS and does not
    # overwrite, so key order still equals FIELDS["hero"] declaration order
    # and a background the owner chose survives a re-run.
    #
    # All three columns in ONE pass by ONE pure function, so draft ==
    # published before implies it after. previous_published is backfilled too
    # — restore copies it verbatim into draft (app/sectionlist.py), and a
    # short payload there would 400 the next save.
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'hero'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            payload.setdefault("background", payload.get("portrait", ""))
            payload.setdefault(
                "background_alt", payload.get("portrait_alt", "")
            )
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the keys is
            # byte-untouched by construction, not merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_10(conn):
    # Login rate limiting (LLM-COP-37). Failed admin logins are counted PER
    # CLIENT KEY, and THAT is why a new table exists: the throttle this
    # replaces counted audit_log rows, and audit_log is (id, at, event) and
    # nothing else (migration 2 above), so there is no client column to key
    # on and no way to add one without giving that table a second meaning it
    # is also trimmed away (AUDIT_KEEP, app/auth.py). Counting per client is
    # impossible against the schema as it stood; this table is the schema
    # the control needs.
    #
    # Being on disk also keeps the count across a restart and shared by every
    # worker — properties app/messages.py's process-local _rate_windows does
    # not have, and which the audit_log count did already have. `at` is an
    # integer Unix epoch in seconds, the representation migration 2
    # established.
    #
    # One row per attempt that was ADMITTED to a credential check; a refused
    # attempt writes nothing (app/auth.py: admit_login_attempt) and a
    # successful login deletes the key's rows, so the rows that survive to
    # reach the threshold are exactly the failures.
    #
    # THIS MIGRATION ADDS A TABLE AND NOTHING ELSE. It reads no sections row,
    # writes no payload, and touches no draft/published/previous_published
    # text — so the frozen-literal splice that proves migrations 4-9
    # (tests/test_prechange_upgrade.py) has nothing to splice here. What has
    # to be proved instead is that it changes NOTHING.
    #
    # IF NOT EXISTS for the reason _migration_6 gives above, and load-bearing
    # here for exactly that reason: this was written as 10 while a sibling
    # unit was writing its own migration as 11, and either may land first. A
    # developer whose database ran this as 10 before a rebase is stamped at
    # user_version 10, so migrate() would run it again as 11 and die on
    # "table login_attempts already exists". Like _migration_6, this one is
    # shaped to be renumbered: it reads no row, writes no payload, and
    # nothing depends on its number.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS login_attempts (
            id         INTEGER PRIMARY KEY,
            client_key TEXT NOT NULL,
            at         INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS login_attempts_key_at"
        " ON login_attempts (client_key, at)"
    )


def _migration_11(conn):
    # The owner's two colours become stored data (USR-COP-2):
    # hero.color_main and hero.color_accent, each an owner-chosen "#rrggbb"
    # or "" (app/palette.py). Existing rows have no such key, so without a
    # backfill validate_payload's required-key check rejects the owner's
    # first save — the hazard _migration_4, _migration_7 and _migration_8
    # exist for, and this is _migration_7's shape applied a third time.
    #
    # The defaults are FROZEN LITERALS and no app.fields or app.palette is
    # imported, for the reason _migration_4 states: a migration that reads
    # the live schema changes behaviour whenever the schema next changes,
    # which is not a migration.
    #
    # "" is the value that reproduces the page the install rendered a moment
    # before the upgrade — _migration_8's rule — because app/palette.py
    # emits no <style> block at all when both roles are "", so an upgraded
    # install serves byte-identical bytes. Either skin's own literal would
    # NOT be equivalent: app/sectionlist.py compares a published payload to
    # blank_payload(kind) by value, and blank_payload gives "" for a plain
    # field.
    #
    # setdefault APPENDS and does not overwrite, so a backfilled row's key
    # order still equals FIELDS["hero"] declaration order — the two colours
    # are last there — and a colour the owner already chose survives a
    # re-run. All three columns are rewritten in ONE pass by ONE pure
    # function of the stored text, so draft == published before implies it
    # after and badge() cannot flip. previous_published is backfilled too:
    # restore copies it verbatim into draft (app/sectionlist.py), and a
    # short payload there would 400 the next save.
    defaults = {"color_main": "", "color_accent": ""}
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'hero'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the keys is
            # byte-untouched by construction, not merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_12(conn):
    # The contact card's button stops calling itself a send button, and the
    # band gains an availability notice (USR-COP-4).
    #
    # TWO changes to one kind's payload, in one migration, because they are
    # one visit to one band: the rename of yhteydenotto.send_label away from
    # the old default, and the backfill of notice_text and notice_on. Every
    # existing row needs the backfill or validate_payload's required-key
    # check rejects the owner's first save — the hazard _migration_4,
    # _migration_7, _migration_8 and _migration_11 exist for, and this is
    # _migration_11's shape applied a fifth time.
    #
    # The literals here are FROZEN and no app.fields, app.seed or app.notice
    # is imported, for the reason _migration_4 states: a migration that
    # reads the live schema changes behaviour whenever the schema next
    # changes, which is not a migration. "Lähetä" below is the OLD default
    # and must stay spelled out here even after nothing else in app/ says
    # it — it is what a pre-USR-COP-4 store holds, not what the app writes.
    #
    # THE RENAME IS GUARDED BY EXACT EQUALITY with the old default, which is
    # the whole safety of it: an owner who typed their own words — "Varaa
    # aika", "Soita minulle" — keeps them, and only an install still
    # carrying the seed's own string is moved. A substring match or a
    # case-insensitive one would take the owner's words with it.
    #
    # setdefault APPENDS and does not overwrite, so a backfilled row's key
    # order still equals FIELDS["yhteydenotto"] declaration order — the two
    # notice keys are last there — and a row that somehow already carries
    # them survives a re-run byte-untouched.
    #
    # "" for both is the value that reproduces the page the install rendered
    # a moment before the upgrade — _migration_8's rule — because
    # app/notice.py renders nothing at all unless the flag is exactly "on".
    #
    # All three columns are rewritten in ONE pass by ONE pure function of
    # the stored text. previous_published is included because restore copies
    # it verbatim into draft (app/sectionlist.py), and a payload short of
    # the two keys there would 400 the owner's next save.
    #
    # THIS MIGRATION IS NOT INJECTIVE, and that is stated rather than
    # claimed away. _migration_5, _migration_8 and _migration_11 each earn
    # an injectivity claim — the input is recoverable from the output, so
    # two distinct stored texts cannot collapse into one and badge()
    # (app/sections.py:15) cannot turn a Luonnos row into a Julkaistu one.
    # This one cannot make that claim: the rename maps "Lähetä" to "Ota
    # yhteyttä" and leaves "Ota yhteyttä" alone, so a row whose DRAFT
    # already said "Ota yhteyttä" while its PUBLISHED still said "Lähetä"
    # becomes equal in both columns, and its badge moves Luonnos ->
    # Julkaistu. (The setdefault half stays injective: no pre-USR-COP-4
    # writer emits the notice keys, so that collision is unreachable.)
    #
    # It is accepted, not overlooked, and it is not a lie: after this runs
    # the two columns really ARE identical and the public page really does
    # show what the draft said, because the published column was rewritten
    # too. The owner's unpublished label edit is effectively adopted — but
    # only where their edit was byte-identical to the new default, and only
    # to the same string every other install gets anyway. Both alternatives
    # are worse: rewriting draft alone flips EVERY site to Luonnos, and a
    # row-atomic rule ("rename only if every non-NULL column holds the old
    # default") would leave a live published page reading "Lähetä" on any
    # row with a dirty draft, which is a different and worse lie.
    defaults = {"notice_text": "", "notice_on": ""}
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'yhteydenotto'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            if payload.get("send_label") == "Lähetä":
                # Assignment to an EXISTING key does not move it in the
                # dict, so the rename cannot reorder a stored payload.
                payload["send_label"] = "Ota yhteyttä"
            for key, value in defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the new
            # label and the keys is byte-untouched by construction, not
            # merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_13(conn):
    # The opt-in TOTP second factor (LLM-COP-39). Three columns on
    # admin_user and two tables, and nothing else.
    #
    # totp_enabled defaults to 0, so every existing account — and every
    # account tests/conftest.py creates by naming (username, password_hash)
    # — logs in in one step exactly as before. The factor is opt-in; that
    # default is what makes it so.
    #
    # totp_last_step is the replay guard: the step a code was last accepted
    # at, so the same six digits cannot be used twice inside their 30-second
    # window (app/totp.py: accepted_step).
    #
    # pending_logins holds the state BETWEEN the password and the code. It
    # is a separate table rather than a flag on sessions on purpose:
    # current_admin_session selects from sessions, so a partial login simply
    # is not there and no query can forget a `WHERE pending = 0` filter.
    # Only sha256(token) is stored, the discipline sessions already keeps.
    #
    # recovery_codes holds werkzeug hashes, never plaintext; used_at stamps
    # the single use.
    #
    # THIS MIGRATION READS NO sections ROW and writes no payload, so the
    # frozen-literal splice that proves migrations 4-9
    # (tests/test_prechange_upgrade.py) has nothing to splice here — the
    # same thing _migration_10 says of itself.
    #
    # SQLite has no ALTER TABLE ... ADD COLUMN IF NOT EXISTS, so the guard
    # is a PRAGMA table_info read — giving this migration the re-runnable
    # property _migration_6 and _migration_10 get from IF NOT EXISTS, for
    # the same rebase reason.
    existing = {
        row[1] for row in conn.execute("PRAGMA table_info(admin_user)")
    }
    if "totp_secret" not in existing:
        conn.execute("ALTER TABLE admin_user ADD COLUMN totp_secret TEXT")
    if "totp_enabled" not in existing:
        conn.execute(
            "ALTER TABLE admin_user ADD COLUMN totp_enabled"
            " INTEGER NOT NULL DEFAULT 0"
        )
    if "totp_last_step" not in existing:
        conn.execute(
            "ALTER TABLE admin_user ADD COLUMN totp_last_step INTEGER"
        )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pending_logins (
            id         INTEGER PRIMARY KEY,
            token_hash TEXT    NOT NULL UNIQUE,
            user_id    INTEGER NOT NULL,
            remember   INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS recovery_codes (
            id         INTEGER PRIMARY KEY,
            user_id    INTEGER NOT NULL,
            code_hash  TEXT    NOT NULL,
            created_at INTEGER NOT NULL,
            used_at    INTEGER
        )
        """
    )


def _migration_14(conn):
    # Every editorial band gets its own picture (LLM-COP-28): image,
    # image_alt and image_shape on tietoa, palvelut, vastaanottoajat and
    # sijainti. Twelve new declared keys, so without a backfill
    # validate_payload's required-key check rejects the owner's first save on
    # every existing row of those four kinds — the hazard _migration_4,
    # _migration_7, _migration_8, _migration_11 and _migration_12 exist for,
    # and this is _migration_8's shape applied again with one read in front
    # of it.
    #
    # THE FIRST MIGRATION IN THIS FILE THAT READS ONE KIND TO WRITE ANOTHER,
    # and that is stated rather than slipped past. Every predecessor computed
    # each row's new text from that row's own stored text and nothing else.
    # This one reads the HERO once, before the loop, and writes what it finds
    # into the tietoa rows.
    #
    # WHY. _migration_8's rule: every default is the value that reproduces
    # the page the install rendered a moment before the upgrade. A V2 install
    # rendered the tietoa band's circle FROM hero.portrait — the template
    # hoisted it across the section boundary — and after this change that
    # band reads tietoa.image. So "" here would blank the bio picture of
    # every deployed V2 site on deploy, which is exactly the harm
    # _migration_9 refused for the hero photograph. The other three kinds
    # DREW NO PICTURE before the upgrade, so for them "" is the value that
    # reproduces the page and a copy would invent one.
    #
    # THE COPY IS ONE-WAY AND hero.portrait IS NOT CLEARED. V1's hero card
    # still draws it (app/templates/page.html), and DEFAULT_STYLE is "v1"
    # (app/styles.py), so clearing it to tidy up after the copy would blank
    # the portrait of every V1 install on deploy. The two fields diverge from
    # here: hero.portrait is V1's picture, tietoa.image is V2's, and the
    # panel shows both rows on both skins so the owner can always set or
    # clear either — the rule _migration_9 wrote down for hero.background.
    #
    # PUBLISHED FIRST, DRAFT ONLY IF NEVER PUBLISHED, and the price of that
    # choice is named rather than hidden. A row that has been published is
    # read from its published column, so the value copied is the one the
    # public page is actually showing. The owner of an install with an
    # UNPUBLISHED new portrait therefore finds the PUBLISHED one in the
    # tietoa band — including in their draft preview, which is the half of
    # this trade a reader meets first. The alternative, copying the draft,
    # would put an unpublished picture into a published column, which is
    # worse: it publishes something the owner did not.
    #
    # IT IS INJECTIVE, so badge() (app/sections.py) cannot flip. For a fixed
    # database the per-kind suffix is a CONSTANT — computed once, before the
    # loop, from a row this migration never rewrites — so the map is "the
    # input plus a fixed appended suffix" and the input is recoverable by
    # dropping it; no two distinct stored texts collapse into one. That is
    # _migration_11's claim rather than _migration_12's refusal, and it
    # carries _migration_12's caveat with it: the claim holds GIVEN that no
    # pre-migration-14 writer emits these three keys, which is what rules out
    # a stored text T' and a stored text T'+suffix both existing.
    #
    # IT IS NOT A PURE FUNCTION OF THE ROW'S OWN STORED TEXT, and that is the
    # honest wording. It is a pure function of (row text, one constant read
    # once). Badge safety survives because ALL THREE COLUMNS OF EVERY ROW get
    # the same constant, so draft == published before implies it after.
    #
    # THE REJECTED ALTERNATIVE, NAMED. A column-wise copy — tietoa.draft.image
    # from hero.draft.portrait, tietoa.published.image from
    # hero.published.portrait — is more faithful per column and is REFUSED:
    # on any install whose hero draft and published portraits differ it makes
    # tietoa.draft != tietoa.published and flips a Julkaistu badge to
    # Luonnos, which is the headline hazard the frozen-install upgrade test
    # exists for. The price paid instead is that a tietoa rollback may
    # restore an image the hero's previous_published did not name — the same
    # class of accepted imperfection _migration_12 writes out above.
    #
    # The literals below are FROZEN and no app.fields, app.seed or app.shapes
    # is imported, for the reason _migration_4 states: a migration that reads
    # the live schema changes behaviour whenever the schema next changes,
    # which is not a migration. "" for image_shape is app/shapes.py's circle,
    # which is the crop the shipped stylesheet already drew, so an upgraded
    # install serves the same picture in the same shape.
    #
    # Each per-kind dict is in FIELDS declaration order, because setdefault
    # APPENDS in iteration order and those two orders being equal is what
    # keeps a backfilled row's key order equal to declaration order — and
    # setdefault does not overwrite, so a re-run is byte-untouched by
    # construction. previous_published is backfilled too: restore copies it
    # verbatim into draft (app/sectionlist.py), and a payload short of the
    # three keys there would 400 the owner's next save (app/sanitize.py ->
    # app/edit.py). A kind absent from the map below is left entirely alone,
    # which is what leaves hero and yhteydenotto byte-untouched.
    hero = conn.execute(
        "SELECT published, draft FROM sections WHERE kind = 'hero'"
    ).fetchone()
    portrait, portrait_alt = "", ""
    if hero is not None:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        text = hero[0] or hero[1]
        if text:
            payload = json.loads(text)
            value = payload.get("portrait")
            portrait = value if isinstance(value, str) else ""
            value = payload.get("portrait_alt")
            portrait_alt = value if isinstance(value, str) else ""
    defaults = {
        "tietoa": {
            "image": portrait,
            "image_alt": portrait_alt,
            "image_shape": "",
        },
        "palvelut": {"image": "", "image_alt": "", "image_shape": ""},
        "vastaanottoajat": {"image": "", "image_alt": "", "image_shape": ""},
        "sijainti": {"image": "", "image_alt": "", "image_shape": ""},
    }
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published, kind FROM sections"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        kind_defaults = defaults.get(row[4])
        if kind_defaults is None:
            continue
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in kind_defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the keys is
            # byte-untouched by construction, not merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_15(conn):
    # Sessions get an owner, and admin_user gets the constraint its single-row
    # rule has only ever had procedurally (LLM-COP-38).
    #
    # THIS MIGRATION READS NO sections ROW and writes no payload, so the
    # frozen-literal splice that proves migrations 4-9
    # (tests/test_prechange_upgrade.py) has nothing to splice here — the same
    # thing _migration_10 and _migration_13 say of themselves.
    #
    # SQLite has no ALTER TABLE ... ADD COLUMN IF NOT EXISTS, so the guard is a
    # PRAGMA table_info read — giving this migration the re-runnable property
    # _migration_6 and _migration_10 get from IF NOT EXISTS, for the same
    # rebase reason _migration_13 states at length.
    #
    # user_id is NULLABLE, and not by preference: SQLite's ADD COLUMN refuses
    # NOT NULL without a non-null default, and 0 is not a real user id.
    # auth.mint_session always writes it, so after this migration a NULL row
    # can only be a pre-migration session on a store that had sessions and no
    # account — which login cannot produce. auth.revoke_sessions_for_user
    # deletes NULL rows anyway, fail-closed; see the comment there.
    existing = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "user_id" not in existing:
        conn.execute("ALTER TABLE sessions ADD COLUMN user_id INTEGER")
    # The backfill ASSUMES THE SINGLE-OWNER INSTALL, which is worth stating
    # rather than leaving in the SQL. With admin_user empty it leaves NULL
    # (correct, and revocation handles it); with two rows it would attribute
    # every pre-migration session to the first — the same assumption a bare
    # DELETE FROM sessions makes today, and one that stops applying to every
    # session minted after this migration, because those carry a real owner.
    conn.execute(
        "UPDATE sessions SET user_id = (SELECT id FROM admin_user)"
        " WHERE user_id IS NULL"
    )
    # A unique INDEX rather than a rebuilt table with a UNIQUE constraint:
    # SQLite implements the constraint as exactly this index, and rebuilding
    # admin_user would mean re-creating it with _migration_13's three TOTP
    # columns and copying every row for no extra guarantee.
    #
    # ITS ONE REAL COST, NAMED RATHER THAN HIDDEN: this is the only statement
    # in this migration that can fail, and a migration that raises aborts
    # migrate() before user_version is stamped — so an install carrying
    # duplicate usernames would not start. That set is empty by construction:
    # the only two writers are admin-create, which refuses outright when a row
    # already exists, and tests/conftest.py's direct SQL. And refusing to
    # start is the better failure: the alternative is kirjaudu()'s
    # `SELECT * FROM admin_user WHERE username = ?` + fetchone() silently
    # picking one of two accounts with the same name.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS admin_user_username"
        " ON admin_user (username)"
    )


def _migration_16(conn):
    # The contact-form switch (LLM-COP-69): yhteydenotto.form_off, appended
    # last to the payload in all three columns. "" is the value that
    # reproduces the page the install rendered a moment before the upgrade —
    # _migration_8's rule — because app/notice.py turns the form off only
    # for exactly "off".
    #
    # The backfill is needed, not tidy: validate_payload (app/sanitize.py)
    # 400s a payload short of a declared key, so a stored row without
    # form_off would refuse the owner's next save. previous_published is
    # included because restore copies it verbatim into draft
    # (app/sectionlist.py).
    #
    # The literal is FROZEN and no app.fields or app.seed is imported, for
    # the reason _migration_4 states. setdefault APPENDS and never
    # overwrites, so a backfilled row's key order equals FIELDS declaration
    # order and a row that already carries the key is byte-untouched by
    # construction. Every column gets the same constant suffix, so the map
    # is injective and draft == published before implies it after: no badge
    # moves. Only the yhteydenotto row is read; every other kind is left
    # entirely alone.
    defaults = {"form_off": ""}
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind = 'yhteydenotto'"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            # _migration_5's convention: a row already carrying the key is
            # byte-untouched by construction, not merely by luck.
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_17(conn):
    # The switched-off elements list (LLM-COP-83): `hidden`, appended last to
    # every kind's payload in all three columns. [] is the value that
    # reproduces the page the install rendered a moment before the upgrade —
    # _migration_8's rule — because app/notice.py's shown() hides an element
    # only when the list names it.
    #
    # Needed, not tidy, for _migration_16's reason: validate_payload 400s a
    # payload short of a declared key, and restore copies previous_published
    # verbatim into draft.
    #
    # The literal is FROZEN and no app.fields is imported, for the reason
    # _migration_4 states. A fresh [] per payload, never one shared object.
    # setdefault APPENDS and never overwrites, so a backfilled row's key
    # order equals FIELDS declaration order, a row already carrying the key
    # is byte-untouched, and the same constant suffix on every column keeps
    # draft == published where it held: no badge moves. Every kind is read,
    # unlike _migration_16, because every kind grew the key.
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            payload.setdefault("hidden", [])
            new_text = json.dumps(payload, ensure_ascii=False)
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_18(conn):
    # Each split section's layout (LLM-COP-89, back end of LLM-COP-84):
    # layout_desktop and layout_phone, appended after `hidden` on tietoa,
    # palvelut, vastaanottoajat and sijainti in all three columns. "" is the
    # value that reproduces the page the install rendered a moment before
    # the upgrade — _migration_8's rule — because app/layouts.py resolves ""
    # to today's alternation on PC and today's stack on a phone.
    #
    # Needed, not tidy, for _migration_16's reason: validate_payload 400s a
    # payload short of a declared key, and restore copies previous_published
    # verbatim into draft.
    #
    # The literal is FROZEN and no app.fields is imported, for the reason
    # _migration_4 states. setdefault APPENDS and never overwrites, so a
    # backfilled row's key order equals FIELDS declaration order, a row
    # already carrying the keys is byte-untouched, and the same constant
    # suffix on every column keeps draft == published where it held: no
    # badge moves. Only the four split kinds are read; hero and yhteydenotto
    # declare neither key and are left entirely alone.
    defaults = {"layout_desktop": "", "layout_phone": ""}
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
        " WHERE kind IN ('tietoa', 'palvelut', 'vastaanottoajat', 'sijainti')"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            for key, value in defaults.items():
                payload.setdefault(key, value)
            new_text = json.dumps(payload, ensure_ascii=False)
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_19(conn):
    # Each section's blocks (LLM-COP-105, back end of LLM-COP-101): `blocks`,
    # appended last to every kind's payload in all three columns. null is the
    # value that reproduces the page the install rendered a moment before the
    # upgrade — _migration_8's rule — because null means the section's
    # built-in layout (app/blocks.py) and no template reads anything else
    # until the owner edits the section. Never the default list: that would
    # put the owner's every section into the block layout on deploy.
    #
    # Needed, not tidy, for _migration_16's reason: validate_payload 400s a
    # payload short of a declared key, and restore copies previous_published
    # verbatim into draft.
    #
    # The literal is FROZEN and no app.fields or app.blocks is imported, for
    # the reason _migration_4 states. setdefault APPENDS and never
    # overwrites, so a backfilled row's key order equals FIELDS declaration
    # order, a row already carrying the key is byte-untouched, and the same
    # constant suffix on every column keeps draft == published where it
    # held: no badge moves. Every kind is read, _migration_17's reach,
    # because every kind grew the key.
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            payload.setdefault("blocks", None)
            new_text = json.dumps(payload, ensure_ascii=False)
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_20(conn):
    # Each section's text alignment (LLM-COP-128, back end of LLM-COP-121):
    # `text_align`, appended last to every kind's payload in all three
    # columns. "" is the value that reproduces the page the install rendered
    # a moment before the upgrade — _migration_8's rule — because
    # app/alignment.py resolves "" to Oletus, today's look. Never a
    # non-empty default: that would realign the owner's every section on
    # deploy.
    #
    # Needed, not tidy, for _migration_16's reason: validate_payload 400s a
    # payload short of a declared key, and restore copies previous_published
    # verbatim into draft.
    #
    # The literal is FROZEN and no app.fields or app.alignment is imported,
    # for the reason _migration_4 states. setdefault APPENDS and never
    # overwrites, so a backfilled row's key order equals FIELDS declaration
    # order, a row already carrying the key is byte-untouched, and the same
    # constant suffix on every column keeps draft == published where it
    # held: no badge moves. Every kind is read, _migration_19's reach,
    # because every kind grew the key.
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, draft, published, previous_published FROM sections"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        for offset, column in enumerate(columns, start=1):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            payload.setdefault("text_align", "")
            new_text = json.dumps(payload, ensure_ascii=False)
            if new_text == text:
                continue
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (new_text, section_id),
            )


def _migration_21(conn):
    # The pictures become elements (LLM-COP-154, the back end of
    # LLM-COP-145): the hero's portrait and each band's image are field
    # blocks, and an absent field block means the owner deleted it, as for
    # every other element. So every stored block list gains its picture's
    # block where the page drew the picture a moment before the upgrade —
    # the hero's first, a band's right after its section label (first when
    # the label was deleted) — and the page keeps its picture. null means the
    # built-in layout, which draws the picture as before, and is left alone.
    #
    # All three columns, for _migration_16's reason: restore copies
    # previous_published verbatim into draft, and a list restored without
    # the block would delete the picture.
    #
    # The literal is FROZEN and no app.blocks is imported, for the reason
    # _migration_4 states. A list that already names its picture, and every
    # row whose blocks is not a list, is byte-untouched; the same block at
    # the same place in every column keeps draft == published where it held,
    # so no badge moves.
    pictures = {
        "hero": "portrait",
        "tietoa": "image",
        "palvelut": "image",
        "vastaanottoajat": "image",
        "sijainti": "image",
    }
    columns = ("draft", "published", "previous_published")
    rows = conn.execute(
        "SELECT id, kind, draft, published, previous_published FROM sections"
        " WHERE kind IN ('hero', 'tietoa', 'palvelut', 'vastaanottoajat',"
        " 'sijainti')"
    ).fetchall()
    for row in rows:
        # Indexed positionally: a migration must not depend on the caller
        # having set sqlite3.Row (app/db.py:110-113).
        section_id = row[0]
        name = pictures[row[1]]
        for offset, column in enumerate(columns, start=2):
            text = row[offset]
            if not text:
                continue
            payload = json.loads(text)
            blocks = payload.get("blocks")
            if not isinstance(blocks, list):
                continue
            names = [
                block.get("name")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "field"
            ]
            if name in names:
                continue
            place = 0
            if name == "image":
                for index, block in enumerate(blocks):
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "field"
                        and block.get("name") == "section_label"
                    ):
                        place = index + 1
                        break
            blocks.insert(place, {"type": "field", "name": name})
            conn.execute(
                f"UPDATE sections SET {column} = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), section_id),
            )


MIGRATIONS = [
    _migration_1,
    _migration_2,
    _migration_3,
    _migration_4,
    _migration_5,
    _migration_6,
    _migration_7,
    _migration_8,
    _migration_9,
    _migration_10,
    _migration_11,
    _migration_12,
    _migration_13,
    _migration_14,
    _migration_15,
    _migration_16,
    _migration_17,
    _migration_18,
    _migration_19,
    _migration_20,
    _migration_21,
]


def migrate(conn):
    """Apply every migration above the current user_version, then stamp it."""
    (version,) = conn.execute("PRAGMA user_version").fetchone()
    for number, migration in enumerate(MIGRATIONS, start=1):
        if number > version:
            migration(conn)
            conn.execute(f"PRAGMA user_version = {number}")
    conn.commit()
