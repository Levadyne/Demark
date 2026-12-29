/* ============================================================================
   LEVADYNE Frontend Controller & Actions (app.js)
   ============================================================================ */

window.LV = window.LV || {};

LV.render = function () {
  const root = document.getElementById("appRoot");
  if (!root) return;

  if (LV.store.view === "login") {
    root.innerHTML = LV.Views.Login();
  } else if (LV.store.view === "onboarding") {
    root.innerHTML = LV.Views.Onboarding();
  } else if (LV.store.view === "workspace") {
    root.innerHTML = LV.Views.Workspace();
  } else if (LV.store.view === "settings") {
    root.innerHTML = LV.Views.Settings();
  } else if (LV.store.view === "review") {
    root.innerHTML = LV.Views.Review();
  }
};

LV.Actions = {
  setAuthMode(mode) {
    LV.store.authMode = mode;
    LV.store.authError = "";
    LV.render();
  },

  async submitRegister() {
    const dname = (document.getElementById("authDisplayName")?.value || "").trim();
    const uname = (document.getElementById("authUsername")?.value || "").trim();
    const pwd = document.getElementById("authPassword")?.value || "";
    if (!window.pywebview) return;

    const res = await window.pywebview.api.register_user(uname, dname, pwd);
    if (!res || !res.ok) {
      LV.Alert.show((res && res.error) || "Kayıt başarısız.", { variant: "error" });
      return;
    }
    LV.store.user = res.user;
    LV.store.authError = "";
    // First login: no default_profile_id -> go to one-time onboarding
    LV.store.view = res.user.default_profile_id ? "workspace" : "onboarding";
    if (res.user.default_profile_id) LV.applyPolicyDefaults(res.user.default_profile_id);
    LV.render();
  },

  async submitLogin() {
    const uname = (document.getElementById("authUsername")?.value || "").trim();
    const pwd = document.getElementById("authPassword")?.value || "";
    if (!window.pywebview) return;

    const res = await window.pywebview.api.login_user(uname, pwd);
    if (!res || !res.ok) {
      LV.Alert.show((res && res.error) || "Giriş başarısız.", { variant: "error" });
      return;
    }
    LV.store.user = res.user;
    LV.store.authError = "";
    if (res.user.default_profile_id) {
      LV.applyPolicyDefaults(res.user.default_profile_id);
      LV.store.view = "workspace";
    } else {
      LV.store.view = "onboarding";
    }
    LV.render();
  },

  async completeOnboarding(profileId) {
    if (window.pywebview) {
      const res = await window.pywebview.api.set_user_profile(profileId);
      if (res && res.ok) LV.store.user = res.user;
    }
    LV.applyPolicyDefaults(profileId);
    LV.store.view = "workspace";
    LV.render();
  },

  toggleUserMenu(ev) {
    if (ev) ev.stopPropagation();
    LV.store.userMenuOpen = !LV.store.userMenuOpen;
    LV.render();
  },

  goHome() {
    LV.store.userMenuOpen = false;
    LV.store.addUserModalOpen = false;
    if (LV.store.user) {
      LV.store.view = "workspace";
      LV.render();
    }
  },

  async openSettings(tab = "account") {
    LV.store.userMenuOpen = false;
    LV.store.addUserModalOpen = false;
    LV.store.settingsTab = tab;
    LV.store.view = "settings";
    if (tab === "users" && window.pywebview) {
      const res = await window.pywebview.api.list_users();
      if (res && res.ok) LV.store.usersList = res.users || [];
    } else if (tab === "history" && window.pywebview) {
      const res = await window.pywebview.api.list_history();
      if (res && res.ok) LV.store.historyList = res.history || [];
    }
    LV.render();
  },

  openAddUserModal() {
    LV.store.addUserModalOpen = true;
    LV.render();
  },

  closeAddUserModal() {
    LV.store.addUserModalOpen = false;
    LV.render();
  },

  async saveDisplayName() {
    const val = (document.getElementById("settingsDisplayName")?.value || "").trim();
    if (!window.pywebview) return;
    const res = await window.pywebview.api.update_profile_name(val);
    if (!res || !res.ok) {
      LV.Alert.show((res && res.error) || "Güncelleme başarısız.", { variant: "error" });
      return;
    }
    LV.store.user = res.user;
    LV.render();
    LV.Alert.show("Ad soyad güncellendi.");
  },

  async savePassword() {
    const cur = document.getElementById("settingsCurrentPwd")?.value || "";
    const nw = document.getElementById("settingsNewPwd")?.value || "";
    if (!window.pywebview) return;
    const res = await window.pywebview.api.change_password(cur, nw);
    if (!res || !res.ok) {
      LV.Alert.show((res && res.error) || "Parola değiştirilemedi.", { variant: "error" });
      return;
    }
    LV.render();
    LV.Alert.show("Parola güncellendi.");
  },

  async selectSettingsProfile(profileId) {
    if (window.pywebview) {
      const res = await window.pywebview.api.set_user_profile(profileId);
      if (res && res.ok) LV.store.user = res.user;
    }
    LV.applyPolicyDefaults(profileId);
    LV.store.analysis = null;
    LV.render();
    LV.Alert.show("Çalışma profili güncellendi.");
  },

  async createLocalUser() {
    const dname = (document.getElementById("newUserDisplayName")?.value || "").trim();
    const uname = (document.getElementById("newUserUsername")?.value || "").trim();
    const pwd = document.getElementById("newUserPassword")?.value || "";
    if (!window.pywebview) return;
    const res = await window.pywebview.api.create_local_user(uname, dname, pwd);
    if (!res || !res.ok) {
      LV.Alert.show((res && res.error) || "Kullanıcı oluşturulamadı.", { variant: "error" });
      return;
    }
    LV.store.usersList = res.users || [];
    LV.store.addUserModalOpen = false;
    LV.render();
    LV.Alert.show("Yeni kullanıcı oluşturuldu.");
  },

  async deleteLocalUser(username) {
    if (!window.pywebview) return;
    const res = await window.pywebview.api.delete_local_user(username);
    if (!res || !res.ok) {
      LV.Alert.show((res && res.error) || "Kullanıcı silinemedi.", { variant: "error" });
      return;
    }
    LV.store.usersList = res.users || [];
    LV.render();
    LV.Alert.show("Kullanıcı kaldırıldı.");
  },

  async setLabelFormat(fmt) {
    if (!window.pywebview || !LV.store.user) return;
    const res = await window.pywebview.api.update_preferences(fmt, null, null);
    if (res && res.ok) {
      LV.store.user = res.user;
      LV.render();
      LV.Alert.show("Etiket biçimi güncellendi.");
    }
  },

  async addPrefTerm(kind) {
    if (!window.pywebview || !LV.store.user) return;
    const inputId = kind === "always" ? "prefAlwaysInput" : "prefNeverInput";
    const val = (document.getElementById(inputId)?.value || "").trim();
    if (!val) return;
    const prefs = LV.store.user.preferences || { always_mask: [], never_mask: [] };
    const list = Array.from(kind === "always" ? prefs.always_mask || [] : prefs.never_mask || []);
    if (list.some((x) => x.toLowerCase() === val.toLowerCase())) {
      LV.Alert.show("Bu ifade zaten listede.", { variant: "error" });
      return;
    }
    list.push(val);
    const res = await window.pywebview.api.update_preferences(
      null,
      kind === "always" ? list : null,
      kind === "never" ? list : null
    );
    if (res && res.ok) {
      LV.store.user = res.user;
      LV.render();
      LV.Alert.show("Özel sözlüğe eklendi.");
    }
  },

  async removePrefTerm(kind, term) {
    if (!window.pywebview || !LV.store.user) return;
    const prefs = LV.store.user.preferences || { always_mask: [], never_mask: [] };
    const list = (kind === "always" ? prefs.always_mask || [] : prefs.never_mask || []).filter((x) => x !== term);
    const res = await window.pywebview.api.update_preferences(
      null,
      kind === "always" ? list : null,
      kind === "never" ? list : null
    );
    if (res && res.ok) {
      LV.store.user = res.user;
      LV.render();
    }
  },

  async clearHistory() {
    if (!window.pywebview) return;
    const res = await window.pywebview.api.clear_history();
    if (res && res.ok) {
      LV.store.historyList = [];
      LV.render();
      LV.Alert.show("Geçmiş temizlendi.");
    }
  },

  async switchProfile(profileId) {
    LV.store.userMenuOpen = false;
    if (window.pywebview) {
      const res = await window.pywebview.api.set_user_profile(profileId);
      if (res && res.ok) LV.store.user = res.user;
    }
    LV.applyPolicyDefaults(profileId);
    LV.store.analysis = null;
    LV.store.view = "workspace";
    LV.render();
  },

  async logout() {
    LV.store.userMenuOpen = false;
    if (window.pywebview) await window.pywebview.api.logout_user();
    LV.store.user = null;
    LV.store.analysis = null;
    LV.store.isProcessing = false;
    LV.store.authMode = "login";
    LV.store.authError = "";
    LV.store.view = "login";
    LV.render();
  },

  _syncCategoryCounter() {
    const pol = LV.getActivePolicy();
    const counter = document.getElementById("catCounter");
    if (counter && pol) counter.textContent = `${LV.store.enabledCategories.size} / ${pol.entity_types.length}`;
  },

  toggleCategory(cat, inputEl) {
    const checked = Boolean(inputEl && inputEl.checked);
    if (checked) LV.store.enabledCategories.add(cat);
    else LV.store.enabledCategories.delete(cat);

    const row = inputEl ? inputEl.closest(".lv-setting-row") : null;
    if (row) row.classList.toggle("is-checked", checked);
    this._syncCategoryCounter();
  },

  toggleProtection(ruleId, inputEl) {
    const checked = Boolean(inputEl && inputEl.checked);
    if (checked) LV.store.enabledProtectionRules.add(ruleId);
    else LV.store.enabledProtectionRules.delete(ruleId);

    const row = inputEl ? inputEl.closest(".lv-setting-row") : null;
    if (row) row.classList.toggle("is-checked", checked);
    const pol = LV.getActivePolicy();
    const counter = document.getElementById("ruleCounter");
    if (counter && pol) counter.textContent = `${LV.store.enabledProtectionRules.size} / ${pol.protection_rules.length}`;
  },

  setAllCategories(flag) {
    const pol = LV.getActivePolicy();
    if (!pol) return;
    LV.store.enabledCategories = flag ? new Set(pol.entity_types.map((t) => t.category)) : new Set();

    const list = document.getElementById("catList");
    if (list) {
      list.querySelectorAll(".lv-setting-row").forEach((row) => {
        row.classList.toggle("is-checked", flag);
        const inp = row.querySelector(".lv-switch__input");
        if (inp) inp.checked = flag;
      });
    }
    this._syncCategoryCounter();
  },

  async pickAndProcess() {
    if (!window.pywebview) return;
    if (LV.store.enabledCategories.size === 0) {
      LV.Alert.show("Lütfen maskelenecek en az bir veri tipi seçin.", { variant: "error" });
      return;
    }
    const res = await window.pywebview.api.start_document_job(
      LV.store.activeProfileId,
      Array.from(LV.store.enabledCategories),
      Array.from(LV.store.enabledProtectionRules)
    );
    if (res && res.started) {
      LV.store.isProcessing = true;
      LV.store.progress = { stage_label_tr: "Belge hazırlanıyor", detail: "", percent: 4 };
      LV.render();
    } else if (res && res.error) {
      LV.Alert.show(res.error, { variant: "error" });
    }
  },

  async cancelJob() {
    if (window.pywebview) await window.pywebview.api.cancel_job();
    LV.store.isProcessing = false;
    LV.render();
  },

  backToWorkspace() {
    LV.store.view = "workspace";
    LV.store.drawerOpen = false;
    LV.render();
  },

  async _loadPdfPage(pageNum) {
    const a = LV.store.analysis;
    if (!a || !a.is_pdf || !window.pywebview) return;
    LV.store.pdfPageLoading = true;
    LV.render();
    const res = await window.pywebview.api.get_pdf_page_image(pageNum);
    LV.store.pdfPageLoading = false;
    if (res && res.ok) {
      LV.store.pdfPageDataUrl = res.data_url;
    }
    LV.render();
  },

  setDocMode(mode) {
    LV.store.docMode = mode;
    if (mode === "pdf") {
      this._loadPdfPage(LV.store.currentPage || 1);
      return;
    }
    LV.render();
  },

  goToPage(pageNum) {
    const a = LV.store.analysis;
    if (!a) return;
    const total = a.total_pages || 1;
    const clamped = Math.max(1, Math.min(total, Number(pageNum) || 1));
    if (clamped === LV.store.currentPage) return;
    LV.store.currentPage = clamped;
    if (LV.store.docMode === "pdf") {
      this._loadPdfPage(clamped);
    } else {
      LV.render();
    }
    const scroller = document.querySelector(".lv-paper-scroll");
    if (scroller) scroller.scrollTop = 0;
  },

  prevPage() {
    this.goToPage((LV.store.currentPage || 1) - 1);
  },

  nextPage() {
    this.goToPage((LV.store.currentPage || 1) + 1);
  },

  toggleDrawer() {
    LV.store.drawerOpen = !LV.store.drawerOpen;
    LV.render();
  },

  setDrawerTab(tab) {
    LV.store.drawerTab = tab;
    LV.render();
  },

  focusEntity(entityId) {
    LV.store.drawerOpen = true;
    LV.store.drawerTab = "entities";
    LV.render();
  },

  setSearch(q) {
    LV.store.searchQuery = q;
    LV.render();
    const inp = document.getElementById("entitySearchInput");
    if (inp) {
      inp.focus();
      inp.setSelectionRange(q.length, q.length);
    }
  },

  toggleRevealEntity(entityId, btnEl) {
    const isNowRevealed = !LV.store.revealedEntities.has(entityId);
    if (isNowRevealed) LV.store.revealedEntities.add(entityId);
    else LV.store.revealedEntities.delete(entityId);

    const row = btnEl ? btnEl.closest(".lv-entity-item") : null;
    const nameEl = row ? row.querySelector(`[data-reveal-for="${entityId}"]`) : null;
    if (nameEl) nameEl.classList.toggle("is-hidden", !isNowRevealed);
    if (btnEl) {
      btnEl.classList.toggle("is-active", isNowRevealed);
      btnEl.title = isNowRevealed ? "Gizle" : "Orijinali göster";
      btnEl.innerHTML = isNowRevealed ? LV.ICONS.eyeOff : LV.ICONS.eye;
    }
  },

  async toggleEntity(entityId, inputEl) {
    const isActive = typeof inputEl === "boolean" ? inputEl : Boolean(inputEl && inputEl.checked);
    const row = inputEl && inputEl.closest ? inputEl.closest(".lv-entity-item") : null;
    if (row) row.classList.toggle("is-checked", isActive);

    if (!window.pywebview) return;
    const res = await window.pywebview.api.toggle_entity(entityId, isActive);
    if (res && res.ok) {
      LV.store.analysis = res;
      const activeCount = res.entities.filter((e) => e.is_active).length;
      const tabBtn = document.getElementById("drawerEntitiesTab");
      if (tabBtn) tabBtn.textContent = `Varlıklar (${activeCount})`;

      if (LV.store.docMode === "pdf") {
        await this._loadPdfPage(LV.store.currentPage || 1);
      } else {
        const paperEl = document.getElementById("paperContent");
        if (paperEl) {
          const totalPages = res.total_pages || 1;
          const currentPage = Math.max(1, Math.min(totalPages, LV.store.currentPage || 1));
          const pageBlocks = res.blocks.filter((b) => (b.page_number || 1) === currentPage);
          paperEl.innerHTML = LV.Views._renderPageBlocks(pageBlocks);
        } else {
          LV.render();
        }
      }
    }
  },

  async resolveAmbiguous(refId, targetName) {
    if (!window.pywebview) return;
    const res = await window.pywebview.api.resolve_ambiguous(refId, targetName);
    if (res && res.ok) {
      LV.store.analysis = res;
      LV.render();
    }
  },

  openExportModal() {
    LV.store.exportModalOpen = true;
    LV.store.lastExportDir = null;
    LV.render();
  },

  closeExportModal() {
    LV.store.exportModalOpen = false;
    LV.render();
  },

  async confirmExport() {
    if (!window.pywebview) return;
    const pass = document.getElementById("exportPassphrase")?.value || "";
    const res = await window.pywebview.api.export_package(pass);
    if (res && res.ok) {
      LV.store.lastExportDir = res.folder;
      LV.render();
      LV.Alert.show("Paket dışa aktarıldı.");
    } else if (res && res.error) {
      LV.Alert.show(res.error, { variant: "error" });
    }
  },

  async openExportDir() {
    if (LV.store.lastExportDir && window.pywebview) {
      await window.pywebview.api.open_folder(LV.store.lastExportDir);
    }
    LV.store.exportModalOpen = false;
    LV.render();
  },
};

