const UI = window.AppUI || {};
const appApiRequest = UI.apiRequest;
const appAnimateCount = UI.animateCount || ((node, value) => { if (node) node.textContent = String(value || 0); });
const appFormatDateTime = UI.formatDateTime || ((value) => new Date(value).toLocaleString());

function normalizeMode(mode) {
  return String(mode || "ask").toLowerCase();
}

function modeLabel(mode) {
  const labels = {
    ask: "Asked",
    summarize: "Summary",
    key_points: "Key Points",
    quiz: "Quiz",
    important_timestamps: "Timestamps",
  };
  return labels[normalizeMode(mode)] || "Asked";
}

function estimateResponseTime(items) {
  if (!items.length) return 18;
  const estimateSeconds = items.reduce((total, item) => {
    const answerWords = String(item.answer || "").split(/\s+/).filter(Boolean).length;
    const questionWords = String(item.question || "").split(/\s+/).filter(Boolean).length;
    return total + Math.max(8, Math.min(45, Math.round((answerWords + questionWords) / 22) + 8));
  }, 0) / items.length;
  return Math.round(estimateSeconds);
}

function renderRecentActivity(items) {
  const list = document.getElementById("recentActivityList");
  if (!list) return;

  if (!items.length) {
    list.innerHTML = '<div class="empty-state">No recent activity yet. Start chatting to see your dashboard fill up.</div>';
    return;
  }

  list.innerHTML = "";
  items.slice(0, 5).forEach((item) => {
    const row = document.createElement("article");
    row.className = "activity-item";

    const header = document.createElement("div");
    header.className = "history-header";

    const left = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = item.question && item.question.length > 2 ? item.question : modeLabel(item.mode);
    const meta = document.createElement("p");
    meta.className = "activity-meta";
    meta.textContent = `${modeLabel(item.mode)} • ${appFormatDateTime(item.created_at)}`;
    left.appendChild(title);
    left.appendChild(meta);

    const badge = document.createElement("span");
    badge.className = "mode-badge";
    badge.textContent = String(item.mode || "ask").replace(/_/g, " ");

    header.appendChild(left);
    header.appendChild(badge);

    const preview = document.createElement("p");
    preview.className = "section-subtitle";
    preview.textContent = String(item.answer || "").replace(/\s+/g, " ").slice(0, 180);

    const actions = document.createElement("div");
    actions.className = "history-actions";

    const openBtn = document.createElement("a");
    openBtn.className = "history-link history-action";
    openBtn.href = item.video_url || "#";
    openBtn.target = "_blank";
    openBtn.rel = "noopener noreferrer";
    openBtn.textContent = "Open source video";

    const copyBtn = document.createElement("button");
    copyBtn.className = "history-action";
    copyBtn.type = "button";
    copyBtn.textContent = "Copy preview";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(item.answer || item.question || "");
        showToast("Preview copied", "success");
      } catch (error) {
        showToast("Unable to copy preview", "error");
      }
    });

    actions.appendChild(openBtn);
    actions.appendChild(copyBtn);

    row.appendChild(header);
    row.appendChild(preview);
    row.appendChild(actions);
    list.appendChild(row);
  });
}

async function loadDashboard() {
  const [statsResponse, historyResponse] = await Promise.all([appApiRequest("/dashboard/stats"), appApiRequest("/history")]);

  if (statsResponse.status === 401 || historyResponse.status === 401) {
    window.location.href = UI.LOGIN_URL || "/login";
    return;
  }

  if (!statsResponse.ok) {
    showToast(statsResponse.payload.message || "Failed to load dashboard stats", "error");
    return;
  }

  const stats = statsResponse.payload.data || {};
  const historyItems = historyResponse.ok ? (historyResponse.payload.data || []) : [];
  const featureCounts = historyItems.reduce((accumulator, item) => {
    const key = normalizeMode(item.mode);
    accumulator[key] = (accumulator[key] || 0) + 1;
    return accumulator;
  }, {});

  const topFeature = Object.entries(featureCounts).sort((left, right) => right[1] - left[1])[0];
  const quizCount = featureCounts.quiz || 0;
  const avgResponseTime = estimateResponseTime(historyItems);

  appAnimateCount(document.getElementById("totalQueries"), stats.total_queries || 0, 900);
  appAnimateCount(document.getElementById("videosProcessed"), stats.videos_processed || 0, 900);
  appAnimateCount(document.getElementById("quizzesGenerated"), quizCount, 900);

  const avgNode = document.getElementById("avgResponseTime");
  if (avgNode) {
    avgNode.textContent = `~${avgResponseTime}s`;
  }

  const featureNode = document.getElementById("mostUsedFeature");
  if (featureNode) {
    featureNode.textContent = topFeature ? modeLabel(topFeature[0]) : "Ask";
  }

  renderRecentActivity(historyItems);
}

loadDashboard();
