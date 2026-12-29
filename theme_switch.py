"""The Light, Dark and Auto switch in the sidebar.

Streamlit has no Python command for changing the theme, so the switch presses the
matching button in Streamlit's own menu. If a later version renames that button,
the choice is still saved and the page reloads to apply it.
"""
import streamlit as st

ICONS = {
    "Light": '<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
    "Dark": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    "System": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
}
NAMES = {"Light": "Light", "Dark": "Dark", "System": "Auto"}

HTML = '<div class="switch" role="group" aria-label="Theme">' + "".join(
    f'<button type="button" data-mode="{mode}" aria-pressed="false"'
    f'{" title=" + chr(34) + "Follow this device" + chr(34) if mode == "System" else ""}>'
    f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[mode]}</svg>{name}</button>'
    for mode, name in NAMES.items()) + "</div>"

CSS = """
.switch { display: flex; gap: 2px; padding: 3px; border-radius: 8px; background: rgba(223, 232, 242, .1); }
button { flex: 1; display: flex; align-items: center; justify-content: center; gap: 6px; padding: 6px 4px;
  border: 0; border-radius: 6px; background: none; color: #b9c6d4; font: 500 13px var(--st-font), sans-serif; cursor: pointer; }
button:hover { color: #fff; }
button:focus-visible { outline: 2px solid #6db0f5; outline-offset: 1px; }
button[aria-pressed="true"] { background: rgba(223, 232, 242, .2); color: #fff; }
svg { width: 15px; height: 15px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
"""

JS = """
const ITEM = "stMainMenuItem-theme-";
const find = (id) => document.querySelector(`[data-testid="${id}"]`);
const key = (path) => `stActiveTheme-${path}-v2`;

export default function ({ parentElement, data, setTriggerValue }) {
  const buttons = [...parentElement.querySelectorAll("button")];
  const mark = (mode) => buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));

  // Streamlit remembers the theme separately for each page address, so save it for all of them.
  const save = (mode) => [location.pathname, ...data.paths].forEach(
    (path) => localStorage.setItem(key(path), JSON.stringify(mode)));

  let saved = "System";
  try { saved = JSON.parse(localStorage.getItem(key(location.pathname))) || saved; } catch {}
  mark(saved);

  // Runs for this switch and for Streamlit's own menu, so the two always agree.
  const chosen = (event) => {
    const item = event.target.closest?.(`[data-testid^="${ITEM}"]`);
    if (!item) return;
    const mode = item.dataset.testid.slice(ITEM.length);
    save(mode);
    mark(mode);
    setTimeout(() => setTriggerValue("changed", mode), 150);  // redraws the charts in the new colours
  };
  document.addEventListener("click", chosen);

  const choose = async (mode) => {
    if (!find(ITEM + mode)) find("stMainMenuButton")?.click();
    for (let i = 0; i < 20 && !find(ITEM + mode); i++) await new Promise((r) => setTimeout(r, 25));
    const item = find(ITEM + mode);
    if (!item) { save(mode); location.reload(); return; }
    item.click();
    if (find(ITEM + mode)) find("stMainMenuButton")?.click();  // close the menu if it stayed open
  };
  buttons.forEach((b) => { b.onclick = () => choose(b.dataset.mode); });
  return () => document.removeEventListener("click", chosen);
}
"""

_switch = st.components.v2.component("theme_switch", html=HTML, css=CSS, js=JS)


def show(pages):
    with st.sidebar:
        _switch(key="theme-switch", data={"paths": [f"/{page.url_path}" for page in pages]},
                on_changed_change=lambda: None)
