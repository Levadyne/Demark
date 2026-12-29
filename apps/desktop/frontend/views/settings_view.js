/* Screen 5: Account, Working Profile, Preferences, History & Local Users Settings — LV.Views.Settings */

window.LV = window.LV || {};
LV.Views = LV.Views || {};

LV.Views._renderSettingsAccount = function () {
  const user = LV.store.user;
  if (!user) return "";

  return `
    <div class="lv-grid lv-grid--2" style="gap:56px;">
      <div class="lv-settings-form">
        <div class="lv-section-title">Profil Bilgisi</div>
        ${LV.Components.Input({
          id: "settingsDisplayName",
          label: "Ad soyad",
          value: user.display_name,
        })}
        <div>
          ${LV.Components.Button({
            label: "Kaydet",
            variant: "primary",
            size: "sm",
            onClick: "LV.Actions.saveDisplayName()",
          })}
        </div>
      </div>

      <div class="lv-settings-form">
        <div class="lv-section-title">Parola Değiştir</div>
        ${LV.Components.Input({
          id: "settingsCurrentPwd",
          label: "Mevcut parola",
          type: "password",
          placeholder: "••••••••",
        })}
        ${LV.Components.Input({
          id: "settingsNewPwd",
          label: "Yeni parola",
          type: "password",
          placeholder: "En az 4 karakter",
        })}
        <div>
          ${LV.Components.Button({
            label: "Parolayı Güncelle",
            variant: "secondary",
            size: "sm",
            onClick: "LV.Actions.savePassword()",
          })}
        </div>
      </div>
    </div>
  `;
};

LV.Views._renderSettingsProfile = function () {
  const cardsHtml = LV.store.policies
    .map((p) =>
      LV.Components.ProfileCard({
        profileId: p.profile_id,
        title: p.title_tr,
        subtitle: p.subtitle_tr,
        active: p.profile_id === LV.store.activeProfileId,
        selectable: true,
        onClick: `LV.Actions.selectSettingsProfile('${p.profile_id}')`,
      })
    )
    .join("");

  return `<div class="lv-grid lv-grid--2 lv-grid--profiles">${cardsHtml}</div>`;
};

LV.Views._renderSettingsPreferences = function () {
  const prefs = (LV.store.user && LV.store.user.preferences) || {
    label_format: "standard",
    always_mask: [],
    never_mask: [],
  };
  const fmt = prefs.label_format || "standard";

  const formats = [
    { id: "standard", title: "Standart", preview: "[Kişi 1] · [Kurum 1]" },
    { id: "llm", title: "AI / LLM Biçimi", preview: "<KISI_1> · <KURUM_1>" },
    { id: "block", title: "Redaksiyon Bandı", preview: "████████ · ██████" },
  ];

  const formatCards = formats
    .map(
      (f) => `
        <button type="button" class="lv-card lv-card--compact ${fmt === f.id ? "is-active" : ""}" onclick="LV.Actions.setLabelFormat('${f.id}')">
          <div class="lv-card__head">
            <div class="lv-card__title">${LV.esc(f.title)}</div>
            <span class="lv-card__status ${fmt === f.id ? "is-active" : ""}">${fmt === f.id ? LV.ICONS.check : ""}</span>
          </div>
          <div class="lv-format-preview">${LV.esc(f.preview)}</div>
        </button>
      `
    )
    .join("");

  const renderChips = (kind, list) => {
    if (!list || list.length === 0) {
      return `<div class="lv-empty-hint">Henüz eklenmiş ifade yok.</div>`;
    }
    return `
      <div class="lv-chip-list">
        ${list
          .map(
            (term) => `
              <span class="lv-chip">
                <span>${LV.esc(term)}</span>
                <button type="button" class="lv-chip__remove" aria-label="Kaldır" onclick="LV.Actions.removePrefTerm('${kind}', '${LV.esc(term)}')">&times;</button>
              </span>
            `
          )
          .join("")}
      </div>
    `;
  };

  return `
    <div style="display:flex; flex-direction:column; gap:36px;">
      <div>
        ${LV.Components.SectionHeader({ title: "Maskeleme etiket biçimi" })}
        <div class="lv-grid lv-grid--3">${formatCards}</div>
      </div>

      <div class="lv-grid lv-grid--2" style="gap:56px;">
        <div class="lv-settings-form">
          ${LV.Components.SectionHeader({ title: "Her zaman maskele", meta: `${(prefs.always_mask || []).length}` })}
          <div style="display:flex; align-items:flex-end; gap:12px;">
            ${LV.Components.Input({
              id: "prefAlwaysInput",
              placeholder: "Örn. Proje Atlas",
              onKeyDown: "if(event.key==='Enter'){ LV.Actions.addPrefTerm('always'); }",
            })}
            ${LV.Components.Button({ label: "Ekle", variant: "secondary", size: "sm", onClick: "LV.Actions.addPrefTerm('always')" })}
          </div>
          ${renderChips("always", prefs.always_mask)}
        </div>

        <div class="lv-settings-form">
          ${LV.Components.SectionHeader({ title: "Asla maskeleme", meta: `${(prefs.never_mask || []).length}` })}
          <div style="display:flex; align-items:flex-end; gap:12px;">
            ${LV.Components.Input({
              id: "prefNeverInput",
              placeholder: "Örn. Özel ölçek veya terim",
              onKeyDown: "if(event.key==='Enter'){ LV.Actions.addPrefTerm('never'); }",
            })}
            ${LV.Components.Button({ label: "Ekle", variant: "secondary", size: "sm", onClick: "LV.Actions.addPrefTerm('never')" })}
          </div>
          ${renderChips("never", prefs.never_mask)}
        </div>
      </div>
    </div>
  `;
};

