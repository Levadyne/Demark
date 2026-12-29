/* Global Minimal Top-Center HUD Alert Component — LV.Components.Alert & LV.Alert */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.Alert = {
  _activeEl: null,
  _timer: null,

  _getHost() {
    let host = document.getElementById("lvAlertHost");
    if (!host) {
      host = document.createElement("div");
      host.id = "lvAlertHost";
      host.className = "lv-alert-host";
      document.body.appendChild(host);
    }
    return host;
  },

  show(message, { variant = "default", duration = 2600 } = {}) {
    if (!message) return;
    const host = this._getHost();

    // Replace any active alert cleanly so only one crisp HUD pill exists at a time
    if (this._timer) {
      window.clearTimeout(this._timer);
      this._timer = null;
    }
    if (this._activeEl && this._activeEl.parentNode) {
      this._activeEl.parentNode.removeChild(this._activeEl);
      this._activeEl = null;
    }

    const el = document.createElement("button");
    el.type = "button";
    el.className = `lv-alert lv-alert--${variant}`;
    el.setAttribute("role", "status");
    el.textContent = String(message);

    const dismiss = () => {
      if (el.dataset.closing) return;
      el.dataset.closing = "1";
      el.classList.remove("is-visible");
      window.setTimeout(() => {
        if (el.parentNode) el.parentNode.removeChild(el);
        if (this._activeEl === el) this._activeEl = null;
      }, 220);
    };

    el.addEventListener("click", dismiss);
    host.appendChild(el);
    this._activeEl = el;

    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        el.classList.add("is-visible");
      });
    });

    if (duration > 0) {
      this._timer = window.setTimeout(dismiss, duration);
    }
  },
};

LV.Alert = LV.Components.Alert;
