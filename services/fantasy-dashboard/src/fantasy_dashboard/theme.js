// The page's colors: the device's own, or the ones chosen here. This runs before the
// page is drawn, so that it never shows in the other ones first.
{
  const KEPT = "agm.theme";
  const root = document.documentElement;
  const chosen = () => localStorage.getItem(KEPT) ?? "auto";
  const use = theme => {
    if (theme === "auto") delete root.dataset.theme;
    else root.dataset.theme = theme;
  };
  use(chosen());
  addEventListener("DOMContentLoaded", () => {
    const buttons = document.querySelectorAll("#theme button");
    const show = () => {
      for (const button of buttons) button.setAttribute("aria-pressed", button.value === chosen());
    };
    for (const button of buttons) {
      button.addEventListener("click", () => {
        localStorage.setItem(KEPT, button.value);
        use(button.value);
        show();
      });
    }
    show();
  });
}
