/* The side panel's block list (LLM-COP-107, the front end of LLM-COP-101).
 *
 * Each section's blocks (app/blocks.py, LLM-COP-105) are drawn as rows, in
 * stored order: a head with the type word, the element's label, the
 * show/hide switch on a built-in row, then Ylös / Alas / Poista; under it the
 * row's own controls. A "+ Lisää" pill between every two rows and after the
 * last opens a menu of the eight block types and the section's deleted
 * built-in elements (Poistetut).
 *
 * A built-in row ({type: "field", name}) draws that element's existing
 * control through the shared builder (section-form.js) with `only`, so its
 * text stays in its own key and the switch keeps working. A new block's
 * controls are drawn here and write the block object itself.
 *
 * A row below the pinned section label is dragged by its grip to another
 * place in its list, or onto a Muut osiot row to move it to that section;
 * Siirrä opens the same move as a menu for the keyboard and touch
 * (LLM-COP-120). Only a block added with + Lisää crosses sections
 * (LLM-COP-117 Q1); a built-in row moves only within its own. The host
 * lists the other sections (otherSections) and saves a move between two
 * (moveOut), so both drafts are written in one request.
 *
 * Untouched (`blocks: null`): the rows are the kind's DEFAULT_ORDER and the
 * list is not written until it is first changed — an insert, a move, a
 * delete or a re-add materializes it. Opening a section never dirties it,
 * and a text or switch edit leaves `blocks` null, so switching an element
 * off and on again leaves the section as published (LLM-COP-80).
 *
 * The list operations below are pure: no DOM, nothing but the arrays they
 * are handed (tests/js/blocks-panel.test.js). createBlocksPanel is the view;
 * every change it makes goes to the draft in place and then to the host's
 * onChange, so the host's autosave carries it in the same whole-payload PUT.
 */
