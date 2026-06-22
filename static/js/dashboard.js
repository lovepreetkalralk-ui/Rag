async function loadStats() {
  const { ok, status, payload } = await apiRequest("/dashboard/stats");

  if (status === 401) {
    window.location.href = "/";
    return;
  }

  if (!ok) {
    showToast(payload.message || "Failed to load dashboard stats", "error");
    return;
  }

  document.getElementById("totalQueries").textContent = payload.data.total_queries;
  document.getElementById("videosProcessed").textContent = payload.data.videos_processed;
}

function formatActivityTime(isoDate) {
  const dt = new Date(isoDate);
  return dt.toLocaleString();
}

async function loadRecentActivity() {
  const list = document.getElementById("recentActivityList");
  if (!list) return;

  const { ok, status, payload } = await apiRequest("/history");
  if (status === 401) {
    window.location.href = "/";
    return;
  }

  if (!ok) {
    list.innerHTML = '<div class="activity-item">Unable to load recent activity.</div>';
    return;
  }

  const items = (payload.data || []).slice(0, 5);
  if (!items.length) {
    list.innerHTML = '<div class="activity-item">No activity yet. Start chatting to see updates.</div>';
    return;
  }

  list.innerHTML = "";
  items.forEach((item) => {
    const row = document.createElement("article");
    row.className = "activity-item";

    const title = document.createElement("p");
    title.className = "activity-question";
    title.textContent = item.question || "Interaction";

    const meta = document.createElement("p");
    meta.className = "activity-meta";
    meta.textContent = `${(item.mode || "ask").toUpperCase()} • ${formatActivityTime(item.created_at)}`;

    row.appendChild(title);
    row.appendChild(meta);
    list.appendChild(row);
  });
}

async function initDashboard() {
  await Promise.all([loadStats(), loadRecentActivity()]);
}

initDashboard();
