/* Live reset-window countdown timers clamped cleanly at 00:00 (never negative) */

(function () {
  function formatRemaining(totalSeconds) {
    const clamped = Math.max(0, Math.floor(totalSeconds));
    const days = Math.floor(clamped / 86400);
    const hours = Math.floor((clamped % 86400) / 3600);
    const minutes = Math.floor((clamped % 3600) / 60);
    const seconds = clamped % 60;
    const pad = (n) => String(n).padStart(2, "0");
    if (days > 0) {
      return `${days}d ${hours}h ${pad(minutes)}m`;
    }
    if (hours > 0) {
      return `${hours}h ${pad(minutes)}m ${pad(seconds)}s`;
    }
    return `${pad(minutes)}:${pad(seconds)}`;
  }

  function updateAllCountdowns() {
    const nowMs = Date.now();
    document.querySelectorAll("[data-countdown-utc]").forEach(function (el) {
      const iso = el.getAttribute("data-countdown-utc");
      if (!iso) {
        el.textContent = "--:--";
        return;
      }
      const targetMs = Date.parse(iso);
      if (Number.isNaN(targetMs)) {
        el.textContent = "--:--";
        return;
      }
      const diffSec = Math.max(0, Math.floor((targetMs - nowMs) / 1000));
      el.textContent = formatRemaining(diffSec);
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    updateAllCountdowns();
    window.setInterval(updateAllCountdowns, 1000);
  });

  window.updateDashboardCountdowns = updateAllCountdowns;
})();
