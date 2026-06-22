const UI = window.AppUI || {};
const LOGIN_URL = UI.LOGIN_URL || "/login";
const appApiRequest = UI.apiRequest;
const appFormatDateTime = UI.formatDateTime || ((value) => new Date(value).toLocaleString());
const appExtractYouTubeVideoId = UI.extractYouTubeVideoId || ((value) => {
  const match = String(value || "").match(/(?:v=|youtu\.be\/)([0-9A-Za-z_-]{11})/);
  return match ? match[1] : "";
});
const appGetYouTubeThumbnail = UI.getYouTubeThumbnail || ((value) => `https://img.youtube.com/vi/${value}/hqdefault.jpg`);
const appTruncateText = UI.truncateText || ((value, limit = 140) => String(value || "").slice(0, limit));
function isQuizContent(content) {
  return String(content || "").includes("Question") && String(content || "").includes("Correct answer:");
}
const videoUrlInput = document.getElementById("videoUrl");
const questionInput = document.getElementById("question");
const askBtn = document.getElementById("askBtn");
const summaryBtn = document.getElementById("summaryBtn");
const keyPointsBtn = document.getElementById("keyPointsBtn");
const quizBtn = document.getElementById("quizBtn");
const timestampsBtn = document.getElementById("timestampsBtn");
const downloadPdfBtn = document.getElementById("downloadPdfBtn");
const preprocessBtn = document.getElementById("preprocessBtn");
const chatWindow = document.getElementById("chatWindow");
const loading = document.getElementById("loading");
const pipelineSteps = document.getElementById("pipelineSteps");
const videoPreview = document.getElementById("videoPreview");
const suggestedPrompts = document.getElementById("suggestedPrompts");
function createSkeletonBubble() {
  const skeleton = document.createElement("div");
  skeleton.className = "message bot skeleton-message";
  skeleton.innerHTML = '<div class="skeleton-line w-90"></div><div class="skeleton-line w-70"></div><div class="skeleton-line w-50"></div>';
  chatWindow.appendChild(skeleton);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return skeleton;
}
const pipelineLabels = [
  "Transcript Extracted",
  "Chunks Created",
  "Embeddings Generated",
  "Retrieving Context",
  "Generating Response",
];

function renderPipelineProgress(progress) {
  if (!pipelineSteps) return;
  const percent = progress && progress.percent ? Number(progress.percent) : 0;
  const step = progress && progress.step ? progress.step : "pending";

  pipelineSteps.classList.remove("hidden");
  pipelineSteps.innerHTML = `
    <div class="progress-bar-wrap">
      <div class="progress-bar" style="width: ${Math.min(100, Math.max(0, percent))}%"></div>
    </div>
    <div class="progress-meta">
      <span class="progress-step">${escapeHtml(step)}</span>
      <span class="progress-percent">${percent}%</span>
    </div>
  `;
  if (percent >= 100) {
    setTimeout(() => pipelineSteps.classList.add("hidden"), 1200);
  }
}
function stopPipelineAnimation() {
  if (pipelineTimer) {
    clearInterval(pipelineTimer);
    pipelineTimer = null;
  }
}

const chatRecords = [];
let pipelineTimer = null;
let previewTimer = null;
let youtubeApiPromise = null;
let youtubePreviewPlayer = null;
let previewHost = null;
let askInFlight = false;

function nowTimestamp() {
  return appFormatDateTime(new Date());
}

function normalizeText(text) {
  return String(text || "").replace(/\r\n/g, "\n").trim();
}

function splitLines(text) {
  return normalizeText(text)
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

function isLikelyTimestamp(line) {
  return /\b\d{1,2}:\d{2}(?::\d{2})?\b/.test(line);
}

function formatDuration(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value <= 0) return "Unknown";
  const totalSeconds = Math.floor(value);
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const secs = totalSeconds % 60;
  const mm = String(minutes).padStart(2, "0");
  const ss = String(secs).padStart(2, "0");
  if (hours > 0) {
    return `${hours}:${mm}:${ss}`;
  }
  return `${minutes}:${ss}`;
}

function modeToUserLabel(mode) {
  const labels = {
    ask: "Ask about this video",
    summarize: "Summarize this video",
    key_points: "Extract key points",
    quiz: "Generate quiz",
    important_timestamps: "Find important timestamps",
  };
  return labels[mode] || "Ask about this video";
}

function showEmptyPreviewState() {
  if (!videoPreview) return;
  videoPreview.classList.add("hidden");
  videoPreview.innerHTML = "";
}

function renderVideoPreviewCard({ videoId, title, author, duration }) {
  if (!videoPreview) return;

  videoPreview.classList.remove("hidden");
  videoPreview.innerHTML = "";

  const thumbWrap = document.createElement("div");
  thumbWrap.className = "video-preview-thumb";
  const thumb = document.createElement("img");
  thumb.alt = title || "YouTube thumbnail";
  thumb.src = appGetYouTubeThumbnail(videoId);
  thumb.loading = "lazy";
  thumbWrap.appendChild(thumb);

  const meta = document.createElement("div");
  meta.className = "video-preview-meta";
  const heading = document.createElement("h3");
  heading.textContent = title || "YouTube video";
  const channel = document.createElement("p");
  channel.textContent = author ? `Channel: ${author}` : "Channel metadata loading...";
  const durationLine = document.createElement("p");
  durationLine.textContent = `Duration: ${duration || "Loading..."}`;

  const videoMetaRow = document.createElement("div");
  videoMetaRow.className = "video-meta-row";
  const chip1 = document.createElement("span");
  chip1.className = "source-pill";
  chip1.textContent = `ID: ${videoId}`;
  const chip2 = document.createElement("span");
  chip2.className = "source-pill";
  chip2.textContent = "Preview ready";
  videoMetaRow.appendChild(chip1);
  videoMetaRow.appendChild(chip2);

  meta.appendChild(heading);
  meta.appendChild(channel);
  meta.appendChild(durationLine);
  meta.appendChild(videoMetaRow);

  videoPreview.appendChild(thumbWrap);
  videoPreview.appendChild(meta);
}

