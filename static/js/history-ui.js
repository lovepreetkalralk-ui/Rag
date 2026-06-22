const UI = window.AppUI || {};
const appApiRequest = UI.apiRequest;
const appFormatDateTime = UI.formatDateTime || ((value) => new Date(value).toLocaleString());
const appExtractYouTubeVideoId = UI.extractYouTubeVideoId || ((value) => {
  const match = String(value || "").match(/(?:v=|youtu\.be\/)([0-9A-Za-z_-]{11})/);
  return match ? match[1] : "";
});
const appGetYouTubeThumbnail = UI.getYouTubeThumbnail || ((value) => `https://img.youtube.com/vi/${value}/hqdefault.jpg`);
const appTruncateText = UI.truncateText || ((value, limit = 120) => String(value || "").slice(0, limit));

const container = document.getElementById("historyContainer");
const filterButtons = Array.from(document.querySelectorAll("[data-filter]"));

let allItems = [];
let activeFilter = "all";
let visibleCount = 8;
const metadataCache = new Map();

function normalizeMode(mode) {
  return String(mode || "ask").toLowerCase();
}

function modeLabel(mode) {
  const labels = {
    ask: "Question",
    summarize: "Summary",
    key_points: "Key points",
    quiz: "Quiz",
    important_timestamps: "Timestamps",
  };
  return labels[normalizeMode(mode)] || "Question";
}

function getVideoTitle(item) {
  return item.video_title || item.video_title_cache || item.title || item.question || "YouTube video";
}

async function fetchVideoMetadata(videoUrl) {
  if (!videoUrl) return {};
  if (metadataCache.has(videoUrl)) return metadataCache.get(videoUrl);

  const promise = fetch(`https://noembed.com/embed?url=${encodeURIComponent(videoUrl)}`)
    .then((response) => response.json())
    .catch(() => ({}));

  metadataCache.set(videoUrl, promise);
  return promise;
}

function createHistoryCard(item) {
  const card = document.createElement("article");
  card.className = "history-card glass";
  card.dataset.mode = normalizeMode(item.mode);

  const header = document.createElement("div");
  header.className = "history-header";

  const left = document.createElement("div");
  const title = document.createElement("h3");
  title.textContent = "Loading title...";
  const meta = document.createElement("p");
  meta.className = "activity-meta";
  meta.textContent = `${modeLabel(item.mode)} • ${appFormatDateTime(item.created_at)}`;
  left.appendChild(title);
  left.appendChild(meta);

  const badges = document.createElement("div");
  badges.className = "history-badges";
  const modeBadge = document.createElement("span");
  modeBadge.className = "mode-badge";
  modeBadge.textContent = String(item.mode || "ask").replace(/_/g, " ");
  badges.appendChild(modeBadge);

  header.appendChild(left);
  header.appendChild(badges);

  const previewRow = document.createElement("div");
  previewRow.className = "video-preview-card";

  const thumbWrap = document.createElement("div");
  thumbWrap.className = "video-preview-thumb";
  const thumb = document.createElement("img");
  const videoId = item.video_id || appExtractYouTubeVideoId(item.video_url);
  thumb.src = videoId ? appGetYouTubeThumbnail(videoId) : "";
  thumb.alt = "Video thumbnail";
  thumbWrap.appendChild(thumb);

  const previewMeta = document.createElement("div");
  previewMeta.className = "video-preview-meta";
  const channel = document.createElement("p");
  channel.textContent = "Channel metadata loading...";
  const videoLink = document.createElement("a");
  videoLink.className = "history-link";
  videoLink.href = item.video_url || "#";
  videoLink.target = "_blank";
  videoLink.rel = "noopener noreferrer";
  videoLink.textContent = "Open source video";
  const answerPreview = document.createElement("p");
  answerPreview.className = "section-subtitle";
  answerPreview.textContent = appTruncateText(item.answer || item.question || "", 180);

  previewMeta.appendChild(title);
  previewMeta.appendChild(channel);
  previewMeta.appendChild(answerPreview);
  previewMeta.appendChild(videoLink);

  previewRow.appendChild(thumbWrap);
  previewRow.appendChild(previewMeta);

  const actions = document.createElement("div");
  actions.className = "history-actions";

  const copyQuestionBtn = document.createElement("button");
  copyQuestionBtn.type = "button";
  copyQuestionBtn.className = "history-action";
  copyQuestionBtn.textContent = "Copy question";
  copyQuestionBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(item.question || "");
      showToast("Question copied", "success");
    } catch (error) {
      showToast("Unable to copy question", "error");
    }
  });

  const copyAnswerBtn = document.createElement("button");
  copyAnswerBtn.type = "button";
  copyAnswerBtn.className = "history-action";
  copyAnswerBtn.textContent = "Copy answer";
  copyAnswerBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(item.answer || "");
      showToast("Answer copied", "success");
    } catch (error) {
      showToast("Unable to copy answer", "error");
    }
  });

  actions.appendChild(copyQuestionBtn);
  actions.appendChild(copyAnswerBtn);

  card.appendChild(header);
  card.appendChild(previewRow);
  card.appendChild(actions);

  fetchVideoMetadata(item.video_url).then((metadata) => {
    if (metadata.title) {
      title.textContent = metadata.title;
    } else {
      title.textContent = getVideoTitle(item);
    }

    if (metadata.author_name) {
      channel.textContent = `Channel: ${metadata.author_name}`;
    } else {
      channel.textContent = "Channel: unavailable";
    }
  });

  return card;
}

function renderHistory() {
  if (!container) return;

  const items = allItems.filter((item) => activeFilter === "all" || normalizeMode(item.mode) === activeFilter);
  const visibleItems = items.slice(0, visibleCount);
  container.innerHTML = "";

  if (!visibleItems.length) {
    container.innerHTML = '<div class="empty-state">No chat history yet. Analyze a YouTube video to get started.</div>';
    return;
  }

  visibleItems.forEach((item) => {
    container.appendChild(createHistoryCard(item));
  });

  if (items.length > visibleCount) {
    const loader = document.createElement("button");
    loader.type = "button";
    loader.className = "btn secondary";
    loader.textContent = "Load more";
    loader.addEventListener("click", () => {
      visibleCount += 8;
      renderHistory();
    });
    container.appendChild(loader);
  }
}

function wireFilters() {
  filterButtons.forEach((button) => {
    button.addEventListener("click", () => {
      activeFilter = String(button.dataset.filter || "all");
      visibleCount = 8;
      filterButtons.forEach((item) => item.classList.toggle("active", item === button));
      renderHistory();
    });
  });
}

async function loadHistory() {
  const { ok, status, payload } = await appApiRequest("/history");

  if (status === 401) {
    window.location.href = UI.LOGIN_URL || "/login";
    return;
  }

  if (!ok) {
    showToast(payload.message || "Failed to load history", "error");
    return;
  }

  allItems = payload.data || [];
  renderHistory();
}

wireFilters();
loadHistory();
