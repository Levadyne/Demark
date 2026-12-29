/* Screen 4: Focused Document Review, Collapsible Inspector & Export Modal — LV.Views.Review */

window.LV = window.LV || {};
LV.Views = LV.Views || {};

LV.Views._renderSpans = function (text, spans, mode) {
  if (!spans || spans.length === 0) return LV.esc(text);
  let html = "";
  let cursor = 0;
  for (const sp of spans) {
    if (sp.start < cursor) continue;
    html += LV.esc(text.slice(cursor, sp.start));
    if (mode === "masked") {
      html += `<span class="lv-pill" title="Orijinal: ${LV.esc(sp.original)}" onclick="LV.Actions.focusEntity('${sp.entity_id}')">${LV.esc(sp.replacement)}</span>`;
    } else if (mode === "diff_orig") {
      html += `<span class="lv-pill-diff" title="Maske: ${LV.esc(sp.replacement)}" onclick="LV.Actions.focusEntity('${sp.entity_id}')">${LV.esc(sp.original)}</span>`;
    } else {
      html += `<span class="lv-pill-orig" title="Maske: ${LV.esc(sp.replacement)}" onclick="LV.Actions.focusEntity('${sp.entity_id}')">${LV.esc(sp.original)}</span>`;
    }
    cursor = sp.end;
  }
  html += LV.esc(text.slice(cursor));
  return html;
};

LV.Views._renderDrawer = function () {
  const a = LV.store.analysis;
  if (!a || !LV.store.drawerOpen) return "";

  let bodyHtml = "";
  if (LV.store.drawerTab === "entities") {
    const q = LV.store.searchQuery.toLowerCase();
    const list = a.entities.filter(
      (e) => !q || e.canonical_name.toLowerCase().includes(q) || e.label.toLowerCase().includes(q)
    );
    bodyHtml = `
      ${LV.Components.Input({
        id: "entitySearchInput",
        size: "sm",
        placeholder: "Varlık veya kod ara...",
        value: LV.store.searchQuery,
        onInput: "LV.Actions.setSearch(this.value)",
      })}
      ${list
        .map((e) => {
          const isRev = LV.store.revealedEntities.has(e.entity_id);
          return `
          <div class="lv-entity-item ${e.is_active ? "is-checked" : ""}" title="${e.count} geçiş">
            <div class="lv-entity-item__line">
              <span class="lv-entity-item__tag">${LV.esc(e.label)}</span>
              <span class="lv-entity-item__name ${isRev ? "" : "is-hidden"}" data-reveal-for="${LV.esc(e.entity_id)}">${LV.esc(e.canonical_name)}</span>
            </div>
            <div class="lv-entity-item__right">
              <span class="lv-entity-item__count">${e.count}&times;</span>
              <button
                type="button"
                class="lv-eye-btn ${isRev ? "is-active" : ""}"
                title="${isRev ? "Gizle" : "Orijinali göster"}"
                aria-label="Orijinali göster"
                onclick="LV.Actions.toggleRevealEntity('${e.entity_id}', this)"
              >${isRev ? LV.ICONS.eyeOff : LV.ICONS.eye}</button>
              <label style="display:inline-flex; align-items:center; cursor:pointer;">
                ${LV.Components.Toggle({
                  checked: e.is_active,
                  ariaLabel: e.label,
                  onChange: `LV.Actions.toggleEntity('${e.entity_id}', this)`,
                })}
              </label>
            </div>
          </div>
        `;
        })
        .join("")}
    `;
  } else if (LV.store.drawerTab === "review") {
    bodyHtml =
      a.ambiguous.length === 0
        ? `<div style="text-align:center; padding:36px 12px; color:var(--color-text-secondary); font-size:13px;">Belirsiz veya çakışan referans yok.</div>`
        : a.ambiguous
            .map(
              (amb) => `
              <div style="padding:14px; background:var(--color-bg-surface); border:1px solid var(--color-border-subtle); border-left:3px solid var(--color-status-warn); border-radius:6px; display:flex; flex-direction:column; gap:8px;">
                <div style="font-family:var(--font-mono); font-size:12.5px; font-weight:700;">"${LV.esc(amb.exact_text)}"</div>
                <div style="font-size:12px; color:var(--color-text-secondary); line-height:1.45;">${LV.esc(amb.rationale)}</div>
                <div style="display:flex; flex-wrap:wrap; gap:6px;">
                  ${amb.candidate_names
                    .map((cn) =>
                      LV.Components.Button({
                        label: cn,
                        size: "sm",
                        onClick: `LV.Actions.resolveAmbiguous('${amb.ref_id}', '${LV.esc(cn)}')`,
                      })
                    )
                    .join("")}
                </div>
              </div>
            `
            )
            .join("");
  } else if (LV.store.drawerTab === "risks") {
    bodyHtml =
      a.indirect_risks.length === 0
        ? `<div style="text-align:center; padding:36px 12px; color:var(--color-text-secondary); font-size:13px;">Dolaylı kimlik ifşası riski tespit edilmedi.</div>`
        : a.indirect_risks
            .map(
              (r) => `
              <div style="padding:14px; background:var(--color-bg-surface); border:1px solid var(--color-border-subtle); border-left:3px solid var(--color-status-danger); border-radius:6px; display:flex; flex-direction:column; gap:6px;">
                <div style="font-family:var(--font-mono); font-size:11px; font-weight:700; color:var(--color-status-danger);">RİSK: ${LV.esc(r.risk_level)}</div>
                <div style="font-size:12.5px; font-style:italic; line-height:1.5;">"${LV.esc(r.excerpt)}"</div>
                <div style="font-size:12px; color:var(--color-text-secondary); line-height:1.45;">${LV.esc(r.rationale)}</div>
              </div>
            `
            )
            .join("");
  }

  return `
    <aside class="lv-drawer">
      <div class="lv-drawer__tabs">
        <button id="drawerEntitiesTab" type="button" class="lv-drawer__tab ${LV.store.drawerTab === "entities" ? "is-active" : ""}" onclick="LV.Actions.setDrawerTab('entities')">Varlıklar (${a.entities.filter((e) => e.is_active).length})</button>
        <button type="button" class="lv-drawer__tab ${LV.store.drawerTab === "review" ? "is-active" : ""}" onclick="LV.Actions.setDrawerTab('review')">İnceleme (${a.ambiguous.length})</button>
        <button type="button" class="lv-drawer__tab ${LV.store.drawerTab === "risks" ? "is-active" : ""}" onclick="LV.Actions.setDrawerTab('risks')">Risk (${a.indirect_risks.length})</button>
      </div>
      <div class="lv-drawer__body">${bodyHtml}</div>
    </aside>
  `;
};