function createPreviewHost() {
  if (previewHost) return previewHost;
  previewHost = document.createElement("div");
  previewHost.id = "youtubePreviewHost";
  previewHost.style.position = "absolute";
  previewHost.style.left = "-9999px";
  previewHost.style.top = "-9999px";
  previewHost.style.width = "1px";
  previewHost.style.height = "1px";
  document.body.appendChild(previewHost);
  return previewHost;
}

function loadYoutubeApi() {
  if (window.YT && window.YT.Player) {
    return Promise.resolve(window.YT);
  }

  if (!youtubeApiPromise) {
    youtubeApiPromise = new Promise((resolve, reject) => {
      const existingScript = document.querySelector('script[data-youtube-api="true"]');
      if (existingScript) {
        const previousReady = window.onYouTubeIframeAPIReady;
        window.onYouTubeIframeAPIReady = () => {
          if (typeof previousReady === "function") {
            previousReady();
          }
          resolve(window.YT);
        };
        return;
      }

      const script = document.createElement("script");
      script.src = "https://www.youtube.com/iframe_api";
      script.async = true;
      script.dataset.youtubeApi = "true";
      script.onerror = () => reject(new Error("Unable to load YouTube preview API"));
      document.head.appendChild(script);

      const previousReady = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = () => {
        if (typeof previousReady === "function") {
          previousReady();
        }
        resolve(window.YT);
      };
    });
  }

  return youtubeApiPromise;
}

async function updateVideoPreview(url) {
  const videoId = appExtractYouTubeVideoId(url);
  if (!videoId) {
    showEmptyPreviewState();
    return;
  }

  if (!videoPreview) return;
  videoPreview.classList.remove("hidden");
  videoPreview.innerHTML = `
    <div class="video-preview-thumb">
      <div class="skeleton-message" style="min-height: 100%;"></div>
    </div>
    <div class="video-preview-meta">
      <h3>Loading preview...</h3>
      <p>Fetching title, channel, and duration.</p>
      <p>${appTruncateText(url, 90)}</p>
    </div>
  `;

  try {
    await loadYoutubeApi();
    const host = createPreviewHost();

    if (youtubePreviewPlayer && typeof youtubePreviewPlayer.destroy === "function") {
      youtubePreviewPlayer.destroy();
      youtubePreviewPlayer = null;
    }

    youtubePreviewPlayer = new window.YT.Player(host, {
      videoId,
      width: 1,
      height: 1,
      playerVars: {
        autoplay: 0,
        controls: 0,
        rel: 0,
        modestbranding: 1,
        playsinline: 1,
      },
      events: {
        onReady: (event) => {
          const data = event.target.getVideoData() || {};
          const title = data.title || `YouTube video ${videoId}`;
          const author = data.author || "YouTube";
          const duration = formatDuration(event.target.getDuration());
          renderVideoPreviewCard({ videoId, title, author, duration });
        },
      },
    });
  } catch (error) {
    renderVideoPreviewCard({
      videoId,
      title: `YouTube video ${videoId}`,
      author: "Metadata unavailable",
      duration: "Unknown",
    });
  }
}

function addMessageHeader(container, role, timestamp, userName = null) {
  const header = document.createElement("div");
  header.className = "message-head";

  const leftSection = document.createElement("div");
  leftSection.className = "message-left";

  const avatar = document.createElement("div");
  avatar.className = `message-avatar ${role}`;
  avatar.textContent = role === "user" && userName ? getInitials(userName) : "AI";
  leftSection.appendChild(avatar);

  const roleTag = document.createElement("span");
  roleTag.className = `message-role ${role}`;
  roleTag.textContent = role === "user" ? "You" : "Assistant";
  leftSection.appendChild(roleTag);

  const timeTag = document.createElement("span");
  timeTag.className = "message-time";
  timeTag.textContent = timestamp;

  header.appendChild(leftSection);
  header.appendChild(timeTag);
  container.appendChild(header);
}

function getInitials(name) {
  const parts = String(name || "User").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "U";
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function appendActionBar(container, content, extraCopy = content) {
  const actions = document.createElement("div");
  actions.className = "message-actions";

  const copyBtn = document.createElement("button");
  copyBtn.className = "copy-btn";
  copyBtn.type = "button";
  copyBtn.textContent = "Copy";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(extraCopy);
      showToast("Response copied", "success");
    } catch (error) {
      showToast("Unable to copy response", "error");
    }
  });

  actions.appendChild(copyBtn);
  container.appendChild(actions);
}

