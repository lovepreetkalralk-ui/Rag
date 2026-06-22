async function loadHistory() {
  const container = document.getElementById("historyContainer");
  const { ok, status, payload } = await apiRequest("/history");

  if (status === 401) {
    window.location.href = "/";
    return;
  }

  if (!ok) {
    showToast(payload.message || "Failed to load history", "error");
    return;
  }

  const items = payload.data || [];
  if (!items.length) {
    return;
  }

  container.innerHTML = "";
  items.forEach((item) => {
    const card = document.createElement("article");
    card.className = "glass history-card";

    const meta = document.createElement("p");
    meta.className = "meta";
    meta.textContent = `${item.mode.toUpperCase()} • ${new Date(item.created_at).toLocaleString()}`;

    const q = document.createElement("div");
    q.className = "message user";
    const qp = document.createElement("p");
    qp.textContent = item.question;
    q.appendChild(qp);

    const a = document.createElement("div");
    a.className = "message bot";
    const ap = document.createElement("p");
    ap.textContent = item.answer;
    a.appendChild(ap);

    const source = document.createElement("a");
    source.href = item.video_url;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    source.textContent = "Open source video";
    source.className = "history-link";

    card.appendChild(meta);
    card.appendChild(q);
    card.appendChild(a);
    card.appendChild(source);

    container.appendChild(card);
  });
}

loadHistory();
