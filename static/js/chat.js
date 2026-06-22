const videoUrlInput = document.getElementById("videoUrl");
const questionInput = document.getElementById("question");
const askBtn = document.getElementById("askBtn");
const summaryBtn = document.getElementById("summaryBtn");
const keyPointsBtn = document.getElementById("keyPointsBtn");
const quizBtn = document.getElementById("quizBtn");
const timestampsBtn = document.getElementById("timestampsBtn");
const downloadPdfBtn = document.getElementById("downloadPdfBtn");
const chatWindow = document.getElementById("chatWindow");
const loading = document.getElementById("loading");
const chatRecords = [];

function nowTimestamp() {
  const date = new Date();
  const day = String(date.getDate()).padStart(2, '0');
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const year = date.getFullYear();
  
  let hours = date.getHours();
  const minutes = String(date.getMinutes()).padStart(2, '0');
  const ampm = hours >= 12 ? 'PM' : 'AM';
  hours = hours % 12;
  hours = hours ? hours : 12;
  const hours12 = String(hours).padStart(2, '0');
  
  return `${day}/${month}/${year} ${hours12}:${minutes} ${ampm}`;
}

function isImportantAnswer(text, mode) {
  if (mode === "summarize" || mode === "key_points" || mode === "quiz" || mode === "important_timestamps") {
    return true;
  }
  const importantWords = ["important", "main", "key", "must", "note", "critical", "summary"];
  const normalized = (text || "").toLowerCase();
  return importantWords.some((word) => normalized.includes(word));
}

function modeToUserLabel(mode) {
  if (mode === "summarize") return "Summarize this video";
  if (mode === "key_points") return "Extract key points";
  if (mode === "quiz") return "Generate a quiz from this video";
  if (mode === "important_timestamps") return "Show important timestamps";
  return "Ask";
}

function extractInitials(userName) {
  if (!userName) return "U";
  const names = userName.trim().split(/\s+/);
  if (names.length >= 2) {
    return (names[0][0] + names[names.length - 1][0]).toUpperCase();
  }
  return userName.substring(0, 2).toUpperCase();
}

function addMessageHeader(container, role, timestamp, userName = null) {
  const header = document.createElement("div");
  header.className = "message-head";

  const leftSection = document.createElement("div");
  leftSection.className = "message-left";

  // Add avatar
  if (role === "user" && userName) {
    const avatar = document.createElement("div");
    avatar.className = "message-avatar user";
    avatar.textContent = extractInitials(userName);
    leftSection.appendChild(avatar);
  } else if (role === "bot") {
    const avatar = document.createElement("div");
    avatar.className = "message-avatar bot";
    avatar.textContent = "AI";
    leftSection.appendChild(avatar);
  }

  const roleTag = document.createElement("span");
  roleTag.className = `message-role ${role}`;
  roleTag.textContent = role === "user" ? "You" : "AI";
  leftSection.appendChild(roleTag);

  const timeTag = document.createElement("span");
  timeTag.className = "message-time";
  timeTag.textContent = timestamp;

  header.appendChild(leftSection);
  header.appendChild(timeTag);
  container.appendChild(header);
}

function addCopyButton(container, content) {
  const actions = document.createElement("div");
  actions.className = "message-actions";
  const copyBtn = document.createElement("button");
  copyBtn.className = "copy-btn";
  copyBtn.type = "button";
  copyBtn.textContent = "Copy";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(content);
      showToast("Response copied", "success");
    } catch (error) {
      showToast("Unable to copy response", "error");
    }
  });
  actions.appendChild(copyBtn);
  container.appendChild(actions);
}

function isQuizContent(content) {
  return content.includes("Question") && content.includes("Correct answer:");
}