function renderPlainText(container, text) {
  const lines = splitLines(text);
  const fragments = [];
  let paragraph = [];

  function flushParagraph() {
    if (!paragraph.length) return;
    const p = document.createElement("p");
    p.textContent = paragraph.join(" ");
    fragments.push(p);
    paragraph = [];
  }

  lines.forEach((line) => {
    if (/^[-*•]/.test(line)) {
      flushParagraph();
      const item = document.createElement("div");
      item.className = "insight-card";
      item.textContent = line.replace(/^[-*•]\s*/, "");
      fragments.push(item);
      return;
    }

    if (!line) {
      flushParagraph();
      return;
    }

    paragraph.push(line);
  });

  flushParagraph();

  if (!fragments.length) {
    const p = document.createElement("p");
    p.textContent = text || "No response.";
    fragments.push(p);
  }

  fragments.forEach((node) => container.appendChild(node));
}

function renderKeyPoints(container, text) {
  const points = parseBulletPoints(text);
  const normalizedPoints = (points.length ? points : [text])
    .map((point) => point.replace(/^\s*[-*•\u2022]\s*/, "").trim())
    .filter(Boolean);

  const wrapper = document.createElement("div");
  wrapper.className = "key-points-list";

  const intro = document.createElement("article");
  intro.className = "summary-section";

  const title = document.createElement("h4");
  title.textContent = "Key Insights";

  const list = document.createElement("ul");
  list.className = "structured-bullets";

  normalizedPoints.forEach((point, index) => {
    const li = document.createElement("li");
    li.className = "structured-bullet";

    const marker = document.createElement("span");
    marker.className = "bullet-marker";
    marker.textContent = `0${index + 1}`.slice(-2);

    const copy = document.createElement("span");
    copy.className = "bullet-copy";
    copy.textContent = point;

    li.appendChild(marker);
    li.appendChild(copy);
    list.appendChild(li);
  });

  if (!normalizedPoints.length) {
    const li = document.createElement("li");
    li.className = "structured-bullet";

    const marker = document.createElement("span");
    marker.className = "bullet-marker";
    marker.textContent = "01";

    const copy = document.createElement("span");
    copy.className = "bullet-copy";
    copy.textContent = text || "No key points available.";

    li.appendChild(marker);
    li.appendChild(copy);
    list.appendChild(li);
  }

  intro.appendChild(title);
  intro.appendChild(list);
  wrapper.appendChild(intro);

  normalizedPoints.slice(0, 4).forEach((point) => {
    const card = document.createElement("article");
    card.className = "insight-card";
    const heading = document.createElement("h4");
    heading.textContent = appTruncateText(point, 70);
    const body = document.createElement("p");
    body.textContent = point;
    card.appendChild(heading);
    card.appendChild(body);
    wrapper.appendChild(card);
  });

  container.appendChild(wrapper);
}

function renderSummary(container, text) {
  const lines = splitLines(text);
  const sections = [];
  const headings = ["Overview", "Main Topics", "Important Concepts", "Final Takeaway"];
  const sentences = normalizeText(text)
    .split(/(?<=[.!?])\s+/)
    .filter(Boolean);

  const fallback = {
    Overview: sentences.slice(0, 2).join(" "),
    "Main Topics": sentences.slice(2, 5).join(" "),
    "Important Concepts": sentences.slice(5, 8).join(" "),
    "Final Takeaway": sentences.slice(-2).join(" "),
  };

  let currentHeading = null;
  let currentBody = [];

  function flushSection() {
    if (!currentHeading && !currentBody.length) return;
    sections.push({
      title: currentHeading || headings[sections.length] || "Section",
      body: currentBody.join(" ").trim(),
    });
    currentHeading = null;
    currentBody = [];
  }

  lines.forEach((line) => {
    const headingMatch = line.match(/^(overview|main topics?|important concepts?|final takeaway|takeaway|summary|key insights?)\s*[:\-]?$/i);
    if (headingMatch) {
      flushSection();
      const normalizedHeading = headingMatch[1]
        .replace(/\b\w/g, (char) => char.toUpperCase())
        .replace(/\bTopics?\b/i, "Topics");
      currentHeading = normalizedHeading === "Takeaway" ? "Final Takeaway" : normalizedHeading;
      return;
    }

    if (/^[-*•]/.test(line) || /^\d+[.)]/.test(line)) {
      currentBody.push(line.replace(/^[-*•]\s*|^\d+[.)]\s*/, "• "));
      return;
    }

    currentBody.push(line);
  });

  flushSection();

  const renderData = sections.length
    ? sections
    : headings.map((title) => ({ title, body: fallback[title] || text }));

  const wrapper = document.createElement("div");
  wrapper.className = "summary-sections";

  renderData.forEach((section) => {
    const card = document.createElement("article");
    card.className = "summary-section";
    const title = document.createElement("h4");
    title.textContent = section.title;
    const body = document.createElement("p");
    body.textContent = section.body || text;
    card.appendChild(title);
    card.appendChild(body);
    wrapper.appendChild(card);
  });

  container.appendChild(wrapper);
}

function parseBulletPoints(text) {
  return splitLines(text)
    .map((line) => line.replace(/^[-*•]\s*|^\d+[.)]\s*/, "").trim())
    .filter(Boolean);
}

function renderKeyPoints(container, text) {
  const points = parseBulletPoints(text);
  const wrapper = document.createElement("div");
  wrapper.className = "key-points-list";

  const intro = document.createElement("article");
  intro.className = "summary-section";
  const title = document.createElement("h4");
  title.textContent = "Key Insights";
  const list = document.createElement("ul");

  (points.length ? points : [text]).forEach((point) => {
    const li = document.createElement("li");
    li.textContent = point;
    list.appendChild(li);
  });

  intro.appendChild(title);
  intro.appendChild(list);
  wrapper.appendChild(intro);

  points.slice(0, 4).forEach((point) => {
    const card = document.createElement("article");
    card.className = "insight-card";
    const heading = document.createElement("h4");
    heading.textContent = appTruncateText(point, 70);
    const body = document.createElement("p");
    body.textContent = point;
    card.appendChild(heading);
    card.appendChild(body);
    wrapper.appendChild(card);
  });

  container.appendChild(wrapper);
}

