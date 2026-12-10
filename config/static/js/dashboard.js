document.addEventListener("DOMContentLoaded", () => window.lucide?.createIcons(), { once: true });

const menu = document.getElementById("mobile-menu");
document.querySelectorAll("[data-open-menu]").forEach((button) => {
  button.addEventListener("click", () => menu.showModal());
});
const desktop = window.matchMedia("(min-width: 54.01rem)");
desktop.addEventListener("change", () => {
  if (desktop.matches && menu.open) menu.close();
});

document.querySelector("[data-open-setup]")?.addEventListener("click", () => {
  document.getElementById("setup-dialog").showModal();
});

const disclosures = [...document.querySelectorAll(".disclosure")];
document.addEventListener("click", (event) => {
  disclosures.forEach((item) => {
    if (item.open && !item.contains(event.target)) item.open = false;
  });
});
document.addEventListener("keydown", (event) => {
  const disclosure = event.target.closest?.(".disclosure[open]");
  if (event.key === "Escape" && disclosure) {
    disclosure.open = false;
    disclosure.querySelector("summary").focus();
  }
});

document.getElementById("period")?.addEventListener("change", (event) => {
  event.target.form.requestSubmit();
});

function initChart(canvasId, dataId, configuration) {
  const canvas = document.getElementById(canvasId);
  if (!canvas || !window.Chart) return;
  const data = JSON.parse(document.getElementById(dataId).textContent);
  canvas.closest("[data-chart-box]").hidden = false;
  new window.Chart(canvas, configuration(data));
}

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  plugins: { legend: { display: false } },
};

document.addEventListener("DOMContentLoaded", () => {
  initChart("outreach-chart", "outreach-data", ({ labels, values, colors }) => ({
    type: "doughnut",
    data: { labels, datasets: [{ data: values, backgroundColor: colors, borderWidth: 2, hoverOffset: 2 }] },
    options: { ...chartOptions, cutout: "76%" },
  }));

  initChart("participation-chart", "participation-data", ({ labels, values }) => ({
    type: "line",
    data: {
      labels,
      datasets: [{
        label: "Participating members",
        data: values,
        borderColor: "#2563eb",
        backgroundColor: "#eff6ff",
        fill: true,
        tension: 0.3,
        borderWidth: 2,
        pointRadius: 3,
      }],
    },
    options: {
      ...chartOptions,
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 6, maxRotation: 0 } },
        y: { beginAtZero: true, ticks: { maxTicksLimit: 6 } },
      },
    },
  }));
}, { once: true });
