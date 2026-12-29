/* ============================================================================
   LEVADYNE Central State Store & Utility Helpers
   ============================================================================ */

window.LV = window.LV || {};

LV.esc = function (s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
};

LV.ICONS = {
  emblem: '<svg width="24" height="24" viewBox="0 0 24 24" fill="none"><path d="M3 4H14L11 9H8V15H3V4Z" fill="#FFFFFF"/><path d="M21 20H10L13 15H16V9H21V20Z" fill="#FFFFFF"/></svg>',
  academic: '<svg class="icon" viewBox="0 0 24 24"><path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>',
  legal: '<svg class="icon" viewBox="0 0 24 24"><path d="m14 14 7 7"/><path d="m14.5 9.5 5-5"/><path d="m3 21 9-9"/><path d="M9.5 14.5 4 9l5-5 5.5 5.5"/></svg>',
  healthcare: '<svg class="icon" viewBox="0 0 24 24"><path d="M12 2v20M2 12h20"/></svg>',
  corporate: '<svg class="icon" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/></svg>',
  upload: '<svg class="icon" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>',
  download: '<svg class="icon" viewBox="0 0 24 24"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>',
  chevronDown: '<svg class="icon" style="width:14px;height:14px;" viewBox="0 0 24 24"><polyline points="6 9 12 15 18 9"/></svg>',
  arrowRight: '<svg class="icon" viewBox="0 0 24 24"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>',
  arrowLeft: '<svg class="icon" viewBox="0 0 24 24"><polyline points="15 18 9 12 15 6"/></svg>',
  check: '<svg class="icon" style="width:14px;height:14px;" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>',
  eye: '<svg class="icon" style="width:15px;height:15px;" viewBox="0 0 24 24"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>',
  eyeOff: '<svg class="icon" style="width:15px;height:15px;" viewBox="0 0 24 24"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>',
};

LV.store = {
  view: "login", // "login" | "onboarding" | "workspace" | "settings" | "review"
  authMode: "login", // "login" | "register"
  authError: "",
  hasUsers: false,
  lastUsername: "",
  user: null, // { username, display_name, initials, default_profile_id }

  settingsTab: "account", // "account" | "profile" | "preferences" | "history" | "users"
  usersList: [],
  historyList: [],
  addUserModalOpen: false,

  policies: [],
  activeProfileId: "academic",
  enabledCategories: new Set(),
  enabledProtectionRules: new Set(),

  userMenuOpen: false,
  isProcessing: false,
  progress: { stage_label_tr: "", detail: "", percent: 0 },

  analysis: null,
  currentPage: 1,
  pdfPageDataUrl: "",
  pdfPageLoading: false,
  docMode: "masked", // "masked" | "original" | "diff" | "pdf"
  docSize: 15,
  drawerOpen: false,
  drawerTab: "entities", // "entities" | "review" | "risks"
  searchQuery: "",
  revealedEntities: new Set(),

  exportModalOpen: false,
  lastExportDir: null,
};

LV.getActivePolicy = function () {
  return LV.store.policies.find((p) => p.profile_id === LV.store.activeProfileId) || LV.store.policies[0] || null;
};

LV.applyPolicyDefaults = function (profileId) {
  LV.store.activeProfileId = profileId;
  const pol = LV.getActivePolicy();
  if (!pol) return;
  LV.store.enabledCategories = new Set(pol.entity_types.filter((t) => t.default_enabled).map((t) => t.category));
  LV.store.enabledProtectionRules = new Set(pol.protection_rules.filter((r) => r.default_enabled).map((r) => r.rule_id));
};