function renderTimestamps(container, text) {
  const lines = splitLines(text);
  const matches = [];

  lines.forEach((line) => {
    const match = line.match(/^(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—:]?\s*(.+)$/);
    if (match) {
      matches.push({ time: match[1], label: match[2] });
    }
  });

  const data = matches.length
    ? matches
    : lines.filter(isLikelyTimestamp).map((line) => {
        const split = line.split(/\s*[-–—:]\s*/);
        return { time: split[0], label: split.slice(1).join(" - ") || line };
      });

  const wrapper = document.createElement("div");
  wrapper.className = "timestamp-list";

  if (!data.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No timestamp references were returned for this video.";
    wrapper.appendChild(empty);
    container.appendChild(wrapper);
    return;
  }

  data.forEach((item) => {
    const card = document.createElement("article");
    card.className = "source-card";
    const row = document.createElement("div");
    row.className = "timestamp-item";
    const time = document.createElement("span");
    time.className = "timestamp-time";
    time.textContent = item.time;
    const label = document.createElement("div");
    label.innerHTML = `<strong>Referenced Section</strong><div>${escapeHtml(item.label)}</div>`;
    row.appendChild(time);
    row.appendChild(label);
    card.appendChild(row);
    wrapper.appendChild(card);
  });

  container.appendChild(wrapper);
}

function renderQuiz(container, text) {
  const blockText = normalizeText(text);
  const blocks = blockText.split(/(?:^|\n)Question\s*\d+[:.)-]?/i).filter(Boolean);
  const quizWrapper = document.createElement("div");
  quizWrapper.className = "quiz-container";

  const candidates = blocks.length > 1 ? blocks : [blockText];

  candidates.forEach((block, index) => {
    const lines = splitLines(block);
    if (!lines.length) return;

    let question = lines[0];
    const options = [];
    let correctAnswer = "";

    lines.forEach((line, lineIndex) => {
      const optionMatch = line.match(/^([A-D])[\).:\-]\s*(.+)$/i);
      if (optionMatch) {
        options.push({ letter: optionMatch[1].toUpperCase(), text: optionMatch[2] });
        return;
      }

      const answerMatch = line.match(/^(correct answer|answer)\s*[:\-]\s*([A-D])/i);
      if (answerMatch) {
        correctAnswer = answerMatch[2].toUpperCase();
        return;
      }

      if (lineIndex === 0 && /question/i.test(line)) {
        question = line.replace(/^question\s*\d*[:.)-]?\s*/i, "");
      }
    });

    const sourceText = normalizeText(block);
    const inlineOptions = sourceText.match(/(?:^|\n)\s*([A-D])[\).:\-]\s*([^\n]+)(?=\n|$)/gi) || [];
    if (!options.length && inlineOptions.length) {
      inlineOptions.slice(0, 4).forEach((entry) => {
        const parsed = entry.match(/([A-D])[\).:\-]\s*([^\n]+)/i);
        if (parsed) {
          options.push({ letter: parsed[1].toUpperCase(), text: parsed[2].trim() });
        }
      });
    }

    if (!options.length) {
      const candidateLines = sourceText
        .split(/\r?\n+/)
        .map((item) => item.trim())
        .filter(Boolean);
      candidateLines.forEach((entry) => {
        const parsed = entry.match(/^([A-D])[\).:\-]\s*(.+)$/i);
        if (parsed) {
          options.push({ letter: parsed[1].toUpperCase(), text: parsed[2].trim() });
        }
      });
    }

    while (options.length < 4) {
      options.push({ letter: String.fromCharCode(65 + options.length), text: "Option pending" });
    }

    const card = document.createElement("article");
    card.className = "quiz-question";

    const number = document.createElement("div");
    number.className = "quiz-number";
    number.textContent = `Question ${index + 1}`;

    const questionText = document.createElement("div");
    questionText.className = "quiz-text";
    questionText.textContent = question;

    const optionsList = document.createElement("div");
    optionsList.className = "quiz-options";
    options.slice(0, 4).forEach((option) => {
      const optionCard = document.createElement("div");
      optionCard.className = "quiz-option";
      optionCard.textContent = `${option.letter}. ${option.text}`;
      if (correctAnswer && option.letter === correctAnswer) {
        optionCard.classList.add("correct");
      }
      optionsList.appendChild(optionCard);
    });

    const answer = document.createElement("div");
    answer.className = "quiz-answer-label";
    answer.textContent = correctAnswer ? `Correct Answer: ${correctAnswer}` : "Answer key included in response";

    const quizBody = document.createElement("div");
    quizBody.className = "quiz-body";
    quizBody.appendChild(questionText);
    quizBody.appendChild(optionsList);

    card.appendChild(number);
    card.appendChild(quizBody);
    card.appendChild(answer);
    quizWrapper.appendChild(card);
  });

  if (!quizWrapper.children.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = text;
    quizWrapper.appendChild(empty);
  }

  container.appendChild(quizWrapper);
}