(function () {
  "use strict";

  // Q1's order, and the word each type is shown by.
  var TYPE_WORDS = {
    heading: "Otsikko",
    text: "Teksti",
    button: "Painike",
    link: "Linkki",
    picture: "Kuva",
    list: "Lista",
    phone: "Puhelin",
    email: "Sähköposti"
  };

  // The type word a built-in element is shown by: what it is on the page.
  var ELEMENT_TYPES = {
    kicker: "text",
    title: "heading",
    subtitle: "text",
    ingress: "text",
    ingress_mobile: "text",
    facts: "list",
    contact_label: "button",
    services_label: "button",
    credentials: "text",
    section_label: "heading",
    nostolause: "text",
    "leipäteksti": "text",
    services: "list",
    more_label: "link",
    days: "list",
    booking_note: "text",
    body: "text",
    notice: "text",
    phone: "phone",
    email: "email",
    caveat: "text",
    send_label: "button",
    address: "text"
  };

  // The field an element's row edits, where it is not the element's own
  // name: the availability notice is drawn from notice_text (its on/off flag
  // stays the Näytä ilmoitus row).
  var ELEMENT_FIELDS = { notice: "notice_text" };
  var ELEMENT_LABELS = { notice: "Ilmoitus" };

  // The element whose place the page fixes (LLM-COP-106): drawn first, never
  // moved, nothing inserted above it.
  var PINNED = "section_label";

  // Where a button leads (app/blocks.py BUTTON_TARGETS), as the Kohde row
  // names it, and the targets whose href is an address that may be unset.
  var TARGET_WORDS = {
    contact: "Yhteydenottolomake",
    section: "Osio",
    phone: "Puhelin",
    email: "Sähköposti",
    url: "Verkko-osoite"
  };
  var ADDRESS_TARGETS = ["section", "email", "url"];

  /* ---- the pure list operations ---- */

  function elementField(name) {
    return ELEMENT_FIELDS[name] || name;
  }

  // An untouched (null) section becomes its kind's default list; a section
  // that already has a list keeps it. Nothing else in the payload changes.
  function materialize(kind, payload, defaultOrder) {
    if (!Array.isArray(payload.blocks)) {
      payload.blocks = (defaultOrder[kind] || []).map(function (name) {
        return { type: "field", name: name };
      });
    }
    return payload.blocks;
  }

  function insertAt(blocks, index, block) {
    blocks.splice(index, 0, block);
    return blocks;
  }

  // Take the block at `from` out and put it back at `to`.
  function move(blocks, from, to) {
    var block = blocks.splice(from, 1)[0];
    blocks.splice(to, 0, block);
    return blocks;
  }

  // A drag's move (LLM-COP-120): the block at `from` goes to the gap before
  // the block now at `to` (`blocks.length` is after the last), so `to` is
  // counted before the block is taken out. The pinned section label never
  // moves and nothing lands above it.
  function moveTo(blocks, from, to) {
    var block = blocks[from];
    if (!block || (block.type === "field" && block.name === PINNED)) return blocks;
    var pinned = -1;
    blocks.forEach(function (other, index) {
      if (other.type === "field" && other.name === PINNED) pinned = index;
    });
    if (to <= pinned) to = pinned + 1;
    if (to > from) to -= 1;
    return move(blocks, from, to);
  }

  // A move to another section (LLM-COP-117 Q1): only a block added with
  // + Lisää crosses, so a built-in row ({type: "field"}) is refused with no
  // change, an untouched list included. Taken, the source list is
  // materialized first, so it keeps every other block.
  function takeOut(kind, payload, index, defaultOrder) {
    var blocks = Array.isArray(payload.blocks)
      ? payload.blocks
      : materialize(kind, { blocks: null }, defaultOrder);
    var block = blocks[index];
    if (!block || block.type === "field") return null;
    return materialize(kind, payload, defaultOrder).splice(index, 1)[0];
  }

  // The other half: the block lands last in the destination, whose
  // untouched list becomes its kind's default list first. A field block
  // never lands in another kind's list.
  function putIn(kind, payload, block, defaultOrder) {
    if (!block || block.type === "field") return null;
    var blocks = materialize(kind, payload, defaultOrder);
    blocks.push(block);
    return blocks;
  }

  // Only the block goes: a built-in element's text stays in its own key, so
  // it comes back with its text from Poistetut (Q2).
  function remove(blocks, index) {
    return blocks.splice(index, 1)[0];
  }

  // The kind's elements no block names: what Poistetut offers.
  function addable(kind, blocks, elements) {
    return (elements[kind] || []).filter(function (name) {
      return !blocks.some(function (block) {
        return block.type === "field" && block.name === name;
      });
    });
  }

  // A new block of `type`, its keys in BLOCK_TYPES' order: a list starts
  // empty, a button opens the contact form, every other value is "" — an
  // address not set yet, which the server keeps and the page does not draw.
  function newBlock(type, blockTypes) {
    var block = { type: type };
    Object.keys(blockTypes[type]).forEach(function (key) {
      var descriptor = blockTypes[type][key];
      if (descriptor.type === "list") {
        block[key] = [];
      } else if (descriptor.type === "target") {
        block[key] = "contact";
      } else {
        block[key] = "";
      }
    });
    return block;
  }

  // The labelled fields of the kind that no element row edits, in
  // declaration order, then the switch-only names (the header button): what
  // Muut asetukset draws through the shared builder.
  function otherFields(kind, fields, labels, elements, switches) {
    var taken = (elements[kind] || []).map(elementField);
    var names = Object.keys(fields[kind] || {}).filter(function (name) {
      return taken.indexOf(name) === -1 && (labels[kind] || {})[name];
    });
    (switches || []).forEach(function (name) {
      if (!Object.prototype.hasOwnProperty.call(fields[kind] || {}, name)) {
        names.push(name);
      }
    });
    return names;
  }

  // Is this block's address still unset? Only a link, and a button whose
  // target takes an address, can be.
  function addressUnset(block) {
    if (block.type === "link") return block.href === "";
    if (block.type === "button") {
      return ADDRESS_TARGETS.indexOf(block.target) !== -1 && block.href === "";
    }
    return false;
  }

  /* ---- the view ---- */

  // The file names picked in this page, by stored reference: the server
  // keeps only the digest, so a name is shown for a picture picked here.
  var pickedNames = {};

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function actionButton(className, text, onClick) {
    var button = el("button", "block-action " + className, text);
    button.type = "button";
    button.addEventListener("click", onClick);
    return button;
  }

  function createBlocksPanel(mount, options) {
    var kind = options.kind;
    var draft = options.draft;
    var blockTypes = options.blockTypes;
    var elements = options.elements;
    var defaultOrder = options.defaultOrder;
    var onChange = options.onChange;
    var labels = options.labels;
    var openMenu = null;
    var openMove = null;
    // The drag in progress, and the rows it can land between: every drawn
    // row but the pinned label, in display order, with its stored index.
    var dragging = null;
    var movableRows = [];
    // The blocks on their way to another section: their rows are inert until
    // the host's answer, so nothing typed into one is left behind.
    var movingBlocks = [];
    // The rows as last drawn, each with its block, so a redraw can put the
    // focus back into the same block's field.
    var drawn = [];

    // The list the rows stand for: the stored one, or, untouched, the
    // default one — drawn, never written until the list is first changed.
    var shadow = null;
    function list() {
      if (Array.isArray(draft.blocks)) return draft.blocks;
      if (!shadow) shadow = materialize(kind, { blocks: null }, defaultOrder);
      return shadow;
    }

    // A row's own edit: text, a switch, a new block's controls. It needs
    // no list — the page draws `blocks: null` as today — so it writes none.
    function edited() {
      onChange();
    }

    // A list operation: materialize, change the list, redraw, save.
    function change(operation) {
      materialize(kind, draft, defaultOrder);
      operation(draft.blocks);
      draw();
      onChange();
    }

    function elementLabel(name) {
      if (ELEMENT_TYPES[name] === "button") {
        var text = (draft[name] || "").trim();
        if (text) return text;
      }
      return ELEMENT_LABELS[name] || (labels[kind] || {})[name] || name;
    }

    /* -- the add menu -- */

    function closeMenu() {
      if (!openMenu) return;
      openMenu.menu.remove();
      openMenu.pill.classList.remove("open");
      openMenu.pill.setAttribute("aria-expanded", "false");
      openMenu = null;
    }

    function menuFor(index) {
      var menu = el("div", "block-menu");
      var grid = el("div", "block-menu-types");
      Object.keys(blockTypes).forEach(function (type) {
        if (!TYPE_WORDS[type]) return;
        grid.appendChild(
          actionButton("block-menu-type", TYPE_WORDS[type], function () {
            change(function (blocks) {
              insertAt(blocks, index, newBlock(type, blockTypes));
            });
          })
        );
      });
      menu.appendChild(grid);
      var gone = addable(kind, list(), elements);
      if (gone.length) {
        menu.appendChild(el("div", "block-menu-heading", "Poistetut"));
        gone.forEach(function (name) {
          var item = actionButton("block-menu-restore", "", function () {
            change(function (blocks) {
              // The section label's place is the page's, so it goes back
              // first whatever pill was pressed.
              insertAt(blocks, name === PINNED ? 0 : index, {
                type: "field",
                name: name
              });
            });
          });
          item.dataset.name = name;
          item.appendChild(
            el(
              "span",
              "block-menu-restore-name",
              TYPE_WORDS[ELEMENT_TYPES[name]] + " · " + elementLabel(name)
            )
          );
          item.appendChild(el("span", "block-menu-note", "palautuu tekstineen"));
          menu.appendChild(item);
        });
      }
      return menu;
    }

    // `index` is where a block chosen from this pill's menu goes.
    function pill(index) {
      var wrap = el("div", "block-add-line");
      var button = el("button", "block-add", "+ Lisää");
      button.type = "button";
      button.setAttribute("aria-expanded", "false");
      button.addEventListener("click", function () {
        var wasOpen = openMenu && openMenu.pill === button;
        closeMenu();
        if (wasOpen) return;
        closeMoveMenu();
        var menu = menuFor(index);
        wrap.after(menu);
        button.classList.add("open");
        button.setAttribute("aria-expanded", "true");
        openMenu = { pill: button, menu: menu };
      });
      wrap.appendChild(button);
      return wrap;
    }

    // Hand a block to the host's move. Its row takes no input until the
    // answer; then the list is drawn again — without the block on success,
    // with it, editable again, on a refusal.
    function moveOut(index, targetIndex) {
      var block = list()[index];
      movingBlocks.push(block);
      var row = mount.querySelector('.block-row[data-index="' + index + '"]');
      if (row) markMoving(row);
      function release() {
        movingBlocks = movingBlocks.filter(function (other) {
          return other !== block;
        });
        draw();
      }
      Promise.resolve(options.moveOut(index, targetIndex)).then(release, release);
    }

    function markMoving(row) {
      row.inert = true;
      row.classList.add("block-row-moving");
    }

    /* -- the Siirrä menu (LLM-COP-120): the keyboard and touch way to move
          an added block to another section; it lands last there -- */

    function closeMoveMenu() {
      if (!openMove) return;
      openMove.menu.remove();
      openMove.button.classList.remove("open");
      openMove.button.setAttribute("aria-expanded", "false");
      openMove = null;
    }

    function moveMenuFor(index) {
      var menu = el("div", "block-move-menu");
      menu.appendChild(el("div", "block-move-title", "Siirrä osioon"));
      options.otherSections().forEach(function (target) {
        var item = actionButton("block-move-target", "", function () {
          closeMoveMenu();
          moveOut(index, target.index);
        });
        item.dataset.section = String(target.index);
        item.appendChild(el("span", "block-move-name", target.name));
        item.appendChild(el("span", "block-move-badge", target.badge));
        menu.appendChild(item);
      });
      menu.appendChild(el("div", "block-move-note", "Lohko siirtyy osion loppuun."));
      // Up and down walk the sections; Escape gives the focus back.
      menu.addEventListener("keydown", function (event) {
        var items = Array.prototype.slice.call(menu.querySelectorAll(".block-move-target"));
        var at = items.indexOf(document.activeElement);
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          var step = event.key === "ArrowDown" ? 1 : -1;
          var next = items[(at + step + items.length) % items.length];
          if (next) next.focus();
        } else if (event.key === "Escape") {
          var button = openMove && openMove.button;
          closeMoveMenu();
          if (button) button.focus();
        }
      });
      return menu;
    }

    function moveButton(head, index) {
      var button = actionButton("block-siirra", "Siirrä", function () {
        var wasOpen = openMove && openMove.button === button;
        closeMoveMenu();
        if (wasOpen) return;
        closeMenu();
        var menu = moveMenuFor(index);
        head.after(menu);
        button.classList.add("open");
        button.setAttribute("aria-expanded", "true");
        openMove = { button: button, menu: menu };
        var first = menu.querySelector(".block-move-target");
        if (first) first.focus();
      });
      button.setAttribute("aria-expanded", "false");
      return button;
    }

    /* -- the drag (LLM-COP-120): pointer events, so mouse, pen and touch
          take one path. Only the grip starts it; a press inside a row's
          controls stays a text selection. -- */

    function crosses(block) {
      return Boolean(options.moveOut) && block.type !== "field";
    }

    function ghostFor(head, block) {
      var ghost = el("div", "block-ghost");
      ghost.appendChild(el("span", "block-grip"));
      var word = head.querySelector(".block-type");
      ghost.appendChild(el("span", "block-type", word ? word.textContent : ""));
      var label = head.querySelector(".field-label");
      var text = label ? label.textContent : typeof block.text === "string" ? block.text : "";
      ghost.appendChild(el("span", "block-ghost-label", text.replace(/<[^>]*>/g, "")));
      var flip = head.querySelector(".field-switch");
      if (flip) ghost.appendChild(el("span", "block-ghost-switch", flip.textContent));
      ghost.appendChild(el("span", "block-ghost-refused-mark", "⊘"));
      document.body.appendChild(ghost);
      return ghost;
    }

    // The Muut osiot row under the point, or null. Only where the panel
    // shows it: a row scrolled under the footer or the tabs is not a target.
    function sectionAt(x, y) {
      if (!options.otherSections) return null;
      var scroller = mount.closest(".panel-body");
      if (scroller) {
        var shown = scroller.getBoundingClientRect();
        if (x < shown.left || x > shown.right || y < shown.top || y > shown.bottom) return null;
      }
      var hit = null;
      options.otherSections().forEach(function (target) {
        var box = target.element.getBoundingClientRect();
        if (x >= box.left && x <= box.right && y >= box.top && y <= box.bottom) hit = target;
      });
      return hit;
    }

    function unmarkSection(drag) {
      if (!drag.section) return;
      var row = drag.section.element;
      row.classList.remove("muut-osiot-drop", "muut-osiot-refused");
      row.querySelectorAll(".muut-osiot-drop-pill, .muut-osiot-refused-note").forEach(function (node) {
        node.remove();
      });
      drag.section = null;
    }

    function markSection(drag, target) {
      if (drag.section && target && drag.section.element === target.element) return;
      unmarkSection(drag);
      drag.ghost.classList.remove("block-ghost-refused");
      if (!target) return;
      drag.section = target;
      if (crosses(drag.block)) {
        target.element.classList.add("muut-osiot-drop");
        target.element.appendChild(el("span", "muut-osiot-drop-pill", "Siirrä tänne"));
      } else {
        target.element.classList.add("muut-osiot-refused");
        var note = el("span", "muut-osiot-refused-note");
        note.appendChild(el("span", "muut-osiot-refused-mark", "⊘"));
        note.appendChild(document.createTextNode("Vain uudet lohkot voi siirtää toiseen osioon"));
        target.element.appendChild(note);
        drag.ghost.classList.add("block-ghost-refused");
      }
    }

    // The gap the pointer is over: the stored index the block would go
    // before (`blocks.length` after the last), with the line drawn there.
    function placeLine(drag, y) {
      var rows = movableRows.filter(function (entry) {
        return entry.row !== drag.row;
      });
      drag.line.style.display = rows.length ? "" : "none";
      if (!rows.length) {
        drag.gap = null;
        return;
      }
      var base = mount.getBoundingClientRect().top;
      var gap = list().length;
      var top = null;
      rows.some(function (entry) {
        var box = entry.row.getBoundingClientRect();
        if (y < box.top + box.height / 2) {
          gap = entry.index;
          top = box.top - base;
          return true;
        }
        return false;
      });
      if (top === null) {
        var last = movableRows[movableRows.length - 1].row.getBoundingClientRect();
        top = last.bottom - base;
      }
      drag.gap = gap;
      drag.line.style.top = top - 5 + "px";
    }

    // Near the scrolling panel's top or bottom edge the panel scrolls, a
    // step on every move and on every frame while the pointer is held.
    var EDGE = 48;
    function edgeSpeed(drag, y) {
      if (!drag.scroller) return 0;
      var box = drag.scroller.getBoundingClientRect();
      if (y > box.bottom - EDGE) return Math.ceil(((y - box.bottom + EDGE) / EDGE) * 16) + 2;
      if (y < box.top + EDGE) return -(Math.ceil(((box.top + EDGE - y) / EDGE) * 16) + 2);
      return 0;
    }

    // The ghost follows the pointer; over a Muut osiot row it sits just
    // above that row, so the row's name and its Siirrä tänne (or the reason
    // it is refused) stay readable.
    function placeGhost(drag) {
      var top = drag.y - 16;
      if (drag.section) {
        var row = drag.section.element.getBoundingClientRect();
        top = row.top - drag.ghost.offsetHeight - 4;
      }
      drag.ghost.style.left = drag.x - 18 + "px";
      drag.ghost.style.top = top + "px";
    }

    function track(drag) {
      var target = sectionAt(drag.x, drag.y);
      markSection(drag, target);
      if (target) {
        drag.gap = null;
        drag.line.style.display = "none";
      } else {
        placeLine(drag, drag.y);
      }
      placeGhost(drag);
    }

    function scrollStep(drag) {
      if (!drag.speed) return;
      drag.scroller.scrollTop += drag.speed;
      track(drag);
    }

    function frame() {
      if (!dragging) return;
      dragging.raf = null;
      scrollStep(dragging);
      if (dragging.speed) dragging.raf = window.requestAnimationFrame(frame);
    }

    function beginDrag(drag) {
      drag.started = true;
      closeMenu();
      closeMoveMenu();
      drag.row.classList.add("block-row-dragging");
      drag.ghost = ghostFor(drag.head, drag.block);
      drag.line = el("div", "block-insert-line");
      mount.appendChild(drag.line);
      document.body.classList.add("block-drag-active");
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
      drag.speed = edgeSpeed(drag, drag.y);
      if (drag.scroller) drag.scroller.classList.toggle("block-autoscroll-down", drag.speed > 0);
      scrollStep(drag);
      track(drag);
      if (drag.speed && !drag.raf) drag.raf = window.requestAnimationFrame(frame);
    }

    function endDrag(event, cancelled) {
      var drag = dragging;
      if (!drag || (event && event.pointerId !== drag.pointerId)) return;
      dragging = null;
      document.removeEventListener("pointermove", onDragMove);
      document.removeEventListener("pointerup", onDragUp);
      document.removeEventListener("pointercancel", onDragCancel);
      document.removeEventListener("keydown", onDragKey);
      if (drag.raf) window.cancelAnimationFrame(drag.raf);
      if (!drag.started) return;
      var target = drag.section;
      unmarkSection(drag);
      drag.ghost.remove();
      drag.line.remove();
      drag.row.classList.remove("block-row-dragging");
      document.body.classList.remove("block-drag-active");
      if (drag.scroller) drag.scroller.classList.remove("block-autoscroll-down");
      if (cancelled) return;
      if (target) {
        // A built-in row's release over another section writes nothing.
        if (crosses(drag.block)) moveOut(drag.index, target.index);
        return;
      }
      if (drag.gap === null || drag.gap === drag.index || drag.gap === drag.index + 1) return;
      var to = drag.gap;
      change(function (blocks) {
        moveTo(blocks, drag.index, to);
      });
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

    function startDrag(event, grip, index) {
      if (dragging || (event.pointerType === "mouse" && event.button !== 0)) return;
      event.preventDefault();
      var row = grip.closest(".block-row");
      dragging = {
        index: index,
        block: list()[index],
        row: row,
        head: grip.parentNode,
        pointerId: event.pointerId,
        x0: event.clientX,
        y0: event.clientY,
        x: event.clientX,
        y: event.clientY,
        started: false,
        gap: null,
        section: null,
        speed: 0,
        raf: null,
        scroller: mount.closest(".panel-body")
      };
      document.addEventListener("pointermove", onDragMove);
      document.addEventListener("pointerup", onDragUp);
      document.addEventListener("pointercancel", onDragCancel);
      document.addEventListener("keydown", onDragKey);
    }

    /* -- a row's head -- */

    function decorateHead(head, type, labelText, index, neighbours, block) {
      head.classList.add("block-head");
      var word = el("span", "block-type", TYPE_WORDS[type]);
      var label = head.querySelector(".field-label");
      if (label) {
        label.textContent = labelText;
        head.insertBefore(word, label);
      } else {
        head.insertBefore(word, head.firstChild);
      }
      if (neighbours) {
        var grip = el("span", "block-grip");
        grip.title = "Vedä siirtääksesi";
        grip.setAttribute("aria-hidden", "true");
        grip.addEventListener("pointerdown", function (event) {
          startDrag(event, grip, index);
        });
        head.insertBefore(grip, head.firstChild);
      }
      var actions = el("span", "block-actions");
      if (neighbours && crosses(block)) actions.appendChild(moveButton(head, index));
      if (neighbours) {
        var up = actionButton("block-up", "Ylös", function () {
          change(function (blocks) {
            move(blocks, index, neighbours.up);
          });
        });
        up.disabled = neighbours.up === null;
        var down = actionButton("block-down", "Alas", function () {
          change(function (blocks) {
            move(blocks, index, neighbours.down);
          });
        });
        down.disabled = neighbours.down === null;
        actions.appendChild(up);
        actions.appendChild(down);
      }
      actions.appendChild(
        actionButton("block-delete", "Poista", function () {
          change(function (blocks) {
            remove(blocks, index);
          });
        })
      );
      head.appendChild(actions);
    }

    /* -- a built-in row -- */

    function fieldRow(row, block, index, neighbours) {
      var name = block.name;
      var field = elementField(name);
      var isButton = ELEMENT_TYPES[name] === "button";
      window.createSectionForm(row, {
        kind: kind,
        draft: draft,
        fields: options.fields,
        labels: labels,
        only: [field],
        switches: options.switches,
        onChange: function () {
          if (isButton) row.querySelector(".field-label").textContent = elementLabel(name);
          edited();
        }
      });
      var head = row.querySelector(".field-head");
      if (!head) {
        // A name the kind cannot draw (no label): the row still moves and
        // deletes, so a stored list is never stuck.
        head = el("div", "field-head");
        head.appendChild(el("span", "field-label", name));
        row.appendChild(head);
      }
      decorateHead(head, ELEMENT_TYPES[name] || "text", elementLabel(name), index, neighbours, block);
    }

    /* -- a new block's controls -- */

    function caption(text) {
      return el("div", "block-caption", text);
    }

    function textInput(block, key, cap, placeholder, after) {
      var input = el("input");
      input.type = "text";
      input.value = block[key];
      if (cap) input.maxLength = cap;
      if (placeholder) input.placeholder = placeholder;
      input.addEventListener("input", function () {
        block[key] = input.value;
        if (after) after();
        edited();
      });
      return input;
    }

    function capOf(type, key) {
      return (blockTypes[type][key] || {}).cap;
    }

    // The quiet hint under an address that is not set yet; the row is not
    // marked and the save is not held (the owner's decision, 2026-12-13).
    function addressHint(body, block) {
      var hint = body.querySelector(".block-hint");
      if (addressUnset(block)) {
        if (!hint) body.appendChild(el("div", "block-hint", "lisää osoite"));
      } else if (hint) {
        hint.remove();
      }
    }

    function listControl(body, block) {
      var rows = el("div", "block-list-items");
      function drawItems() {
        rows.textContent = "";
        block.items.forEach(function (item, at) {
          var line = el("div", "list-row");
          var input = el("input");
          input.type = "text";
          input.value = item;
          input.addEventListener("input", function () {
            block.items[at] = input.value;
            edited();
          });
          var drop = el("button", "list-remove", "×");
          drop.type = "button";
          drop.title = "Poista";
          drop.addEventListener("click", function () {
            block.items.splice(at, 1);
            drawItems();
            edited();
          });
          line.appendChild(input);
          line.appendChild(drop);
          rows.appendChild(line);
        });
      }
      var add = el("button", "list-add", "+ Lisää kohta");
      add.type = "button";
      add.addEventListener("click", function () {
        block.items.push("");
        drawItems();
        edited();
      });
      drawItems();
      body.appendChild(rows);
      body.appendChild(add);
    }

    function pictureControl(body, block) {
      var picked = el("div", "block-picture");
      var thumb = el("span", "block-picture-thumb");
      var name = el("span", "block-picture-name");
      var vaihda = el("button", "button secondary block-picture-vaihda", "Vaihda");
      vaihda.type = "button";
      var input = el("input");
      input.type = "file";
      input.accept = "image/png,image/jpeg";
      // Never shown: Vaihda opens it. Hidden by its class in edit.css.
      input.className = "block-picture-input";
      var error = el("div", "block-picture-error");
      error.setAttribute("role", "alert");
      function refresh() {
        thumb.textContent = "";
        if (block.image) {
          var img = el("img");
          img.src = "/kuvat/" + block.image;
          img.alt = "";
          thumb.appendChild(img);
        }
        name.textContent = block.image
          ? pickedNames[block.image] || "Tallennettu kuva"
          : "Ei kuvaa";
      }
      vaihda.addEventListener("click", function () {
        input.click();
      });
      input.addEventListener("change", function () {
        var file = input.files && input.files[0];
        input.value = "";
        if (!file) return;
        error.textContent = "";
        options.uploadImage(file).then(function (result) {
          if (!result) return;
          if (result.error) {
            error.textContent = result.error;
            return;
          }
          pickedNames[result.ref] = file.name;
          block.image = result.ref;
          refresh();
          edited();
        });
      });
      refresh();
      picked.appendChild(thumb);
      picked.appendChild(name);
      picked.appendChild(vaihda);
      picked.appendChild(input);
      body.appendChild(picked);
      body.appendChild(error);
      body.appendChild(caption("Vaihtoehtoinen teksti"));
      body.appendChild(textInput(block, "alt"));
    }

    function buttonControl(body, block) {
      body.appendChild(caption("Teksti"));
      body.appendChild(textInput(block, "text", capOf("button", "text")));
      body.appendChild(caption("Kohde"));
      var targets = el("div", "block-targets");
      var choices = blockTypes.button.target.choices || Object.keys(TARGET_WORDS);
      choices.forEach(function (target) {
        var choice = actionButton("block-target", TARGET_WORDS[target] || target, function () {
          if (block.target === target) return;
          block.target = target;
          // A new target starts with its address unset: never a guess.
          block.href = "";
          drawBody(body, block);
          edited();
        });
        choice.dataset.target = target;
        choice.setAttribute("aria-pressed", block.target === target ? "true" : "false");
        targets.appendChild(choice);
      });
      body.appendChild(targets);
      var after = function () {
        addressHint(body, block);
      };
      if (block.target === "phone") {
        body.appendChild(caption("Numero"));
        body.appendChild(textInput(block, "href", null, null, after));
      } else if (block.target === "email") {
        body.appendChild(caption("Osoite"));
        body.appendChild(textInput(block, "href", null, "nimi@esimerkki.fi", after));
      } else if (block.target === "url") {
        body.appendChild(caption("Osoite"));
        body.appendChild(textInput(block, "href", null, "https://", after));
      } else if (block.target === "section") {
        body.appendChild(caption("Osio"));
        var select = el("select", "block-section-select");
        var none = el("option", "", "Valitse osio");
        none.value = "";
        select.appendChild(none);
        Object.keys(options.sectionNames).forEach(function (key) {
          var option = el("option", "", options.sectionNames[key]);
          option.value = key;
          select.appendChild(option);
        });
        select.value = block.href;
        select.addEventListener("change", function () {
          block.href = select.value;
          after();
          edited();
        });
        body.appendChild(select);
      }
      addressHint(body, block);
    }

    function drawBody(body, block) {
      body.textContent = "";
      if (block.type === "heading") {
        body.appendChild(textInput(block, "text", capOf("heading", "text")));
      } else if (block.type === "text") {
        var editor = window.createRichEditor(body, {
          onInput: function () {
            block.text = editor.getHTML();
            edited();
          }
        });
        editor.setHTML(block.text);
      } else if (block.type === "list") {
        listControl(body, block);
      } else if (block.type === "picture") {
        pictureControl(body, block);
      } else if (block.type === "button") {
        buttonControl(body, block);
      } else if (block.type === "link") {
        body.appendChild(textInput(block, "text", capOf("link", "text")));
        body.appendChild(caption("Osoite"));
        body.appendChild(
          textInput(block, "href", null, "https://", function () {
            addressHint(body, block);
          })
        );
        addressHint(body, block);
      } else if (block.type === "phone" || block.type === "email") {
        body.appendChild(textInput(block, "text"));
      }
    }

    function newRow(row, block, index, neighbours) {
      var field = el("div", "field block-new");
      var head = el("div", "field-head");
      field.appendChild(head);
      decorateHead(head, block.type, "", index, neighbours, block);
      var body = el("div", "block-body");
      drawBody(body, block);
      field.appendChild(body);
      row.appendChild(field);
    }

    /* -- the whole list -- */

    var FOCUSABLE = "input, textarea, select, [contenteditable=true]";

    // Where the focus is inside the list: the block whose row holds it, the
    // field's place among that row's fields, and the caret. Null when the
    // focus is elsewhere.
    function focusPlace() {
      var active = document.activeElement;
      if (!active || !mount.contains(active)) return null;
      var place = null;
      drawn.forEach(function (entry) {
        if (!entry.row.contains(active)) return;
        var fields = Array.prototype.slice.call(entry.row.querySelectorAll(FOCUSABLE));
        place = {
          block: entry.block,
          at: fields.indexOf(active),
          start: active.selectionStart,
          end: active.selectionEnd
        };
        // A rich-text field has no selectionStart: its caret is kept as
        // character offsets from the field's start.
        var selection = window.getSelection();
        if (active.isContentEditable && selection.rangeCount &&
            active.contains(selection.anchorNode)) {
          place.rich = {
            anchor: textOffset(active, selection.anchorNode, selection.anchorOffset),
            focus: textOffset(active, selection.focusNode, selection.focusOffset)
          };
        }
      });
      return place;
    }

    // A rich-text caret as a count of the units the field's saved text is
    // made of (editor.js serialize): each character, each <br>, and the line
    // break a <div> or <p> stands for when it opens after anything at its
    // level. The redraw sets the field from that saved text, so counting the
    // same units on both sides puts the caret back on the same line.
    function textOffset(root, node, offset) {
      var count = 0;
      function walk(parent) {
        var produced = false;
        for (var i = 0; i <= parent.childNodes.length; i++) {
          if (parent === node && i === offset) return true;
          if (i === parent.childNodes.length) break;
          var child = parent.childNodes[i];
          var before = count;
          if (child.nodeType === 3) {
            if (child === node) {
              count += offset;
              return true;
            }
            count += child.data.length;
          } else if (child.nodeType === 1) {
            var tag = child.tagName;
            if (tag === "BR") {
              count += 1;
            } else {
              if ((tag === "DIV" || tag === "P") && produced) count += 1;
              if (walk(child)) return true;
            }
          }
          produced = produced || count > before;
        }
        return false;
      }
      walk(root);
      return count;
    }

    // The point `chars` units into the redrawn field: the inverse of
    // textOffset over text and <br>, which is all the saved text holds. A
    // count that ends on a <br> is the point just after it, the start of
    // the next line.
    function pointAt(root, chars) {
      var last = { node: root, offset: 0 };
      var found = null;
      function walk(parent) {
        for (var i = 0; i < parent.childNodes.length; i++) {
          var child = parent.childNodes[i];
          if (child.nodeType === 3) {
            if (chars <= child.data.length) {
              found = { node: child, offset: chars };
              return true;
            }
            chars -= child.data.length;
            last = { node: child, offset: child.data.length };
          } else if (child.nodeType === 1) {
            if (child.tagName === "BR") {
              if (chars === 0) {
                found = { node: parent, offset: i };
                return true;
              }
              chars -= 1;
              last = { node: parent, offset: i + 1 };
            } else if (walk(child)) {
              return true;
            }
          }
        }
        return false;
      }
      walk(root);
      return found || last;
    }

    function restoreFocus(place) {
      if (!place || place.at === -1) return;
      drawn.forEach(function (entry) {
        if (entry.block !== place.block) return;
        var field = entry.row.querySelectorAll(FOCUSABLE)[place.at];
        if (!field) return;
        field.focus();
        if (typeof place.start === "number" && field.setSelectionRange) {
          field.setSelectionRange(place.start, place.end);
        } else if (place.rich && field.isContentEditable) {
          var anchor = pointAt(field, place.rich.anchor);
          var focus = pointAt(field, place.rich.focus);
          window.getSelection().setBaseAndExtent(
            anchor.node, anchor.offset, focus.node, focus.offset
          );
        }
      });
    }

    // A redraw (a move's answer above all) keeps the owner's focus and caret
    // in the field they were typing in, so no keystroke goes astray.
    function draw() {
      var place = focusPlace();
      drawRows();
      restoreFocus(place);
    }

    function drawRows() {
      closeMenu();
      closeMoveMenu();
      mount.textContent = "";
      movableRows = [];
      drawn = [];
      var blocks = list();
      if (!Array.isArray(draft.blocks)) {
        mount.appendChild(
          el(
            "p",
            "blocks-untouched-note",
            "Muokkaamaton osio: rivit ovat nykyiset kentät nykyisessä järjestyksessä."
          )
        );
      }
      // Display order: the pinned section label first, then the rest as
      // stored. Each row keeps its index in the stored list.
      var order = [];
      blocks.forEach(function (block, index) {
        if (block.type === "field" && block.name === PINNED) order.unshift(index);
        else order.push(index);
      });
      var pinned = order.length && blocks[order[0]].type === "field" &&
        blocks[order[0]].name === PINNED;
      var movable = pinned ? order.slice(1) : order;
      if (!order.length) {
        // An empty list (not an untouched one, which draws its defaults):
        // the box marks where blocks go; one arrives by + Lisää or by a
        // move from another section (LLM-COP-120).
        mount.appendChild(el("div", "blocks-drop-placeholder", "Pudota lohko tähän"));
        mount.appendChild(pill(0));
        return;
      }
      order.forEach(function (index, position) {
        var block = blocks[index];
        var row = el("div", "block-row");
        row.dataset.index = String(index);
        var neighbours = null;
        if (!(pinned && position === 0)) {
          var at = movable.indexOf(index);
          neighbours = {
            up: at > 0 ? movable[at - 1] : null,
            down: at < movable.length - 1 ? movable[at + 1] : null
          };
        }
        if (block.type === "field") {
          row.dataset.block = block.name;
          fieldRow(row, block, index, neighbours);
        } else {
          row.dataset.block = block.type;
          newRow(row, block, index, neighbours);
        }
        if (neighbours) movableRows.push({ row: row, index: index });
        if (movingBlocks.indexOf(block) !== -1) markMoving(row);
        drawn.push({ row: row, block: block });
        mount.appendChild(row);
        // A pill between this row and the next inserts before the next; the
        // last one inserts after this row.
        var next = order[position + 1];
        mount.appendChild(pill(next === undefined ? index + 1 : next));
      });
    }

    // Mark the row the server refused (`index` counted from 0) with its
    // reason; the rest of the list is untouched.
    function markError(index, reason) {
      clearError();
      var row = mount.querySelector('.block-row[data-index="' + index + '"]');
      if (!row) return false;
      row.classList.add("block-row-error");
      row.appendChild(
        el("div", "block-error-text", "Palvelin hylkäsi lohkon: " + reason + ".")
      );
      return true;
    }

    function clearError() {
      mount.querySelectorAll(".block-row-error").forEach(function (row) {
        row.classList.remove("block-row-error");
      });
      mount.querySelectorAll(".block-error-text").forEach(function (note) {
        note.remove();
      });
    }

    draw();
    return { markError: markError, clearError: clearError, redraw: draw };
  }

  window.createBlocksPanel = createBlocksPanel;
  createBlocksPanel.materialize = materialize;
  createBlocksPanel.insertAt = insertAt;
  createBlocksPanel.move = move;
  createBlocksPanel.moveTo = moveTo;
  createBlocksPanel.takeOut = takeOut;
  createBlocksPanel.putIn = putIn;
  createBlocksPanel.remove = remove;
  createBlocksPanel.addable = addable;
  createBlocksPanel.newBlock = newBlock;
  createBlocksPanel.otherFields = otherFields;
  createBlocksPanel.addressUnset = addressUnset;
  // The word each block type is shown by, for the drag on the page
  // (direct-edit.js, LLM-COP-127), which names the block a refused move left
  // in place.
  createBlocksPanel.typeWords = TYPE_WORDS;
})();
