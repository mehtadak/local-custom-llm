/**
 * Build an element. String children become text nodes, never HTML,
 * so file names and other user-supplied text can't inject markup.
 * Empty children (null, false) are skipped.
 */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === false || value == null) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.filter((child) => child != null && child !== false));
  return el;
}

/** The API sends timestamps without a timezone; they are UTC, so say so before parsing. */
export function formatDate(iso) {
  const hasZone = /(Z|[+-]\d\d:\d\d)$/.test(iso);
  const date = new Date(hasZone ? iso : `${iso}Z`);
  return date.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

/** A button that needs two clicks. The first arms it, the second runs onConfirm. It disarms itself after 4 seconds. */
export function confirmButton({
  label, armedLabel, ariaLabel, armedAriaLabel,
  className = "btn btn-text", disabled = false, onConfirm,
}) {
  const btn = h("button", { class: className, type: "button", "aria-label": ariaLabel, disabled }, label);
  let timer;

  const disarm = () => {
    clearTimeout(timer);
    btn.classList.remove("is-danger");
    btn.textContent = label;
    btn.setAttribute("aria-label", ariaLabel);
  };

  btn.addEventListener("click", async () => {
    if (!btn.classList.contains("is-danger")) {
      btn.classList.add("is-danger");
      btn.textContent = armedLabel;
      btn.setAttribute("aria-label", armedAriaLabel);
      timer = setTimeout(disarm, 4000);
      return;
    }
    disarm();
    btn.disabled = true;
    try {
      await onConfirm();
    } finally {
      btn.disabled = false;
    }
  });
  return btn;
}