function renderGenericSources(container, text) {
  const refs = splitLines(text).filter(isLikelyTimestamp).slice(0, 6);
  if (!refs.length) return;

  const wrapper = document.createElement("div");
  wrapper.className = "source-list";

  refs.forEach((ref) => {
    const card = document.createElement("article");
    card.className = "source-card";
    const timeMatch = ref.match(/^(\d{1,2}:\d{2}(?::\d{2})?)/);
    const time = timeMatch ? timeMatch[1] : "--";
    const label = ref.replace(time, "").replace(/^[-–—:]\s*/, "").trim() || "Referenced section";

    card.innerHTML = `
      <div class="timestamp-item">
        <span class="timestamp-time">${time}</span>
        <div><strong>Referenced Sections</strong><div>${escapeHtml(label)}</div></div>
      </div>
    `;
    wrapper.appendChild(card);
  });

  container.appendChild(wrapper);
}

function parseQuizQuestions(text) {
  const normalized = normalizeText(text);
  const splitPattern = /(?:^|\n)Question\s*\d+[:.)-]?/i;
  const rawBlocks = normalized.split(splitPattern).filter(Boolean);
  const blocks = rawBlocks.length > 1 ? rawBlocks : [normalized];

  return blocks
    .map((block, index) => {
      const lines = splitLines(block);
      if (!lines.length) return null;

      let question = "";
      let correctAnswer = "";
      const options = [];

      lines.forEach((line, lineIndex) => {
        const cleanedLine = line.trim();
        if (!cleanedLine) return;

        const answerMatch = cleanedLine.match(/^(correct answer|answer)\s*[:\-]\s*([A-D])/i);
        if (answerMatch) {
          correctAnswer = answerMatch[2].toUpperCase();
          return;
        }

        const optionMatch = cleanedLine.match(/^([A-D])[\).:\-]\s*(.+)$/i);
        if (optionMatch) {
          options.push({ letter: optionMatch[1].toUpperCase(), text: optionMatch[2].trim() });
          return;
        }

        if (!question) {
          const stripped = cleanedLine.replace(/^question\s*\d*[:.)-]?\s*/i, "");
          if (stripped) {
            question = stripped;
          } else if (lineIndex === 0) {
            question = cleanedLine;
          }
        }
      });

      if (!options.length) {
        const inlineOptions = normalized.match(/(?:^|\n)\s*([A-D])[\).:\-]\s*([^\n]+)(?=\n|$)/gi) || [];
        inlineOptions.slice(0, 4).forEach((entry) => {
          const parsed = entry.match(/([A-D])[\).:\-]\s*([^\n]+)/i);
          if (parsed) {
            options.push({ letter: parsed[1].toUpperCase(), text: parsed[2].trim() });
          }
        });
      }

      while (options.length < 4) {
        options.push({ letter: String.fromCharCode(65 + options.length), text: "Option pending" });
      }

      return {
        id: index,
        question: question || `Question ${index + 1}`,
        options: options.slice(0, 4),
        correctAnswer,
      };
    })
    .filter(Boolean);
}

