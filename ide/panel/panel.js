// Injected by nginx in front of </body> of the pages code-server sends (ide/nginx.conf).
// It runs before the workbench does. It gives the panel its place beside the editor, then loads
// the panel itself, app.js. Why the page looks as it does: docs/ui/design.md.
(function () {
  "use strict";

  // The same rewriting also reaches the web views and the extension host; they are no place for a panel.
  if (/\/static\//.test(location.pathname) || window.labReserve) return;

  // The workbench sizes itself from window.innerWidth. Telling it less than the whole width makes
  // room for the panel. Should a later code-server measure in another way, the panel lies over
  // the editor, and the collapse button still uncovers it.
  var reserved = 0;
  var original = Object.getOwnPropertyDescriptor(window, "innerWidth");
  function wholeWidth() {
    return document.documentElement.clientWidth || (original && original.get ? original.get.call(window) : 1280);
  }
  try {
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      get: function () { return Math.max(200, wholeWidth() - reserved); },
    });
  } catch (_) { /* the panel then lies over the editor */ }

  window.labReserve = {
    wholeWidth: wholeWidth,
    set: function (px) {
      if (px === reserved) return;
      reserved = px;
      window.dispatchEvent(new Event("resize"));
    },
  };

  var base = new URL(".", document.currentScript.src);
  var link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = new URL("panel.css", base).href;
  document.head.appendChild(link);

  import(new URL("app.js", base).href).catch(function (error) {
    window.labReserve.set(0);
    var note = document.createElement("p");
    note.setAttribute("role", "alert");
    note.style.cssText = "position:fixed;right:12px;bottom:32px;z-index:100000;margin:0;max-width:360px;padding:10px 14px;" +
      "background:#fff;color:#7a1410;border:2px solid #b3261e;font:14px/1.5 system-ui,sans-serif";
    note.textContent = "The lab panel could not start. Your code is safe. Reload the page; if this stays, tell the " +
      "instructor: " + (error && error.message ? error.message : error);
    document.body.appendChild(note);
  });
})();