function parseAndFormatQuiz(content) {
  const quizContainer = document.createElement("div");
  quizContainer.className = "quiz-container";

  // Split by "Question X:" to get individual questions
  const questions = content.split(/Question\s+\d+:/i).slice(1);

  questions.forEach((questionBlock, index) => {
    const questionDiv = document.createElement("div");
    questionDiv.className = "quiz-question";

    // Extract question text and options
    const lines = questionBlock.trim().split("\n");
    const questionText = lines[0].trim();

    // Find the correct answer line
    let correctAnswer = "";
    let optionsLines = [];

    for (let line of lines) {
      if (line.includes("Correct answer:")) {
        correctAnswer = line.replace("Correct answer:", "").trim();
      } else if (line.match(/^[A-D]\)/)) {
        optionsLines.push(line.trim());
      }
    }

    // Question number
    const numSpan = document.createElement("div");
    numSpan.className = "quiz-number";
    numSpan.textContent = `Question ${index + 1}`;
    questionDiv.appendChild(numSpan);

    // Question text
    const textSpan = document.createElement("div");
    textSpan.className = "quiz-text";
    textSpan.textContent = questionText;
    questionDiv.appendChild(textSpan);

    // Options
    const optionsDiv = document.createElement("div");
    optionsDiv.className = "quiz-options";

    optionsLines.forEach((option) => {
      const optionSpan = document.createElement("div");
      optionSpan.className = "quiz-option";
      optionSpan.textContent = option;

      if (correctAnswer && option.startsWith(correctAnswer.charAt(0))) {
        optionSpan.classList.add("correct");
      }

      optionsDiv.appendChild(optionSpan);
    });

    questionDiv.appendChild(optionsDiv);

    // Correct answer label
    const answerLabel = document.createElement("div");
    answerLabel.className = "quiz-answer-label";
    answerLabel.textContent = `✓ ${correctAnswer}`;
    questionDiv.appendChild(answerLabel);

    quizContainer.appendChild(questionDiv);
  });

  return quizContainer;
}

function appendMessage(content, role = "bot", options = {}) {
  const message = document.createElement("div");
  message.className = `message ${role}`;

  if (options.important) {
    message.classList.add("important-answer");
  }

  const userName = role === "user" ? chatWindow.dataset.userName : null;
  addMessageHeader(message, role, options.timestamp || nowTimestamp(), userName);

  // Check if content is quiz content
  if (role === "bot" && isQuizContent(content)) {
    const quizElement = parseAndFormatQuiz(content);
    message.appendChild(quizElement);
  } else {
    const p = document.createElement("p");
    p.textContent = content;
    message.appendChild(p);
  }

  if (role === "bot") {
    addCopyButton(message, content);
  }

  chatWindow.appendChild(message);
  chatWindow.scrollTop = chatWindow.scrollHeight;

  chatRecords.push({
    role,
    content,
    timestamp: options.timestamp || nowTimestamp(),
  });

  return { message, paragraph: null };
}

function createSkeletonBubble() {
  const skeleton = document.createElement("div");
  skeleton.className = "message bot skeleton-message";
  skeleton.innerHTML = '<div class="skeleton-line w-90"></div><div class="skeleton-line w-70"></div><div class="skeleton-line w-50"></div>';
  chatWindow.appendChild(skeleton);
  chatWindow.scrollTop = chatWindow.scrollHeight;
  return skeleton;
}

async function animateTyping(paragraph, text, delay = 12) {
  paragraph.textContent = "";
  for (let i = 0; i < text.length; i += 1) {
    paragraph.textContent += text[i];
    if (i % 3 === 0) {
      await new Promise((resolve) => setTimeout(resolve, delay));
    }
  }
}

function toggleLoading(isLoading) {
  loading.classList.toggle("hidden", !isLoading);
  askBtn.disabled = isLoading;
  summaryBtn.disabled = isLoading;
  keyPointsBtn.disabled = isLoading;
  quizBtn.disabled = isLoading;
  timestampsBtn.disabled = isLoading;
}