function escapeHtml(value) {
  return String(value || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderAnswerContent(container, text, mode) {
  const content = normalizeText(text);
  if (mode === "quiz") {
    renderQuiz(container, content);
    return;
  }

  if (mode === "summarize") {
    renderSummary(container, content);
    renderGenericSources(container, content);
    return;
  }

  if (mode === "key_points") {
    renderKeyPoints(container, content);
    renderGenericSources(container, content);
    return;
  }

  if (mode === "important_timestamps") {
    renderTimestamps(container, content);
    return;
  }

  renderPlainText(container, content);
  renderGenericSources(container, content);
}

function renderQuiz(container, text) {
  const questions = parseQuizQuestions(text);
  const quizWrapper = document.createElement("div");
  quizWrapper.className = "quiz-container quiz-assessment";

  if (!questions.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = text;
    quizWrapper.appendChild(empty);
    container.appendChild(quizWrapper);
    return;
  }

  const scoreboard = document.createElement("div");
  scoreboard.className = "quiz-assessment-header";

  const summaryTitle = document.createElement("div");
  summaryTitle.className = "quiz-assessment-title";
  summaryTitle.innerHTML = "<strong>Assessment Mode</strong><span>Choose one answer, submit, and review your score.</span>";

  const scoreChip = document.createElement("div");
  scoreChip.className = "quiz-scoreboard";

  const progressText = document.createElement("span");
  const scoreText = document.createElement("span");
  scoreChip.appendChild(progressText);
  scoreChip.appendChild(scoreText);

  scoreboard.appendChild(summaryTitle);
  scoreboard.appendChild(scoreChip);
  quizWrapper.appendChild(scoreboard);

  const assessmentState = {
    answered: 0,
    correct: 0,
    total: questions.length,
  };

  const updateScoreboard = () => {
    progressText.textContent = `${assessmentState.answered}/${assessmentState.total} answered`;
    scoreText.textContent = `${assessmentState.correct}/${assessmentState.total} correct`;
    if (assessmentState.answered === assessmentState.total) {
      scoreChip.classList.add("is-complete");
    }
  };

  updateScoreboard();

  questions.forEach((item) => {
    const card = document.createElement("article");
    card.className = "quiz-question assessment-card";

    const number = document.createElement("div");
    number.className = "quiz-number";
    number.textContent = `Question ${item.id + 1} of ${questions.length}`;

    const questionText = document.createElement("div");
    questionText.className = "quiz-text";
    questionText.textContent = item.question;

    const optionsList = document.createElement("div");
    optionsList.className = "quiz-options quiz-options-assessment";

    const feedback = document.createElement("div");
    feedback.className = "quiz-feedback";
    feedback.textContent = "Select one option to start the assessment.";

    const actions = document.createElement("div");
    actions.className = "quiz-actions";

    const checkBtn = document.createElement("button");
    checkBtn.type = "button";
    checkBtn.className = "quiz-action-btn quiz-submit-btn";
    checkBtn.textContent = "Check answer";
    checkBtn.disabled = true;

    const revealBtn = document.createElement("button");
    revealBtn.type = "button";
    revealBtn.className = "quiz-action-btn quiz-reveal-btn";
    revealBtn.textContent = "Reveal answer";

    actions.appendChild(checkBtn);
    actions.appendChild(revealBtn);

    const quizBody = document.createElement("div");
    quizBody.className = "quiz-body assessment-body";
    quizBody.appendChild(questionText);
    quizBody.appendChild(optionsList);
    quizBody.appendChild(actions);
    quizBody.appendChild(feedback);

    const state = {
      selected: "",
      graded: false,
    };

    const selectOption = (letter) => {
      if (state.graded) return;
      state.selected = letter;
      optionsList.querySelectorAll("button").forEach((button) => {
        button.classList.remove("selected");
        button.setAttribute("aria-pressed", "false");
      });
      const active = optionsList.querySelector(`[data-option="${letter}"]`);
      if (active) {
        active.classList.add("selected");
        active.setAttribute("aria-pressed", "true");
      }
      feedback.className = "quiz-feedback";
      feedback.textContent = `Selected option ${letter}.`;
      checkBtn.disabled = false;
    };

    const finalizeQuestion = (showOnly = false) => {
      if (state.graded) return;
      if (!state.selected) {
        feedback.className = "quiz-feedback error";
        feedback.textContent = "Please choose an option before checking the answer.";
        return;
      }

      state.graded = true;
      assessmentState.answered += 1;

      const buttons = optionsList.querySelectorAll("button");
      buttons.forEach((button) => {
        button.disabled = true;
        const optionLetter = button.getAttribute("data-option");
        if (optionLetter && optionLetter === item.correctAnswer) {
          button.classList.add("correct");
        }
      });

      const selectedButton = optionsList.querySelector(`[data-option="${state.selected}"]`);
      const answeredCorrectly = item.correctAnswer && state.selected === item.correctAnswer;

      if (selectedButton) {
        if (answeredCorrectly) {
          selectedButton.classList.add("correct");
        } else {
          selectedButton.classList.add("wrong");
        }
      }

      if (answeredCorrectly) {
        assessmentState.correct += 1;
        feedback.className = "quiz-feedback success";
        feedback.textContent = showOnly ? `Answer revealed: ${item.correctAnswer}.` : `Correct. ${item.correctAnswer} is the right answer.`;
      } else if (item.correctAnswer) {
        feedback.className = "quiz-feedback error";
        feedback.textContent = showOnly
          ? `Answer revealed: ${item.correctAnswer}.`
          : `Incorrect. The correct answer is ${item.correctAnswer}.`;
      } else {
        feedback.className = "quiz-feedback neutral";
        feedback.textContent = showOnly
          ? "Answer revealed."
          : "Answer submitted. The model response did not include a marked correct answer.";
      }

      checkBtn.disabled = true;
      revealBtn.disabled = true;
      updateScoreboard();

      if (assessmentState.answered === assessmentState.total) {
        let completion = quizWrapper.querySelector(".quiz-completion");
        if (!completion) {
          completion = document.createElement("div");
          completion.className = "quiz-completion";
          quizWrapper.appendChild(completion);
        }
        completion.textContent = `Final score: ${assessmentState.correct}/${assessmentState.total}`;
      }
    };

    item.options.forEach((option) => {
      const optionBtn = document.createElement("button");
      optionBtn.type = "button";
      optionBtn.className = "quiz-option quiz-choice-btn";
      optionBtn.dataset.option = option.letter;
      optionBtn.innerHTML = `<span class="quiz-option-key">${option.letter}</span><span class="quiz-option-text">${escapeHtml(option.text)}</span>`;
      optionBtn.setAttribute("aria-pressed", "false");
      optionBtn.addEventListener("click", () => selectOption(option.letter));
      optionsList.appendChild(optionBtn);
    });

    checkBtn.addEventListener("click", () => finalizeQuestion(false));
    revealBtn.addEventListener("click", () => finalizeQuestion(true));

    card.appendChild(number);
    card.appendChild(quizBody);
    quizWrapper.appendChild(card);
  });

  container.appendChild(quizWrapper);
}

function createChatMessage(role, content, options = {}) {
  const message = document.createElement("div");
  message.className = `message ${role}`;

  addMessageHeader(message, role, options.timestamp || nowTimestamp(), role === "user" ? chatWindow.dataset.userName : null);

  const body = document.createElement("div");
  body.className = "message-body";
  if (role === "bot") {
    renderAnswerContent(body, content, options.mode || "ask");
  } else {
    const p = document.createElement("p");
    p.textContent = content;
    body.appendChild(p);
  }

  message.appendChild(body);

  if (role === "bot") {
    appendActionBar(message, content);
  }

  chatWindow.appendChild(message);
  chatWindow.scrollTop = chatWindow.scrollHeight;

  chatRecords.push({
    role,
    content,
    timestamp: options.timestamp || nowTimestamp(),
    mode: options.mode || "ask",
  });

  return message;
}

function toggleLoading(isLoading) {
  if (loading) {
    loading.classList.toggle("hidden", !isLoading);
  }
  [askBtn, summaryBtn, keyPointsBtn, quizBtn, timestampsBtn].forEach((button) => {
    if (button) button.disabled = isLoading;
  });
}

function getModeContentLabel(mode) {
  if (mode === "summarize") return "Summarized video";
  if (mode === "key_points") return "Key insights";
  if (mode === "quiz") return "Quiz generated";
  if (mode === "important_timestamps") return "Timestamp references";
  return "Question answered";
}

function renderAskResponse(payload, mode) {
  const answer = payload && payload.data && payload.data.answer ? payload.data.answer : "No response";

  if (isQuizContent(answer)) {
    createChatMessage("bot", answer, {
      timestamp: nowTimestamp(),
      mode,
    });
    showToast("Quiz generated successfully", "success");
    return;
  }

  createChatMessage("bot", answer, {
    timestamp: nowTimestamp(),
    mode,
  });
  showToast(getModeContentLabel(mode), "success");
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function waitForVideoReady(videoUrl, mode, question) {
  const startedAt = Date.now();
  const maxWaitMs = 1000 * 60 * 10;

  while (Date.now() - startedAt < maxWaitMs) {
    try {
      const { ok, payload } = await appApiRequest("/video_progress", "POST", { video_url: videoUrl });
      if (ok && payload && payload.data && payload.data.progress) {
        renderPipelineProgress(payload.data.progress);
        if (Number(payload.data.progress.percent || 0) >= 100) {
          return true;
        }
      }
    } catch (error) {
      // Ignore transient progress polling errors.
    }

    await sleep(3000);
  }

  return false;
}

async function retryAskAfterProcessing(videoUrl, question, mode) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const ready = await waitForVideoReady(videoUrl, mode, question);
    if (!ready) {
      showToast("Processing is still running. Please try again in a moment.", "info");
      return;
    }

    const { ok, status, payload } = await appApiRequest("/ask", "POST", {
      video_url: videoUrl,
      question: mode === "ask" ? question : "",
      mode,
    });

    if (status === 401) {
      window.location.href = LOGIN_URL;
      return;
    }

    if (status === 202) {
      createChatMessage("bot", payload && payload.message ? payload.message : "Still processing. Rechecking shortly...", {
        timestamp: nowTimestamp(),
        mode,
      });
      continue;
    }

    if (!ok) {
      const errorMessage = payload && payload.message ? payload.message : "Failed to get answer";
      createChatMessage("bot", errorMessage, { timestamp: nowTimestamp(), mode });
      showToast(errorMessage, "error");
      return;
    }

    renderAskResponse(payload, mode);
    return;
  }

  showToast("Processing is still running. Please try again in a moment.", "info");
}

function attachPromptShortcuts() {
  if (!suggestedPrompts) return;

  suggestedPrompts.addEventListener("click", (event) => {
    const button = event.target.closest("[data-prompt]");
    if (!button) return;
    const prompt = button.dataset.prompt || "";
    if (questionInput) {
      questionInput.value = prompt;
      questionInput.focus();
    }
  });
}

async function sendAsk(mode = "ask") {
  const videoUrl = videoUrlInput && videoUrlInput.value ? videoUrlInput.value.trim() : "";
  const question = questionInput && questionInput.value ? questionInput.value.trim() : "";

  if (!videoUrl) {
    showToast("Please enter a YouTube URL", "error");
    return;
  }

  if (mode === "ask" && !question) {
    showToast("Please enter your query", "error");
    return;
  }

  const userLabel = mode === "ask" ? question : modeToUserLabel(mode);
  createChatMessage("user", userLabel, { timestamp: nowTimestamp(), mode });

  toggleLoading(true);
  const skeleton = createSkeletonBubble();

  const requestBody = {
    video_url: videoUrl,
    question: mode === "ask" ? question : "",
    mode,
  };

  try {
    const { ok, status, payload } = await appApiRequest("/ask", "POST", requestBody);

    if (status === 401) {
      window.location.href = LOGIN_URL;
      return;
    }

    if (status === 202) {
      if (skeleton) skeleton.remove();
      stopPipelineAnimation();
      toggleLoading(false);
      createChatMessage("bot", payload && payload.message ? payload.message : "Processing started. I will reply when the cache is ready.", {
        timestamp: nowTimestamp(),
        mode,
      });
      showToast("Processing started", "info");
      retryAskAfterProcessing(videoUrl, question, mode).catch((error) => {
        createChatMessage("bot", "Network error while contacting server.", {
          timestamp: nowTimestamp(),
          mode,
        });
        showToast("Network error", "error");
      });
      return;
    }

    if (skeleton) skeleton.remove();
    stopPipelineAnimation();
    toggleLoading(false);

    if (!ok) {
      const errorMessage = payload && payload.message ? payload.message : "Failed to get answer";
      createChatMessage("bot", errorMessage, { timestamp: nowTimestamp(), mode });
      showToast(errorMessage, "error");
      return;
    }

    renderAskResponse(payload, mode);
  } catch (error) {
    if (skeleton) skeleton.remove();
    stopPipelineAnimation();
    toggleLoading(false);
    createChatMessage("bot", "Network error while contacting server.", { timestamp: nowTimestamp(), mode });
    showToast("Network error", "error");
  }
}

function exportChatAsPdf() {
  const chatMessages = Array.from(chatWindow.querySelectorAll(".message"));
  if (!chatMessages.length) {
    showToast("No chat messages to export", "error");
    return;
  }

  const jsPDFLib = window.jspdf && window.jspdf.jsPDF;
  if (!jsPDFLib) {
    showToast("PDF library not loaded", "error");
    return;
  }

  const doc = new jsPDFLib({ unit: "mm", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const marginX = 14;
  let cursorY = 16;

  doc.setFillColor(8, 20, 32);
  doc.rect(0, 0, pageWidth, pageHeight, "F");

  doc.setTextColor(234, 244, 255);
  doc.setFont("helvetica", "bold");
  doc.setFontSize(18);
  doc.text("AI YouTube Learning Assistant", marginX, cursorY);
  cursorY += 8;

  doc.setFont("helvetica", "normal");
  doc.setFontSize(10);
  doc.setTextColor(150, 172, 195);
  doc.text(`Exported: ${nowTimestamp()}`, marginX, cursorY);
  cursorY += 10;

  const videoUrl = videoUrlInput && videoUrlInput.value ? videoUrlInput.value.trim() : "";
  if (videoUrl) {
    const wrapped = doc.splitTextToSize(`Video URL: ${videoUrl}`, pageWidth - marginX * 2);
    doc.text(wrapped, marginX, cursorY);
    cursorY += wrapped.length * 5 + 4;
  }

  chatMessages.forEach((messageNode) => {
    const roleTag = messageNode.querySelector(".message-role");
    const timeTag = messageNode.querySelector(".message-time");
    const role = roleTag ? roleTag.textContent.trim() : messageNode.classList.contains("user") ? "You" : "Assistant";
    const timestamp = timeTag ? timeTag.textContent.trim() : "";
    const text = messageNode.innerText.replace(/\n{3,}/g, "\n\n").trim();
    const block = `${role}${timestamp ? ` | ${timestamp}` : ""}\n${text}`;
    const wrapped = doc.splitTextToSize(block, pageWidth - marginX * 2);

    if (cursorY + wrapped.length * 5 > pageHeight - 14) {
      doc.addPage();
      cursorY = 16;
    }

    doc.setFillColor(role === "You" ? 18 : 13, role === "You" ? 35 : 28, role === "You" ? 56 : 45);
    doc.roundedRect(marginX - 2, cursorY - 4, pageWidth - marginX * 2 + 4, wrapped.length * 5 + 6, 3, 3, "F");
    doc.setTextColor(234, 244, 255);
    doc.text(wrapped, marginX, cursorY);
    cursorY += wrapped.length * 5 + 8;
  });

  doc.save("chat-history.pdf");
  showToast("Chat downloaded as PDF", "success");
}

function bindEvents() {
  if (askBtn) askBtn.addEventListener("click", () => sendAsk("ask"));
  if (summaryBtn) summaryBtn.addEventListener("click", () => sendAsk("summarize"));
  if (keyPointsBtn) keyPointsBtn.addEventListener("click", () => sendAsk("key_points"));
  if (quizBtn) quizBtn.addEventListener("click", () => sendAsk("quiz"));
  if (timestampsBtn) timestampsBtn.addEventListener("click", () => sendAsk("important_timestamps"));
  if (downloadPdfBtn) downloadPdfBtn.addEventListener("click", exportChatAsPdf);
  if (preprocessBtn) preprocessBtn.addEventListener("click", () => sendPreprocess());

  if (videoUrlInput) {
    videoUrlInput.addEventListener("input", () => {
      window.clearTimeout(previewTimer);
      previewTimer = window.setTimeout(() => updateVideoPreview(videoUrlInput.value), 450);
    });
  }
}

async function sendPreprocess() {
  const videoUrl = videoUrlInput && videoUrlInput.value ? videoUrlInput.value.trim() : "";
  if (!videoUrl) {
    showToast("Please enter a YouTube URL", "error");
    return;
  }

  toggleLoading(true);
  try {
    const { ok, status, payload } = await appApiRequest("/preprocess", "POST", { video_url: videoUrl });
    toggleLoading(false);
    if (!ok) {
      showToast(payload.message || "Failed to start preprocessing", "error");
      return;
    }

    showToast("Background preprocessing started", "success");

    // Poll progress until complete or timeout
    const start = Date.now();
    const timeoutMs = 1000 * 60 * 5; // 5 minutes
    const poll = async () => {
      try {
        const { ok: ok2, payload: p2 } = await appApiRequest("/video_progress", "POST", { video_url: videoUrl });
        if (ok2 && p2 && p2.data && p2.data.progress) {
          renderPipelineProgress(p2.data.progress);
          if (p2.data.progress.percent >= 100) {
            showToast("Preprocessing complete — cache warmed", "success");
            return;
          }
        }
      } catch (err) {
        // ignore transient errors
      }

      if (Date.now() - start < timeoutMs) {
        setTimeout(poll, 1500);
      } else {
        showToast("Preprocessing started; it may take a while to finish.", "info");
      }
    };

    setTimeout(poll, 800);
  } catch (error) {
    toggleLoading(false);
    showToast("Network error while starting preprocessing.", "error");
  }
}

function initChat() {
  bindEvents();
  attachPromptShortcuts();

  if (videoUrlInput && videoUrlInput.value.trim()) {
    updateVideoPreview(videoUrlInput.value);
  }
}

initChat();