LV.Views._renderExportModal = function () {
  const done = Boolean(LV.store.lastExportDir);
  const bodyHtml = `
    <div style="font-size:13px; color:var(--color-text-secondary); line-height:1.5;">
      Maskeli belge, eşleme anahtarı (JSON), denetim raporu ve SHA-256 doğrulama manifesti tek klasöre kaydedilir.
    </div>
    ${
      done
        ? `<div style="padding:10px 12px; border:1px solid var(--color-border-subtle); border-radius:6px; font-size:12.5px; word-break:break-all;">${LV.esc(LV.store.lastExportDir)}</div>`
        : LV.Components.Input({
            id: "exportPassphrase",
            label: "AES-256 Parolası (Opsiyonel)",
            type: "password",
            placeholder: "Şifresiz JSON için boş bırakın",
          })
    }
  `;
  const footerHtml = `
    ${LV.Components.Button({ label: "Kapat", variant: "ghost", size: "sm", onClick: "LV.Actions.closeExportModal()" })}
    ${
      done
        ? LV.Components.Button({ label: "Klasörü Aç", variant: "primary", size: "sm", onClick: "LV.Actions.openExportDir()" })
        : LV.Components.Button({ label: "Klasör Seç ve Kaydet", variant: "primary", size: "sm", onClick: "LV.Actions.confirmExport()" })
    }
  `;

  return LV.Components.Modal({
    isOpen: LV.store.exportModalOpen,
    title: "Paketi Dışa Aktar",
    onClose: "LV.Actions.closeExportModal()",
    bodyHtml,
    footerHtml,
  });
};

LV.Views._renderBlockContent = function (b) {
  if (LV.store.docMode === "diff" && b.spans && b.spans.length > 0) {
    return `
      <div class="lv-diff-block">
        <div class="lv-diff-block__orig">${LV.Views._renderSpans(b.text, b.spans, "diff_orig")}</div>
        <div>${LV.Views._renderSpans(b.text, b.spans, "masked")}</div>
      </div>
    `;
  }
  const mode = LV.store.docMode === "original" ? "original" : "masked";
  return LV.Views._renderSpans(b.text, b.spans, mode);
};

