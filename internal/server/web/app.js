const namespace = "http://www.w3.org/2000/svg";
const storageKey = "tinygpt.chat.v1";
const answerStates = new Set(["generating", "completed", "stopped", "error"]);

class APIConnectionError extends Error {}

export function normalizeModelText(text) {
  return text.replace(/【(?:对话|作文|解题|推理|工具|推导)】/g, "");
}

function modelMessages(messages) {
  return messages.map(({ role, content }) => {
    const normalized = normalizeModelText(content);
    if (!normalized.trim()) throw new Error("去除历史任务标签后消息为空，请输入正文。");
    return { role, content: normalized };
  });
}

export function buildMessages(turns, targetIndex) {
  const messages = [];
  for (const turn of turns.slice(0, targetIndex)) {
    const answer = turn.attempts.at(-1);
    if (answer?.status === "completed" && answer.text.trim()) {
      messages.push({ role: "user", content: turn.question }, { role: "assistant", content: answer.text });
    }
  }
  messages.push({ role: "user", content: turns[targetIndex].question });
  return modelMessages(messages);
}

function errorMessage(error, fallback) {
  return typeof error?.message === "string" && error.message ? error.message : fallback;
}

async function fetchLocal(url, init, request) {
  try {
    return await request(url, { ...init, cache: "no-store", redirect: "error" });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new APIConnectionError("无法连接到 API，请检查服务地址、运行状态和跨域配置。");
  }
}

function apiHeaders(key, accept) {
  const headers = { Accept: accept };
  if (key) headers.Authorization = "Bearer " + key;
  return headers;
}

async function requireOK(response) {
  if (response.ok) return;
  const payload = await response.json().catch(() => null);
  const detail = errorMessage(payload?.error, response.statusText);
  throw new Error("HTTP " + response.status + (detail ? " · " + detail : ""));
}

export async function postChat({ baseURL, key, model, messages, signal, onDelta, onUsage }, request = fetch) {
  const inputMessages = modelMessages(messages);
  const response = await fetchLocal(baseURL + "/chat/completions", {
    method: "POST",
    headers: { ...apiHeaders(key, "text/event-stream"), "Content-Type": "application/json" },
    body: JSON.stringify({
      model, messages: inputMessages, stream: true, temperature: 0, max_completion_tokens: 128,
      stream_options: { include_usage: true },
    }),
    signal,
  }, request);
  await requireOK(response);
  if (!/^text\/event-stream(?:\s*;|$)/i.test(response.headers.get("Content-Type") ?? "")) {
    throw new Error("服务未返回 SSE 对话流。");
  }
  return readChatStream(response.body, { onDelta, onUsage });
}