LV.Views._renderSettingsHistory = function () {
  const items = LV.store.historyList || [];
  if (items.length === 0) {
    return `<div class="lv-empty-state">Henüz işlenmiş belge kaydı bulunmuyor.</div>`;
  }

  const rowsHtml = items
    .map(
      (h) => `
        <div class="lv-history-row">
          <div class="lv-history-row__main">
            <div class="lv-history-row__file">${LV.esc(h.filename)}</div>
            <div class="lv-history-row__meta">
              <span>${LV.esc(h.profile_title)}</span>
              <span>·</span>
              <span>${LV.esc(h.display_name)}</span>
              <span>·</span>
              <span>${LV.esc(h.timestamp)}</span>
            </div>
          </div>
          <div class="lv-history-row__right">
            <span class="lv-history-row__stat">${h.entity_count} kayıt</span>
            <span class="lv-history-row__badge ${h.verified ? "" : "is-warn"}">${h.verified ? "Doğrulandı" : "Uyarı"}</span>
          </div>
        </div>
      `
    )
    .join("");

  return `<div class="lv-history-list">${rowsHtml}</div>`;
};

LV.Views._renderSettingsUsers = function () {
  const currentUname = LV.store.user ? LV.store.user.username : "";
  const users = LV.store.usersList || [];

  const cardsHtml = users
    .map((u) =>
      LV.Components.UserCard({
        initials: u.initials,
        displayName: u.display_name,
        username: u.username,
        isSelf: u.username === currentUname,
        onDelete: `LV.Actions.deleteLocalUser('${LV.esc(u.username)}')`,
      })
    )
    .join("");

  const modalHtml = LV.Components.Modal({
    isOpen: LV.store.addUserModalOpen,
    title: "Yeni Kullanıcı Oluştur",
    onClose: "LV.Actions.closeAddUserModal()",
    bodyHtml: `
      ${LV.Components.Input({
        id: "newUserDisplayName",
        label: "Ad soyad",
        placeholder: "Örn. Selin Kaya",
      })}
      ${LV.Components.Input({
        id: "newUserUsername",
        label: "Kullanıcı adı",
        placeholder: "selinkaya",
      })}
      ${LV.Components.Input({
        id: "newUserPassword",
        label: "Parola",
        type: "password",
        placeholder: "En az 4 karakter",
        onKeyDown: "if(event.key==='Enter'){ LV.Actions.createLocalUser(); }",
      })}
    `,
    footerHtml: `
      ${LV.Components.Button({ label: "Vazgeç", variant: "ghost", size: "sm", onClick: "LV.Actions.closeAddUserModal()" })}
      ${LV.Components.Button({ label: "Oluştur", variant: "primary", size: "sm", onClick: "LV.Actions.createLocalUser()" })}
    `,
  });

  return `
    <div class="lv-grid lv-grid--3">${cardsHtml}</div>
    ${modalHtml}
  `;
};

