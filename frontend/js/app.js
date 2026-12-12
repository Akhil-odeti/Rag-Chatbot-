(function () {
  "use strict";

  var $ = function (selector) { return document.querySelector(selector); };
  var els = {
    status: $("#status"),
    scroll: $("#scroll"),
    viewChat: $("#view-chat"),
    viewDocuments: $("#view-documents"),
    documentsBody: $("#documents-body"),
    messages: $("#messages"),
    composer: $("#composer"),
    question: $("#question"),
    send: $("#send"),
    fileInput: $("#file-input"),
    dropzone: $("#dropzone"),
    railButtons: document.querySelectorAll(".rail-btn[data-view]"),
    keyDialog: $("#key-dialog"),
    keyForm: $("#key-form"),
    keyInput: $("#key-input"),
    keyToggle: $("#key-toggle"),
    keyError: $("#key-error"),
    keyRemove: $("#key-remove"),
    keyDot: $("#key-dot")
  };
  var busy = false;
  var serverHasKey = false;

  /* ---------------- API key (kept in this browser, sent as a header with each question) ---------------- */

  var KEY_STORAGE = "openai_api_key";
  var apiKey = "";
  try { apiKey = localStorage.getItem(KEY_STORAGE) || ""; } catch (e) { /* storage blocked */ }

  function saveKey(key) {
    apiKey = key;
    try {
      if (key) localStorage.setItem(KEY_STORAGE, key);
      else localStorage.removeItem(KEY_STORAGE);
    } catch (e) { /* storage blocked: the key then lasts until the page is closed */ }
    refreshKeyIndicator();
  }

  function refreshKeyIndicator() {
    els.keyDot.hidden = !!(apiKey || serverHasKey);
  }

  function openKeyDialog(message) {
    els.keyInput.value = apiKey;
    els.keyInput.type = "password";
    els.keyToggle.textContent = "Show";
    els.keyToggle.setAttribute("aria-pressed", "false");
    els.keyRemove.hidden = !apiKey;
    els.keyError.hidden = !message;
    els.keyError.textContent = message || "";
    if (!els.keyDialog.open) els.keyDialog.showModal();
    els.keyInput.focus();
  }

  function closeKeyDialog() {
    if (els.keyDialog.open) els.keyDialog.close();
  }

  /* ---------------- small helpers ---------------- */

  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function escapeHtml(text) {
    return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  function pdfUrl(source, page) {
    return "/files/" + encodeURIComponent(source) + (page ? "#page=" + page : "");
  }

  function scrollToBottom() {
    els.scroll.scrollTop = els.scroll.scrollHeight;
  }

  function setBusy(isBusy) {
    busy = isBusy;
    els.send.disabled = isBusy;
    els.status.classList.toggle("working", isBusy);
    els.status.querySelector("span").textContent = isBusy ? "Thinking…" : "Ready";
  }

  function errorText(data, status) {
    if (data && typeof data.detail === "string") return data.detail;
    if (data && Array.isArray(data.detail) && data.detail.length) return data.detail[0].msg || "Invalid request.";
    return "Something went wrong (error " + status + ").";
  }

  /* ---------------- Markdown (escaped first, so the answer can never inject HTML) ---------------- */

  function inline(text) {
    return escapeHtml(text)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>");
  }

  function splitRow(line) {
    var trimmed = line.trim();
    if (trimmed.charAt(0) === "|") trimmed = trimmed.slice(1);
    if (trimmed.charAt(trimmed.length - 1) === "|") trimmed = trimmed.slice(0, -1);
    return trimmed.split("|").map(function (cell) { return cell.trim(); });
  }

  var TABLE_RULE = /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/;
  var LIST_ITEM = /^\s*([-*]|\d+\.)\s+/;

  function renderMarkdown(markdown) {
    var lines = markdown.replace(/\r/g, "").split("\n");
    var html = "";
    var i = 0;

    while (i < lines.length) {
      var line = lines[i];

      if (!line.trim()) { i++; continue; }

      if (line.indexOf("|") !== -1 && i + 1 < lines.length && TABLE_RULE.test(lines[i + 1])) {
        var head = splitRow(line);
        i += 2;
        var rows = [];
        while (i < lines.length && lines[i].indexOf("|") !== -1 && lines[i].trim()) {
          rows.push(splitRow(lines[i]));
          i++;
        }
        html += '<div class="table-wrap"><table><thead><tr>' +
          head.map(function (cell) { return "<th>" + inline(cell) + "</th>"; }).join("") +
          "</tr></thead><tbody>" +
          rows.map(function (row) {
            return "<tr>" + row.map(function (cell) { return "<td>" + inline(cell) + "</td>"; }).join("") + "</tr>";
          }).join("") +
          "</tbody></table></div>";
        continue;
      }

      if (LIST_ITEM.test(line)) {
        var ordered = /^\s*\d+\./.test(line);
        var items = "";
        while (i < lines.length && LIST_ITEM.test(lines[i])) {
          items += "<li>" + inline(lines[i].replace(LIST_ITEM, "")) + "</li>";
          i++;
        }
        html += (ordered ? "<ol>" : "<ul>") + items + (ordered ? "</ol>" : "</ul>");
        continue;
      }

      var heading = /^#{1,6}\s+(.*)$/.exec(line);
      if (heading) {
        html += "<h4>" + inline(heading[1]) + "</h4>";
        i++;
        continue;
      }

      var paragraph = [];
      while (i < lines.length && lines[i].trim() && !LIST_ITEM.test(lines[i]) && !/^#{1,6}\s+/.test(lines[i]) &&
             !(lines[i].indexOf("|") !== -1 && i + 1 < lines.length && TABLE_RULE.test(lines[i + 1]))) {
        paragraph.push(lines[i]);
        i++;
      }
      html += "<p>" + paragraph.map(inline).join("<br>") + "</p>";
    }
    return html;
  }

  /* ---------------- views ---------------- */

  function setView(view) {
    els.viewChat.hidden = view !== "chat";
    els.viewDocuments.hidden = view !== "documents";
    els.railButtons.forEach(function (button) {
      var active = button.getAttribute("data-view") === view;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (view === "documents") loadDocuments();
  }

  function markHasMessages() {
    els.viewChat.classList.add("has-messages");
  }

  /* ---------------- chat ---------------- */

  function addUser(text) {
    markHasMessages();
    els.messages.appendChild(make("div", "user-msg", text));
    scrollToBottom();
  }

  function addThinking() {
    var wrap = make("div", "thinking");
    wrap.setAttribute("aria-label", "Searching your documents");
    wrap.appendChild(make("span"));
    wrap.appendChild(make("span"));
    wrap.appendChild(make("span"));
    els.messages.appendChild(wrap);
    scrollToBottom();
    return wrap;
  }

  function addNotice(text, kind) {
    markHasMessages();
    var node = make("div", "notice" + (kind ? " " + kind : ""), text);
    els.messages.appendChild(node);
    scrollToBottom();
    return node;
  }

  function setNotice(node, text, kind) {
    node.textContent = text;
    node.className = "notice" + (kind ? " " + kind : "");
  }

  function addAnswer(data) {
    var bot = make("div", "bot");
    var answer = make("div", "answer");
    answer.innerHTML = renderMarkdown(data.answer || "");
    bot.appendChild(answer);

    if (data.citations && data.citations.length) {
      var row = make("div", "sources-row");
      row.appendChild(make("span", "label", "Sources"));
      data.citations.forEach(function (citation) {
        var chip = make("a", "chip", citation.source + ", page " + citation.page);
        chip.href = pdfUrl(citation.source, citation.page);
        chip.target = "_blank";
        chip.rel = "noopener";
        row.appendChild(chip);
      });
      bot.appendChild(row);
    }
    els.messages.appendChild(bot);
    scrollToBottom();
  }

  async function ask(question) {
    question = (question || "").trim();
    if (busy || !question) return;

    setView("chat");
    addUser(question);
    var thinking = addThinking();
    setBusy(true);
    var headers = { "Content-Type": "application/json" };
    if (apiKey) headers["X-OpenAI-Key"] = apiKey;
    try {
      var response = await fetch("/ask", {
        method: "POST",
        headers: headers,
        body: JSON.stringify({ question: question })
      });
      var data = await response.json().catch(function () { return null; });
      if (!response.ok) {
        var failure = new Error(errorText(data, response.status));
        failure.keyProblem = response.status === 401 || response.status === 503;
        throw failure;
      }
      thinking.remove();
      addAnswer(data);
    } catch (error) {
      thinking.remove();
      addNotice(error.message || "Could not reach the server.", "error");
      if (error.keyProblem) openKeyDialog(error.message);
    } finally {
      setBusy(false);
      els.question.focus();
    }
  }

  /* ---------------- uploads ---------------- */

  function describeUpload(data) {
    var name = data.filename;
    if (data.status === "stored") return { text: name + " is ready: " + data.pages + " pages stored as " + data.chunks + " chunks. You can ask questions now.", kind: "" };
    if (data.status === "updated") return { text: name + " was updated with the new version (" + data.pages + " pages, " + data.chunks + " chunks).", kind: "" };
    var reason = data.reason || "";
    if (reason === "already ingested, unchanged") return { text: name + " is already uploaded and unchanged, so it was skipped.", kind: "info" };
    if (reason.indexOf("duplicate of ") === 0) return { text: name + " has the same content as " + reason.slice(13) + ", which is already uploaded, so it was skipped.", kind: "info" };
    return { text: name + " was skipped: " + reason + ".", kind: "info" };
  }

  async function uploadFiles(fileList) {
    var files = Array.prototype.slice.call(fileList || []);
    if (!files.length) return;
    setView("chat");

    for (var i = 0; i < files.length; i++) {
      var file = files[i];
      if (!/\.pdf$/i.test(file.name)) {
        addNotice(file.name + " is not a PDF, so it was skipped.", "error");
        continue;
      }
      var notice = addNotice("Reading " + file.name + " and adding it to the knowledge base…", "info");
      var form = new FormData();
      form.append("file", file);
      try {
        var response = await fetch("/upload", { method: "POST", body: form });
        var data = await response.json().catch(function () { return null; });
        if (!response.ok) throw new Error(errorText(data, response.status));
        var result = describeUpload(data);
        setNotice(notice, result.text, result.kind);
      } catch (error) {
        setNotice(notice, file.name + ": " + (error.message || "upload failed."), "error");
      }
      scrollToBottom();
    }
  }

  /* ---------------- documents list ---------------- */

  async function loadDocuments() {
    els.documentsBody.textContent = "Loading…";
    els.documentsBody.className = "empty";
    try {
      var response = await fetch("/documents");
      var data = await response.json();
      if (!response.ok) throw new Error(errorText(data, response.status));
      renderDocuments(data.documents || []);
    } catch (error) {
      els.documentsBody.className = "";
      els.documentsBody.textContent = "";
      els.documentsBody.appendChild(make("div", "notice error", error.message || "Could not load documents."));
    }
  }

  function renderDocuments(documents) {
    els.documentsBody.textContent = "";
    els.documentsBody.className = "";
    if (!documents.length) {
      els.documentsBody.className = "empty";
      els.documentsBody.textContent = "No documents yet. Click the paperclip, or drop a PDF here, to add one.";
      return;
    }
    var wrap = make("div", "table-wrap");
    var table = make("table");
    var headRow = make("tr");
    ["File", "Pages", "Chunks"].forEach(function (name) { headRow.appendChild(make("th", null, name)); });
    table.appendChild(make("thead")).appendChild(headRow);

    var body = make("tbody");
    documents.forEach(function (doc) {
      var row = make("tr");
      var nameCell = make("td");
      var link = make("a", "doc-link", doc.source);
      link.href = pdfUrl(doc.source);
      link.target = "_blank";
      link.rel = "noopener";
      nameCell.appendChild(link);
      row.appendChild(nameCell);
      row.appendChild(make("td", null, String(doc.pages)));
      row.appendChild(make("td", null, String(doc.chunks)));
      body.appendChild(row);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    els.documentsBody.appendChild(wrap);
  }

  /* ---------------- new chat ---------------- */

  function newChat() {
    if (busy) return;
    els.messages.textContent = "";
    els.viewChat.classList.remove("has-messages");
    els.question.value = "";
    autoGrow();
    setView("chat");
    els.question.focus();
  }

  /* ---------------- wiring ---------------- */

  function autoGrow() {
    els.question.style.height = "auto";
    els.question.style.height = Math.min(els.question.scrollHeight, 160) + "px";
  }

  els.composer.addEventListener("submit", function (event) {
    event.preventDefault();
    var text = els.question.value;
    els.question.value = "";
    autoGrow();
    ask(text);
  });

  els.question.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      els.composer.requestSubmit();
    }
  });
  els.question.addEventListener("input", autoGrow);

  document.querySelectorAll(".starter").forEach(function (button) {
    button.addEventListener("click", function () { ask(button.textContent); });
  });

  els.railButtons.forEach(function (button) {
    button.addEventListener("click", function () { setView(button.getAttribute("data-view")); });
  });

  function openFilePicker() { els.fileInput.click(); }
  $("#attach").addEventListener("click", openFilePicker);
  $("#rail-upload").addEventListener("click", openFilePicker);
  els.dropzone.addEventListener("click", openFilePicker);
  els.fileInput.addEventListener("change", function () {
    uploadFiles(els.fileInput.files);
    els.fileInput.value = "";
  });

  $("#new-chat").addEventListener("click", newChat);

  // API key dialog
  $("#rail-key").addEventListener("click", function () { openKeyDialog(); });
  $("#key-btn").addEventListener("click", function () { openKeyDialog(); });
  $("#key-cancel").addEventListener("click", closeKeyDialog);
  els.keyToggle.addEventListener("click", function () {
    var show = els.keyInput.type === "password";
    els.keyInput.type = show ? "text" : "password";
    els.keyToggle.textContent = show ? "Hide" : "Show";
    els.keyToggle.setAttribute("aria-pressed", show ? "true" : "false");
  });
  els.keyForm.addEventListener("submit", function (event) {
    event.preventDefault();
    var key = els.keyInput.value.trim();
    if (!key) {
      els.keyError.textContent = "Paste your OpenAI API key first.";
      els.keyError.hidden = false;
      return;
    }
    saveKey(key);
    closeKeyDialog();
    els.question.focus();
  });
  els.keyRemove.addEventListener("click", function () {
    saveKey("");
    closeKeyDialog();
  });

  // Ask for a key on the first visit, unless the server already has one in .env
  refreshKeyIndicator();
  fetch("/config")
    .then(function (response) { return response.json(); })
    .then(function (data) {
      serverHasKey = !!data.server_key;
      refreshKeyIndicator();
      if (!serverHasKey && !apiKey) openKeyDialog();
    })
    .catch(function () { /* the server reports a missing key when a question is asked */ });

  // Drag and drop a PDF anywhere on the page
  window.addEventListener("dragover", function (event) {
    event.preventDefault();
    els.dropzone.classList.add("dragging");
  });
  window.addEventListener("dragleave", function (event) {
    if (!event.relatedTarget) els.dropzone.classList.remove("dragging");
  });
  window.addEventListener("drop", function (event) {
    event.preventDefault();
    els.dropzone.classList.remove("dragging");
    if (event.dataTransfer && event.dataTransfer.files.length) uploadFiles(event.dataTransfer.files);
  });

  // Deep links: /chat/?q=your+question or /chat/?view=documents
  var params = new URLSearchParams(window.location.search);
  if (params.get("view") === "documents") setView("documents");
  else if (params.get("q")) ask(params.get("q"));
  else els.question.focus();
})();
