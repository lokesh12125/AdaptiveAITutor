// Runs before first paint: apply the saved (or system) theme and the UI scale
// (text-size choice and zoom fix; see src/lib/uiScale.ts) so nothing jumps.
try {
  var saved = localStorage.getItem("eg-theme");
  var dark = saved ? saved === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.classList.toggle("dark", dark);

  var factors = { large: 1.12, larger: 1.25 };
  var scale = factors[localStorage.getItem("eg-text")] || 1;
  if (localStorage.getItem("eg-zoomfix") === "on" && screen.width && innerWidth) {
    var z = screen.width / innerWidth;
    if (z < 0.9) {
      var base = function (w) { return w < 640 ? 15 : Math.min(28, Math.max(16, 0.0045 * w + 9.5)); };
      scale *= Math.min(2.5, Math.max(1, base(screen.width) / z / base(innerWidth)));
    }
  }
  document.documentElement.style.setProperty("--ui-scale", scale.toFixed(3));
} catch (_) {}
