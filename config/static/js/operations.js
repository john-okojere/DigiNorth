document.addEventListener("DOMContentLoaded", () => {
  const reportToggle = document.querySelector("#id_report");
  const assignee = document.querySelector("#id_assignee");
  if (reportToggle && assignee) {
    reportToggle.addEventListener("change", () => {
      assignee.value = "";
      assignee.dispatchEvent(new Event("change", {bubbles: true}));
    });
  }
  if (!window.Chart) return;
  const palette = ["#2563eb", "#9fbeed", "#38bdf8", "#f59e0b", "#16a34a", "#8b5cf6"];
  document.querySelectorAll("[data-ops-chart]").forEach((section) => {
    const rows = [...section.querySelectorAll("[data-value]")];
    const data = rows.map((row) => Number(row.dataset.value));
    if (!data.some((value) => value > 0)) return;
    const type = section.dataset.opsChart;
    section.querySelector(".ops-canvas").hidden = false;
    new window.Chart(section.querySelector("canvas"), {
      type,
      data: {
        labels: rows.map((row) => row.querySelector("span").textContent),
        datasets: [{data, backgroundColor: type === "line" ? "#dbeafe" : palette, borderColor: type === "line" ? "#2563eb" : "#fff", tension: 0.2, fill: type === "line"}],
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, cutout: "72%",
        plugins: {legend: {display: false}},
        ...(type === "line" ? {scales: {y: {beginAtZero: true, ticks: {precision: 0}}}} : {}),
      },
    });
  });
});

