/* Global Vertical Page Indicator & Prev/Next Control — LV.Components.PageRail */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.PageRail = function ({ currentPage = 1, totalPages = 1 } = {}) {
  if (totalPages <= 1) return "";

  const ticksHtml = Array.from({ length: totalPages }, (_, idx) => {
    const p = idx + 1;
    const isActive = p === currentPage;
    return `
      <button
        type="button"
        class="lv-page-tick ${isActive ? "is-active" : ""}"
        title="Sayfa ${p}"
        aria-label="Sayfa ${p}"
        onclick="LV.Actions.goToPage(${p})"
      ></button>
    `;
  }).join("");

  return `
    <nav class="lv-page-rail" aria-label="Sayfa Gezinme">
      <button
        type="button"
        class="lv-pager-btn"
        title="Önceki sayfa"
        ${currentPage <= 1 ? "disabled" : ""}
        onclick="LV.Actions.prevPage()"
      >
        <svg class="icon" viewBox="0 0 24 24"><polyline points="18 15 12 9 6 15"/></svg>
      </button>

      <div class="lv-page-ticks">
        ${ticksHtml}
      </div>

      <div class="lv-page-counter">${currentPage} / ${totalPages}</div>

      <button
        type="button"
        class="lv-pager-btn"
        title="Sonraki sayfa"
        ${currentPage >= totalPages ? "disabled" : ""}
        onclick="LV.Actions.nextPage()"
      >
        <svg class="icon" viewBox="0 0 24 24"><polyline points="6 9 12 15 18 9"/></svg>
      </button>
    </nav>
  `;
};
