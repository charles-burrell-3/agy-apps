/* Theme-aware Chart.js rendering and no-reload Web App quota quick-log handlers */

(function () {
  const chartInstances = {};

  function paletteForTheme() {
    const styles = getComputedStyle(document.documentElement);
    return {
      text: styles.getPropertyValue("--bs-body-color").trim() || "#212529",
      grid: styles.getPropertyValue("--bs-border-color").trim() || "rgba(128,128,128,0.2)",
      primary: "#0d6efd",
      success: "#198754",
      warning: "#ffc107",
      danger: "#dc3545",
      purple: "#6f42c1",
      teal: "#20c997",
    };
  }

  function renderCharts(data) {
    if (typeof Chart === "undefined" || !data) return;
    const colors = paletteForTheme();

    const tsCanvas = document.getElementById("usageTimeSeriesChart");
    if (tsCanvas) {
      if (chartInstances.ts) chartInstances.ts.destroy();
      const metric = (document.getElementById("chartMetricSelect") || {}).value || "spend_usd";
      const labels = data.labels && data.labels.length ? data.labels : ["No Data"];
      let values = data.spend_usd || [0];
      let datasetLabel = "Estimated Spend ($ USD)";
      if (metric === "tokens") {
        values = data.tokens || [0];
        datasetLabel = "Total Tokens";
      } else if (metric === "requests") {
        values = data.requests || [0];
        datasetLabel = "API Requests";
      }
      if (!data.labels || !data.labels.length) {
        values = [0];
      }
      chartInstances.ts = new Chart(tsCanvas, {
        type: "line",
        data: {
          labels: labels,
          datasets: [
            {
              label: datasetLabel,
              data: values,
              borderColor: colors.primary,
              backgroundColor: "rgba(13, 110, 253, 0.15)",
              fill: true,
              tension: 0.25,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { labels: { color: colors.text } } },
          scales: {
            x: { ticks: { color: colors.text }, grid: { color: colors.grid } },
            y: { beginAtZero: true, ticks: { color: colors.text }, grid: { color: colors.grid } },
          },
        },
      });
    }

    const bdCanvas = document.getElementById("usageBreakdownChart");
    if (bdCanvas) {
      if (chartInstances.bd) chartInstances.bd.destroy();
      const mode = (document.getElementById("breakdownModeSelect") || {}).value || "by_model";
      const rows = mode === "by_project" ? data.by_project || [] : data.by_model || [];
      const labels = rows.length ? rows.map((r) => r.model || r.project) : ["No Data"];
      const values = rows.length ? rows.map((r) => r.spend_usd) : [0];
      chartInstances.bd = new Chart(bdCanvas, {
        type: "doughnut",
        data: {
          labels: labels,
          datasets: [
            {
              data: values,
              backgroundColor: [
                colors.primary,
                colors.teal,
                colors.purple,
                colors.warning,
                colors.danger,
                colors.success,
              ],
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom", labels: { color: colors.text } } },
        },
      });
    }
  }

  function updateQuotaCardDom(card, status) {
    if (!card || !status) return;
    const valEl = card.querySelector(".quota-value-text");
    const pctEl = card.querySelector(".quota-pct-text");
    const barEl = card.querySelector(".quota-progress-bar");
    const badgeEl = card.querySelector(".quota-alert-badge");
    const cdEl = card.querySelector(".quota-countdown");

    if (valEl) {
      valEl.textContent =
        status.unit === "percent"
          ? `${Math.round(status.used_value)}% / ${Math.round(status.limit_value)}%`
          : `${Math.round(status.used_value)} / ${Math.round(status.limit_value)}`;
    }
    if (pctEl) {
      pctEl.textContent = `${Number(status.pct).toFixed(1)}%`;
    }
    if (barEl) {
      barEl.style.width = `${Math.min(100, Number(status.pct))}%`;
      barEl.classList.remove("bg-primary", "bg-warning", "bg-danger");
      barEl.classList.add(
        status.alert_level === "critical"
          ? "bg-danger"
          : status.alert_level === "warning"
            ? "bg-warning"
            : "bg-primary",
      );
    }
    if (badgeEl) {
      badgeEl.textContent =
        status.alert_level.charAt(0).toUpperCase() + status.alert_level.slice(1);
      badgeEl.classList.remove("text-bg-success", "text-bg-warning", "text-bg-danger");
      badgeEl.classList.add(
        status.alert_level === "critical"
          ? "text-bg-danger"
          : status.alert_level === "warning"
            ? "text-bg-warning"
            : "text-bg-success",
      );
    }
    if (cdEl && status.next_reset_utc) {
      cdEl.setAttribute("data-countdown-utc", status.next_reset_utc);
      if (window.updateDashboardCountdowns) window.updateDashboardCountdowns();
    }
  }

  async function postJson(url, body) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!resp.ok) throw new Error(`Request failed (${resp.status})`);
    return resp.json();
  }

  document.addEventListener("DOMContentLoaded", function () {
    const chartDataEl = document.getElementById("dashboardChartData");
    let chartData = null;
    if (chartDataEl) {
      try {
        chartData = JSON.parse(chartDataEl.textContent || "{}");
        renderCharts(chartData);
      } catch (_err) {
        chartData = null;
      }
    }

    const metricSel = document.getElementById("chartMetricSelect");
    if (metricSel) metricSel.addEventListener("change", () => renderCharts(chartData));
    const bdSel = document.getElementById("breakdownModeSelect");
    if (bdSel) bdSel.addEventListener("change", () => renderCharts(chartData));
    window.addEventListener("dashboard-theme-changed", () => renderCharts(chartData));

    document.querySelectorAll("[data-quota-adjust]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const quotaId = btn.getAttribute("data-quota-adjust");
        const delta = parseFloat(btn.getAttribute("data-delta") || "0");
        const note = btn.getAttribute("data-note") || "";
        const card = btn.closest(".quota-card");
        btn.disabled = true;
        try {
          const updated = await postJson(`/api/v1/subscriptions/quotas/${quotaId}/adjust`, {
            delta,
            note,
          });
          updateQuotaCardDom(card, updated);
        } finally {
          btn.disabled = false;
        }
      });
    });

    document.querySelectorAll("[data-quota-sync]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const quotaId = btn.getAttribute("data-quota-sync");
        const card = btn.closest(".quota-card");
        const input = card ? card.querySelector(".quota-sync-input") : null;
        if (!input || input.value === "") return;
        const val = parseFloat(input.value);
        if (Number.isNaN(val) || val < 0) return;
        btn.disabled = true;
        try {
          const updated = await postJson(`/api/v1/subscriptions/quotas/${quotaId}/override`, {
            used_value: val,
          });
          updateQuotaCardDom(card, updated);
          input.value = "";
        } finally {
          btn.disabled = false;
        }
      });
    });

    document.querySelectorAll("[data-quota-cap]").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        const quotaId = btn.getAttribute("data-quota-cap");
        const card = btn.closest(".quota-card");
        btn.disabled = true;
        try {
          const updated = await postJson(`/api/v1/subscriptions/quotas/${quotaId}/override`, {
            mark_capped: true,
          });
          updateQuotaCardDom(card, updated);
        } finally {
          btn.disabled = false;
        }
      });
    });

    document.querySelectorAll("[data-copy-target]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const target = document.querySelector(btn.getAttribute("data-copy-target"));
        if (!target || !navigator.clipboard) return;
        navigator.clipboard.writeText(target.textContent || "");
        const prev = btn.textContent;
        btn.textContent = "Copied!";
        window.setTimeout(() => {
          btn.textContent = prev;
        }, 1200);
      });
    });
  });
})();
