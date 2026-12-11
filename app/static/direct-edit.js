/* Direct edit mode controller (LLM-COP-6).
 *
 * The page is the editor: every element page.html marked with
 * data-section/data-field becomes an editing host, plain fields as bare
 * contenteditable with the schema's cap enforced, rich fields through
 * the one shared editor (app/static/editor.js) in adopt mode — it takes
 * the element the template already rendered instead of building one.
 *
 * The dashed affordance is a class on <body>, never an inline style, so
 * nothing can leak into the public page or the draft preview. Saving
 * goes through the side panel's own routes: PUT /api/sections/<id>/draft
 * with the whole payload (that route validates the whole payload) and
 * POST /api/publish. No second write path, no second sanitizer. Both save
 * buttons go through the one save queue (app/static/save-queue.js), so a
 * second click never starts a draft PUT while the first is still in
 * flight — that route is last-write-wins, and overlapping writes to one
 * section would be decided by arrival order.
 *
 * data-field is bound at boot, not per click: a <button> or an <a href>
 * that becomes an editing host only on focus is a different, unmeasured
 * path, and these four labels (the hero's Ota yhteyttä, Lue palveluista,
 * the palvelut link and the contact card's button) are real fields. Since
 * USR-COP-4 the card's button reads Ota yhteyttä too, so it is named here
 * by what it is rather than by a word two of them now share.
 */
