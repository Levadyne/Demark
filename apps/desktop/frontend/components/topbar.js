/* Global TopBar Component with User Menu Dropdown — LV.Components.TopBar */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.TopBar = function ({ showUserMenu = true } = {}) {
  const user = LV.store.user;

  let rightHtml = "";
  if (showUserMenu && user) {
    const dropdownHtml = LV.Components.Dropdown({
      isOpen: LV.store.userMenuOpen,
      headerTitle: user.display_name,
      headerMeta: `@${user.username}`,
      items: [
        {
          label: "Hesap Ayarları",
          active: LV.store.view === "settings" && LV.store.settingsTab === "account",
          onClick: "LV.Actions.openSettings('account')",
        },
        {
          label: "Çalışma Profili",
          active: LV.store.view === "settings" && LV.store.settingsTab === "profile",
          onClick: "LV.Actions.openSettings('profile')",
        },
        {
          label: "Tercihler",
          active: LV.store.view === "settings" && LV.store.settingsTab === "preferences",
          onClick: "LV.Actions.openSettings('preferences')",
        },
        {
          label: "Geçmiş",
          active: LV.store.view === "settings" && LV.store.settingsTab === "history",
          onClick: "LV.Actions.openSettings('history')",
        },
        {
          label: "Kullanıcılar",
          active: LV.store.view === "settings" && LV.store.settingsTab === "users",
          onClick: "LV.Actions.openSettings('users')",
        },
      ],
      footerItems: [
        {
          label: "Oturumu Kapat",
          onClick: "LV.Actions.logout()",
        },
      ],
    });

    rightHtml = `
      <div class="lv-topbar__right">
        <div class="lv-user-menu">
          <button type="button" class="lv-user-trigger" onclick="LV.Actions.toggleUserMenu(event)">
            <span class="lv-avatar">${LV.esc(user.initials)}</span>
            <span style="font-size:13px; font-weight:500;">${LV.esc(user.display_name)}</span>
            ${LV.ICONS.chevronDown}
          </button>
          ${dropdownHtml}
        </div>
      </div>
    `;
  }

  const brandHtml = window.__DEMARK_LOGO_SVG__
    ? `<div class="lv-brand" style="display:flex; align-items:center; cursor:pointer;" onclick="LV.Actions.goHome()">${window.__DEMARK_LOGO_SVG__}</div>`
    : `<div class="lv-brand" style="cursor:pointer;" onclick="LV.Actions.goHome()"><span class="lv-wordmark">DEMARK</span></div>`;

  return `
    <header class="lv-topbar">
      ${brandHtml}
      ${rightHtml}
    </header>
  `;
};
