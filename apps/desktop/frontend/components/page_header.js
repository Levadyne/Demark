/* Global Standardized Page Header Component (Title + Meta + Functional Action Slot) — LV.Components.PageHeader */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.PageHeader = function ({ title = "", meta = "", metaId = "", actionsHtml = "" } = {}) {
  const metaIdAttr = metaId ? `id="${LV.esc(metaId)}"` : "";
  const metaHtml = meta ? `<span ${metaIdAttr} class="lv-page-header__meta">${LV.esc(meta)}</span>` : "";
  const rightHtml = actionsHtml ? `<div class="lv-page-header__actions">${actionsHtml}</div>` : "";

  return `
    <div class="lv-page-header">
      <div class="lv-page-header__left">
        <h1 class="lv-page-header__title">${LV.esc(title)}</h1>
        ${metaHtml}
      </div>
      ${rightHtml}
    </div>
  `;
};
