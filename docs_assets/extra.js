(() => {
  const root = document.documentElement;
  const KEY = "focus-mode";
  let button;

  const read = () => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } };

  function setFocus(on) {
    root.classList.toggle("focus-mode", on);
    button?.setAttribute("aria-pressed", String(on));
    try { localStorage.setItem(KEY, on ? "1" : "0"); } catch {}
  }

  function addButton() {
    if (document.querySelector(".focus-toggle")) return;
    button = document.createElement("button");
    button.type = "button";
    button.className = "md-header__button md-icon focus-toggle";
    button.title = "Focus mode (z)";
    button.setAttribute("aria-label", "Focus mode");
    button.innerHTML =
      '<svg viewBox="0 0 24 24"><path d="M4 4h6v2H6v4H4zm10 0h6v6h-2V6h-4zM4 14h2v4h4v2H4zm14 0h2v6h-6v-2h4z"/></svg>';
    button.addEventListener("click", () => setFocus(!root.classList.contains("focus-mode")));
    document.querySelector(".md-header__inner [data-md-component=search], .md-header__inner .md-search")
      ?.before(button);
  }

  const bar = document.createElement("div");
  bar.className = "read-progress";
  document.body.append(bar);

  function progress() {
    const max = root.scrollHeight - innerHeight;
    bar.style.transform = `scaleX(${max > 0 ? Math.min(scrollY / max, 1) : 0})`;
  }
  addEventListener("scroll", progress, { passive: true });

  addEventListener("keydown", (e) => {
    if (e.key !== "z" || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.closest("input, textarea, select, [contenteditable]")) return;
    setFocus(!root.classList.contains("focus-mode"));
  });

  function init() {
    addButton();
    setFocus(read());
    progress();
  }

  // document$ re-fires on every instant-navigation page load
  if (window.document$) document$.subscribe(init); else init();
})();
