const state = {
  view: "dashboard",
  context: { page: "dashboard" },
  pendingInterrupt: false,
};

const $ = (id) => document.getElementById(id);

function setStatus(label, busy = false) {
  $("globalStatus").textContent = label;
  $("agentDot").classList.toggle("busy", busy);
}

function setContext(context) {
  state.context = context;
  const label = {
    dashboard: "总览",
    sources: "信息源管理",
    jobs: "定时任务",
    runs: "运行记录",
  }[context.page] || context.page;
  $("agentContext").textContent = `当前上下文：${label}`;
}

function addMessage(role, text) {
  const node = document.createElement("div");
  node.className = `message ${role}`;
  node.innerHTML = `<div class="message-label">${role === "user" ? "You" : "Infobot"}</div><div>${escapeHtml(text).replace(/\n/g, "<br>")}</div>`;
  $("messages").appendChild(node);
  $("messages").scrollTop = $("messages").scrollHeight;
}

function showProgress(messages) {
  $("taskCard").hidden = messages.length === 0;
  $("taskLog").innerHTML = messages.map((item) => `<div>${escapeHtml(item)}</div>`).join("");
}

async function sendAgentMessage(message) {
  const content = message ?? $("agentInput").value.trim();
  if (!content) return;
  $("agentInput").value = "";
  addMessage("user", content);
  setStatus("Running", true);

  const response = await fetch("/api/agent/message", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: content, context: state.context }),
  });
  const data = await response.json();
  if (!response.ok) {
    addMessage("assistant", data.detail || "请求失败");
    setStatus("Error", false);
    return;
  }

  showProgress(data.progress || []);
  addMessage("assistant", data.reply || "");
  state.pendingInterrupt = Boolean(data.pending_interrupt);
  renderInterruptActions();
  setStatus(state.pendingInterrupt ? "Waiting confirmation" : "Ready", false);
  await refreshAll();
}

function renderInterruptActions() {
  $("approveBtn").hidden = !state.pendingInterrupt;
  $("rejectBtn").hidden = !state.pendingInterrupt;
  $("editBtn").hidden = !state.pendingInterrupt;
}

async function refreshAll() {
  if (state.view === "dashboard") await loadDashboard();
  if (state.view === "sources") await loadSources();
  if (state.view === "jobs") await loadJobs();
  if (state.view === "runs") await loadRuns();
}