// Async callbacks from Python IPC Bridge
window.__onPipelineProgress = function (evt) {
  const prevPct = Number(LV.store.progress.percent || 0);
  const incomingPct = Number(evt.percent || 0);
  const pct = incomingPct >= 100 ? 100 : Math.max(prevPct, incomingPct);
  LV.store.progress = Object.assign({}, evt, { percent: pct });

  const fill = document.getElementById("progFill");
  if (fill) {
    fill.style.width = `${pct}%`;
    const pctEl = document.getElementById("progPct");
    if (pctEl) pctEl.textContent = `${pct}%`;
    const stageEl = document.getElementById("progStage");
    if (stageEl && evt.stage_label_tr) stageEl.textContent = evt.stage_label_tr;
    const detailEl = document.getElementById("progDetail");
    if (detailEl) detailEl.textContent = evt.detail || "";
    return;
  }
  LV.render();
};

window.__onPipelineComplete = function (payload) {
  LV.store.isProcessing = false;
  if (!payload || !payload.ok) {
    if (payload && payload.error && payload.error !== "cancelled") {
      LV.Alert.show(payload.error, { variant: "error", duration: 5000 });
    }
    LV.render();
    return;
  }
  LV.store.analysis = payload;
  LV.store.currentPage = 1;
  LV.store.revealedEntities = new Set();
  LV.store.pdfPageDataUrl = "";
  LV.store.docMode = payload.is_pdf ? "pdf" : "masked";
  LV.store.view = "review";
  LV.render();
  if (payload.is_pdf) {
    LV.Actions._loadPdfPage(1);
  }
};

