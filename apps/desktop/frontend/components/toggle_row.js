/* Global Setting Row Component with Precision Hardware Toggle — LV.Components.ToggleRow */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.ToggleRow = function ({ title, description = "", tooltip = "", checked = false, onChange = "" }) {
  const titleAttr = tooltip && !description ? `title="${LV.esc(tooltip)}"` : "";
  return `
    <label class="lv-setting-row ${description ? "lv-setting-row--detailed" : ""} ${checked ? "is-checked" : ""}" ${titleAttr}>
      <div class="lv-setting-row__copy">
        <span class="lv-setting-row__title">${LV.esc(title)}</span>
        ${description ? `<span class="lv-setting-row__desc">${LV.esc(description)}</span>` : ""}
      </div>
      ${LV.Components.Toggle({ checked, onChange, ariaLabel: title })}
    </label>
  `;
};