async function sendAsk(mode = "ask") {
  const videoUrl = videoUrlInput.value.trim();
  const question = questionInput.value.trim();

  if (!videoUrl) {
    showToast("Please enter a YouTube URL", "error");
    return;
  }

  if (mode === "ask" && !question) {
    showToast("Please enter your query", "error");
    return;
  }

  if (mode === "ask") {
    appendMessage(question, "user", { timestamp: nowTimestamp() });
  } else {
    appendMessage(modeToUserLabel(mode), "user", {
      timestamp: nowTimestamp(),
    });
  }

  toggleLoading(true);
  const skeleton = createSkeletonBubble();

  try {
    const { ok, status, payload } = await apiRequest("/ask", "POST", {
      video_url: videoUrl,
      question,
      mode,
    });

    if (skeleton) skeleton.remove();
    toggleLoading(false);

    if (status === 401) {
      window.location.href = "/";
      return;
    }

    if (!ok) {
      appendMessage(payload.message || "Failed to get answer", "bot", { timestamp: nowTimestamp() });
      showToast(payload.message || "Request failed", "error");
      return;
    }

    const answer = payload.data.answer || "No response";
    
    // For quiz content, display immediately with formatting; for others, use typing animation
    if (isQuizContent(answer)) {
      appendMessage(answer, "bot", {
        timestamp: nowTimestamp(),
        important: false,
      });
      showToast("Quiz generated successfully", "success");
    } else {
      const result = appendMessage("", "bot", {
        timestamp: nowTimestamp(),
        important: isImportantAnswer(answer, mode),
      });
      
      // Find the paragraph element in the result message
      const paragraphForAnimation = result.message?.querySelector("p");
      if (paragraphForAnimation) {
        await animateTyping(paragraphForAnimation, answer);
      } else {
        result.message?.appendChild(Object.assign(document.createElement("p"), { textContent: answer }));
      }
      showToast("AI response ready", "success");
    }
  } catch (error) {
    if (skeleton) skeleton.remove();
    toggleLoading(false);
    appendMessage("Network error while contacting server.", "bot", { timestamp: nowTimestamp() });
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
  const marginTop = 16;
  const lineHeight = 5;

  doc.setFont("helvetica", "bold");
  doc.setFontSize(16);
  doc.text("AI YouTube Chatbot - Chat Export", marginX, marginTop);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(10);

  const headerVideoUrl = videoUrlInput.value.trim();
  const exportGeneratedAt = nowTimestamp();
  let cursorY = marginTop + 10;

  if (headerVideoUrl) {
    const videoLine = `Video URL: ${headerVideoUrl}`;
    const wrappedVideoLine = doc.splitTextToSize(videoLine, pageWidth - marginX * 2);
    doc.text(wrappedVideoLine, marginX, cursorY);
    cursorY += wrappedVideoLine.length * lineHeight + 2;
  }

  const generatedLine = `Generated: ${exportGeneratedAt}`;
  doc.text(generatedLine, marginX, cursorY);
  cursorY += 10;

  chatMessages.forEach((messageNode) => {
    const roleTag = messageNode.querySelector(".message-role");
    const timeTag = messageNode.querySelector(".message-time");
    const role = roleTag
      ? roleTag.textContent.trim()
      : messageNode.classList.contains("user")
        ? "You"
        : "AI";
    const timestamp = timeTag ? timeTag.textContent.trim() : "";
    const clone = messageNode.cloneNode(true);
    clone.querySelectorAll(".message-head").forEach((node) => node.remove());
    clone.querySelectorAll(".message-actions").forEach((node) => node.remove());
    const content = clone.innerText.replace(/\n{3,}/g, "\n\n").trim();

    const blockText = [
      `${role}${timestamp ? ` | ${timestamp}` : ""}`,
      content,
      "",
    ].join("\n");
    const wrapped = doc.splitTextToSize(blockText, pageWidth - marginX * 2);

    if (cursorY + wrapped.length * lineHeight > pageHeight - 14) {
      doc.addPage();
      cursorY = marginTop;
    }
    doc.text(wrapped, marginX, cursorY);
    cursorY += wrapped.length * lineHeight + 2;
  });

  doc.save("chat-history.pdf");
  showToast("Chat downloaded as PDF", "success");
}

askBtn?.addEventListener("click", () => sendAsk("ask"));
summaryBtn?.addEventListener("click", () => sendAsk("summarize"));
keyPointsBtn?.addEventListener("click", () => sendAsk("key_points"));
quizBtn?.addEventListener("click", () => sendAsk("quiz"));
timestampsBtn?.addEventListener("click", () => sendAsk("important_timestamps"));
downloadPdfBtn?.addEventListener("click", exportChatAsPdf);
