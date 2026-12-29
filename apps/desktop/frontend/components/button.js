/* Global Button Component — LV.Components.Button */

window.LV = window.LV || {};
LV.Components = LV.Components || {};

LV.Components.Button = function ({
  label,
  variant = "secondary", // "primary" | "secondary" | "ghost"
  size = "md",           // "sm" | "md" | "lg"
  block = false,
  icon = "",
  onClick = "",
  type = "button",
  disabled = false,
  id = "",
}) {
  const classes = ["lv-btn"];
  if (variant === "primary") classes.push("lv-btn--primary");
  if (variant === "ghost") classes.push("lv-btn--ghost");
  if (size === "sm") classes.push("lv-btn--sm");
  if (size === "lg") classes.push("lv-btn--lg");
  if (block) classes.push("lv-btn--block");

  const idAttr = id ? `id="${LV.esc(id)}"` : "";
  const disAttr = disabled ? "disabled" : "";
  const clickAttr = onClick ? `onclick="${onClick}"` : "";

  return `<button type="${type}" ${idAttr} class="${classes.join(" ")}" ${disAttr} ${clickAttr}>${icon}<span>${LV.esc(label)}</span></button>`;
};
