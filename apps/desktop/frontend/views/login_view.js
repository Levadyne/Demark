/* Screen 1: Local Offline Login & Account Creation — LV.Views.Login */

window.LV = window.LV || {};
LV.Views = LV.Views || {};

LV.Views.Login = function () {
  const isRegister = LV.store.authMode === "register";

  const nameField = isRegister
    ? LV.Components.Input({
        id: "authDisplayName",
        label: "Ad soyad",
        placeholder: "Beytullah Erden",
      })
    : "";

  const submitBtn = LV.Components.Button({
    label: isRegister ? "Hesap Oluştur" : "Oturum Aç",
    variant: "primary",
    size: "md",
    block: true,
    onClick: isRegister ? "LV.Actions.submitRegister()" : "LV.Actions.submitLogin()",
  });

  const switchBtn = LV.Components.Button({
    label: isRegister ? "Mevcut hesabımla giriş yap" : "Yeni yerel hesap oluştur",
    variant: "ghost",
    size: "sm",
    block: true,
    onClick: `LV.Actions.setAuthMode('${isRegister ? "login" : "register"}')`,
  });

  const brandHtml = window.__DEMARK_LOGO_SVG__
    ? `<div class="lv-auth-brand">${window.__DEMARK_LOGO_SVG__}</div>`
    : `<div class="lv-auth-brand"><span class="lv-wordmark" style="font-size:20px;">DEMARK</span></div>`;

  return `
    <main class="lv-auth-shell">
      <div class="lv-auth-box">
        ${brandHtml}

        <div style="display:flex; flex-direction:column; gap:22px;">
          ${nameField}
          ${LV.Components.Input({
            id: "authUsername",
            label: "Kullanıcı adı",
            placeholder: "kullanici",
            value: isRegister ? "" : LV.store.lastUsername || "",
          })}
          ${LV.Components.Input({
            id: "authPassword",
            label: "Parola",
            type: "password",
            placeholder: "••••••••",
            onKeyDown: `if(event.key==='Enter'){ ${isRegister ? "LV.Actions.submitRegister()" : "LV.Actions.submitLogin()"} }`,
          })}
        </div>

        <div style="display:flex; flex-direction:column; gap:10px; margin-top:4px;">
          ${submitBtn}
          ${switchBtn}
        </div>
      </div>

      <div class="lv-auth-footer">BY LEVADYNE</div>
    </main>
  `;
};
