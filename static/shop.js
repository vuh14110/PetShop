document.addEventListener("DOMContentLoaded", function () {
  const menuButton = document.querySelector("[data-menu-toggle]");
  const menu = document.querySelector("[data-menu]");

  if (menuButton && menu) {
    menuButton.addEventListener("click", function () {
      const expanded = menuButton.getAttribute("aria-expanded") === "true";
      menuButton.setAttribute("aria-expanded", String(!expanded));
      menu.classList.toggle("is-open", !expanded);
    });
  }

  const adminButton = document.querySelector("[data-admin-toggle]");
  const adminMenu = document.querySelector("[data-admin-menu]");
  if (adminButton && adminMenu) {
    const overlay = document.querySelector("[data-admin-overlay]");
    function setAdminMenuOpen(open) {
      adminButton.setAttribute("aria-expanded", String(open));
      adminMenu.classList.toggle("is-open", open);
      if (overlay) overlay.classList.toggle("is-open", open);
    }
    adminButton.addEventListener("click", function () {
      setAdminMenuOpen(adminButton.getAttribute("aria-expanded") !== "true");
    });
    if (overlay) {
      overlay.addEventListener("click", function () {
        setAdminMenuOpen(false);
        adminButton.focus();
      });
    }
    adminMenu.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        if (window.innerWidth <= 760) setAdminMenuOpen(false);
      });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && adminMenu.classList.contains("is-open")) {
        setAdminMenuOpen(false);
        adminButton.focus();
      }
    });
  }

  document.querySelectorAll("[data-filter-table]").forEach(function (input) {
    const table = document.getElementById(input.dataset.filterTable);
    if (!table) return;
    input.addEventListener("input", function () {
      const query = input.value.trim().toLocaleLowerCase("vi");
      table.querySelectorAll("tbody tr[data-search]").forEach(function (row) {
        row.hidden = !row.dataset.search.toLocaleLowerCase("vi").includes(query);
      });
    });
  });

  const chatWidget = document.querySelector("[data-chat-widget]");
  if (chatWidget) {
    const toggle = chatWidget.querySelector("[data-chat-toggle]");
    const panel = chatWidget.querySelector("[data-chat-panel]");
    const close = chatWidget.querySelector("[data-chat-close]");
    const form = chatWidget.querySelector("[data-chat-form]");
    const messages = chatWidget.querySelector("[data-chat-messages]");
    const status = chatWidget.querySelector("[data-chat-status]");
    const seenReplyIds = new Set();

    function setChatOpen(open) {
      panel.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      if (open) {
        form.querySelector("textarea").focus();
        fetchStaffReplies();
      }
    }

    function addChatBubble(text, className) {
      const bubble = document.createElement("div");
      bubble.className = "chat-bubble " + className;
      bubble.textContent = text;
      messages.appendChild(bubble);
      messages.scrollTop = messages.scrollHeight;
    }

    async function fetchStaffReplies() {
      const token = sessionStorage.getItem("hana-chat-token");
      if (!token || panel.hidden) return;

      try {
        const response = await fetch(
          "/api/contact/replies?token=" + encodeURIComponent(token)
        );
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Không tải được phản hồi từ cửa hàng.");
        result.replies.forEach(function (reply) {
          if (seenReplyIds.has(reply.id)) return;
          seenReplyIds.add(reply.id);
          addChatBubble(reply.message, "chat-bubble-shop");
        });
        if (result.replies.length) status.textContent = "";
      } catch (error) {
        status.textContent = error.message || "Không tải được phản hồi từ cửa hàng.";
      }
    }

    toggle.addEventListener("click", function () {
      setChatOpen(panel.hidden);
    });
    document.querySelectorAll("[data-chat-open]").forEach(function (link) {
      link.addEventListener("click", function () {
        setChatOpen(true);
      });
    });
    close.addEventListener("click", function () {
      setChatOpen(false);
      toggle.focus();
    });

    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      if (!form.reportValidity()) return;

      const submitButton = form.querySelector('button[type="submit"]');
      const fields = new FormData(form);
      const message = String(fields.get("message") || "").trim();
      const payload = {
        sender_name: String(fields.get("sender_name") || "").trim(),
        phone: String(fields.get("phone") || "").trim(),
        message: message,
        conversation_token: sessionStorage.getItem("hana-chat-token") || "",
      };
      status.textContent = "";
      submitButton.disabled = true;

      try {
        const response = await fetch(form.action, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "Không gửi được tin nhắn. Vui lòng thử lại.");
        sessionStorage.setItem("hana-chat-token", result.conversation_token);
        addChatBubble(message, "chat-bubble-customer");
        addChatBubble(result.reply, "chat-bubble-shop");
        form.elements.message.value = "";
        status.textContent = "Đã gửi tin nhắn. Cửa hàng sẽ phản hồi tại đây.";
        window.setTimeout(fetchStaffReplies, 1000);
      } catch (error) {
        status.textContent = error.message || "Không gửi được tin nhắn. Vui lòng thử lại.";
      } finally {
        submitButton.disabled = false;
        form.elements.message.focus();
      }
    });
    window.setInterval(fetchStaffReplies, 5000);
  }
});