(function () {
  "use strict";

  var bootstrap = JSON.parse(
    document.getElementById("direct-bootstrap").textContent
  );
  var sections = bootstrap.sections;
  var FIELDS = bootstrap.fields;
  var LABELS = bootstrap.field_labels;
  var NAMES = bootstrap.section_names;

  var PLAIN_ONLY_TITLE = "Vain rich-tekstikentissä";

  function deepCopy(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function query(selector) {
    return document.querySelector(selector);
  }

  /* ---- chrome ---- */

  var tag = query(".direct-field-tag");
  var counter = query(".direct-counter");
  var counterValue = query(".direct-counter-value");
  var toolbar = query(".direct-toolbar");
  var changes = query(".direct-changes");
  var changesCount = query(".direct-changes-count");
  var autosave = query(".direct-autosave");
  var savedTime = query(".direct-saved-time");
  var errorNote = query(".direct-errors");
  var portraitPill = query(".direct-portrait-pill");

  document.body.classList.add("direct-edit");

  // The fixed top bar wraps, so its height follows the width, the owner's
  // name and the admin strip (LLM-COP-55). direct-edit.css offsets the body's
  // top padding and the sticky .site-header by --direct-topbar-h; this keeps
  // it at the bar's real height through a wrap, a font load or a resize.
  // Written through CSSOM, never a style attribute (style-src-attr 'none').
  var topbar = query(".direct-topbar");
  if (topbar && window.ResizeObserver) {
    new ResizeObserver(function () {
      document.body.style.setProperty(
        "--direct-topbar-h",
        topbar.getBoundingClientRect().height + "px"
      );
    }).observe(topbar, { box: "border-box" });
  }

  // The section names ship hidden (page.html must not be restructured);
  // each one moves into the band it names.
  document
    .querySelectorAll(".direct-section-names [data-kind]")
    .forEach(function (name) {
      var band = document.querySelector(
        'section[data-kind="' + name.dataset.kind + '"]'
      );
      if (!band) return;
      name.className = "direct-section-name";
      band.insertBefore(name, band.firstChild);
    });

  // The disabled Vaihda kuva pill sits under the portrait circle, as a
  // sibling — the circle itself is a centred flex column of its own.
  var portrait = query(".portrait");
  if (portrait) {
    portrait.parentNode.insertBefore(portraitPill, portrait.nextSibling);
  }

  /* ---- state ---- */

  var working = {}; // section id -> the payload as edited
  var lastSaved = {}; // section id -> the payload as the server has it
  var kinds = {};

  sections.forEach(function (section) {
    working[section.id] = deepCopy(section.payload);
    lastSaved[section.id] = deepCopy(section.payload);
    kinds[section.id] = section.kind;
  });

  var fields = [];
  var active = null;

  function isDirty() {
    return sections.some(function (section) {
      return (
        JSON.stringify(working[section.id]) !==
        JSON.stringify(lastSaved[section.id])
      );
    });
  }

  function changedFieldCount() {
    var count = 0;
    fields.forEach(function (field) {
      if (working[field.sid][field.name] !== lastSaved[field.sid][field.name]) {
        count++;
      }
    });
    return count;
  }

  function updateChanges() {
    var count = changedFieldCount();
    changesCount.textContent = String(count);
    changes.hidden = count === 0;
    autosave.hidden = count === 0;
  }

  /* ---- the floating field chrome ---- */

  function placeChrome(element) {
    var rect = element.getBoundingClientRect();
    var top = rect.top + window.pageYOffset;
    var left = rect.left + window.pageXOffset;
    tag.style.top = top - tag.offsetHeight - 4 + "px";
    tag.style.left = left + "px";
    if (!counter.hidden) {
      counter.style.top = top + rect.height + 4 + "px";
      counter.style.left = left + rect.width - counter.offsetWidth + "px";
    }
    var toolbarTop = top + rect.height + (counter.hidden ? 6 : 28);
    toolbar.style.top = toolbarTop + "px";
    toolbar.style.left = left + "px";
  }

  function commandButtons() {
    return toolbar.querySelectorAll(".direct-command");
  }

  function updateCounter(field) {
    if (!field.descriptor.cap) {
      counter.hidden = true;
      return;
    }
    counter.hidden = false;
    counterValue.textContent =
      field.read().length + " / " + field.descriptor.cap;
  }

  function activate(field) {
    if (active && active !== field) active.element.classList.remove("direct-active");
    active = field;
    field.element.classList.add("direct-active");
    tag.textContent = (LABELS[field.kind][field.name] || field.name).toUpperCase();
    tag.hidden = false;
    updateCounter(field);
    // Rule D: B / I / Linkki are functional on rich fields only, and say
    // so when they are not, rather than quietly doing nothing.
    commandButtons().forEach(function (button) {
      button.disabled = !field.rich;
      button.title = field.rich ? button.dataset.title : PLAIN_ONLY_TITLE;
    });
    toolbar.hidden = false;
    placeChrome(field.element);
  }

  function deactivate(field) {
    if (active !== field) return;
    field.element.classList.remove("direct-active");
    active = null;
    tag.hidden = true;
    counter.hidden = true;
    toolbar.hidden = true;
  }

  function reposition() {
    if (active) placeChrome(active.element);
  }

  window.addEventListener("scroll", reposition, true);
  window.addEventListener("resize", reposition);

  /* ---- binding ---- */

  function placeCaretAtEnd(element) {
    var range = document.createRange();
    range.selectNodeContents(element);
    range.collapse(false);
    var selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  }

  function bindPlain(field) {
    var element = field.element;
    element.contentEditable = "true";

    var undoStack = window.createUndoStack(
      function () {
        return element.textContent;
      },
      function (text) {
        element.textContent = text;
        placeCaretAtEnd(element);
      }
    );

    function commit() {
      var text = element.textContent;
      var cap = field.descriptor.cap;
      if (cap && text.length > cap) {
        // The cap is the schema's (app/fields.py) and the server rejects
        // an over-cap payload outright, so stopping input here is the
        // affordance, not the enforcement.
        text = text.slice(0, cap);
        element.textContent = text;
        placeCaretAtEnd(element);
      }
      working[field.sid][field.name] = text;
      if (active === field) updateCounter(field);
      updateChanges();
    }

    element.addEventListener("input", function () {
      undoStack.record();
      commit();
    });

    // Plain fields are one line: Enter in a contenteditable inserts a
    // div or a br that textContent flattens unpredictably, and the
    // stored value is a single line of text either way.
    element.addEventListener("keydown", function (event) {
      if (event.key === "Enter") event.preventDefault();
    });

    // Paste is text only, and truncated like typed input.
    element.addEventListener("paste", function (event) {
      var data = event.clipboardData;
      if (!data) return;
      event.preventDefault();
      var text = data.getData("text/plain").replace(/\s*\r?\n\s*/g, " ");
      document.execCommand("insertText", false, text);
      undoStack.record();
      commit();
    });

    field.read = function () {
      return element.textContent;
    };
    field.undo = function () {
      if (undoStack.undo()) commit();
    };
  }

  function bindRich(field) {
    var element = field.element;
    var editor = window.createRichEditor(null, {
      editable: element,
      toolbar: false,
      onInput: function () {
        working[field.sid][field.name] = editor.getHTML();
        if (active === field) updateCounter(field);
        updateChanges();
      }
    });
    field.editor = editor;
    field.read = function () {
      return element.textContent;
    };
    field.undo = function () {
      editor.undo();
    };
  }

  document.querySelectorAll("[data-field]").forEach(function (element) {
    var sid = Number(element.getAttribute("data-section"));
    var name = element.getAttribute("data-field");
    var kind = kinds[sid];
    if (!kind) return;
    var descriptor = (FIELDS[kind] || {})[name];
    if (!descriptor) return;

    var field = {
      element: element,
      sid: sid,
      kind: kind,
      name: name,
      descriptor: descriptor,
      rich: descriptor.type === "rich"
    };

    if (field.rich) {
      bindRich(field);
    } else {
      bindPlain(field);
    }

    var tagName = element.tagName.toLowerCase();
    if (tagName === "a" || tagName === "button") {
      // The element is an editing host now, not a control: say so, or
      // assistive tech announces a button whose content happens to be
      // editable. (Not spec-asserted; cheap and true.)
      element.setAttribute("role", "textbox");
      element.setAttribute("aria-multiline", field.rich ? "true" : "false");
    }
    if (tagName === "a") {
      // Links are draggable by default, which turns a drag-select across
      // the label into a link drag. (The in-page jump is suppressed by
      // the document-level click rule below, with every other click.)
      element.draggable = false;
    }

    element.addEventListener("focus", function () {
      activate(field);
    });
    element.addEventListener("blur", function () {
      deactivate(field);
    });

    fields.push(field);
  });

  /* In edit mode a click on a bound field means "edit me" and nothing
   * else — it must not also fire whatever that element does on the
   * public page. LLM-COP-3 opens the contact dialog from .cta-contact,
   * which is hero.contact_label; the dialog's backdrop then swallows
   * pointer events and editing stops dead.
   *
   * This is one delegated listener on the document in the CAPTURE
   * phase, deliberately, not a listener per element: contact_dialog.html
   * is included before this script, so it registers on the element
   * first, and listeners on one node run in registration order whatever
   * their capture flag — an element-level listener could never beat it,
   * and stopImmediatePropagation from a handler that runs second cannot
   * undo what already ran. Capturing on an ancestor runs before the
   * event reaches the target at all, so the rule holds however page.html
   * later orders its includes.
   *
   * Focus and caret placement come from mousedown, which is untouched,
   * so the field still activates and the toolbar still appears. Only
   * bound fields are suppressed: the header's own Ota yhteyttä carries
   * no data-field, so it keeps opening the dialog in edit mode too.
   */
  document.addEventListener(
    "click",
    function (event) {
      var target = event.target;
      if (!target || !target.closest || !target.closest("[data-field]")) return;
      event.preventDefault();
      event.stopPropagation();
    },
    true
  );

  /* ---- toolbar ---- */

  commandButtons().forEach(function (button) {
    button.dataset.title = button.title;
    button.addEventListener("mousedown", function (event) {
      // mousedown, so the selection inside the field survives the click.
      event.preventDefault();
      var field = active;
      if (!field || !field.rich) return;
      if (button.dataset.command === "link") {
        var url = window.prompt("Linkin osoite", "https://");
        if (!url) return;
        // One call, one undo step: the editor owns the command, the
        // normalize and the undo bookkeeping. Its onInput writes the
        // value back and updates the change count.
        field.editor.link(url);
      } else {
        field.editor.exec(button.dataset.command);
      }
    });
  });

  query(".direct-undo").addEventListener("mousedown", function (event) {
    event.preventDefault();
    if (active) active.undo();
  });

  /* ---- saving ---- */

  function showSavedTime(savedAt) {
    var when = new Date(savedAt * 1000);
    savedTime.textContent =
      when.getHours() + "." + ("0" + when.getMinutes()).slice(-2);
  }

  // One dropped connection fails every dirty section at once, so a note
  // that replaces itself would report one unattributed failure for all
  // of them. Messages accumulate within a single saveDrafts() run and
  // each carries the section it belongs to.
  function showMessages(messages) {
    errorNote.textContent = messages.join(" · ");
    errorNote.hidden = messages.length === 0;
  }

  function sectionMessages(section, errors) {
    var where = NAMES[section.kind] || section.kind;
    return Object.keys(errors).map(function (name) {
      var label = (LABELS[section.kind] || {})[name] || name;
      return where + " — " + label + ": " + errors[name];
    });
  }

  function saveDrafts() {
    var messages = [];
    showMessages(messages);

    function fail(section, errors) {
      messages = messages.concat(sectionMessages(section, errors));
      showMessages(messages);
    }

    var dirty = sections.filter(function (section) {
      return (
        JSON.stringify(working[section.id]) !==
        JSON.stringify(lastSaved[section.id])
      );
    });
    var ok = true;
    return Promise.all(
      dirty.map(function (section) {
        // Snapshot BEFORE the request: this is the payload that gets
        // sent and, on success, the exact bytes that become the saved
        // baseline. Re-reading working[] when the response lands would
        // fold in whatever was typed during the flight — the counter
        // would clear and beforeunload disarm for characters the server
        // never received. edit.js:93 takes the same snapshot.
        //
        // The whole payload, because the route validates the whole
        // payload — the same contract the side panel saves under.
        var payload = deepCopy(working[section.id]);
        return fetch("/api/sections/" + section.id + "/draft", {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json"
          },
          body: JSON.stringify(payload)
        }).then(function (response) {
          if (response.status === 401) {
            window.location = "/yllapito";
            ok = false;
            return null;
          }
          // A 500 answers HTML, so parsing it rejects; without this the
          // whole save would reject unhandled and the owner would see
          // nothing at all happen.
          return response.json().catch(function () {
            return null;
          }).then(function (data) {
            if (!response.ok || data === null) {
              fail(section, (data && data.errors) || {
                tallennus: "tallennus epäonnistui (" + response.status + ")"
              });
              ok = false;
              return null;
            }
            // The snapshot that was sent — never a fresh read.
            lastSaved[section.id] = payload;
            return data.saved_at;
          });
        }, function () {
          // Attached to the fetch ALONE, not to the chain above, so the
          // "yhteysvirhe" label is honest by construction: only a
          // request that never completed can land here. A dropped
          // connection never reaches the response handler, and without
          // this the per-section promise rejects, Promise.all with it,
          // and it escapes both button handlers.
          fail(section, { tallennus: "tallennus epäonnistui (yhteysvirhe)" });
          ok = false;
          return null;
        }).catch(function () {
          // Safety net for anything thrown by the handlers themselves,
          // so a bug up there can still never reject out of Promise.all
          // and silently abort a publish. Deliberately unlabelled: this
          // is not known to be reachable.
          fail(section, { tallennus: "tallennus epäonnistui" });
          ok = false;
          return null;
        });
      })
    ).then(function (times) {
      var stamps = times.filter(function (value) {
        return typeof value === "number";
      });
      if (stamps.length) showSavedTime(Math.max.apply(null, stamps));
      updateChanges();
      return ok;
    });
  }

  // One queue for the page, not one per button: the invariant is per
  // section id and both buttons write the same rows. saveDrafts reads
  // working[] and lastSaved[] in its own body, so a run that waits
  // recomputes its dirty set when it starts — a queued save with nothing
  // left to send issues no request.
  var saveQueue = window.createSaveQueue();

  function queueSave() {
    return saveQueue.add(saveDrafts);
  }

  // Queued, a synchronous throw inside saveDrafts — the JSON.stringify in
  // the dirty filter, the deepCopy snapshot — stops being an uncaught
  // exception out of the click handler and becomes a rejected run promise
  // instead. Left unchained that is worse than what it replaced: the
  // click does nothing and says nothing. Deliberately unlabelled, like
  // the safety net inside the run: this is not known to be reachable.
  function reportSaveFailure() {
    showMessages(["tallennus epäonnistui"]);
  }

  query(".direct-tallenna").addEventListener("click", function () {
    queueSave().catch(reportSaveFailure);
  });

  query(".direct-julkaise").addEventListener("click", function () {
    queueSave().then(function (ok) {
      if (!ok) return;
      return fetch("/api/publish", {
        method: "POST",
        headers: { "Accept": "application/json" }
      }).then(function (response) {
        if (response.status === 401) {
          window.location = "/yllapito";
          return;
        }
        if (!response.ok) {
          // Reloading here would hand the owner a clean page and an
          // empty badge while the public site still shows the old copy
          // — a positive claim of success on a failure. Say what
          // happened and leave the page alone.
          showMessages([
            "julkaisu epäonnistui (" + response.status + ")"
          ]);
          return;
        }
        window.location.reload();
      }, function () {
        // The publish fetch needs its own rejection handler: with
        // nothing dirty, saveDrafts resolves ok === true without
        // issuing a request, so the save-side handlers are never
        // involved and this is the only thing standing between a
        // dropped connection and a click that visibly does nothing.
        showMessages(["julkaisu epäonnistui (yhteysvirhe)"]);
      });
    }).catch(reportSaveFailure);
  });

  query(".direct-hylkaa").addEventListener("click", function () {
    if (!window.confirm("Hylätäänkö tallentamattomat muutokset?")) return;
    // The server's drafts are the truth and local edits were never
    // persisted, so a reload is exactly "re-fetch drafts, drop edits".
    unguard();
    window.location.reload();
  });

  query(".direct-poistu").addEventListener("click", function () {
    if (
      isDirty() &&
      !window.confirm("Sinulla on tallentamattomia muutoksia. Poistutaanko?")
    ) {
      return;
    }
    unguard();
    window.location = "/";
  });

  function guard(event) {
    if (!isDirty()) return;
    event.preventDefault();
    event.returnValue = "";
    return "";
  }

  function unguard() {
    window.removeEventListener("beforeunload", guard);
  }

  window.addEventListener("beforeunload", guard);

  updateChanges();
})();
