/* The phone's Teksti | Kuva switch on a split band (LLM-COP-84).
 *
 * A band whose owner chose Välilehdet for the phone is served with its two
 * halves — .v2-band-media and .v2-band-copy, each a role="tabpanel" — and a
 * role="tablist" carrying `hidden` (app/templates/page_v2.html, band_tabs).
 * page_v2.html loads this file only when some band asked for the switch.
 *
 * Under the phone width (the stylesheet's own breakpoint) this lifts the
 * list's `hidden`, selects Teksti — the text first, the picture one tap away
 * (LLM-COP-84, answer 4) — and hides the other panel. Click, Left/Right and
 * Home/End move the selection, the WAI-ARIA tabs pattern with automatic
 * activation. Leaving the phone width puts back every `hidden` this file
 * took away or set, so on PC both halves are drawn and no tab is.
 *
 * Both halves stay in the DOM throughout: only the attribute moves, so the
 * in-place editor (direct-edit.js) keeps every binding in either panel. No
 * swipe: a tap reaches the picture, and a swipe would fight page scroll.
 * Without this script nothing is hidden and both halves stack.
 */
(function () {
  "use strict";

  // style-v2.css's phone block is @media (max-width: 720px); the two must
  // agree or a width between them would show the switch over a PC grid.
  var phone = window.matchMedia("(max-width: 720px)");
  var lists = document.querySelectorAll(".v2-band-tabs[role='tablist']");

  function tabsOf(list) {
    return Array.prototype.slice.call(list.querySelectorAll("[role='tab']"));
  }

  function panelOf(tab) {
    return document.getElementById(tab.getAttribute("aria-controls"));
  }

  function select(list, chosen, focus) {
    tabsOf(list).forEach(function (tab) {
      var on = tab === chosen;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      var panel = panelOf(tab);
      if (panel) panel.hidden = !on;
    });
    if (focus) chosen.focus();
  }

  function apply() {
    Array.prototype.forEach.call(lists, function (list) {
      var tabs = tabsOf(list);
      if (phone.matches) {
        list.hidden = false;
        select(list, tabs[0], false);
      } else {
        list.hidden = true;
        tabs.forEach(function (tab) {
          var panel = panelOf(tab);
          if (panel) panel.hidden = false;
        });
      }
    });
  }

  Array.prototype.forEach.call(lists, function (list) {
    var tabs = tabsOf(list);
    tabs.forEach(function (tab, index) {
      tab.addEventListener("click", function () {
        select(list, tab, false);
      });
      tab.addEventListener("keydown", function (event) {
        var next = null;
        if (event.key === "ArrowRight") next = tabs[(index + 1) % tabs.length];
        else if (event.key === "ArrowLeft") {
          next = tabs[(index - 1 + tabs.length) % tabs.length];
        } else if (event.key === "Home") next = tabs[0];
        else if (event.key === "End") next = tabs[tabs.length - 1];
        if (!next) return;
        event.preventDefault();
        select(list, next, true);
      });
    });
  });

  // addEventListener("change") on a MediaQueryList is the current API; the
  // older addListener is kept for a browser that predates it.
  if (phone.addEventListener) phone.addEventListener("change", apply);
  else phone.addListener(apply);
  apply();
})();
