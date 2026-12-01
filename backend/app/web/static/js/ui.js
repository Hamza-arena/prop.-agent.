/* Progressive enhancement for PropAgent AI (no inline scripts in templates) */
document.addEventListener("DOMContentLoaded", () => {
  document.addEventListener("click", (event) => {
    const disabledLink = event.target.closest('a[aria-disabled="true"]');
    if (disabledLink) event.preventDefault();

    const promptBtn = event.target.closest("[data-assistant-prompt]");
    if (promptBtn) {
      const card = promptBtn.closest(".assistant-card");
      const input = card ? card.querySelector('input[name="query"]') : null;
      if (input) {
        input.value = promptBtn.getAttribute("data-assistant-prompt") || "";
        input.focus();
      }
    }

    const chatToggle = event.target.closest("[data-chat-toggle]");
    if (chatToggle) {
      const panel = document.getElementById("floating-chat-panel");
      if (panel) {
        const open = panel.classList.toggle("is-open");
        panel.setAttribute("aria-hidden", String(!open));
        chatToggle.setAttribute("aria-expanded", String(open));
        if (open) {
          const inp = panel.querySelector('input[name="query"]');
          if (inp) inp.focus();
        }
      }
    }

    const chatClose = event.target.closest("[data-chat-close]");
    if (chatClose) {
      const panel = document.getElementById("floating-chat-panel");
      const toggle = document.querySelector("[data-chat-toggle]");
      if (panel) {
        panel.classList.remove("is-open");
        panel.setAttribute("aria-hidden", "true");
      }
      if (toggle) toggle.setAttribute("aria-expanded", "false");
    }
  });

  document.querySelectorAll("[data-auto-submit]").forEach((el) => {
    el.addEventListener("change", () => {
      if (el.form) el.form.submit();
    });
  });

  const rail = document.getElementById("console-rail");
  document.querySelectorAll("[data-drawer-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (rail) rail.classList.toggle("is-open");
    });
  });

  document.querySelectorAll("[data-table-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-table-toggle");
      const tbl = targetId ? document.getElementById(targetId) : null;
      if (tbl) {
        const hidden = tbl.classList.toggle("is-hidden");
        btn.textContent = hidden ? "View as table" : "Hide table";
      }
    });
  });

  document.querySelectorAll("[data-confirm-open]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-confirm-open");
      const modal = id ? document.getElementById(id) : null;
      if (modal) modal.classList.add("is-open");
    });
  });

  document.querySelectorAll("[data-confirm-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const modal = btn.closest(".modal-backdrop");
      if (modal) modal.classList.remove("is-open");
    });
  });

  document.querySelectorAll("[data-typeahead]").forEach((input) => {
    const listId = input.getAttribute("data-typeahead");
    const selectEl = listId ? document.getElementById(listId) : null;
    if (!selectEl) return;
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      Array.from(selectEl.options).forEach((opt) => {
        if (!opt.value) return;
        opt.hidden = q !== "" && !opt.text.toLowerCase().includes(q);
      });
    });
  });
});