export async function readChatStream(body, { onDelta, onUsage } = {}) {
  if (!body) throw new Error("服务未返回对话流。");
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffered = "";
  let data = [];
  let finishReason = "";
  let done = false;
  let eof = false;

  function dispatch() {
    if (!data.length) return;
    const payload = data.join("\n");
    data = [];
    if (payload === "[DONE]") {
      if (!finishReason) throw new Error("对话流缺少正常结束原因。");
      done = true;
      return;
    }

    let event;
    try {
      event = JSON.parse(payload);
    } catch {
      throw new Error("对话流包含无效的 JSON 帧。");
    }
    if (event?.error) throw new Error(errorMessage(event.error, "服务报告生成失败。"));
    if (!Array.isArray(event?.choices)) throw new Error("对话流包含无效的响应帧。");
    const choice = event.choices[0];
    if (!choice) {
      if (event.usage) onUsage?.(event.usage);
      return;
    }

    const content = choice.delta?.content;
    if (typeof content === "string" && content) {
      if (finishReason) throw new Error("对话流在结束后又返回了内容。");
      onDelta?.(content);
    }
    if (choice.finish_reason != null) {
      if (finishReason || !["stop", "length"].includes(choice.finish_reason)) {
        throw new Error("对话流包含无效的结束原因。");
      }
      finishReason = choice.finish_reason;
    }
  }

  function consumeLines(lastChunk) {
    let offset = 0;
    const lineBreak = /\r\n|\r|\n/g;
    for (let next = lineBreak.exec(buffered); next; next = lineBreak.exec(buffered)) {
      if (next[0] === "\r" && lineBreak.lastIndex === buffered.length && !lastChunk) break;
      const line = buffered.slice(offset, next.index);
      offset = lineBreak.lastIndex;
      if (!line) dispatch();
      if (line === "data" || line.startsWith("data:")) {
        let value = line.slice(5);
        if (value.startsWith(" ")) value = value.slice(1);
        data.push(value);
      }
      if (done) break;
    }
    buffered = buffered.slice(offset);
  }

  try {
    while (!done && !eof) {
      const chunk = await reader.read();
      eof = chunk.done;
      try {
        buffered += decoder.decode(chunk.value, { stream: !eof });
      } catch {
        throw new Error("对话流包含无效的 UTF-8 文本。");
      }
      consumeLines(eof);
    }
    if (!done) throw new Error("连接在对话流正常结束前中断。");
    return finishReason;
  } finally {
    if (!eof) void reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

function id() {
  return Array.from(crypto.getRandomValues(new Uint8Array(12)), (value) => value.toString(16).padStart(2, "0")).join("");
}

function blankConversation(model = "") {
  return { id: id(), model, updatedAt: Date.now(), turns: [] };
}

function restoreHistory() {
  try {
    const parsed = JSON.parse(localStorage.getItem(storageKey));
    if (parsed?.version !== 1 || !Array.isArray(parsed.conversations)) return { conversations: [] };
    const conversations = parsed.conversations.filter((conversation) =>
      typeof conversation?.id === "string" && typeof conversation.model === "string" &&
      Number.isFinite(conversation.updatedAt) && Array.isArray(conversation.turns)
    ).map((conversation) => ({
      id: conversation.id,
      model: conversation.model,
      updatedAt: conversation.updatedAt,
      turns: conversation.turns.filter((turn) =>
        typeof turn?.question === "string" && turn.question.trim() && Array.isArray(turn.attempts)
      ).map((turn) => ({
        question: turn.question,
        attempts: turn.attempts.filter((answer) =>
          typeof answer?.id === "string" && typeof answer.text === "string" && answerStates.has(answer.status)
        ).map((answer) => ({
          id: answer.id,
          text: answer.text,
          status: answer.status === "generating" ? "stopped" : answer.status,
          error: typeof answer.error === "string" ? answer.error : undefined,
          finishReason: answer.finishReason === "length" ? "length" : undefined,
        })),
      })),
    }));
    return { conversations, activeId: parsed.activeId };
  } catch {
    return { conversations: [] };
  }
}

function element(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value != null) node.textContent = value;
  return node;
}

function icon(name) {
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(namespace, "use");
  use.setAttribute("href", "#icon-" + name);
  svg.append(use);
  return svg;
}

function iconButton(name, label, action) {
  const button = element("button", "icon-button");
  button.type = "button";
  button.title = label;
  button.setAttribute("aria-label", label);
  button.append(icon(name));
  button.addEventListener("click", action);
  return button;
}

function endpoint(value) {
  const raw = value.trim();
  if (!raw.startsWith("/") && !/^https?:\/\//i.test(raw)) {
    throw new Error("请输入 /v1 或完整的 HTTP(S) 地址。");
  }
  if (raw.includes("\\")) throw new Error("API 地址不能包含反斜杠。");
  const url = new URL(raw, window.location.origin);
  if (raw.startsWith("//") || url.username || url.password || url.search || url.hash) {
    throw new Error("API 地址不能包含凭据、查询参数或片段。");
  }
  return (raw.startsWith("/") ? url.pathname : url.origin + url.pathname).replace(/\/+$/, "") || url.origin;
}

function formatDateGroup(time) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  if (time >= today.getTime()) return "今天";
  today.setDate(today.getDate() - 1);
  return time >= today.getTime() ? "昨天" : "更早";
}

function displayTitle(conversation) {
  return conversation.turns[0]?.question.replace(/\s+/g, " ").slice(0, 64) || "新会话";
}

