/* Global Section Header Component — LV.Components.SectionHeader */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.SectionHeader = function ({ title, meta = "", actionsHtml = "", metaId = "" } = {}) {
  const metaIdAttr = metaId ? `id="${LV.esc(metaId)}"` : "";
  const rightContent = actionsHtml
    ? `<div class="lv-section-actions">${actionsHtml}</div>`
    : meta
      ? `<div ${metaIdAttr} class="lv-section-meta">${LV.esc(meta)}</div>`
      : "";

  return `
    <div class="lv-section-head">
      <div class="lv-section-title-wrap">
        <div class="lv-section-title">${LV.esc(title)}</div>
        ${actionsHtml && meta ? `<span ${metaIdAttr} class="lv-section-meta">${LV.esc(meta)}</span>` : ""}
      </div>
      ${rightContent}
    </div>
  `;
};