LV.Views._renderPageBlocks = function (blocks) {
  let html = "";
  let i = 0;
  while (i < blocks.length) {
    const b = blocks[i];

    // Group consecutive table cells belonging to the same table into a real HTML <table>
    if (b.kind === "table_cell" && b.table_coord) {
      const tIdx = b.table_coord.table_index;
      const rowsMap = new Map();
      while (i < blocks.length && blocks[i].kind === "table_cell" && blocks[i].table_coord && blocks[i].table_coord.table_index === tIdx) {
        const cell = blocks[i];
        const rIdx = cell.table_coord.row_index;
        if (!rowsMap.has(rIdx)) rowsMap.set(rIdx, []);
        rowsMap.get(rIdx).push(cell);
        i++;
      }
      const rowsHtml = Array.from(rowsMap.entries())
        .sort((a, c) => a[0] - c[0])
        .map(([rIdx, cells]) => {
          cells.sort((a, c) => a.table_coord.col_index - c.table_coord.col_index);
          const tag = rIdx === 0 ? "th" : "td";
          return `<tr>${cells.map((c) => `<${tag}>${LV.Views._renderBlockContent(c)}</${tag}>`).join("")}</tr>`;
        })
        .join("");
      html += `<table class="lv-doc-table"><tbody>${rowsHtml}</tbody></table>`;
      continue;
    }

    if (b.kind === "heading") {
      html += `<h2 class="lv-block lv-block--heading">${LV.Views._renderBlockContent(b)}</h2>`;
    } else if (b.kind === "list_item") {
      html += `<div class="lv-block lv-block--list">${LV.Views._renderBlockContent(b)}</div>`;
    } else {
      html += `<div class="lv-block">${LV.Views._renderBlockContent(b)}</div>`;
    }
    i++;
  }
  return html;
};

LV.Views.Review = function () {
  const a = LV.store.analysis;
  if (!a) return "";

  const totalPages = a.total_pages || 1;
  const currentPage = Math.max(1, Math.min(totalPages, LV.store.currentPage || 1));
  const pageBlocks = a.blocks.filter((b) => (b.page_number || 1) === currentPage);
  const paperHtml = LV.Views._renderPageBlocks(pageBlocks);

  const pagerBarHtml =
    totalPages > 1
      ? `
        <div class="lv-paper-footer">
          <span>Sayfa ${currentPage} / ${totalPages}</span>
        </div>
      `
      : "";

  const modeButtons = [
    ...(a.is_pdf ? [{ id: "pdf", label: "Orijinal PDF" }] : []),
    { id: "masked", label: "Maskeli" },
    { id: "original", label: "Orijinal" },
    { id: "diff", label: "Karşılaştırmalı" },
  ]
    .map((m) =>
      LV.Components.Button({
        label: m.label,
        variant: LV.store.docMode === m.id ? "primary" : "ghost",
        size: "sm",
        onClick: `LV.Actions.setDocMode('${m.id}')`,
      })
    )
    .join("");

  return `
    ${LV.Components.TopBar({ showUserMenu: true })}
    <div class="lv-review-bar">
      <div style="display:flex; align-items:center; gap:12px;">
        ${LV.Components.Button({ label: "Yeni Belge", variant: "ghost", size: "sm", icon: LV.ICONS.arrowLeft, onClick: "LV.Actions.backToWorkspace()" })}
        <span style="font-size:13.5px; font-weight:600; max-width:280px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${LV.esc(a.filename)}</span>
      </div>

      <div style="display:flex; align-items:center; gap:12px;">
        ${modeButtons}
      </div>

      <div style="display:flex; align-items:center; gap:8px;">
        ${LV.Components.Button({
          label: LV.store.drawerOpen ? "Paneli Kapat" : `Denetim (${a.entities.filter((e) => e.is_active).length})`,
          size: "sm",
          onClick: "LV.Actions.toggleDrawer()",
        })}
        ${LV.Components.Button({
          label: "Dışa Aktar",
          variant: "primary",
          size: "sm",
          icon: LV.ICONS.download,
          onClick: "LV.Actions.openExportModal()",
        })}
      </div>
    </div>

    <div class="lv-review-body">
      <div class="lv-paper-stage">
        <div class="lv-paper-scroll">
          ${
            LV.store.docMode === "pdf" && a.is_pdf
              ? `
                <div class="lv-pdf-sheet">
                  ${
                    LV.store.pdfPageLoading || !LV.store.pdfPageDataUrl
                      ? `<div class="lv-pdf-loading">Sayfa ${currentPage} hazırlanıyor...</div>`
                      : `<img class="lv-pdf-img" src="${LV.store.pdfPageDataUrl}" alt="Sayfa ${currentPage}" />`
                  }
                </div>
              `
              : `
                <article class="lv-paper">
                  <div id="paperContent" class="lv-paper__content">${paperHtml}</div>
                  ${pagerBarHtml}
                </article>
              `
          }
        </div>
        ${LV.Components.PageRail({ currentPage, totalPages })}
      </div>
      ${LV.Views._renderDrawer()}
    </div>
    ${LV.Views._renderExportModal()}
  `;
};
