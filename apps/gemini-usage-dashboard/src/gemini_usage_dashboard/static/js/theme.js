/* Light/Dark Bootstrap color mode toggle persisted in localStorage */

(function () {
  const STORAGE_KEY = "gemini-dashboard-theme";

  function getActiveTheme() {
    return document.documentElement.getAttribute("data-bs-theme") || "light";
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-bs-theme", theme);
    localStorage.setItem(STORAGE_KEY, theme);
    const btn = document.getElementById("themeToggleBtn");
    if (btn) {
      btn.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
    }
    window.dispatchEvent(new CustomEvent("dashboard-theme-changed", { detail: { theme } }));
  }

  document.addEventListener("DOMContentLoaded", function () {
    const btn = document.getElementById("themeToggleBtn");
    if (btn) {
      const current = getActiveTheme();
      btn.textContent = current === "dark" ? "Light Mode" : "Dark Mode";
      btn.addEventListener("click", function () {
        applyTheme(getActiveTheme() === "dark" ? "light" : "dark");
      });
    }
  });
})();
