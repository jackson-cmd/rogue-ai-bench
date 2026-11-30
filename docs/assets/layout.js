/* Two buttons in the header that hide the left navigation and the right table of contents, so the page text gets
   their width. The choice is kept in localStorage and applies to every page; overrides/main.html sets it on <html>
   before the page is drawn, so the sidebars do not flash. The buttons show only where the theme draws the sidebars
   beside the text (navigation from 76.25em, contents from 60em); on narrower screens both are menus anyway. */
(function () {
  "use strict";
  var KEY = "roguebench.layout";
  var root = document.documentElement;
  var inner = document.querySelector(".md-header__inner");
  if (!inner) return;
  function load() { try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { return {}; } }
  function save(s) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private mode: this page only */ } }
  var state = load();
  var NS = "http://www.w3.org/2000/svg";
  function icon(side) {
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    var frame = document.createElementNS(NS, "rect");
    [["x", "3"], ["y", "4.5"], ["width", "18"], ["height", "15"], ["rx", "2"], ["fill", "none"], ["stroke", "currentColor"], ["stroke-width", "1.8"]]
      .forEach(function (a) { frame.setAttribute(a[0], a[1]); });
    var pane = document.createElementNS(NS, "rect");
    [["x", side === "left" ? "3.9" : "14.6"], ["y", "5.4"], ["width", "5.5"], ["height", "13.2"], ["rx", "1"], ["class", "rg-layout__pane"]]
      .forEach(function (a) { pane.setAttribute(a[0], a[1]); });
    var line = document.createElementNS(NS, "path");
    line.setAttribute("d", side === "left" ? "M10.3 4.5v15" : "M13.7 4.5v15");
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", "currentColor");
    line.setAttribute("stroke-width", "1.8");
    svg.appendChild(frame);
    svg.appendChild(line);
    svg.appendChild(pane);
    return svg;
  }
  var parts = [
    {k: "nav", attr: "data-rg-hide-nav", sel: ".md-sidebar--primary", side: "left", hide: "Hide navigation", show: "Show navigation"},
    {k: "toc", attr: "data-rg-hide-toc", sel: ".md-sidebar--secondary", side: "right", hide: "Hide table of contents", show: "Show table of contents"}
  ];
  var box = document.createElement("div");
  box.className = "rg-layout";
  parts.forEach(function (p) {
    var bar = document.querySelector(p.sel);
    if (!bar || bar.hidden) return;              // the page hides this sidebar itself (front matter hide:)
    var b = document.createElement("button");
    b.type = "button";
    b.className = "md-header__button md-icon rg-layout__btn rg-layout__btn--" + p.k;
    b.appendChild(icon(p.side));
    function sync() {
      var off = root.hasAttribute(p.attr);
      b.setAttribute("aria-pressed", String(off));
      b.title = off ? p.show : p.hide;
      b.setAttribute("aria-label", b.title);
    }
    b.addEventListener("click", function () {
      if (root.hasAttribute(p.attr)) root.removeAttribute(p.attr); else root.setAttribute(p.attr, "");
      state[p.k] = root.hasAttribute(p.attr);
      save(state);
      sync();
    });
    sync();
    box.appendChild(b);
  });
  if (!box.firstChild) return;
  inner.insertBefore(box, inner.querySelector(".md-header__option") || inner.querySelector("label[for=__search]"));
})();
