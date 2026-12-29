/* Global Modal Dialog Component (Header · Body · Footer) — LV.Components.Modal */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.Modal = function ({
  isOpen = false,
  title = "",
  bodyHtml = "",
  footerHtml = "",
  onClose = "",
} = {}) {
  if (!isOpen) return "";
  const backdropClick = onClose ? `onclick="if(event.target===this){${onClose}}"` : "";
  const closeBtn = onClose
    ? `<button type="button" class="lv-modal__close" aria-label="Kapat" onclick="${onClose}">&times;</button>`
    : "";

  return `
    <div class="lv-modal-backdrop is-open" ${backdropClick}>
      <div class="lv-modal" role="dialog" aria-modal="true">
        <div class="lv-modal__header">
          <div class="lv-modal__title">${LV.esc(title)}</div>
          ${closeBtn}
        </div>
        <div class="lv-modal__body">${bodyHtml}</div>
        ${footerHtml ? `<div class="lv-modal__footer">${footerHtml}</div>` : ""}
      </div>
    </div>
  `;
};