LV.Views.Settings = function () {
  const tab = LV.store.settingsTab || "account";

  let headerConfig = { title: "Hesap Ayarları", meta: "", actionsHtml: "" };
  let contentHtml = "";

  if (tab === "account") {
    headerConfig = { title: "Hesap Ayarları" };
    contentHtml = LV.Views._renderSettingsAccount();
  } else if (tab === "profile") {
    const activePol = LV.getActivePolicy();
    headerConfig = {
      title: "Çalışma Profili",
      meta: activePol ? activePol.title_tr : "",
    };
    contentHtml = LV.Views._renderSettingsProfile();
  } else if (tab === "preferences") {
    headerConfig = { title: "Tercihler" };
    contentHtml = LV.Views._renderSettingsPreferences();
  } else if (tab === "history") {
    const items = LV.store.historyList || [];
    headerConfig = {
      title: "Geçmiş",
      meta: items.length ? `${items.length}` : "",
      actionsHtml: items.length
        ? LV.Components.Button({
            label: "Geçmişi Temizle",
            variant: "ghost",
            size: "sm",
            onClick: "LV.Actions.clearHistory()",
          })
        : "",
    };
    contentHtml = LV.Views._renderSettingsHistory();
  } else if (tab === "users") {
    const users = LV.store.usersList || [];
    headerConfig = {
      title: "Kullanıcılar",
      meta: `${users.length}`,
      actionsHtml: LV.Components.Button({
        label: "+ Yeni Kullanıcı",
        variant: "ghost",
        size: "sm",
        onClick: "LV.Actions.openAddUserModal()",
      }),
    };
    contentHtml = LV.Views._renderSettingsUsers();
  }

  return `
    ${LV.Components.TopBar({ showUserMenu: true })}
    <main class="lv-settings-shell">
      <nav class="lv-settings-nav">
        <div class="lv-settings-back">
          ${LV.Components.Button({
            label: "Çalışma Alanı",
            variant: "ghost",
            size: "sm",
            icon: LV.ICONS.arrowLeft,
            onClick: "LV.Actions.goHome()",
          })}
        </div>

        <button type="button" class="lv-settings-nav__item ${tab === "account" ? "is-active" : ""}" onclick="LV.Actions.openSettings('account')">
          Hesap Ayarları
        </button>
        <button type="button" class="lv-settings-nav__item ${tab === "profile" ? "is-active" : ""}" onclick="LV.Actions.openSettings('profile')">
          Çalışma Profili
        </button>
        <button type="button" class="lv-settings-nav__item ${tab === "preferences" ? "is-active" : ""}" onclick="LV.Actions.openSettings('preferences')">
          Tercihler
        </button>
        <button type="button" class="lv-settings-nav__item ${tab === "history" ? "is-active" : ""}" onclick="LV.Actions.openSettings('history')">
          Geçmiş
        </button>
        <button type="button" class="lv-settings-nav__item ${tab === "users" ? "is-active" : ""}" onclick="LV.Actions.openSettings('users')">
          Kullanıcılar
        </button>
      </nav>

      <section class="lv-settings-main">
        ${LV.Components.PageHeader(headerConfig)}
        <div class="lv-settings-body">
          <div class="lv-settings-inner">
            ${contentHtml}
          </div>
        </div>
      </section>
    </main>
  `;
};
