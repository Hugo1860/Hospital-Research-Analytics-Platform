const $ = (id) => document.getElementById(id);

const storage = (() => {
  try {
    return window.sessionStorage;
  } catch {
    return {
      getItem: () => null,
      setItem: () => {},
    };
  }
})();

const DEFAULT_CONFIG = {
  baseUrl: "http://127.0.0.1:8000",
  apiKey: "demo-key",
  role: "uploader",
  timeoutMs: 10000,
};
const MAX_TIMEOUT_MS = 120000;

const state = {
  baseUrl: storage.getItem("baseUrl") || DEFAULT_CONFIG.baseUrl,
  apiKey: storage.getItem("apiKey") || DEFAULT_CONFIG.apiKey,
  role: storage.getItem("role") || DEFAULT_CONFIG.role,
  timeoutMs: Number.parseInt(storage.getItem("timeoutMs") || String(DEFAULT_CONFIG.timeoutMs), 10) || DEFAULT_CONFIG.timeoutMs,
  queryText: storage.getItem("queryText") || "",
  querySource: storage.getItem("querySource") || "",
  queryHistoryFilter: "",
  queryHistoryRoleFilter: "",
  queryHistory: (() => {
    try {
      const parsed = JSON.parse(storage.getItem("queryHistory") || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  })(),
  lastTraceId: "",
  docsOffset: 0,
  auditOffset: 0,
  feedbackLogsOffset: 0,
  traceOffset: 0,
  lastIntegrityRemediations: [],
};

const ROLE_PERMS = {
  admin: new Set(["upload", "review", "audit", "admin"]),
  reviewer: new Set(["upload", "review", "audit"]),
  uploader: new Set(["upload"]),
};

const PANEL_OUTPUT_IDS = [
  "overviewBox", "statusBox", "queryBox", "querySummary", "uploadBox", "integrityBox",
  "docsBox", "reviewBox", "docManageBox", "feedbackBox", "traceBox", "systemBox",
  "packageBox", "reportBox", "snapshotBox", "queryStatsBox", "dashboardBox",
  "dashboardSummary", "feedbackManageBox", "auditBox",
];

const QUERY_TEMPLATES = {
  vte_path: {
    query: "术后VTE护理路径",
    source: "护理部SOP",
    role: "nurse",
  },
  antibiotic_allergy: {
    query: "青霉素过敏患者的抗菌药替代建议",
    source: "药学部抗菌药手册",
    role: "pharmacist",
  },
  icu_sedation: {
    query: "ICU镇静评估与减停药流程",
    source: "重症医学科SOP",
    role: "doctor",
  },
};

function syncConfigToUI() {
  $("baseUrl").value = state.baseUrl;
  $("apiKey").value = state.apiKey;
  $("role").value = state.role;
  $("timeoutMs").value = String(state.timeoutMs);
  $("queryText").value = state.queryText;
  $("querySource").value = state.querySource;
  $("queryHistoryFilter").value = state.queryHistoryFilter;
  $("queryHistoryRoleFilter").value = state.queryHistoryRoleFilter;
  refreshQueryHistoryOptions();
  applyRoleUIRestrictions();
}

function saveConfigFromUI() {
  state.baseUrl = $("baseUrl").value.trim();
  state.apiKey = $("apiKey").value.trim();
  state.role = $("role").value.trim();
  const parsedTimeout = Number.parseInt($("timeoutMs").value || String(DEFAULT_CONFIG.timeoutMs), 10) || DEFAULT_CONFIG.timeoutMs;
  state.timeoutMs = Math.min(MAX_TIMEOUT_MS, Math.max(1000, parsedTimeout));
  let clampMsg = "";
  if (state.timeoutMs !== parsedTimeout) {
    $("timeoutMs").value = String(state.timeoutMs);
    clampMsg = `timeout 已自动调整到 ${state.timeoutMs}ms`;
  }
  storage.setItem("baseUrl", state.baseUrl);
  storage.setItem("apiKey", state.apiKey);
  storage.setItem("role", state.role);
  storage.setItem("timeoutMs", String(state.timeoutMs));
  return clampMsg;
}

function saveQueryDraftFromUI() {
  state.queryText = $("queryText").value;
  state.querySource = $("querySource").value;
  storage.setItem("queryText", state.queryText);
  storage.setItem("querySource", state.querySource);
}

function persistQueryHistory() {
  storage.setItem("queryHistory", JSON.stringify(state.queryHistory.slice(0, 10)));
}

function refreshQueryHistoryOptions() {
  const select = $("queryHistorySelect");
  select.innerHTML = "";
  const rawKeyword = state.queryHistoryFilter.trim();
  const keyword = rawKeyword.toLowerCase();
  const roleFilter = state.queryHistoryRoleFilter.trim();
  const candidates = state.queryHistory.slice(0, 10);
  const matches = candidates
    .map((item, idx) => ({ item, idx }))
    .filter(({ item }) => {
      if (!keyword) return true;
      const query = String(item.query || "");
      const sourceRaw = String(item.source || "");
      const traceIdRaw = String(item.trace_id || "");
      const hay = `${query} ${sourceRaw} ${traceIdRaw}`.toLowerCase();
      return hay.includes(keyword);
    })
    .filter(({ item }) => (!roleFilter ? true : String(item.role || "") === roleFilter));
  const empty = document.createElement("option");
  empty.value = "";
  if (!candidates.length) {
    empty.textContent = "暂无历史问答";
  } else if (!matches.length) {
    empty.textContent = "暂无匹配历史问答";
  } else {
    empty.textContent = `选择历史问答...（${matches.length}）`;
  }
  const filterLabel = rawKeyword || roleFilter ? `（过滤词:${rawKeyword || "-"} 角色:${roleFilter || "全部"}）` : "";
  $("queryHistoryMeta").textContent = `历史总数 ${candidates.length}，当前匹配 ${matches.length}${filterLabel}`;
  select.appendChild(empty);
  matches.forEach(({ item, idx }) => {
    const sourceRaw = String(item.source || "");
    const opt = document.createElement("option");
    opt.value = String(idx);
    const source = sourceRaw ? ` | ${sourceRaw}` : "";
    const at = item.at ? ` | ${String(item.at).slice(0, 19)}` : "";
    const trace = item.trace_id ? ` | trace:${String(item.trace_id).slice(0, 8)}` : "";
    opt.textContent = `${item.query || "(empty)"}${source}${at}${trace}`;
    select.appendChild(opt);
  });
}

async function api(path, options = {}) {
  const headers = {
    "x-api-key": state.apiKey,
    "x-role": state.role,
    ...(options.headers || {}),
  };
  const timeoutMs = options.timeoutMs || state.timeoutMs;
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const resp = await fetch(`${state.baseUrl}${path}`, { ...options, headers, signal: ctrl.signal });
    const text = await resp.text();
    let body;
    try { body = JSON.parse(text); } catch { body = text; }
    return { ok: resp.ok, status: resp.status, body };
  } catch (error) {
    if (error?.name === "AbortError") {
      return { ok: false, status: 0, body: `请求超时（>${timeoutMs}ms）` };
    }
    return { ok: false, status: 0, body: `网络错误: ${error.message}` };
  } finally {
    clearTimeout(timer);
  }
}

function pretty(v) {
  return typeof v === "string" ? v : JSON.stringify(v, null, 2);
}

function getPaginationValues(limitId, offsetId, fallbackLimit = 20, fallbackOffset = 0) {
  const limit = Math.max(1, Number.parseInt($(limitId).value || String(fallbackLimit), 10) || fallbackLimit);
  const offset = Math.max(0, Number.parseInt($(offsetId).value || String(fallbackOffset), 10) || fallbackOffset);
  $(limitId).value = String(limit);
  $(offsetId).value = String(offset);
  return { limit, offset };
}

function parsePanelValue(raw) {
  const text = String(raw || "").trim();
  if (!text) return "";
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function isEmptyApiBody(result) {
  if (!result || !result.ok) return false;
  const body = result.body;
  if (Array.isArray(body)) return body.length === 0;
  if (!body || typeof body !== "object") return false;
  if (Array.isArray(body.items)) return body.items.length === 0;
  if (Array.isArray(body.logs)) return body.logs.length === 0;
  return false;
}

async function runAction(btnId, boxId, action) {
  const btn = $(btnId);
  const box = boxId ? $(boxId) : null;
  const prev = btn.textContent;
  btn.disabled = true;
  btn.textContent = "处理中...";
  if (box) box.textContent = "加载中...";
  try {
    const result = await action();
    if (box) {
      box.textContent = isEmptyApiBody(result) ? "暂无数据（接口返回为空）" : pretty(result);
    }
    return result;
  } catch (error) {
    const msg = `执行失败: ${error.message}`;
    if (box) box.textContent = msg;
    return { ok: false, status: 0, body: msg };
  } finally {
    btn.disabled = false;
    btn.textContent = prev;
    applyRoleUIRestrictions();
  }
}

function applyRoleUIRestrictions() {
  const perms = ROLE_PERMS[state.role] || new Set();
  $("roleHint").textContent = `当前角色：${state.role}（权限：${Array.from(perms).join(", ") || "无"}）`;
  $("feedbackLogHint").textContent = state.role === "admin"
    ? "当前角色可查看反馈 comment 原文。"
    : "当前角色查询反馈日志时，comment 字段默认脱敏。";
  document.querySelectorAll("button[data-perm]").forEach((btn) => {
    const need = btn.getAttribute("data-perm");
    const allowed = perms.has(need);
    btn.disabled = !allowed;
    btn.title = allowed ? "" : `当前角色 ${state.role} 无 ${need} 权限`;
  });
  document.querySelectorAll("section[data-perm-section]").forEach((section) => {
    const need = section.getAttribute("data-perm-section");
    section.hidden = !perms.has(need);
  });
  document.querySelectorAll("a[data-perm-link]").forEach((link) => {
    const need = link.getAttribute("data-perm-link");
    link.hidden = !perms.has(need);
  });
}

function enforceRoutePermission() {
  const hash = window.location.hash;
  if (!hash || hash === "#") return;
  const section = document.querySelector(hash);
  if (!section || !section.matches("section[data-perm-section]")) return;
  const need = section.getAttribute("data-perm-section");
  const perms = ROLE_PERMS[state.role] || new Set();
  if (perms.has(need)) return;
  window.location.hash = "#workbench";
  $("statusBox").textContent = `当前角色 ${state.role} 无法访问 ${hash}，已跳转到工作台`;
}

function renderQuerySummary(body) {
  const riskAlert = $("queryRiskAlert");
  if (!body || typeof body !== "object") {
    $("querySummary").textContent = "";
    riskAlert.hidden = true;
    riskAlert.textContent = "";
    return;
  }
  const risk = String(body.risk_level || "unknown").toLowerCase();
  const riskClass = risk === "high" ? "risk-high" : risk === "medium" ? "risk-medium" : "risk-low";
  const citations = Array.isArray(body.citations) ? body.citations.length : 0;
  const traceId = body.trace_id || "-";
  $("querySummary").innerHTML = `risk: <span class="${riskClass}">${risk}</span> · citations: ${citations} · trace_id: ${traceId}`;
  if (risk === "high") {
    riskAlert.hidden = false;
    riskAlert.textContent = "高风险提示：请复核引用依据并结合临床规范谨慎使用该答复。";
  } else {
    riskAlert.hidden = true;
    riskAlert.textContent = "";
  }
}

function applyIntegrityTone(severity) {
  const box = $("integrityBox");
  box.classList.remove("integrity-critical", "integrity-warning", "integrity-ok");
  if (severity === "critical") {
    box.classList.add("integrity-critical");
  } else if (severity === "warning") {
    box.classList.add("integrity-warning");
  } else if (severity === "none") {
    box.classList.add("integrity-ok");
  }
}

$("btnOverview").onclick = async () => {
  saveConfigFromUI();
  await runAction("btnOverview", "overviewBox", async () => api("/api/v1/metrics/overview"));
};

$("queryHistoryFilter").addEventListener("input", () => {
  state.queryHistoryFilter = $("queryHistoryFilter").value;
  refreshQueryHistoryOptions();
});
$("queryHistoryRoleFilter").addEventListener("change", () => {
  state.queryHistoryRoleFilter = $("queryHistoryRoleFilter").value;
  refreshQueryHistoryOptions();
});
$("queryHistoryFilter").addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    event.preventDefault();
    $("btnClearHistoryFilter").click();
  }
});

