/* Screen 2 (First Login Only): One-Time Profession / Document Profile Selection — LV.Views.Onboarding */

window.LV = window.LV || {};
LV.Views = LV.Views || {};

LV.Views.Onboarding = function () {
  const cardsHtml = LV.store.policies
    .map((p) =>
      LV.Components.ProfileCard({
        profileId: p.profile_id,
        title: p.title_tr,
        subtitle: p.subtitle_tr,
        selectable: true,
        active: false,
        onClick: `LV.Actions.completeOnboarding('${p.profile_id}')`,
      })
    )
    .join("");

  return `
    ${LV.Components.TopBar({ showUserMenu: false })}
    <main class="lv-center-shell">
      <div>
        <h1 style="font-size:20px; font-weight:700; letter-spacing:-0.02em;">
          Çalışma Profilinizi Seçin
        </h1>
      </div>
      <div class="lv-profile-grid">
        ${cardsHtml}
      </div>
    </main>
  `;
};
