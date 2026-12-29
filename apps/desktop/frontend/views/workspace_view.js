/* Screen 3: Main Native Workspace (Individual Horizontal Rule Tiles + Flat Upload Bar) — LV.Views.Workspace */

window.LV = window.LV || {};
LV.Views = LV.Views || {};

LV.Views.Workspace = function () {
  const pol = LV.getActivePolicy();
  if (!pol) return "";

  const totalCats = pol.entity_types.length;
  const activeCats = LV.store.enabledCategories.size;

  const typesHtml = pol.entity_types
    .map((t) =>
      LV.Components.ToggleRow({
        title: t.label_tr,
        tooltip: t.description_tr,
        checked: LV.store.enabledCategories.has(t.category),
        onChange: `LV.Actions.toggleCategory('${t.category}', this)`,
      })
    )
    .join("");

  const rulesHtml = pol.protection_rules
    .map((r) =>
      LV.Components.ToggleRow({
        title: r.label_tr,
        description: r.description_tr,
        checked: LV.store.enabledProtectionRules.has(r.rule_id),
        onChange: `LV.Actions.toggleProtection('${r.rule_id}', this)`,
      })
    )
    .join("");

  const bulkActionsHtml = `
    ${LV.Components.Button({ label: "Tümünü Aç", variant: "ghost", size: "sm", onClick: "LV.Actions.setAllCategories(true)" })}
    <span class="lv-dot-sep">·</span>
    ${LV.Components.Button({ label: "Tümünü Kapat", variant: "ghost", size: "sm", onClick: "LV.Actions.setAllCategories(false)" })}
  `;

  const uploadBlock = LV.store.isProcessing
    ? `
      <div class="lv-progress-surface">
        <div style="display:flex; align-items:center; justify-content:space-between; gap:16px;">
          <div>
            <div id="progStage" style="font-size:14.5px; font-weight:600; color:var(--color-text-primary);">${LV.esc(LV.store.progress.stage_label_tr || "Belge işleniyor...")}</div>
            <div id="progDetail" style="font-size:12.5px; color:var(--color-text-muted); margin-top:3px;">${LV.esc(LV.store.progress.detail || "")}</div>
          </div>
          <div style="display:flex; align-items:center; gap:14px;">
            <span id="progPct" style="font-family:var(--font-mono); font-size:13px; font-weight:600; color:var(--color-text-secondary);">${LV.store.progress.percent || 0}%</span>
            ${LV.Components.Button({ label: "İptal Et", variant: "secondary", size: "sm", onClick: "LV.Actions.cancelJob()" })}
          </div>
        </div>
        <div class="lv-progress-bar">
          <div id="progFill" class="lv-progress-bar__fill" style="width:${LV.store.progress.percent || 0}%;"></div>
        </div>
      </div>
    `
    : `
      <div class="lv-upload-bar" onclick="LV.Actions.pickAndProcess()">
        <div class="lv-upload-bar__left">
          <span class="lv-upload-bar__icon">${LV.ICONS.upload}</span>
          <div class="lv-upload-bar__title">Anonimleştirilecek belgeyi seçin</div>
        </div>
        ${LV.Components.Button({ label: "Belge Seç", variant: "primary", size: "md", icon: LV.ICONS.upload })}
      </div>
    `;

  return `
    ${LV.Components.TopBar({ showUserMenu: true })}
    <main class="lv-workspace-page">
      ${LV.Components.PageHeader({ title: pol.title_tr })}

      <div class="lv-workspace-body">
        ${uploadBlock}

        <div>
          ${LV.Components.SectionHeader({
            title: "Maskelenecek veri tipleri",
            meta: `${activeCats} / ${totalCats}`,
            metaId: "catCounter",
            actionsHtml: bulkActionsHtml,
          })}
          <div id="catList" class="lv-list">${typesHtml}</div>
        </div>

        <div>
          ${LV.Components.SectionHeader({
            title: "İstisnalar (Dokunulmayacaklar)",
            meta: `${LV.store.enabledProtectionRules.size} / ${pol.protection_rules.length}`,
            metaId: "ruleCounter",
          })}
          <div id="ruleList" class="lv-list lv-list--2">${rulesHtml}</div>
        </div>
      </div>
    </main>
  `;
};
