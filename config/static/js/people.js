document.addEventListener("DOMContentLoaded", () => {
  const invitationForm = document.querySelector("[data-invitation-form]");
  invitationForm?.addEventListener("submit", (event) => {
    const button = event.submitter;
    if (!button || button.value === "preview" || button.disabled) return;
    // Disabling a submitter during submit excludes its name/value from form data.
    // Preserve the server action in a hidden field before showing the loading state.
    let action = invitationForm.querySelector("[data-submit-action]");
    if (!action) {
      action = document.createElement("input");
      action.type = "hidden";
      action.name = "submit_action";
      action.dataset.submitAction = "";
      invitationForm.append(action);
    }
    action.value = button.value;
    button.disabled = true;
    button.dataset.originalLabel = button.textContent;
    button.textContent = button.value === "send" ? "Sending invitation…" : "Saving draft…";
    invitationForm.querySelector("[data-invitation-status]").textContent = button.value === "send" ? "Sending invitation." : "Saving invitation draft.";
  });
  invitationForm && window.addEventListener("pageshow", () => {
    invitationForm.querySelectorAll("button[disabled][data-original-label]").forEach((button) => {
      button.disabled = false;
      button.textContent = button.dataset.originalLabel;
      delete button.dataset.originalLabel;
    });
    invitationForm.querySelector("[data-invitation-status]").textContent = "";
  });
  const photo = document.getElementById("id_photo");
  const preview = document.querySelector("[data-photo-preview]");
  let previewUrl;
  photo?.addEventListener("change", () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const image = photo.files[0];
    preview.hidden = !image;
    if (image) {
      previewUrl = URL.createObjectURL(image);
      preview.src = previewUrl;
    } else {
      preview.removeAttribute("src");
    }
  });

  const canvas = document.getElementById("people-chart");
  if (canvas && window.Chart) {
    const rows = [...document.querySelectorAll("#people-chart-data [data-count]")];
    canvas.parentElement.hidden = false;
    new window.Chart(canvas, {
      type: "doughnut",
      data: {
        labels: rows.map((row) => row.querySelector("[data-chart-label]").textContent),
        datasets: [{
          data: rows.map((row) => Number(row.dataset.count)),
          backgroundColor: rows.map((row) => row.dataset.color),
          borderWidth: 2,
        }],
      },
      options: { responsive: true, maintainAspectRatio: false, cutout: "72%", animation: false, plugins: { legend: { display: false } } },
    });
  }

  const panel = document.querySelector(".directory-panel");
  let activeRequest;
  panel?.addEventListener("click", async (event) => {
    const tab = event.target.closest("[data-people-tab]");
    if (!tab || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    activeRequest?.abort();
    const request = new AbortController();
    activeRequest = request;
    panel.setAttribute("aria-busy", "true");
    try {
      const response = await fetch(tab.href, {headers: {"X-People-Fragment": "records"}, signal: request.signal});
      if (!response.ok || response.redirected) throw new Error("Tab navigation failed.");
      panel.innerHTML = await response.text();
      window.lucide?.createIcons();
      window.history.pushState(null, "", tab.href);
      const currentTab = new URL(tab.href).searchParams.get("tab");
      const search = document.querySelector(".people-top-search");
      if (search && currentTab) {
        search.elements.tab.value = currentTab;
        search.elements.q.placeholder = `Search ${currentTab}...`;
        search.elements.q.value = "";
      }
      panel.querySelector('[aria-current="page"]')?.focus();
    } catch (error) {
      if (error.name !== "AbortError") window.location.assign(tab.href);
    } finally {
      if (activeRequest === request) panel.removeAttribute("aria-busy");
    }
  });
  if (panel) window.addEventListener("popstate", () => window.location.reload());
});