async function loadDashboard() {
  const data = await getJson("/api/dashboard");
  const metrics = data.metrics || {};
  $("metrics").innerHTML = [
    ["信息源", metrics.source_count || 0],
    ["启用任务", metrics.enabled_jobs || 0],
    ["今日运行", metrics.today_runs || 0],
    ["失败记录", metrics.recent_failures || 0],
  ].map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`).join("");
  $("recentRuns").innerHTML = renderCompactList(data.recent_runs, "暂无运行记录");
  $("unhealthySources").innerHTML = renderCompactList(data.unhealthy_sources, "暂无异常信息源");
}

async function loadSources() {
  const rows = await getJson("/api/sources");
  $("sourcesTable").innerHTML = renderTable(
    ["名称", "URL", "字段", "最近状态", "定时", "操作"],
    rows.map((row) => [
      escapeHtml(row.name),
      `<span class="muted">${escapeHtml(row.url || "-")}</span>`,
      escapeHtml(shortText(row.fields || "-", 42)),
      statusBadge(row.last_status || row.status),
      row.job_id ? (row.job_enabled ? "已启用" : "已停用") : "未配置",
      `<button onclick="runSource('${row.id}')">运行</button>
       <button onclick="createJob('${row.id}')">定时</button>
       <button onclick="askAgentToFix('${row.id}')">交给 Agent</button>`,
    ]),
    "还没有信息源。先在左侧让 Infobot 创建一个。"
  );
}

async function loadJobs() {
  const rows = await getJson("/api/jobs");
  $("jobsTable").innerHTML = renderTable(
    ["信息源", "频率", "状态", "上次运行", "下次运行", "操作"],
    rows.map((row) => [
      escapeHtml(row.source_name || row.source_id),
      intervalLabel(row.interval_seconds),
      row.enabled ? "启用" : "停用",
      formatDate(row.last_run_at),
      formatDate(row.next_run_at),
      `<button onclick="toggleJob('${row.id}', ${row.enabled ? "false" : "true"})">${row.enabled ? "停用" : "启用"}</button>`,
    ]),
    "还没有定时任务。"
  );
}

async function loadRuns() {
  const rows = await getJson("/api/runs");
  $("runsTable").innerHTML = renderTable(
    ["时间", "信息源", "触发", "状态", "耗时", "操作"],
    rows.map((row) => [
      formatDate(row.started_at),
      escapeHtml(row.source_name || row.source_id),
      escapeHtml(row.trigger_type),
      statusBadge(row.status),
      `${row.duration_ms || 0}ms`,
      `<button onclick="askAgentAboutRun('${row.source_id}', '${row.id}')">让 Agent 分析</button>`,
    ]),
    "暂无运行记录。"
  );
}

async function runSource(sourceId) {
  setStatus("Running source", true);
  await fetch(`/api/sources/${sourceId}/run`, { method: "POST" });
  setStatus("Ready", false);
  await refreshAll();
}

async function createJob(sourceId) {
  await fetch("/api/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source_id: sourceId, interval_seconds: 3600, enabled: true }),
  });
  await refreshAll();
}

async function toggleJob(jobId, enabled) {
  await fetch(`/api/jobs/${jobId}/state`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
  await refreshAll();
}

function askAgentToFix(sourceId) {
  setContext({ page: "sources", source_id: sourceId });
  sendAgentMessage("请检查并优化当前信息源的抓取脚本。");
}

function askAgentAboutRun(sourceId, runId) {
  setContext({ page: "runs", source_id: sourceId, run_id: runId });
  sendAgentMessage("请分析这次运行记录，如果失败请给出修复方案。");
}

function renderTable(headers, rows, emptyText) {
  if (!rows.length) return `<div class="empty">${emptyText}</div>`;
  return `<table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows
    .map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`)
    .join("")}</tbody></table>`;
}

function renderCompactList(rows, emptyText) {
  if (!rows || !rows.length) return `<div class="empty">${emptyText}</div>`;
  return rows.map((row) => `<div class="compact-row"><strong>${escapeHtml(row.name || row.source_name || row.id)}</strong><span>${statusBadge(row.status || row.last_status || "active")}</span></div>`).join("");
}

function statusBadge(status) {
  const clean = escapeHtml(status || "-");
  return `<span class="badge ${clean}">${clean}</span>`;
}

async function getJson(url) {
  const response = await fetch(url);
  return response.json();
}

function shortText(text, max) {
  return text.length > max ? `${text.slice(0, max)}...` : text;
}

function formatDate(value) {
  if (!value) return "-";
  return new Date(value).toLocaleString();
}

function intervalLabel(seconds) {
  if (!seconds) return "-";
  if (seconds >= 86400) return `每 ${Math.round(seconds / 86400)} 天`;
  if (seconds >= 3600) return `每 ${Math.round(seconds / 3600)} 小时`;
  return `每 ${Math.round(seconds / 60)} 分钟`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", async () => {
    document.querySelectorAll(".tab").forEach((item) => item.classList.remove("active"));
    document.querySelectorAll(".view").forEach((item) => item.classList.remove("active"));
    tab.classList.add("active");
    state.view = tab.dataset.view;
    $(`${state.view}View`).classList.add("active");
    setContext({ page: state.view });
    await refreshAll();
  });
});

$("sendBtn").addEventListener("click", () => sendAgentMessage());
$("agentInput").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) sendAgentMessage();
});
$("approveBtn").addEventListener("click", () => sendAgentMessage("确认保存"));
$("rejectBtn").addEventListener("click", () => sendAgentMessage("不保存"));
$("editBtn").addEventListener("click", () => {
  $("agentInput").focus();
  $("agentInput").placeholder = "输入修改意见后发送";
});

loadDashboard();
