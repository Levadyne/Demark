/* Global Selectable Card Component — LV.Components.ProfileCard */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.ProfileCard = function ({
  profileId,
  title,
  subtitle = "",
  active = false,
  selectable = false,
  onClick = "",
} = {}) {
  const icon = LV.ICONS[profileId] || LV.ICONS.corporate;
  const trailing = selectable
    ? `<span class="lv-card__status ${active ? "is-active" : ""}">${active ? LV.ICONS.check : ""}</span>`
    : `<span class="lv-card__arrow">${LV.ICONS.arrowRight}</span>`;

  return `
    <button type="button" class="lv-card ${active ? "is-active" : ""}" onclick="${onClick}">
      <div class="lv-card__head">
        <div class="lv-card__icon">${icon}</div>
        ${trailing}
      </div>
      <div class="lv-card__body">
        <div class="lv-card__title">${LV.esc(title)}</div>
        ${subtitle ? `<div class="lv-card__desc">${LV.esc(subtitle)}</div>` : ""}
      </div>
    </button>
  `;
};

/* Global User Card Component — LV.Components.UserCard */
LV.Components.UserCard = function ({ initials, displayName, username, isSelf = false, onDelete = "" } = {}) {
  const actionHtml = isSelf
    ? `<span class="lv-card__badge">Aktif</span>`
    : LV.Components.Button({
        label: "Kaldır",
        variant: "ghost",
        size: "sm",
        onClick: onDelete,
      });

  return `
    <div class="lv-card lv-card--static ${isSelf ? "is-active" : ""}">
      <div class="lv-card__head">
        <span class="lv-avatar lv-avatar--md">${LV.esc(initials)}</span>
        ${actionHtml}
      </div>
      <div class="lv-card__body">
        <div class="lv-card__title">${LV.esc(displayName)}</div>
        <div class="lv-card__desc">@${LV.esc(username)}</div>
      </div>
    </div>
  `;
};
