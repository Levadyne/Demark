/* Global Architectural Minimalist Input Component — LV.Components.Input */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.Input = function ({
  id,
  label = "",
  type = "text",
  placeholder = "",
  value = "",
  size = "md", // "sm" | "md"
  onInput = "",
  onKeyDown = "",
}) {
  const sizeCls = size === "sm" ? "lv-input--sm" : "";
  const labelHtml = label ? `<label class="lv-label" for="${LV.esc(id)}">${LV.esc(label)}</label>` : "";
  const onInputAttr = onInput ? `oninput="${onInput}"` : "";
  const onKeyAttr = onKeyDown ? `onkeydown="${onKeyDown}"` : "";

  return `
    <div class="lv-field">
      ${labelHtml}
      <div class="lv-input-wrap">
        <input
          id="${LV.esc(id)}"
          type="${LV.esc(type)}"
          class="lv-input ${sizeCls}"
          placeholder="${LV.esc(placeholder)}"
          value="${LV.esc(value)}"
          autocomplete="off"
          ${onInputAttr}
          ${onKeyAttr}
        />
        <span class="lv-input-bar" aria-hidden="true"></span>
      </div>
    </div>
  `;
};
