"use strict";

const statusNode = document.getElementById("adminStatus");

function addRows(target, items, format) {
  const list = document.getElementById(target);
  list.replaceChildren();
  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "microcopy";
    empty.textContent = "No entries.";
    list.append(empty);
    return;
  }
  for (const item of items) {
    const row = document.createElement("article");
    row.className = "room-item";
    row.textContent = format(item);
    list.append(row);
  }
}

async function loadAdmin() {
  try {
    const [response, accountsResponse] = await Promise.all([
      fetch("/api/admin/overview", {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      }),
      fetch("/api/admin/users", {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      }),
    ]);
    const data = await response.json().catch(() => ({}));
    const accounts = await accountsResponse.json().catch(() => ({}));
    if (!response.ok || !accountsResponse.ok) {
      if ([401, 404].includes(response.status) || [401, 404].includes(accountsResponse.status)) {
        throw new Error("Admin access unavailable. Check BLUEHUB_ADMIN_USERNAME and restart both servers, then sign in with that account.");
      }
      throw new Error(data.detail || accounts.detail || "Admin access required.");
    }

    addRows("adminCounts", Object.entries(data.counts), ([name, count]) => `${name}: ${count}`);
    addRows("accountsList", accounts.users, (account) => `${account.username} — created ${account.created_at} — ${account.status}`);
    addRows("trafficList", data.traffic, (item) => `${item.request} — ${item.count}`);
    addRows("eventList", data.events, (item) => `${item.time} — ${item.username} — ${item.event}`);
    addRows("errorList", data.errors, (item) => `${item.timestamp} — ${item.method} ${item.path} — ${item.error}`);
    document.getElementById("adminContent").hidden = false;
    statusNode.textContent = `Storage directory: ${data.storage_path}`;
  } catch (error) {
    statusNode.textContent = error.message;
  }
}

loadAdmin();
