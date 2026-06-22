async function apiRequest(url, method = "GET", data = null) {
  const options = {
    method,
    headers: {
      "Content-Type": "application/json",
    },
    credentials: "same-origin",
  };

  if (data) {
    options.body = JSON.stringify(data);
  }

  const response = await fetch(url, options);
  const payload = await response.json().catch(() => ({}));
  return { ok: response.ok, status: response.status, payload };
}

function formatDateTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "Unknown time";
  }

  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

function formatRelativeDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "just now";
  }

  const delta = Date.now() - date.getTime();
  const minutes = Math.max(1, Math.round(delta / 60000));
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  return `${days}d ago`;
}

function extractYouTubeVideoId(input) {
  if (!input) return "";
  const text = String(input).trim();

  const directMatch = text.match(/(?:v=|\/)([0-9A-Za-z_-]{11})(?:[?&/]|$)/);
  if (directMatch) {
    return directMatch[1];
  }

  const shortMatch = text.match(/youtu\.be\/([0-9A-Za-z_-]{11})/);
  if (shortMatch) {
    return shortMatch[1];
  }

  const bareMatch = text.match(/^([0-9A-Za-z_-]{11})$/);
  return bareMatch ? bareMatch[1] : "";
}

function getYouTubeThumbnail(input, quality = "hqdefault") {
  const videoId = extractYouTubeVideoId(input) || input;
  if (!videoId) return "";
  return `https://img.youtube.com/vi/${videoId}/${quality}.jpg`;
}

function truncateText(text, maxLength = 140) {
  const value = String(text || "").trim();
  if (value.length <= maxLength) return value;
  return `${value.slice(0, maxLength - 1).trimEnd()}…`;
}

function animateCount(node, targetValue, duration = 900) {
  if (!node) return;

  const end = Number(targetValue) || 0;
  const start = 0;
  const startedAt = performance.now();

  function step(now) {
    const progress = Math.min(1, (now - startedAt) / duration);
    const current = Math.round(start + (end - start) * progress);
    node.textContent = String(current);
    if (progress < 1) {
      requestAnimationFrame(step);
    }
  }

  requestAnimationFrame(step);
}

window.AppUI = {
  apiRequest,
  formatDateTime,
  formatRelativeDate,
  extractYouTubeVideoId,
  getYouTubeThumbnail,
  truncateText,
  animateCount,
  LOGIN_URL: "/login",
};

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.classList.add("hide");
    setTimeout(() => toast.remove(), 250);
  }, 2600);
}

function wireLogout() {
  const logoutBtn = document.getElementById("logoutBtn");
  if (!logoutBtn) return;

  logoutBtn.addEventListener("click", async () => {
    const { ok, payload } = await apiRequest("/logout", "POST");
    if (ok) {
      showToast("Logged out successfully", "success");
      setTimeout(() => {
        window.location.href = "/";
      }, 400);
    } else {
      showToast(payload.message || "Logout failed", "error");
    }
  });
}

wireLogout();