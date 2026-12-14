/* Loads the Stage on demand: its CSS and JS are added when #stage is within one screen of the viewport, or when #stg-start is
   pressed. It runs once, makes no request of its own and keeps nothing. Any failure shows #stg-fallback (docs/SITE.md;
   tests/test_stage_static.py::test_the_loader_is_small_and_quiet). */
(function () {
  "use strict";
  var section = document.getElementById("stage");
  if (!section) return;
  var button = document.getElementById("stg-start");
  var fallback = document.getElementById("stg-fallback");
  var observer = null;
  var started = false;

  function fail() {
    if (fallback) fallback.hidden = false;
  }

  function booted() {
    var api = window.ToolForgeStage;
    if (!api || !api.boot || typeof api.boot.start !== "function") return fail();
    try {
      var result = api.boot.start(section);
      if (result && typeof result.catch === "function") result.catch(fail);
    } catch (error) {
      fail();
    }
  }

  function start() {
    if (started) return;
    started = true;
    if (observer) observer.disconnect();
    var css = section.getAttribute("data-css");
    var js = section.getAttribute("data-js");
    if (!css || !js) return fail();
    var link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = css;
    link.addEventListener("error", fail);
    var script = document.createElement("script");
    script.src = js;
    script.addEventListener("load", booted);
    script.addEventListener("error", fail);
    document.head.appendChild(link);
    document.head.appendChild(script);
  }

  if (button) button.addEventListener("click", start);
  if ("IntersectionObserver" in window) {
    observer = new IntersectionObserver(
      function (entries) {
        for (var i = 0; i < entries.length; i++) {
          if (entries[i].isIntersecting) return start();
        }
      },
      { rootMargin: "100% 0%" }
    );
    observer.observe(section);
  }
})();