$("btnClearHistoryFilter").onclick = () => {
  state.queryHistoryFilter = "";
  $("queryHistoryFilter").value = "";
  state.queryHistoryRoleFilter = "";
  $("queryHistoryRoleFilter").value = "";
  refreshQueryHistoryOptions();
  $("statusBox").textContent = "历史筛选已清空";
};

$("btnClearOutputs").onclick = () => {
  PANEL_OUTPUT_IDS.forEach((id) => {
    $(id).textContent = "";
  });
};

$("btnExportPanels").onclick = () => {
  const payload = {
    schema_version: 1,
    exported_at: new Date().toISOString(),
    role: state.role,
    base_url: state.baseUrl,
    panels: Object.fromEntries(PANEL_OUTPUT_IDS.map((id) => [id, parsePanelValue($(id).textContent)])),
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `frontend-panels-${Date.now()}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  $("statusBox").textContent = "已导出当前面板 JSON";
};

$("btnImportPanels").onclick = async () => {
  const file = $("panelImportFile").files[0];
  if (!file) {
    $("statusBox").textContent = "请先选择 JSON 文件";
    return;
  }
  try {
    const raw = await file.text();
    const payload = JSON.parse(raw);
    if (payload?.schema_version !== 1) {
      $("statusBox").textContent = "导入文件版本不兼容";
      return;
    }
    const panels = payload?.panels;
    if (!panels || typeof panels !== "object") {
      $("statusBox").textContent = "导入文件缺少 panels 字段";
      return;
    }
    PANEL_OUTPUT_IDS.forEach((id) => {
      if (!(id in panels)) return;
      $(id).textContent = pretty(panels[id]);
    });
    if (typeof payload.base_url === "string" && payload.base_url.trim()) {
      state.baseUrl = payload.base_url.trim();
    }
    if (typeof payload.role === "string" && ROLE_PERMS[payload.role]) {
      state.role = payload.role;
    }
    syncConfigToUI();
    $("panelImportFile").value = "";
    $("statusBox").textContent = "已导入面板 JSON";
  } catch (error) {
    $("statusBox").textContent = `导入失败: ${error.message}`;
  }
};

$("btnSave").onclick = () => {
  const clampMsg = saveConfigFromUI();
  applyRoleUIRestrictions();
  $("statusBox").textContent = clampMsg ? `配置已保存（${clampMsg}）` : "配置已保存";
};

$("btnCopyHeaders").onclick = async () => {
  saveConfigFromUI();
  const headers = {
    "x-api-key": state.apiKey,
    "x-role": state.role,
  };
  const text = JSON.stringify(headers, null, 2);
  try {
    await navigator.clipboard.writeText(text);
    $("statusBox").textContent = "请求头已复制";
  } catch {
    $("statusBox").textContent = `复制失败，请手动复制：\n${text}`;
  }
};

$("btnResetSession").onclick = () => {
  state.baseUrl = DEFAULT_CONFIG.baseUrl;
  state.apiKey = DEFAULT_CONFIG.apiKey;
  state.role = DEFAULT_CONFIG.role;
  state.timeoutMs = DEFAULT_CONFIG.timeoutMs;
  state.queryText = "";
  state.querySource = "";
  state.queryHistoryFilter = "";
  state.queryHistoryRoleFilter = "";
  state.queryHistory = [];
  storage.setItem("baseUrl", state.baseUrl);
  storage.setItem("apiKey", state.apiKey);
  storage.setItem("role", state.role);
  storage.setItem("timeoutMs", String(state.timeoutMs));
  storage.setItem("queryText", state.queryText);
  storage.setItem("querySource", state.querySource);
  persistQueryHistory();
  syncConfigToUI();
  $("statusBox").textContent = "会话配置已重置";
  enforceRoutePermission();
};

$("role").onchange = () => {
  saveConfigFromUI();
  applyRoleUIRestrictions();
  enforceRoutePermission();
};

$("timeoutMs").addEventListener("blur", () => {
  const clampMsg = saveConfigFromUI();
  if (clampMsg) {
    $("statusBox").textContent = clampMsg;
  }
});

function switchRole(role) {
  if (!ROLE_PERMS[role]) return;
  state.role = role;
  storage.setItem("role", state.role);
  syncConfigToUI();
  $("statusBox").textContent = `角色已切换为 ${role}`;
  enforceRoutePermission();
}

$("btnRoleAdmin").onclick = () => switchRole("admin");
$("btnRoleReviewer").onclick = () => switchRole("reviewer");
$("btnRoleUploader").onclick = () => switchRole("uploader");

$("btnHealth").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/healthz", { headers: {} });
  $("statusBox").textContent = pretty(r);
};

$("btnCaps").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/system/capabilities");
  $("statusBox").textContent = pretty(r);
};

$("btnApplyQueryTemplate").onclick = () => {
  const key = $("queryTemplate").value;
  const template = QUERY_TEMPLATES[key];
  if (!template) {
    $("statusBox").textContent = "请选择一个问答模板";
    return;
  }
  $("queryText").value = template.query;
  $("querySource").value = template.source;
  $("queryRole").value = template.role;
  saveQueryDraftFromUI();
  $("statusBox").textContent = `已应用模板: ${key}`;
};

function applyQueryHistoryByIndex(idx) {
  if (!Number.isInteger(idx) || idx < 0 || idx >= state.queryHistory.length) {
    return false;
  }
  const item = state.queryHistory[idx] || {};
  $("queryText").value = item.query || "";
  $("querySource").value = item.source || "";
  if (item.role) $("queryRole").value = item.role;
  if (item.trace_id) {
    state.lastTraceId = item.trace_id;
    $("feedbackTraceId").value = item.trace_id;
  }
  saveQueryDraftFromUI();
  $("statusBox").textContent = "已加载历史问答";
  return true;
}

$("btnApplyQueryHistory").onclick = () => {
  const idx = Number.parseInt($("queryHistorySelect").value || "", 10);
  if (!applyQueryHistoryByIndex(idx)) {
    $("statusBox").textContent = "请选择一条历史问答";
  }
};

$("queryHistorySelect").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    $("btnApplyQueryHistory").click();
  }
});

$("queryHistorySelect").addEventListener("dblclick", () => {
  $("btnApplyQueryHistory").click();
});

$("btnDeleteQueryHistory").onclick = () => {
  const idx = Number.parseInt($("queryHistorySelect").value || "", 10);
  if (!Number.isInteger(idx) || idx < 0 || idx >= state.queryHistory.length) {
    $("statusBox").textContent = "请选择要删除的历史问答";
    return;
  }
  state.queryHistory.splice(idx, 1);
  persistQueryHistory();
  refreshQueryHistoryOptions();
  $("statusBox").textContent = "已删除所选历史问答";
};

$("btnCopyHistoryTrace").onclick = async () => {
  const idx = Number.parseInt($("queryHistorySelect").value || "", 10);
  if (!Number.isInteger(idx) || idx < 0 || idx >= state.queryHistory.length) {
    $("statusBox").textContent = "请选择一条历史问答";
    return;
  }
  const traceId = state.queryHistory[idx]?.trace_id || "";
  if (!traceId) {
    $("statusBox").textContent = "该历史问答没有 trace_id";
    return;
  }
  try {
    await navigator.clipboard.writeText(traceId);
    $("statusBox").textContent = `已复制历史 trace_id: ${traceId}`;
  } catch {
    $("statusBox").textContent = `复制失败，请手动复制: ${traceId}`;
  }
};

$("btnClearQueryHistory").onclick = () => {
  state.queryHistory = [];
  persistQueryHistory();
  refreshQueryHistoryOptions();
  $("queryHistorySelect").value = "";
  $("statusBox").textContent = "历史问答已清空";
};

$("btnClearQueryDraft").onclick = () => {
  $("queryText").value = "";
  $("querySource").value = "";
  saveQueryDraftFromUI();
  $("statusBox").textContent = "问题输入已清空";
};

$("queryText").addEventListener("input", saveQueryDraftFromUI);
$("querySource").addEventListener("input", saveQueryDraftFromUI);
$("queryText").addEventListener("keydown", (event) => {
  if (event.altKey && event.key === "ArrowUp") {
    event.preventDefault();
    if (!state.queryHistory.length) {
      $("statusBox").textContent = "暂无历史问答";
      return;
    }
    $("queryHistorySelect").value = "0";
    applyQueryHistoryByIndex(0);
  }
});

$("btnQuery").onclick = async () => {
  saveConfigFromUI();
  saveQueryDraftFromUI();
  const r = await runAction("btnQuery", "queryBox", async () => {
    const payload = { query: $("queryText").value, user_role: $("queryRole").value };
    const source = $("querySource").value.trim();
    if (source) payload.source = source;
    return api("/api/v1/query", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
  });
  if (r?.body?.trace_id) {
    state.lastTraceId = r.body.trace_id;
    $("feedbackTraceId").value = state.lastTraceId;
  }
  if (r?.ok) {
    const query = $("queryText").value.trim();
    const source = $("querySource").value.trim();
    if (query) {
      state.queryHistory = [
        { query, source, role: $("queryRole").value, trace_id: r?.body?.trace_id || "", at: new Date().toISOString() },
        ...state.queryHistory.filter((x) => !(x.query === query && (x.source || "") === source)),
      ].slice(0, 10);
      persistQueryHistory();
      refreshQueryHistoryOptions();
    }
  }
  renderQuerySummary(r?.body);
};

$("btnTraceFromQuery").onclick = () => {
  const traceId = state.lastTraceId || $("feedbackTraceId").value.trim();
  if (!traceId) {
    $("querySummary").textContent = "暂无 trace_id，请先执行一次问答";
    return;
  }
  $("traceDetailId").value = traceId;
  window.location.hash = "#audit";
  $("btnTraceDetail").click();
};

$("btnCopyQuery").onclick = async () => {
  const query = $("queryText").value.trim();
  const source = $("querySource").value.trim();
  if (!query) {
    $("querySummary").textContent = "暂无问题可复制";
    return;
  }
  const text = source ? `${query}\nsource=${source}` : query;
  try {
    await navigator.clipboard.writeText(text);
    $("querySummary").textContent = "已复制当前问题";
  } catch {
    $("querySummary").textContent = `复制失败，请手动复制：${text}`;
  }
};

$("btnCopyTrace").onclick = async () => {
  const traceId = state.lastTraceId || $("feedbackTraceId").value.trim();
  if (!traceId) {
    $("querySummary").textContent = "暂无 trace_id 可复制";
    return;
  }
  try {
    await navigator.clipboard.writeText(traceId);
    $("querySummary").textContent = `已复制 trace_id: ${traceId}`;
  } catch {
    $("querySummary").textContent = `复制失败，请手动复制: ${traceId}`;
  }
};

$("btnUpload").onclick = async () => {
  saveConfigFromUI();
  const file = $("uploadFile").files[0];
  if (!file) {
    $("uploadBox").textContent = "请选择文件";
    return;
  }
  const form = new FormData();
  form.append("file", file);
  form.append("source", $("uploadSource").value);
  form.append("version", $("uploadVersion").value);
  form.append("effective_date", $("uploadDate").value);
  const r = await api("/api/v1/docs/upload", { method: "POST", body: form });
  $("uploadBox").textContent = pretty(r);
};

$("btnIntegrity").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/system/integrity");
  const remediations = Array.isArray(r?.body?.remediations) ? r.body.remediations : [];
  const checks = r?.body?.checks && typeof r.body.checks === "object" ? r.body.checks : null;
  applyIntegrityTone(String(r?.body?.severity || ""));
  state.lastIntegrityRemediations = remediations;
  const checksText = checks
    ? `\nChecks:\n- ${Object.entries(checks).map(([k, v]) => `${k}: ${v ? "PASS" : "FAIL"}`).join("\n- ")}`
    : "";
  if (r?.ok && remediations.length > 0) {
    $("integrityBox").textContent = `${pretty(r)}${checksText}\n\nRemediations:\n- ${remediations.join("\n- ")}`;
    return;
  }
  $("integrityBox").textContent = `${pretty(r)}${checksText}`;
};

$("btnCopyIntegrityRemediations").onclick = async () => {
  const items = state.lastIntegrityRemediations;
  if (!Array.isArray(items) || items.length === 0) {
    $("integrityBox").textContent = "暂无可复制的修复建议，请先执行完整性检查。";
    return;
  }
  const text = items.join("\n");
  try {
    await navigator.clipboard.writeText(text);
    $("integrityBox").textContent = `已复制修复建议（${items.length} 条）`;
  } catch {
    $("integrityBox").textContent = `复制失败，请手动复制：\n${text}`;
  }
};

$("btnListDocs").onclick = async () => {
  saveConfigFromUI();
  const { offset } = getPaginationValues("docLimit", "docOffset", 20, state.docsOffset);
  state.docsOffset = offset;
  await fetchDocs();
};

async function fetchDocs() {
  $("docOffset").value = String(state.docsOffset);
  await runAction("btnListDocs", "docsBox", async () => {
    const params = new URLSearchParams();
    const status = $("docStatus").value.trim();
    const source = $("docSource").value.trim();
    const { limit } = getPaginationValues("docLimit", "docOffset", 20, state.docsOffset);
    if (status) params.set("status", status);
    if (source) params.set("source", source);
    params.set("limit", String(limit));
    params.set("offset", String(state.docsOffset));
    return api(`/api/v1/docs?${params.toString()}`);
  });
}

$("btnDocsPrev").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("docLimit", "docOffset", 20, state.docsOffset);
  state.docsOffset = Math.max(0, state.docsOffset - limit);
  await fetchDocs();
};

$("btnDocsNext").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("docLimit", "docOffset", 20, state.docsOffset);
  state.docsOffset += limit;
  await fetchDocs();
};

$("btnDocsResetFilters").onclick = () => {
  $("docStatus").value = "";
  $("docSource").value = "";
  $("docLimit").value = "20";
  state.docsOffset = 0;
  $("docOffset").value = "0";
  $("docsBox").textContent = "文档筛选已重置";
};

$("btnReview").onclick = async () => {
  saveConfigFromUI();
  await runAction("btnReview", "reviewBox", async () => {
    const targetId = $("reviewDocId").value.trim();
    const reviewer = $("reviewerName").value.trim();
    if (!targetId || !reviewer) {
      return { ok: false, status: 0, body: "请填写 doc_id 与 reviewer" };
    }
    const payload = {
      target_id: targetId,
      reviewer,
      action: $("reviewAction").value,
    };
    return api("/api/v1/review/approve", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
  });
};

$("btnBulkReview").onclick = async () => {
  saveConfigFromUI();
  const reviewer = $("bulkReviewer").value.trim();
  const docIds = $("bulkDocIds").value.split(",").map((x) => x.trim()).filter(Boolean);
  if (!reviewer || docIds.length === 0) {
    $("reviewBox").textContent = "请填写 reviewer 与至少一个 doc_id";
    return;
  }
  const payload = {
    reviewer,
    action: $("bulkReviewAction").value,
    doc_ids: docIds,
  };
  const r = await api("/api/v1/review/bulk", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  $("reviewBox").textContent = pretty(r);
};

$("btnReviewStats").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/reviews/stats");
  $("reviewBox").textContent = pretty(r);
};

$("btnReviewTargetLogs").onclick = async () => {
  saveConfigFromUI();
  const docId = getManagedDocId();
  if (!docId) {
    $("reviewBox").textContent = "请填写 doc_id";
    return;
  }
  const r = await api(`/api/v1/reviews/${encodeURIComponent(docId)}?limit=20`);
  $("reviewBox").textContent = pretty(r);
};

function getManagedDocId() {
  return $("docManageId").value.trim() || $("reviewDocId").value.trim();
}

$("btnDocDetail").onclick = async () => {
  saveConfigFromUI();
  const docId = getManagedDocId();
  if (!docId) {
    $("docManageBox").textContent = "请填写 doc_id";
    return;
  }
  const r = await api(`/api/v1/docs/${encodeURIComponent(docId)}`);
  $("docManageBox").textContent = pretty(r);
};

$("btnDocArchive").onclick = async () => {
  saveConfigFromUI();
  const docId = getManagedDocId();
  if (!docId) {
    $("docManageBox").textContent = "请填写 doc_id";
    return;
  }
  const r = await api(`/api/v1/docs/${encodeURIComponent(docId)}/archive`, {
    method: "POST",
  });
  $("docManageBox").textContent = pretty(r);
};

$("btnDocDelete").onclick = async () => {
  saveConfigFromUI();
  const docId = getManagedDocId();
  if (!docId) {
    $("docManageBox").textContent = "请填写 doc_id";
    return;
  }
  const ok = window.confirm(`确认删除文档 ${docId} ？该操作不可恢复，且仅已归档文档可删除。`);
  if (!ok) {
    $("docManageBox").textContent = "已取消删除";
    return;
  }
  const r = await api(`/api/v1/docs/${encodeURIComponent(docId)}`, {
    method: "DELETE",
  });
  $("docManageBox").textContent = pretty(r);
};

$("btnFeedback").onclick = async () => {
  saveConfigFromUI();
  const traceId = $("feedbackTraceId").value.trim() || state.lastTraceId;
  if (!traceId) {
    $("feedbackBox").textContent = "请填写 trace_id（可先执行一次问答自动回填）";
    return;
  }
  const payload = {
    trace_id: traceId,
    type: $("feedbackType").value,
    comment: $("feedbackComment").value.trim() || undefined,
  };
  const r = await api("/api/v1/feedback", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  $("feedbackBox").textContent = pretty(r);
};

$("btnFeedbackLogs").onclick = async () => {
  saveConfigFromUI();
  const { offset } = getPaginationValues("feedbackLogLimit", "feedbackLogOffset", 20, state.feedbackLogsOffset);
  state.feedbackLogsOffset = offset;
  await fetchFeedbackLogs("btnFeedbackLogs");
};

async function fetchFeedbackLogs(triggerBtnId) {
  $("feedbackLogOffset").value = String(state.feedbackLogsOffset);
  const btnId = triggerBtnId || "btnFeedbackLogs";
  await runAction(btnId, "feedbackBox", async () => {
    const params = new URLSearchParams();
    const { limit } = getPaginationValues("feedbackLogLimit", "feedbackLogOffset", 20, state.feedbackLogsOffset);
    const traceId = $("feedbackLogTraceId").value.trim();
    const feedbackType = $("feedbackLogType").value.trim();
    params.set("limit", String(limit));
    params.set("offset", String(state.feedbackLogsOffset));
    if (traceId) params.set("trace_id", traceId);
    if (feedbackType) params.set("feedback_type", feedbackType);
    return api(`/api/v1/feedback/logs?${params.toString()}`);
  });
}

$("btnFeedbackLogsPrev").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("feedbackLogLimit", "feedbackLogOffset", 20, state.feedbackLogsOffset);
  state.feedbackLogsOffset = Math.max(0, state.feedbackLogsOffset - limit);
  await fetchFeedbackLogs("btnFeedbackLogsPrev");
};

$("btnFeedbackLogsNext").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("feedbackLogLimit", "feedbackLogOffset", 20, state.feedbackLogsOffset);
  state.feedbackLogsOffset += limit;
  await fetchFeedbackLogs("btnFeedbackLogsNext");
};

$("btnFeedbackLogsReset").onclick = () => {
  $("feedbackLogTraceId").value = "";
  $("feedbackLogType").value = "";
  $("feedbackLogLimit").value = "20";
  state.feedbackLogsOffset = 0;
  $("feedbackLogOffset").value = "0";
  $("feedbackBox").textContent = "反馈日志筛选已重置";
};

$("btnListTraces").onclick = async () => {
  saveConfigFromUI();
  const { offset } = getPaginationValues("traceLimit", "traceOffset", 20, state.traceOffset);
  state.traceOffset = offset;
  await fetchTraces("btnListTraces");
};

async function fetchTraces(triggerBtnId) {
  $("traceOffset").value = String(state.traceOffset);
  const btnId = triggerBtnId || "btnListTraces";
  await runAction(btnId, "traceBox", async () => {
    const params = new URLSearchParams();
    const { limit } = getPaginationValues("traceLimit", "traceOffset", 20, state.traceOffset);
    const source = $("traceSource").value.trim();
    const riskLevel = $("traceRiskLevel").value.trim();
    params.set("limit", String(limit));
    params.set("offset", String(state.traceOffset));
    if (source) params.set("source", source);
    if (riskLevel) params.set("risk_level", riskLevel);
    return api(`/api/v1/query/traces?${params.toString()}`);
  });
}

$("btnTracePrev").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("traceLimit", "traceOffset", 20, state.traceOffset);
  state.traceOffset = Math.max(0, state.traceOffset - limit);
  await fetchTraces("btnTracePrev");
};

$("btnTraceNext").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("traceLimit", "traceOffset", 20, state.traceOffset);
  state.traceOffset += limit;
  await fetchTraces("btnTraceNext");
};

$("btnTraceResetFilters").onclick = () => {
  $("traceSource").value = "";
  $("traceRiskLevel").value = "";
  $("traceLimit").value = "20";
  state.traceOffset = 0;
  $("traceOffset").value = "0";
  $("traceBox").textContent = "轨迹筛选已重置";
};

$("btnTraceDetail").onclick = async () => {
  saveConfigFromUI();
  const traceId = $("traceDetailId").value.trim();
  if (!traceId) {
    $("traceBox").textContent = "请填写 trace_id";
    return;
  }
  const r = await api(`/api/v1/query/traces/${encodeURIComponent(traceId)}`);
  $("traceBox").textContent = pretty(r);
};

$("btnSystemConfig").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/system/config");
  $("systemBox").textContent = pretty(r);
};

$("btnSystemDeps").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/system/dependencies");
  $("systemBox").textContent = pretty(r);
};

$("btnBacklog").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/system/backlog");
  $("systemBox").textContent = pretty(r);
};

$("btnAdminReset").onclick = async () => {
  saveConfigFromUI();
  const ok = window.confirm("确认清空当前演示数据并重置存储？");
  if (!ok) {
    $("systemBox").textContent = "已取消重置";
    return;
  }
  const r = await api("/api/v1/admin/reset", {
    method: "POST",
  });
  $("systemBox").textContent = pretty(r);
};

function buildPackageParams({ includeFormat = false } = {}) {
  const params = new URLSearchParams();
  const exclude = $("packageExclude").value.trim();
  const sampleLimit = $("packageSampleLimit").value.trim();
  const format = $("packageFormat").value.trim();
  if (includeFormat && format) params.set("format", format);
  if (exclude) params.append("exclude", exclude);
  if (sampleLimit) params.set("sample_limit", sampleLimit);
  return params.toString();
}

$("btnPackagePreview").onclick = async () => {
  saveConfigFromUI();
  const query = buildPackageParams();
  const suffix = query ? `?${query}` : "";
  const r = await api(`/api/v1/system/package/preview${suffix}`);
  $("packageBox").textContent = pretty(r);
};

$("btnPackageBuild").onclick = async () => {
  saveConfigFromUI();
  const query = buildPackageParams({ includeFormat: true });
  const suffix = query ? `?${query}` : "";
  const r = await api(`/api/v1/system/package${suffix}`);
  $("packageBox").textContent = pretty(r);
};

$("btnWeeklyReport").onclick = async () => {
  saveConfigFromUI();
  const params = new URLSearchParams();
  const days = $("reportDays").value.trim();
  const format = $("reportFormat").value.trim();
  const now = $("reportNow").value.trim();
  if (days) params.set("days", days);
  if (format) params.set("format", format);
  if (now) params.set("now", now);
  const r = await api(`/api/v1/reports/weekly?${params.toString()}`);
  $("reportBox").textContent = pretty(r);
};

$("btnExportSnapshot").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/export/snapshot");
  $("snapshotBox").textContent = pretty(r);
  if (r?.ok && r?.body) {
    $("snapshotJson").value = JSON.stringify(r.body, null, 2);
  }
};

$("btnImportSnapshot").onclick = async () => {
  saveConfigFromUI();
  const raw = $("snapshotJson").value.trim();
  if (!raw) {
    $("snapshotBox").textContent = "请先粘贴导入 JSON";
    return;
  }
  let payload;
  try {
    payload = JSON.parse(raw);
  } catch {
    $("snapshotBox").textContent = "JSON 格式错误";
    return;
  }
  const r = await api("/api/v1/import/snapshot", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  $("snapshotBox").textContent = pretty(r);
};

$("btnQueryRiskStats").onclick = async () => {
  saveConfigFromUI();
  const params = new URLSearchParams();
  const source = $("queryStatsSource").value.trim();
  if (source) params.set("source", source);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const r = await api(`/api/v1/query/stats${suffix}`);
  $("queryStatsBox").textContent = pretty(r);
};

$("btnQuerySources").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/query/sources");
  $("queryStatsBox").textContent = pretty(r);
};

$("btnQueryRiskLevels").onclick = async () => {
  saveConfigFromUI();
  const r = await api("/api/v1/query/risk-levels");
  $("queryStatsBox").textContent = pretty(r);
};

$("btnDashboard").onclick = async () => {
  saveConfigFromUI();
  const [overview, docsStats, reviewStats, feedbackStats, metricsTrend] = await Promise.all([
    api("/api/v1/metrics/overview"),
    api("/api/v1/stats/docs"),
    api("/api/v1/reviews/stats"),
    api("/api/v1/feedback/stats"),
    api("/api/v1/metrics/trend?limit=200"),
  ]);
  const dashboard = { overview, docsStats, reviewStats, feedbackStats, metricsTrend };
  const o = overview?.body || {};
  const docsBody = docsStats?.body || {};
  const reviewsBody = reviewStats?.body || {};
  const feedbackBody = feedbackStats?.body || {};
  const trendActions = Object.keys(metricsTrend?.body?.actions || {}).length;
  const summaryItems = [
    ["hit_rate", o.hit_rate ?? "-"],
    ["citation_rate", o.citation_rate ?? "-"],
    ["negative_feedback_rate", o.negative_feedback_rate ?? "-"],
    ["p95_latency_ms", o.p95_latency_ms ?? "-"],
    ["wau", o.wau ?? "-"],
    ["docs_count", docsBody.count ?? "-"],
    ["reviews_count", reviewsBody.count ?? "-"],
    ["feedback_count", feedbackBody.count ?? "-"],
    ["trend_actions", trendActions],
  ];
  $("dashboardSummary").innerHTML = `<div class="metric-chips">${summaryItems
    .map(([k, v]) => `<span class="metric-chip"><strong>${k}</strong>: ${v}</span>`)
    .join("")}</div>`;
  $("dashboardBox").textContent = pretty(dashboard);
};

$("btnFeedbackStatus").onclick = async () => {
  saveConfigFromUI();
  const traceId = $("feedbackManageTraceId").value.trim();
  if (!traceId) {
    $("feedbackManageBox").textContent = "请填写 trace_id";
    return;
  }
  const payload = {
    trace_id: traceId,
    status: $("feedbackManageStatus").value,
  };
  const r = await api("/api/v1/feedback/status", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!r?.ok) {
    $("feedbackManageBox").textContent = pretty(r);
    return;
  }
  const stats = await api(`/api/v1/feedback/stats?trace_id=${encodeURIComponent(traceId)}`);
  const combined = {
    status_update: r,
    stats_refreshed: stats,
  };
  $("feedbackManageBox").textContent = pretty(combined);
};

$("btnFeedbackStats").onclick = async () => {
  saveConfigFromUI();
  const params = new URLSearchParams();
  const traceId = $("feedbackManageTraceId").value.trim();
  if (traceId) params.set("trace_id", traceId);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const r = await api(`/api/v1/feedback/stats${suffix}`);
  $("feedbackManageBox").textContent = pretty(r);
};

$("btnAuditLogs").onclick = async () => {
  saveConfigFromUI();
  const { offset } = getPaginationValues("auditLimit", "auditOffset", 20, state.auditOffset);
  state.auditOffset = offset;
  await fetchAuditLogs();
};

async function fetchAuditLogs() {
  $("auditOffset").value = String(state.auditOffset);
  const params = new URLSearchParams();
  const action = $("auditAction").value.trim();
  const fromTime = $("auditFromTime").value.trim();
  const toTime = $("auditToTime").value.trim();
  const { limit } = getPaginationValues("auditLimit", "auditOffset", 20, state.auditOffset);
  if (action) params.set("action", action);
  if (fromTime) params.set("from_time", fromTime);
  if (toTime) params.set("to_time", toTime);
  params.set("limit", String(limit));
  params.set("offset", String(state.auditOffset));
  const r = await api(`/api/v1/audit?${params.toString()}`);
  $("auditBox").textContent = pretty(r);
}

$("btnAuditPrev").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("auditLimit", "auditOffset", 20, state.auditOffset);
  state.auditOffset = Math.max(0, state.auditOffset - limit);
  await fetchAuditLogs();
};

$("btnAuditNext").onclick = async () => {
  saveConfigFromUI();
  const { limit } = getPaginationValues("auditLimit", "auditOffset", 20, state.auditOffset);
  state.auditOffset += limit;
  await fetchAuditLogs();
};

$("btnAuditResetFilters").onclick = () => {
  $("auditAction").value = "";
  $("auditFromTime").value = "";
  $("auditToTime").value = "";
  $("auditLimit").value = "20";
  state.auditOffset = 0;
  $("auditOffset").value = "0";
  $("auditBox").textContent = "审计筛选已重置";
};

function bindQueryShortcut(id) {
  $(id).addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    const key = String(event.key || "").toLowerCase();
    if ((event.ctrlKey || event.metaKey) && key === "enter") {
      event.preventDefault();
      $("btnQuery").click();
    }
  });
}

bindQueryShortcut("queryText");
bindQueryShortcut("querySource");

window.addEventListener("hashchange", enforceRoutePermission);
syncConfigToUI();
enforceRoutePermission();
$("btnHealth").click();
