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
 *
 * Elements and sections move on the page too (LLM-COP-127): an element by
 * its grip, a section by the handle in its name chip, with the side
 * panel's own list operations (blocks-panel.js, loaded first). A drop
 * saves and then reloads; see "moving elements and sections" below.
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

  /* ---- moving elements and sections on the page (LLM-COP-127) ----
   *
   * An element is moved by its grip, a button at its left edge shown on
   * hover and focus; a section by the handle in its name chip. Only the
   * grip and the handle start a drag, so a press in the text is still a
   * text selection. Pointer events, so mouse, pen and touch take one path;
   * every position is written through CSSOM.
   *
   * Only a block added with + Lisää crosses sections (LLM-COP-117 Q1): a
   * built-in element moves within its own, and over another section that
   * section is dimmed and says why. The list changes are the side panel's
   * own pure operations (blocks-panel.js: moveTo, takeOut, putIn).
   *
   * A drop saves, then reloads. The server draws an untouched section, a
   * block list and V2's alternating sides differently from anything moving
   * nodes here could show, so the page is drawn again by the server. Every
   * dirty draft goes first, the moved one with it: in one PUT
   * /api/sections/drafts when two or more sections are dirty (a move
   * between sections always is), else the one PUT the Tallenna button
   * makes; then, for a section, PUT /api/sections/order with every id,
   * hidden ones in their slots — the order is live at once, as the Osiot
   * list's is. A refusal reloads nothing: the move is undone in the working
   * copy, the typed text stays, and the publish bar says what stayed put.
   * One move at a time, queued behind any save on the wire.
   */

  var ORDER = bootstrap.order;
  var ELEMENTS = bootstrap.elements;
  var DEFAULT_ORDER = bootstrap.default_order;
  var lists = window.createBlocksPanel;
  var TYPE_WORDS = lists.typeWords;
  var PINNED = "section_label";
  var AFTER_MOVE = "direct-edit-after-move";
  var EDGE = 48;

  var savingNote = query(".direct-saving");
  var publishbar = query(".direct-publishbar");

  var sectionById = {};
  sections.forEach(function (section) {
    sectionById[section.id] = section;
  });

  function el(tag, className, text) {
    var node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function sidOf(band) {
    return Number(band.getAttribute("data-section"));
  }

  // The bands drawn on the page, in page order.
  function bands() {
    return Array.prototype.filter.call(
      document.querySelectorAll("section[data-kind][data-section]"),
      function (band) {
        return Boolean(sectionById[sidOf(band)]);
      }
    );
  }

  function bandOf(sid) {
    return bands().filter(function (band) {
      return sidOf(band) === sid;
    })[0] || null;
  }

  function shown(element) {
    return element.getClientRects().length > 0;
  }

  // An untouched section's built-in elements: those bound in place
  // (data-field) and the lists and notice the built-in body marks with
  // data-element in direct mode only (app/templates/page.html), in page
  // order, each once.
  function builtInNodes(sid) {
    var band = bandOf(sid);
    if (!band) return [];
    var kind = kinds[sid];
    var seen = {};
    return Array.prototype.filter.call(
      band.querySelectorAll('[data-field][data-section="' + sid + '"], [data-element]'),
      function (element) {
        var name = element.getAttribute("data-field") || element.getAttribute("data-element");
        if ((ELEMENTS[kind] || []).indexOf(name) === -1 || seen[name]) return false;
        seen[name] = true;
        return true;
      }
    );
  }

  function nameOf(element) {
    return element.getAttribute("data-field") || element.getAttribute("data-element");
  }

  // The columns a section's shown elements are drawn in, each read top
  // to bottom. Columns are found in page (HTML) order: an element that
  // starts above the one before it, and right of the column so far, begins
  // a new one (V2's untouched contact card draws its text on the left and
  // its button, phone and email on the right). Only then is each column put
  // in the order it is drawn, by box top, side by side by left: V2's
  // untouched hero draws its title above its kicker, and on a phone its
  // facts above its intro (style-v2.css, `order`), so there page order is
  // not what the owner sees. The one drawn order the line, the first list
  // and the grip's menu all read.
  function drawnColumns(list) {
    var columns = [];
    list.forEach(function (entry) {
      var box = entry.element.getBoundingClientRect();
      var column = columns[columns.length - 1];
      var prior = column && column.boxes[column.boxes.length - 1];
      if (!column || (box.top < prior.top - 4 && box.left >= column.right - 4)) {
        column = { entries: [], boxes: [], left: Infinity, right: -Infinity };
        columns.push(column);
      }
      column.entries.push(entry);
      column.boxes.push(box);
      column.left = Math.min(column.left, box.left);
      column.right = Math.max(column.right, box.right);
    });
    columns.forEach(function (column) {
      var items = column.entries.map(function (entry, at) {
        return { entry: entry, box: column.boxes[at], at: at };
      });
      items.sort(function (a, b) {
        if (Math.abs(a.box.top - b.box.top) > 4) return a.box.top - b.box.top;
        return a.box.left - b.box.left || a.at - b.at;
      });
      column.entries = items.map(function (item) {
        return item.entry;
      });
      column.boxes = items.map(function (item) {
        return item.box;
      });
    });
    return columns;
  }

  function drawnOrder(list) {
    return drawnColumns(list).reduce(function (all, column) {
      return all.concat(column.entries);
    }, []);
  }

  // The list an untouched section's first move writes is the order the
  // page draws it in, not the kind's DEFAULT_ORDER nor the HTML order: V2's
  // built-in contact card draws the caveat and its button before phone and
  // email (page_v2.html), and V2's hero draws its title above its kicker
  // (and, on a phone, its facts above its intro), so a move counted in
  // either moved something other than what the owner saw. Each shown
  // element takes, in drawn order, one of the slots the shown elements hold
  // in DEFAULT_ORDER; an element that draws nothing (the other width's
  // intro), and the pinned label, keep their own. Read again when a move
  // starts, so the first move keeps the drawn order of the width it is made
  // on (LLM-COP-140 Q1).
  var PAGE_ORDER = {};
  function readPageOrder() {
    Object.keys(DEFAULT_ORDER).forEach(function (kind) {
      PAGE_ORDER[kind] = DEFAULT_ORDER[kind].slice();
    });
    sections.forEach(function (section) {
      if (Array.isArray(section.payload.blocks)) return;
      var defaults = DEFAULT_ORDER[section.kind] || [];
      var nodes = builtInNodes(section.id).filter(function (element) {
        var name = nameOf(element);
        return name !== PINNED && defaults.indexOf(name) !== -1 && shown(element);
      });
      var drawn = drawnOrder(nodes.map(function (element) {
        return { element: element };
      })).map(function (item) {
        return nameOf(item.element);
      });
      var slots = drawn.map(function (name) {
        return defaults.indexOf(name);
      }).sort(function (a, b) {
        return a - b;
      });
      var order = defaults.slice();
      slots.forEach(function (slot, at) {
        order[slot] = drawn[at];
      });
      PAGE_ORDER[section.kind] = order;
    });
  }
  readPageOrder();

  // The elements a section draws that can move, in page order, each with
  // its index in the section's list. A section with a list marks each drawn
  // block with data-block (app/templates/_blocks.html); an untouched one
  // draws its built-in body, whose elements are counted in PAGE_ORDER, the
  // list its first move writes, in drawn order. The section label never
  // moves, and an element that draws nothing is not here: it moves only in
  // the side panel.
  function entriesOf(sid) {
    if (!bandOf(sid)) return [];
    var kind = kinds[sid];
    var stored = sectionById[sid].payload.blocks;
    var listed = Array.isArray(stored);
    var nodes = listed ? bandOf(sid).querySelectorAll("[data-block]") : builtInNodes(sid);
    var seen = {};
    var found = [];
    Array.prototype.forEach.call(nodes, function (element) {
      var index;
      var block;
      if (listed) {
        index = Number(element.getAttribute("data-block"));
        block = stored[index];
      } else {
        var name = nameOf(element);
        index = (PAGE_ORDER[kind] || []).indexOf(name);
        block = { type: "field", name: name };
      }
      if (!block || index < 0 || seen[index]) return;
      if (block.type === "field" && block.name === PINNED) return;
      seen[index] = true;
      found.push({ sid: sid, index: index, block: block, element: element });
    });
    return found;
  }

  function crosses(entry) {
    return entry.block.type !== "field";
  }

  function labelOf(entry) {
    var block = entry.block;
    if (block.type === "field") {
      // The notice's text is labelled under its own key, notice_text.
      var own = LABELS[kinds[entry.sid]] || {};
      return own[block.name] || own[block.name + "_text"] || block.name;
    }
    return TYPE_WORDS[block.type] || block.type;
  }

  /* -- placing a node: viewport coordinates into its containing block -- */

  function placeAt(node, left, top) {
    var parent = node.offsetParent;
    var base = { left: 0, top: 0 };
    if (parent && (parent !== document.body ||
        window.getComputedStyle(parent).position !== "static")) {
      var box = parent.getBoundingClientRect();
      base.left = box.left + parent.clientLeft - parent.scrollLeft;
      base.top = box.top + parent.clientTop - parent.scrollTop;
    } else {
      base.left = -window.pageXOffset;
      base.top = -window.pageYOffset;
    }
    node.style.left = left - base.left + "px";
    node.style.top = top - base.top + "px";
  }

  // The drag's furniture is position: fixed, placed in viewport terms.
  function placeFixed(node, left, top) {
    node.style.left = left + "px";
    node.style.top = top + "px";
  }

  /* -- the grips -- */

  var entries = [];

  // When a move starts, the first list is read again at the width it is
  // made on, and an untouched section's grips take their index from it.
  function readDrawnOrder() {
    readPageOrder();
    entries.forEach(function (entry) {
      if (Array.isArray(sectionById[entry.sid].payload.blocks)) return;
      entry.index = (PAGE_ORDER[kinds[entry.sid]] || []).indexOf(entry.block.name);
    });
  }

  function placeGrip(entry) {
    var visible = shown(entry.element);
    entry.grip.hidden = !visible;
    if (!visible) return;
    var box = entry.element.getBoundingClientRect();
    // Outside the text at its left edge; on a narrow screen, where that
    // is off the page, over the edge instead.
    placeAt(entry.grip, Math.max(2, box.left - entry.grip.offsetWidth - 8), box.top + 2);
  }

  var placing = null;
  function placeGrips() {
    if (placing) return;
    placing = window.requestAnimationFrame(function () {
      placing = null;
      entries.forEach(placeGrip);
    });
  }

  bands().forEach(function (band) {
    var sid = sidOf(band);
    var found = entriesOf(sid);
    if (!found.length) return;
    // One set per band, right after its name chip, so the grips come in
    // the tab order with their section; it is out of the band's flow.
    var set = el("div", "direct-grip-set");
    var chip = band.querySelector(".direct-section-name");
    band.insertBefore(set, chip ? chip.nextSibling : band.firstChild);
    found.forEach(function (entry) {
      var grip = el("button", "direct-grip");
      grip.type = "button";
      grip.title = "Vedä siirtääksesi, tai paina avataksesi valikon";
      grip.setAttribute("aria-label", "Siirrä: " + labelOf(entry));
      grip.setAttribute("aria-haspopup", "menu");
      grip.setAttribute("aria-expanded", "false");
      entry.grip = grip;
      set.appendChild(grip);
      entries.push(entry);
      grip.addEventListener("pointerdown", function (event) {
        startDrag(event, { entry: entry });
      });
      grip.addEventListener("click", function () {
        if (suppressClick) return;
        var wasOpen = openMenu && openMenu.entry === entry;
        closeMenu(false);
        if (!wasOpen) showMenu(entry);
      });
      grip.addEventListener("focus", function () {
        placeGrip(entry);
      });
    });
  });

  entries.forEach(placeGrip);
  window.addEventListener("resize", placeGrips);
  window.addEventListener("load", placeGrips);
  if (window.ResizeObserver) {
    // Typing, a font arriving or a picture loading moves what follows.
    new ResizeObserver(placeGrips).observe(document.body);
  }
  document.addEventListener("input", placeGrips);

  // A grip shows while the pointer is over its element or over itself,
  // and a moment after it leaves, so the pointer can reach it.
  var hovered = null;
  var hideTimer = null;

  function entryAt(node) {
    for (var i = 0; i < entries.length; i++) {
      if (entries[i].grip === node || entries[i].element.contains(node)) {
        return entries[i];
      }
    }
    return null;
  }

  document.addEventListener("pointerover", function (event) {
    if (dragging) return;
    var entry = entryAt(event.target);
    window.clearTimeout(hideTimer);
    if (entry) {
      if (hovered && hovered !== entry) hovered.grip.classList.remove("direct-grip-shown");
      hovered = entry;
      placeGrip(entry);
      entry.grip.classList.add("direct-grip-shown");
      return;
    }
    hideTimer = window.setTimeout(function () {
      if (hovered) hovered.grip.classList.remove("direct-grip-shown");
      hovered = null;
    }, 400);
  });

  /* -- the grip's menu: the keyboard and touch way to move an element -- */

  var openMenu = null;

  function closeMenu(refocus) {
    if (!openMenu) return;
    var grip = openMenu.entry.grip;
    openMenu.menu.remove();
    grip.setAttribute("aria-expanded", "false");
    openMenu = null;
    if (refocus) grip.focus();
  }

  function placeMenu() {
    if (!openMenu) return;
    var grip = openMenu.entry.grip.getBoundingClientRect();
    var menu = openMenu.menu;
    var left = grip.right + 8;
    if (left + menu.offsetWidth > window.innerWidth - 8) {
      left = Math.max(8, grip.left - menu.offsetWidth - 8);
    }
    var bottom = publishbar ? publishbar.getBoundingClientRect().top : window.innerHeight;
    var top = Math.min(grip.top, bottom - menu.offsetHeight - 8);
    placeFixed(menu, left, Math.max(8, top));
  }

  function menuItem(menu, text, enabled, choose) {
    var item = el("button", "direct-grip-menu-item", text);
    item.type = "button";
    item.setAttribute("role", "menuitem");
    item.disabled = !enabled;
    item.addEventListener("click", function () {
      // The focus goes back to the grip first: a refused move leaves the
      // owner where they were, and a move that lands reloads anyway.
      closeMenu(true);
      choose();
    });
    menu.appendChild(item);
    return item;
  }

  function showMenu(entry) {
    readDrawnOrder();
    var own = drawnOrder(entries.filter(function (other) {
      return other.sid === entry.sid && shown(other.element);
    }));
    var at = own.indexOf(entry);
    var menu = el("div", "direct-grip-menu");
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", labelOf(entry));
    menuItem(menu, "Ylös", at > 0, function () {
      moveWithin(entry, own[at - 1].index, true);
    });
    menuItem(menu, "Alas", at !== -1 && at < own.length - 1, function () {
      moveWithin(entry, own[at + 1].index + 1, true);
    });
    if (crosses(entry)) {
      menu.appendChild(el("div", "direct-grip-menu-rule"));
      menu.appendChild(el("div", "direct-grip-menu-title", "Siirrä osioon"));
      bands().forEach(function (band) {
        var sid = sidOf(band);
        if (sid === entry.sid) return;
        menuItem(menu, NAMES[kinds[sid]] || kinds[sid], true, function () {
          moveAcross(entry, sid, true);
        });
      });
    }
    // Up and down walk the choices; Escape gives the focus back; Tab
    // leaves the menu, which closes it.
    menu.addEventListener("keydown", function (event) {
      var items = Array.prototype.filter.call(
        menu.querySelectorAll(".direct-grip-menu-item"),
        function (item) {
          return !item.disabled;
        }
      );
      var now = items.indexOf(document.activeElement);
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        var step = event.key === "ArrowDown" ? 1 : -1;
        var next = items[(now + step + items.length) % items.length];
        if (next) next.focus({ preventScroll: true });
      } else if (event.key === "Escape") {
        event.preventDefault();
        closeMenu(true);
      } else if (event.key === "Tab") {
        closeMenu(false);
      }
    });
    document.body.appendChild(menu);
    openMenu = { entry: entry, menu: menu };
    entry.grip.setAttribute("aria-expanded", "true");
    placeMenu();
    var first = menu.querySelector(".direct-grip-menu-item:not(:disabled)");
    if (first) first.focus({ preventScroll: true });
  }

  document.addEventListener(
    "pointerdown",
    function (event) {
      if (!openMenu) return;
      if (openMenu.menu.contains(event.target) || openMenu.entry.grip === event.target) return;
      closeMenu(false);
    },
    true
  );
  window.addEventListener("scroll", placeMenu, true);
  window.addEventListener("resize", placeMenu);

  /* -- the section handles: drag, or ArrowUp / ArrowDown -- */

  document.querySelectorAll(".direct-section-handle").forEach(function (handle) {
    var band = handle.closest("section[data-kind][data-section]");
    if (!band || !sectionById[sidOf(band)]) return;
    var sid = sidOf(band);
    handle.addEventListener("pointerdown", function (event) {
      startDrag(event, { band: band, sid: sid });
    });
    handle.addEventListener("keydown", function (event) {
      if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
      event.preventDefault();
      var shownBands = bands();
      var at = shownBands.indexOf(band);
      if (event.key === "ArrowUp" && at > 0) {
        moveSection(sid, sidOf(shownBands[at - 1]), null, true);
      } else if (event.key === "ArrowDown" && at < shownBands.length - 1) {
        moveSection(sid, null, sidOf(shownBands[at + 1]), true);
      }
    });
  });

  /* -- the drag -- */

  var dragging = null;
  var suppressClick = false;

  // The band whose own pixels are under the point, or null. Hit-tested,
  // not read off the bands' boxes: a band scrolled under the top bar, the
  // publish bar or the sticky public header is not under the point, and
  // the drag's own furniture takes no pointer events.
  function bandAt(x, y) {
    var hit = document.elementFromPoint(x, y);
    var band = hit && hit.closest("section[data-kind][data-section]");
    return band && sectionById[sidOf(band)] ? band : null;
  }

  function ghostFor(drag) {
    var ghost = el("div", "direct-ghost");
    ghost.appendChild(el("span", "direct-ghost-grip"));
    var body = el("div", "direct-ghost-body");
    if (drag.entry) {
      // A copy of what is moved, without its bindings or its edit marks.
      var copy = drag.entry.element.cloneNode(true);
      [copy].concat(Array.prototype.slice.call(copy.querySelectorAll("*"))).forEach(function (node) {
        Array.prototype.slice.call(node.attributes).forEach(function (attribute) {
          if (/^(id|data-|contenteditable|role|aria-|tabindex|href)/.test(attribute.name)) {
            node.removeAttribute(attribute.name);
          }
        });
        node.classList.remove("direct-active", "direct-drag-origin");
      });
      body.appendChild(copy);
    } else {
      ghost.classList.add("direct-ghost-section");
      body.appendChild(el("span", "direct-ghost-name", NAMES[kinds[drag.sid]] || kinds[drag.sid]));
      var first = drag.band.querySelector('[data-field]:not([data-field="section_label"])');
      var text = first ? first.textContent.replace(/\s+/g, " ").trim() : "";
      if (text.length > 80) text = text.slice(0, 79) + "…";
      if (text) body.appendChild(el("span", "direct-ghost-title", text));
    }
    ghost.appendChild(body);
    ghost.appendChild(el("span", "direct-ghost-mark", "⊘"));
    document.body.appendChild(ghost);
    return ghost;
  }

  function beginDrag(drag) {
    drag.started = true;
    suppressClick = true;
    closeMenu(false);
    if (hovered) hovered.grip.classList.remove("direct-grip-shown");
    document.body.classList.add("direct-dragging");
    drag.ghost = ghostFor(drag);
    drag.line = el("div", "direct-insert-line");
    drag.line.hidden = true;
    document.body.appendChild(drag.line);
    drag.marks = [];
    if (drag.entry) {
      readDrawnOrder();
      drag.entry.element.classList.add("direct-drag-origin");
      if (crosses(drag.entry)) {
        // A section that draws no element still takes the block: it shows
        // where while the block is in the air.
        bands().forEach(function (band) {
          var sid = sidOf(band);
          if (sid === drag.entry.sid || entriesOf(sid).length) return;
          band.classList.add("direct-drop-empty");
          var zone = el("div", "direct-drop-zone", "Pudota lohko tähän");
          document.body.appendChild(zone);
          drag.zones.push({ band: band, zone: zone });
        });
      }
    } else {
      drag.band.classList.add("direct-section-dragging");
    }
  }

  function unmark(drag) {
    if (drag.over) {
      drag.over.classList.remove("direct-drop-target", "direct-drop-refused");
      drag.over = null;
    }
    drag.marks.forEach(function (node) {
      node.remove();
    });
    drag.marks = [];
    drag.ghost.classList.remove("direct-ghost-refused");
  }

  function markOver(drag, band) {
    if (drag.over === band) return;
    unmark(drag);
    if (!band) return;
    drag.over = band;
    var sid = sidOf(band);
    if (crosses(drag.entry)) {
      band.classList.add("direct-drop-target");
      if (entriesOf(sid).length) {
        var pill = el("span", "direct-drop-pill", "Siirrä tänne");
        document.body.appendChild(pill);
        drag.marks.push(pill);
      }
    } else {
      band.classList.add("direct-drop-refused");
      var note = el("span", "direct-refused-note");
      note.appendChild(el("span", "direct-refused-mark", "⊘"));
      note.appendChild(document.createTextNode("Vain uudet lohkot voi siirtää toiseen osioon"));
      document.body.appendChild(note);
      drag.marks.push(note);
      drag.ghost.classList.add("direct-ghost-refused");
    }
  }

  function showLine(drag, left, top, width, height) {
    drag.line.hidden = false;
    drag.line.classList.toggle("direct-insert-line-vertical", height > width);
    placeFixed(drag.line, left, top);
    drag.line.style.width = width + "px";
    drag.line.style.height = height + "px";
  }

  // The gap the point is over among a section's drawn elements, as the
  // index the element would go before (one past the last after the last),
  // with the line drawn there. The elements are read in drawn order
  // (drawnColumns): the column is the one under the point, or the nearest
  // across. Inside it, elements side by side (a button row) are a row, and
  // inside a row the gap is read across.
  function gapAt(drag, list, x, y) {
    var columns = drawnColumns(list);
    var near = columns[0];
    var nearest = Infinity;
    columns.forEach(function (column) {
      var off = x < column.left ? column.left - x : x > column.right ? x - column.right : 0;
      if (off < nearest) {
        nearest = off;
        near = column;
      }
    });
    var rows = [];
    near.entries.forEach(function (entry, at) {
      var box = near.boxes[at];
      var row = rows[rows.length - 1];
      var prior = row && row.items[row.items.length - 1].box;
      if (row && box.top < row.bottom - 4 && box.left >= prior.right - 4) {
        row.items.push({ entry: entry, box: box });
        row.top = Math.min(row.top, box.top);
        row.bottom = Math.max(row.bottom, box.bottom);
      } else {
        rows.push({ top: box.top, bottom: box.bottom, items: [{ entry: entry, box: box }] });
      }
    });
    var left = Infinity;
    var right = -Infinity;
    rows.forEach(function (row) {
      row.items.forEach(function (item) {
        left = Math.min(left, item.box.left);
        right = Math.max(right, item.box.right);
      });
    });
    function across(item, top) {
      showLine(drag, left, top - 5, right - left, 3);
      return item.entry.index;
    }
    function beside(item, x0) {
      showLine(drag, x0 - 6, item.box.top, 3, item.box.height);
    }
    for (var r = 0; r < rows.length; r++) {
      var row = rows[r];
      if (row.items.length === 1) {
        var only = row.items[0];
        if (y < (only.box.top + only.box.bottom) / 2) return across(only, only.box.top);
        continue;
      }
      if (y < row.top) return across(row.items[0], row.top);
      if (y <= row.bottom) {
        for (var i = 0; i < row.items.length; i++) {
          var item = row.items[i];
          if (x < (item.box.left + item.box.right) / 2) {
            beside(item, item.box.left);
            return item.entry.index;
          }
        }
        var end = row.items[row.items.length - 1];
        beside(end, end.box.right + 10);
        return end.entry.index + 1;
      }
    }
    var lastRow = rows[rows.length - 1];
    var last = lastRow.items[lastRow.items.length - 1];
    showLine(drag, left, lastRow.bottom + 4, right - left, 3);
    return last.entry.index + 1;
  }

  function trackBlock(drag) {
    var band = bandAt(drag.x, drag.y);
    var sid = band ? sidOf(band) : null;
    drag.drop = null;
    drag.line.hidden = true;
    if (!band) {
      markOver(drag, null);
    } else if (sid === drag.entry.sid) {
      markOver(drag, null);
      var list = entriesOf(sid).filter(function (entry) {
        return entry.index !== drag.entry.index && shown(entry.element);
      });
      if (list.length) {
        var gap = gapAt(drag, list, drag.x, drag.y);
        // A gap that leaves the drawn order as it is (either side of the
        // element, or beside the other width's hidden intro) is where it
        // already is: no line promises a move there, and a release writes
        // nothing.
        if (staysInPlace(drag.entry, gap)) {
          drag.line.hidden = true;
        } else {
          drag.drop = { within: gap };
        }
      }
    } else {
      markOver(drag, band);
      if (crosses(drag.entry)) drag.drop = { across: sid };
    }
    drag.zones.forEach(function (held) {
      var box = held.band.getBoundingClientRect();
      var narrow = box.width < 720;
      var left = box.left + (narrow ? 16 : box.width * 0.3);
      var width = narrow ? box.width - 32 : box.width * 0.53;
      held.zone.style.width = width + "px";
      held.zone.style.height = Math.max(64, Math.min(box.height - 96, 150)) + "px";
      placeFixed(held.zone, left, box.top + 56);
    });
    drag.marks.forEach(function (node) {
      var box = drag.over.getBoundingClientRect();
      if (node.classList.contains("direct-drop-pill")) {
        var top = Math.max(box.top + 14, (topbar ? topbar.getBoundingClientRect().bottom : 0) + 8);
        placeFixed(node, box.right - node.offsetWidth - 20, top);
      } else {
        // The reason sits above the ghost, never on what it points at.
        placeFixed(node, drag.x + 12, drag.y - node.offsetHeight - 10);
      }
    });
  }

  function trackSection(drag) {
    var shownBands = bands();
    var before = null;
    for (var i = 0; i < shownBands.length; i++) {
      var box = shownBands[i].getBoundingClientRect();
      if (drag.y < (box.top + box.bottom) / 2) {
        before = shownBands[i];
        break;
      }
    }
    var edge = before
      ? before.getBoundingClientRect().top
      : shownBands[shownBands.length - 1].getBoundingClientRect().bottom;
    showLine(drag, 0, edge - 2, document.documentElement.clientWidth, 3);
    drag.drop = { before: before };
  }

  function track(drag) {
    if (drag.entry) {
      trackBlock(drag);
    } else {
      trackSection(drag);
    }
    // Beside and below the point, so the line and the band it points at
    // stay in sight.
    placeFixed(drag.ghost, drag.x + 14, drag.y + 14);
  }

  // Near the top bar or the publish bar the page scrolls, a step on every
  // move and on every frame while the pointer is held there.
  function edgeSpeed(y) {
    var top = topbar ? topbar.getBoundingClientRect().bottom : 0;
    var bottom = publishbar ? publishbar.getBoundingClientRect().top : window.innerHeight;
    if (y > bottom - EDGE) return Math.min(40, Math.ceil(((y - bottom + EDGE) / EDGE) * 16) + 2);
    if (y < top + EDGE) return -Math.min(40, Math.ceil(((top + EDGE - y) / EDGE) * 16) + 2);
    return 0;
  }

  var autoscrollHint = null;

  function scrollStep(drag) {
    if (!drag.speed) return;
    window.scrollBy(0, drag.speed);
    track(drag);
  }

  function frame() {
    if (!dragging) return;
    dragging.raf = null;
    scrollStep(dragging);
    if (dragging && dragging.speed) dragging.raf = window.requestAnimationFrame(frame);
  }

  function onDragMove(event) {
    var drag = dragging;
    if (!drag || event.pointerId !== drag.pointerId) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (!drag.started) {
      if (Math.abs(drag.x - drag.x0) + Math.abs(drag.y - drag.y0) < 5) return;
      beginDrag(drag);
    }
    event.preventDefault();
    drag.speed = edgeSpeed(drag.y);
    if (drag.speed > 0 && !autoscrollHint) {
      autoscrollHint = el("div", "direct-autoscroll");
      autoscrollHint.setAttribute("aria-hidden", "true");
      document.body.appendChild(autoscrollHint);
      var barTop = publishbar ? publishbar.getBoundingClientRect().top : window.innerHeight;
      placeFixed(autoscrollHint, 0, barTop - autoscrollHint.offsetHeight);
    } else if (drag.speed <= 0 && autoscrollHint) {
      autoscrollHint.remove();
      autoscrollHint = null;
    }
    track(drag);
    if (drag.speed && !drag.raf) drag.raf = window.requestAnimationFrame(frame);
  }

  function onDragScroll() {
    if (dragging && dragging.started) track(dragging);
  }

  function endDrag(event, cancelled) {
    var drag = dragging;
    if (!drag || (event && event.pointerId !== drag.pointerId)) return;
    dragging = null;
    document.removeEventListener("pointermove", onDragMove);
    document.removeEventListener("pointerup", onDragUp);
    document.removeEventListener("pointercancel", onDragCancel);
    document.removeEventListener("keydown", onDragKey);
    window.removeEventListener("scroll", onDragScroll, true);
    if (drag.raf) window.cancelAnimationFrame(drag.raf);
    if (!drag.started) return;
    // The click a release over the grip fires is not a press of it.
    window.setTimeout(function () {
      suppressClick = false;
    }, 0);
    unmark(drag);
    drag.ghost.remove();
    drag.line.remove();
    drag.zones.forEach(function (held) {
      held.band.classList.remove("direct-drop-empty");
      held.zone.remove();
    });
    if (autoscrollHint) {
      autoscrollHint.remove();
      autoscrollHint = null;
    }
    document.body.classList.remove("direct-dragging");
    if (drag.entry) drag.entry.element.classList.remove("direct-drag-origin");
    if (drag.band) drag.band.classList.remove("direct-section-dragging");
    if (cancelled || !drag.drop) return;
    if (drag.entry && drag.drop.across !== undefined) {
      moveAcross(drag.entry, drag.drop.across, false);
    } else if (drag.entry) {
      moveWithin(drag.entry, drag.drop.within, false);
    } else if (drag.drop.before) {
      moveSection(drag.sid, sidOf(drag.drop.before), null, false);
    } else {
      var shownBands = bands();
      moveSection(drag.sid, null, sidOf(shownBands[shownBands.length - 1]), false);
    }
  }

  function onDragUp(event) {
    endDrag(event, false);
  }

  function onDragCancel(event) {
    endDrag(event, true);
  }

  function onDragKey(event) {
    if (event.key === "Escape") endDrag(null, true);
  }

  // what: {entry} for an element's grip, {band, sid} for a section's handle.
  function startDrag(event, what) {
    if (dragging || moving || (event.pointerType === "mouse" && event.button !== 0)) return;
    // No focus move, no text selection, no native drag from the press.
    event.preventDefault();
    dragging = {
      entry: what.entry || null,
      band: what.band || null,
      sid: what.entry ? what.entry.sid : what.sid,
      pointerId: event.pointerId,
      x0: event.clientX,
      y0: event.clientY,
      x: event.clientX,
      y: event.clientY,
      started: false,
      drop: null,
      over: null,
      marks: [],
      zones: [],
      speed: 0,
      raf: null
    };
    document.addEventListener("pointermove", onDragMove);
    document.addEventListener("pointerup", onDragUp);
    document.addEventListener("pointercancel", onDragCancel);
    document.addEventListener("keydown", onDragKey);
    window.addEventListener("scroll", onDragScroll, true);
  }

  /* -- the moves -- */

  var moving = false;

  // Whether moving the element to the gap before index `to` (counted as
  // lists.moveTo counts it) leaves the section's shown elements in the
  // order they have now, as moveSection compares shown sections. An element
  // that draws nothing at this width (the other width's intro) keeps a slot
  // between two drawn ones, so the indices on either side of the element
  // are not the only gaps that move nothing. The shown elements' list order
  // is their drawn order: readPageOrder gives them their drawn slots.
  function staysInPlace(entry, to) {
    var now = entriesOf(entry.sid).filter(function (other) {
      return other.index === entry.index || shown(other.element);
    }).map(function (other) {
      return other.index;
    }).sort(function (a, b) {
      return a - b;
    });
    var then = now.filter(function (index) {
      return index !== entry.index;
    });
    var at = 0;
    while (at < then.length && then[at] < to) at++;
    then.splice(at, 0, entry.index);
    return JSON.stringify(then) === JSON.stringify(now);
  }

  function moveWithin(entry, to, byKeyboard) {
    var from = entry.index;
    if (staysInPlace(entry, to)) return;
    commitMove({
      label: labelOf(entry),
      sections: [entry.sid],
      change: function () {
        var blocks = lists.materialize(kinds[entry.sid], working[entry.sid], PAGE_ORDER);
        var block = blocks[from];
        lists.moveTo(blocks, from, to);
        return { sid: entry.sid, block: blocks.indexOf(block), focus: byKeyboard ? "grip" : null };
      }
    });
  }

  function moveAcross(entry, target, byKeyboard) {
    if (!crosses(entry)) return;
    commitMove({
      label: labelOf(entry),
      sections: [entry.sid, target],
      change: function () {
        var block = lists.takeOut(kinds[entry.sid], working[entry.sid], entry.index, PAGE_ORDER);
        if (!block) return null;
        var blocks = lists.putIn(kinds[target], working[target], block, PAGE_ORDER);
        return { sid: target, block: blocks.length - 1, focus: byKeyboard ? "grip" : null };
      }
    });
  }

  // The whole order with the section placed before one shown section or
  // after one; every other section, hidden ones too, keeps its slot.
  function moveSection(sid, beforeSid, afterSid, byKeyboard) {
    if (beforeSid === sid || afterSid === sid) return;
    var ids = ORDER.filter(function (id) {
      return id !== sid;
    });
    var at = beforeSid !== null ? ids.indexOf(beforeSid) : ids.indexOf(afterSid) + 1;
    ids.splice(at, 0, sid);
    var shownNow = bands().map(sidOf);
    var shownThen = ids.filter(function (id) {
      return shownNow.indexOf(id) !== -1;
    });
    if (JSON.stringify(shownThen) === JSON.stringify(shownNow)) return;
    commitMove({
      label: NAMES[kinds[sid]] || kinds[sid],
      sections: [],
      order: ids,
      change: function () {
        return { sid: sid, block: null, focus: byKeyboard ? "handle" : null };
      }
    });
  }

  function dirtySections() {
    return sections.filter(function (section) {
      return (
        JSON.stringify(working[section.id]) !==
        JSON.stringify(lastSaved[section.id])
      );
    });
  }

  // Two or more dirty sections in one request, all or nothing
  // (LLM-COP-119): a block moved between them never lands in both or in
  // neither, and a refusal leaves every one of them as it was.
  function saveTogether(dirty) {
    var sent = dirty.map(function (section) {
      return { section: section, payload: deepCopy(working[section.id]) };
    });
    showMessages([]);
    return fetch("/api/sections/drafts", {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json"
      },
      body: JSON.stringify({
        drafts: sent.map(function (item) {
          return { id: item.section.id, payload: item.payload };
        })
      })
    }).then(function (response) {
      if (response.status === 401) {
        window.location = "/yllapito";
        return false;
      }
      return response.json().catch(function () {
        return null;
      }).then(function (data) {
        if (!response.ok || data === null || !data.sections) {
          var errors = (data && data.errors) || {};
          var messages = [];
          sent.forEach(function (item) {
            var own = errors[String(item.section.id)];
            if (own) messages = messages.concat(sectionMessages(item.section, own));
          });
          if (!messages.length) messages.push("tallennus epäonnistui (" + response.status + ")");
          showMessages(messages);
          return false;
        }
        sent.forEach(function (item) {
          lastSaved[item.section.id] = item.payload;
        });
        var stamp = data.sections[String(sent[0].section.id)];
        if (stamp) showSavedTime(stamp.saved_at);
        updateChanges();
        return true;
      });
    }, function () {
      showMessages(["tallennus epäonnistui (yhteysvirhe)"]);
      return false;
    });
  }

  function saveForMove() {
    var dirty = dirtySections();
    return dirty.length > 1 ? saveTogether(dirty) : saveDrafts();
  }

  function putOrder(ids) {
    return fetch("/api/sections/order", {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        "Accept": "application/json"
      },
      body: JSON.stringify({ ids: ids })
    }).then(function (response) {
      if (response.status === 401) {
        window.location = "/yllapito";
        return false;
      }
      if (!response.ok) {
        showMessages(["järjestyksen tallennus epäonnistui (" + response.status + ")"]);
        return false;
      }
      return true;
    }, function () {
      showMessages(["järjestyksen tallennus epäonnistui (yhteysvirhe)"]);
      return false;
    });
  }

  function setBusy(busy) {
    savingNote.hidden = !busy;
    document.body.classList.toggle("direct-moving", busy);
    [".direct-tallenna", ".direct-julkaise", ".direct-hylkaa"].forEach(function (selector) {
      query(selector).disabled = busy;
    });
  }

  function noteMoveFailed(label) {
    var text = "Siirto epäonnistui: " + label + " jäi paikalleen";
    var already = errorNote.hidden ? "" : errorNote.textContent;
    errorNote.textContent = already ? text + " · " + already : text;
    errorNote.hidden = false;
  }

  function reloadAt(land) {
    try {
      window.sessionStorage.setItem(AFTER_MOVE, JSON.stringify(land));
      // The reloaded page scrolls to the moved thing itself.
      window.history.scrollRestoration = "manual";
    } catch (error) {
      /* no storage: the page reloads where the browser puts it */
    }
    unguard();
    window.location.reload();
  }

  function commitMove(move) {
    if (moving) return;
    var before = {};
    move.sections.forEach(function (sid) {
      before[sid] = deepCopy(working[sid].blocks);
    });
    function undo() {
      move.sections.forEach(function (sid) {
        working[sid].blocks = before[sid];
      });
    }
    var land = move.change();
    if (!land) {
      undo();
      return;
    }
    moving = true;
    setBusy(true);
    saveQueue.add(function () {
      return saveForMove().then(function (ok) {
        if (!ok || !move.order) return ok;
        return putOrder(move.order);
      });
    }).then(null, function () {
      return false;
    }).then(function (ok) {
      if (!ok) {
        undo();
        moving = false;
        setBusy(false);
        noteMoveFailed(move.label);
        updateChanges();
        return;
      }
      // Typed while the move was on the wire: that goes too, before the
      // reload drops the page.
      if (!isDirty()) {
        reloadAt(land);
        return;
      }
      queueSave().then(function (saved) {
        if (saved) {
          reloadAt(land);
        } else {
          // Saved and moved, but the text after it was refused: the page
          // stays, with the reason, and further moves wait for a reload.
          setBusy(false);
        }
      }, function () {
        setBusy(false);
        reportSaveFailure();
      });
    });
  }

  /* -- after the reload: back at what moved -- */

  function landAfterMove() {
    var land = null;
    try {
      land = JSON.parse(window.sessionStorage.getItem(AFTER_MOVE));
      window.sessionStorage.removeItem(AFTER_MOVE);
      window.history.scrollRestoration = "auto";
    } catch (error) {
      land = null;
    }
    if (!land) return;
    var band = bandOf(land.sid);
    if (!band) return;
    var target = band;
    var focus = null;
    if (land.block !== null && land.block !== undefined) {
      var entry = entries.filter(function (item) {
        return item.sid === land.sid && item.index === land.block;
      })[0];
      if (entry) {
        target = entry.element;
        if (land.focus === "grip") focus = entry.grip;
      }
    } else if (land.focus === "handle") {
      focus = band.querySelector(".direct-section-handle");
    }
    function arrive() {
      var header = query(".site-header");
      var cover = (topbar ? topbar.getBoundingClientRect().height : 0) +
        (header ? header.getBoundingClientRect().height : 0) + 16;
      var top = target.getBoundingClientRect().top + window.pageYOffset - cover;
      window.scrollTo(0, Math.max(0, top));
      if (focus) {
        placeGrips();
        focus.focus({ preventScroll: true });
      }
    }
    arrive();
    if (document.readyState !== "complete") window.addEventListener("load", arrive);
  }

  landAfterMove();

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