// Keyboard arrow navigation for multi-page document review
document.addEventListener("keydown", (ev) => {
  if (LV.store.view !== "review" || LV.store.exportModalOpen) return;
  const tag = (ev.target && ev.target.tagName) || "";
  if (tag === "INPUT" || tag === "TEXTAREA") return;
  if (ev.key === "ArrowLeft" || ev.key === "PageUp") {
    ev.preventDefault();
    LV.Actions.prevPage();
  } else if (ev.key === "ArrowRight" || ev.key === "PageDown") {
    ev.preventDefault();
    LV.Actions.nextPage();
  }
});

// Close dropdown on outside click
document.addEventListener("click", () => {
  if (LV.store.userMenuOpen) {
    LV.store.userMenuOpen = false;
    LV.render();
  }
});

// Bootstrap with pre-hydrated policies & auth state
(function bootstrap() {
  LV.store.policies = window.__INITIAL_POLICIES__ || [];
  const authMeta = window.__INITIAL_AUTH__ || { has_users: false, last_username: "" };
  LV.store.hasUsers = Boolean(authMeta.has_users);
  LV.store.lastUsername = authMeta.last_username || "";
  LV.store.authMode = LV.store.hasUsers ? "login" : "register";
  LV.store.view = "login";
  LV.render();
})();