function startApp() {
  const byId = (name) => document.getElementById(name);
  const ui = {
    workspace: byId("workspace"), sidebar: byId("sidebar"), main: byId("main"),
    history: byId("history"), drawer: byId("open-drawer"), backdrop: byId("drawer-backdrop"),
    log: byId("chat-log"), messages: byId("messages"), prompt: byId("prompt"),
    sendStop: byId("send-stop"), retry: byId("retry-last"), bottom: byId("scroll-bottom"),
    model: byId("model-select"), settings: byId("settings"), confirm: byId("confirm-dialog"),
    options: byId("chat-options"), result: byId("settings-result"),
  };
  const mobile = matchMedia("(max-width: 767px)");
  const drafts = new Map();
  const saved = restoreHistory();
  let conversations = saved.conversations.sort((a, b) => b.updatedAt - a.updatedAt);
  let current = conversations.find((conversation) => conversation.id === saved.activeId) ??
    conversations[0] ?? blankConversation();
  if (!conversations.length) conversations.push(current);
  let preferredModel = current.model;
  let connection = { baseURL: "/v1", key: "", state: "connecting", models: [], error: "" };
  let activeGeneration = null;
  let activeCheck = null;
  let confirmation = null;
  let composing = false;
  let drawerOpen = false;
  let followsOutput = true;

  function announce(message) {
    byId("announcements").textContent = message;
  }

  function save() {
    try {
      localStorage.setItem(storageKey, JSON.stringify({
        version: 1,
        activeId: current.id,
        conversations: conversations.filter((conversation) => conversation.turns.length),
      }));
    } catch {
      announce("浏览器无法保存历史，本页中的会话仍可继续使用。");
    }
  }

  function moveToBottom() {
    ui.log.scrollTop = ui.log.scrollHeight;
    ui.bottom.hidden = true;
  }

  function updateScroll() {
    followsOutput = ui.log.scrollHeight - ui.log.scrollTop - ui.log.clientHeight < 40;
    ui.bottom.hidden = followsOutput;
  }

  function updateDrawer(open) {
    const wasOpen = drawerOpen;
    drawerOpen = mobile.matches && open;
    ui.workspace.classList.toggle("drawer-open", drawerOpen);
    ui.sidebar.inert = mobile.matches && !drawerOpen;
    ui.main.inert = drawerOpen;
    ui.drawer.setAttribute("aria-expanded", String(drawerOpen));
    ui.backdrop.hidden = !drawerOpen;
    if (drawerOpen) byId("new-chat").focus();
    if (wasOpen && !drawerOpen && mobile.matches) ui.drawer.focus();
  }

  function renderHistory() {
    const priorScroll = ui.history.scrollTop;
    const fragment = document.createDocumentFragment();
    let group = "";
    for (const conversation of conversations.filter((item) => item.turns.length).sort((a, b) => b.updatedAt - a.updatedAt)) {
      const nextGroup = formatDateGroup(conversation.updatedAt);
      if (group !== nextGroup) {
        fragment.append(element("h2", "history-heading", nextGroup));
        group = nextGroup;
      }
      const row = element("div", "history-row");
      const select = element("button", "history-select");
      const title = displayTitle(conversation);
      select.title = title;
      select.type = "button";
      select.append(icon("message"), element("span", "", title));
      select.addEventListener("click", () => switchTo(conversation));
      if (conversation === current) {
        row.classList.add("active");
        select.setAttribute("aria-current", "true");
      }
      const remove = iconButton("trash", "删除会话 " + title, () => confirmDelete(conversation));
      remove.classList.add("history-delete");
      row.append(select, remove);
      fragment.append(row);
    }
    ui.history.replaceChildren(fragment);
    ui.history.scrollTop = priorScroll;
    byId("clear-chats").disabled = !conversations.some((item) => item.turns.length);
    byId("options-delete").disabled = !current.turns.length;
  }

  function modelAvailable() {
    return connection.state === "online" && connection.models.includes(current.model);
  }

  function renderModel() {
    if (!current.turns.length && !connection.models.includes(current.model) && connection.models.length) {
      current.model = connection.models.includes(preferredModel) ? preferredModel : connection.models[0];
    }
    const models = [...connection.models];
    if (current.model && !models.includes(current.model)) models.unshift(current.model);
    if (!models.length) models.push("");
    ui.model.replaceChildren(...models.map((model) => new Option(model || "选择模型", model)));
    ui.model.value = current.model;
    ui.model.disabled = connection.state !== "online" || Boolean(current.turns.length);
    ui.model.title = current.turns.length ? "会话已固定模型，请新建会话切换" : "选择已加载模型";
  }

  function renderControls() {
    const busy = Boolean(activeGeneration);
    const available = modelAvailable();
    ui.sendStop.disabled = !busy && (!available || !ui.prompt.value.trim());
    const label = busy ? "停止生成" : "发送消息";
    ui.sendStop.setAttribute("aria-label", label);
    ui.sendStop.title = label;
    byId("send-icon").toggleAttribute("hidden", busy);
    byId("stop-icon").toggleAttribute("hidden", !busy);
    ui.retry.hidden = busy || !current.turns.length;
    ui.retry.disabled = !available;
    for (const button of ui.messages.querySelectorAll("[data-retry]")) {
      button.disabled = busy || !available;
    }
    const status = byId("composer-status");
    let hint = "";
    if (connection.state === "offline") hint = connection.error + " 可在连接设置中重试。";
    if (connection.state === "online" && !available) hint = "当前会话的模型尚未加载，可以新建会话选择可用模型。";
    status.hidden = !hint;
    status.textContent = hint;
  }

  function renderConnection() {
    const labels = { connecting: "正在连接", offline: "未连接", online: "已连接" };
    byId("header-status").textContent = labels[connection.state];
    byId("sidebar-status").textContent = { ...labels, online: "已连接模型" }[connection.state];
    byId("sidebar-detail").textContent = connection.state === "online" ?
      "可用模型 " + connection.models.length + " 个" : connection.error || connection.baseURL;
    for (const dot of document.querySelectorAll("[data-connection-dot]")) {
      dot.dataset.state = connection.state;
    }
    renderModel();
    renderControls();
  }

  async function connect(baseURL, key) {
    activeCheck?.abort();
    const controller = new AbortController();
    activeCheck = controller;
    const timeout = setTimeout(() => controller.abort(), 10000);
    connection = { baseURL, key, state: "connecting", models: [], error: "" };
    renderConnection();

    try {
      const response = await fetchLocal(baseURL + "/models", {
        headers: apiHeaders(key, "application/json"), signal: controller.signal,
      }, fetch);
      await requireOK(response);
      const payload = await response.json().catch(() => null);
      const models = Array.isArray(payload?.data) ?
        [...new Set(payload.data.map((model) => model?.id).filter((model) => typeof model === "string" && model))] : [];
      if (!models.length) throw new Error("API 未返回可用模型。");
      if (activeCheck !== controller) return;
      connection.models = models;
      connection.state = "online";
    } catch (error) {
      if (activeCheck !== controller) return;
      connection.error = controller.signal.aborted ? "连接超时。" : errorMessage(error, "连接失败。");
      connection.state = "offline";
    } finally {
      clearTimeout(timeout);
    }
    activeCheck = null;
    renderConnection();
    if (ui.settings.open) showConnectionResult();
  }

  function showConnectionResult() {
    ui.result.hidden = false;
    ui.result.classList.toggle("error", connection.state === "offline");
    const text = { connecting: "正在测试连接…", online: "已连接，加载了 " + connection.models.length + " 个模型。" };
    ui.result.textContent = text[connection.state] || connection.error;
  }

  async function copyText(value) {
    try {
      await navigator.clipboard.writeText(value);
      announce("已复制回答。");
    } catch {
      announce("无法访问剪贴板，请选择回答文本后手动复制。");
    }
  }

  function messageRow(role, text) {
    const row = element("article", "message " + role);
    const inner = element("div", "message-inner");
    const body = element("div", "message-body");
    const assistant = role === "assistant";
    const avatar = element("span", assistant ? "avatar assistant-avatar" : "avatar");
    avatar.setAttribute("aria-hidden", "true");
    avatar.append(assistant ? icon("sprout") : "我");
    const textNode = element("p", "message-text", text);
    body.append(element("div", "message-author", assistant ? "TinyGPT" : "你"), textNode);
    inner.append(avatar, body);
    row.append(inner);
    return { row, body, textNode };
  }

  function answerStatus(answer) {
    if (answer.status === "generating") return "正在生成…";
    if (answer.status === "stopped") return "已停止生成";
    if (answer.status === "error") return answer.error || "生成失败";
    if (!answer.text.trim()) return "模型未生成文本";
    if (answer.finishReason === "length") return "已达到本轮输出上限";
    return "";
  }

  function renderAnswer(answer, turnIndex) {
    const view = messageRow("assistant", answer.text);
    view.row.id = "answer-" + answer.id;
    const status = answerStatus(answer);
    if (status) view.body.append(element("p", "answer-status " + answer.status, status));
    if (answer.status === "generating") return view.row;

    const actions = element("div", "answer-actions");
    if (answer.text) actions.append(iconButton("copy", "复制回答", () => void copyText(answer.text)));
    const retry = iconButton("retry", "重新生成这条回答", () => retryTurn(turnIndex));
    retry.dataset.retry = "";
    actions.append(retry);
    view.body.append(actions);
    return view.row;
  }

  function renderConversation() {
    const offset = ui.log.scrollTop;
    const fragment = document.createDocumentFragment();
    current.turns.forEach((turn, index) => {
      fragment.append(messageRow("user", turn.question).row);
      for (const answer of turn.attempts) fragment.append(renderAnswer(answer, index));
    });
    ui.messages.replaceChildren(fragment);
    renderHistory();
    renderModel();
    renderControls();
    if (followsOutput) moveToBottom();
    else ui.log.scrollTop = offset;
    updateScroll();
  }

  function syncPrompt() {
    const wasFollowing = followsOutput;
    ui.prompt.style.height = "auto";
    ui.prompt.style.height = Math.min(ui.prompt.scrollHeight, 160) + "px";
    if (wasFollowing) moveToBottom();
    renderControls();
  }

  function switchTo(conversation) {
    if (conversation !== current) {
      stopGeneration();
      if (current.turns.length) drafts.set(current.id, ui.prompt.value);
      else conversations = conversations.filter((item) => item !== current);
      current = conversation;
      ui.prompt.value = drafts.get(current.id) || "";
      followsOutput = true;
      renderConversation();
      syncPrompt();
      save();
    }
    updateDrawer(false);
    ui.options.open = false;
    ui.prompt.focus();
  }

  function newChat() {
    const conversation = blankConversation(preferredModel);
    conversations.push(conversation);
    switchTo(conversation);
  }

  function showSettings() {
    updateDrawer(false);
    byId("api-base").value = connection.baseURL;
    byId("api-key").value = connection.key;
    showConnectionResult();
    ui.settings.showModal();
  }

  function confirmAction(title, detail, label, action) {
    updateDrawer(false);
    ui.options.open = false;
    confirmation = action;
    byId("confirm-heading").textContent = title;
    byId("confirm-detail").textContent = detail;
    byId("confirm-action").textContent = label;
    ui.confirm.returnValue = "";
    ui.confirm.showModal();
  }

  function confirmDelete(conversation) {
    confirmAction("删除会话", "此操作会从当前浏览器删除「" + displayTitle(conversation) + "」。", "删除", () => {
      const removeCurrent = current === conversation;
      if (removeCurrent) stopGeneration();
      conversations = conversations.filter((item) => item !== conversation);
      drafts.delete(conversation.id);
      if (removeCurrent) {
        ui.prompt.value = "";
        const next = [...conversations].sort((a, b) => b.updatedAt - a.updatedAt)[0];
        if (next) switchTo(next);
        else newChat();
        drafts.delete(conversation.id);
      } else {
        renderHistory();
        byId("new-chat").focus();
      }
      save();
    });
  }

  function clearChats() {
    confirmAction("清空会话", "此操作会删除当前浏览器中的所有 TinyGPT 会话。", "清空", () => {
      stopGeneration();
      conversations = [];
      drafts.clear();
      ui.prompt.value = "";
      current = blankConversation(preferredModel);
      conversations.push(current);
      followsOutput = true;
      renderConversation();
      syncPrompt();
      ui.prompt.focus();
      save();
    });
  }

  function isCurrent(job) {
    return activeGeneration === job && current.id === job.conversationId &&
      current.turns[job.turnIndex]?.attempts.at(-1)?.id === job.assistantId;
  }

  function stopGeneration(render = true) {
    if (!activeGeneration) return;
    const job = activeGeneration;
    activeGeneration = null;
    job.answer.status = "stopped";
    job.controller.abort();
    save();
    if (render) renderConversation();
    announce("已停止生成。");
  }

  async function generate(turnIndex) {
    if (activeGeneration || !modelAvailable()) return;
    const conversation = current;
    const answer = { id: id(), text: "", status: "generating" };
    const job = {
      conversationId: conversation.id, turnIndex, assistantId: answer.id, answer, controller: new AbortController(),
    };
    conversation.turns[turnIndex].attempts.push(answer);
    conversation.updatedAt = Date.now();
    preferredModel = conversation.model;
    activeGeneration = job;
    renderConversation();
    save();

    const row = byId("answer-" + answer.id);
    const content = row.querySelector(".message-text");
    const text = document.createTextNode("");
    content.append(text);
    const status = row.querySelector(".answer-status");

    try {
      const reason = await postChat({
        baseURL: connection.baseURL, key: connection.key, model: conversation.model,
        messages: buildMessages(conversation.turns, turnIndex), signal: job.controller.signal,
        onDelta(delta) {
          if (!isCurrent(job)) return;
          answer.text += delta;
          text.appendData(delta);
          status.hidden = true;
          if (followsOutput) moveToBottom();
        },
        onUsage(usage) {
          if (isCurrent(job)) answer.usage = usage;
        },
      });
      if (!isCurrent(job)) return;
      answer.status = "completed";
      answer.finishReason = reason;
      announce("回答已生成。");
    } catch (error) {
      if (!isCurrent(job)) return;
      answer.status = "error";
      answer.error = errorMessage(error, "生成失败，请重试。");
      if (error instanceof APIConnectionError) {
        connection.state = "offline";
        connection.models = [];
        connection.error = answer.error;
      }
      announce(answer.error);
    } finally {
      if (isCurrent(job)) {
        activeGeneration = null;
        save();
        renderConversation();
        renderConnection();
      }
    }
  }

  function retryTurn(index) {
    if (activeGeneration || !modelAvailable() || !current.turns[index]) return;
    if (index < current.turns.length - 1) {
      const branch = blankConversation(current.model);
      branch.turns = structuredClone(current.turns.slice(0, index));
      branch.turns.push({ question: current.turns[index].question, attempts: [] });
      conversations.push(branch);
      switchTo(branch);
    }
    void generate(index);
  }

  function send() {
    const question = ui.prompt.value;
    if (!question.trim() || activeGeneration || !modelAvailable() || composing) return;
    current.turns.push({ question, attempts: [] });
    ui.prompt.value = "";
    syncPrompt();
    void generate(current.turns.length - 1);
    ui.prompt.focus();
  }

  byId("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    if (activeGeneration) {
      stopGeneration();
      ui.prompt.focus();
    } else send();
  });
  ui.prompt.addEventListener("input", syncPrompt);
  ui.prompt.addEventListener("compositionstart", () => { composing = true; });
  ui.prompt.addEventListener("compositionend", () => { composing = false; });
  ui.prompt.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing || event.keyCode === 229 || composing) return;
    event.preventDefault();
    send();
  });
  ui.log.addEventListener("scroll", updateScroll, { passive: true });
  ui.bottom.addEventListener("click", () => {
    followsOutput = true;
    moveToBottom();
    ui.prompt.focus();
  });
  ui.retry.addEventListener("click", () => retryTurn(current.turns.length - 1));
  byId("new-chat").addEventListener("click", newChat);
  byId("options-new").addEventListener("click", newChat);
  byId("options-delete").addEventListener("click", () => confirmDelete(current));
  byId("clear-chats").addEventListener("click", clearChats);
  byId("open-settings").addEventListener("click", showSettings);
  byId("header-settings").addEventListener("click", showSettings);
  byId("close-settings").addEventListener("click", () => ui.settings.close());
  ui.settings.addEventListener("close", () => { byId("api-key").value = ""; });
  byId("settings-form").addEventListener("submit", (event) => {
    event.preventDefault();
    try {
      const baseURL = endpoint(byId("api-base").value);
      const key = byId("api-key").value.trim();
      stopGeneration();
      void connect(baseURL, key);
      showConnectionResult();
    } catch (error) {
      ui.result.textContent = errorMessage(error, "无法识别 API 地址。");
      ui.result.classList.add("error");
      ui.result.hidden = false;
    }
  });
  ui.confirm.addEventListener("close", () => {
    const action = confirmation;
    confirmation = null;
    if (ui.confirm.returnValue === "confirm") action?.();
  });
  ui.model.addEventListener("change", () => {
    if (current.turns.length || !connection.models.includes(ui.model.value)) return;
    current.model = ui.model.value;
    preferredModel = current.model;
    renderControls();
  });
  ui.drawer.addEventListener("click", () => updateDrawer(true));
  ui.backdrop.addEventListener("click", () => updateDrawer(false));
  mobile.addEventListener("change", () => updateDrawer(false));
  document.addEventListener("click", (event) => {
    if (ui.options.open && !ui.options.contains(event.target)) ui.options.open = false;
  });
  document.addEventListener("keydown", (event) => {
    if (event.isComposing || composing || ui.settings.open || ui.confirm.open) return;
    if (event.key === "Escape" && drawerOpen) updateDrawer(false);
    if (event.key === "Escape" && ui.options.open) {
      ui.options.open = false;
      ui.options.querySelector("summary").focus();
    }
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      newChat();
    }
  });
  window.addEventListener("pagehide", () => stopGeneration(false));
  if (/Mac/.test(navigator.platform)) byId("new-shortcut").textContent = "⌘ K";
  updateDrawer(false);
  renderConversation();
  void connect(connection.baseURL, connection.key);
}

if (typeof document !== "undefined") startApp();
