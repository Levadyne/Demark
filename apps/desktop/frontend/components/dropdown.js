/* Global Dropdown Component (Header · Body · Footer) — LV.Components.Dropdown */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.Dropdown = function ({
  isOpen = false,
  headerTitle = "",
  headerMeta = "",
  items = [],       // [{ label, onClick, active? }]
  footerItems = [], // [{ label, onClick }]
} = {}) {
  const headerHtml = headerTitle
    ? `
      <div class="lv-dropdown__header">
        <div class="lv-dropdown__title">${LV.esc(headerTitle)}</div>
        ${headerMeta ? `<div class="lv-dropdown__meta">${LV.esc(headerMeta)}</div>` : ""}
      </div>
    `
    : "";

  const bodyHtml = items
    .map(
      (item) => `
        <button type="button" class="lv-dropdown__item ${item.active ? "is-active" : ""}" onclick="${item.onClick}">
          <span>${LV.esc(item.label)}</span>
        </button>
      `
    )
    .join("");

  const footerHtml = footerItems.length
    ? `
      <div class="lv-dropdown__footer">
        ${footerItems
          .map(
            (item) => `
              <button type="button" class="lv-dropdown__item" onclick="${item.onClick}">
                <span>${LV.esc(item.label)}</span>
              </button>
            `
          )
          .join("")}
      </div>
    `
    : "";

  return `
    <div class="lv-dropdown ${isOpen ? "is-open" : ""}" onclick="event.stopPropagation()">
      ${headerHtml}
      <div class="lv-dropdown__body">${bodyHtml}</div>
      ${footerHtml}
    </div>
  `;
};
