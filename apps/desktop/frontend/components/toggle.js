/* Global Monochrome Pill Toggle Switch Component — LV.Components.Toggle */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.Toggle = function ({
  checked = false,
  onChange = "",
  disabled = false,
  ariaLabel = "",
} = {}) {
  const ariaAttr = ariaLabel ? `aria-label="${LV.esc(ariaLabel)}"` : "";
  const disAttr = disabled ? "disabled" : "";
  return `
    <span class="lv-switch ${checked ? "is-on" : ""}">
      <input
        type="checkbox"
        class="lv-switch__input"
        ${checked ? "checked" : ""}
        ${disAttr}
        ${ariaAttr}
        onchange="${onChange}"
      />
      <span class="lv-switch__track" aria-hidden="true">
        <span class="lv-switch__thumb"></span>
      </span>
    </span>
  `;
};
