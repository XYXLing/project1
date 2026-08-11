const API = "/api/v1";
const STORAGE_KEY = "petContentProject";

const state = {
  project: null,
  documents: [],
  workflow: null,
  review: null,
  citations: [],
  drafts: [],
  artifacts: [],
  activeArtifactId: null,
};

const views = {
  project: ["先建立一个内容项目", "项目是整条内容工作流的容器。创建后，页面会记住它，方便你继续下一步。"],
  knowledge: ["给内容准备可靠的知识", "上传本地资料并标注适用对象，让每条健康信息都有来源可查。"],
  topic: ["从证据中找到合适的主题", "提供关键词，工作流会生成候选方向，并等待你做出选择。"],
  review: ["让人做最后的判断", "在发布前检查表达、风险提醒与引用依据，可以批准，也可以带着反馈退回。"],
  outputs: ["把草稿适配到不同渠道", "同一份批准草稿会生成小红书、微信文章和三张内容卡片计划。"],
  export: ["交付一份可追踪的发布包", "下载渠道文件、引用记录和版本清单，完整保留内容依据。"],
};

const artifactLabels = {
  xiaohongshu: "小红书文案",
  wechat: "微信文章",
  card_plan: "卡片计划",
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API}${path}`, options);
  if (!response.ok) {
    let message = `请求失败（${response.status}）`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((item) => item.msg).join("；");
    } catch {
      // Keep the status-based fallback when the server did not return JSON.
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) return null;
  const contentType = response.headers.get("content-type") || "";
  return contentType.includes("application/json") ? response.json() : response.text();
}

function switchView(viewName) {
  if (!views[viewName]) return;
  document.querySelectorAll(".nav-step").forEach((button) => {
    const active = button.dataset.view === viewName;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  document.querySelectorAll(".view-panel").forEach((panel) => {
    panel.classList.toggle("is-active", panel.id === `view-${viewName}`);
  });
  document.querySelector("#pageTitle").textContent = views[viewName][0];
  document.querySelector("#pageSummary").textContent = views[viewName][1];
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function showFeedback(id, message, type = "success") {
  const element = document.querySelector(`#${id}`);
  element.textContent = message;
  element.className = `feedback is-${type}`;
  element.hidden = false;
}

function hideFeedback(id) {
  document.querySelector(`#${id}`).hidden = true;
}

function showToast(message, type = "success") {
  const toast = document.querySelector("#toast");
  toast.textContent = message;
  toast.className = `toast is-${type}`;
  toast.hidden = false;
  window.clearTimeout(showToast.timeoutId);
  showToast.timeoutId = window.setTimeout(() => { toast.hidden = true; }, 3600);
}

function setButtonBusy(button, busy, busyLabel) {
  if (busy) {
    button.dataset.originalLabel = button.textContent;
    button.textContent = busyLabel;
    button.disabled = true;
    button.classList.add("is-loading");
  } else {
    button.textContent = button.dataset.originalLabel || button.textContent;
    button.disabled = false;
    button.classList.remove("is-loading");
  }
}

function saveProject(project) {
  state.project = project;
  localStorage.setItem(STORAGE_KEY, JSON.stringify({ id: project.id }));
  const chip = document.querySelector("#projectChip");
  document.querySelector("#projectChipTitle").textContent = project.title;
  chip.hidden = false;
  updateStepStates();
}

function clearProject() {
  localStorage.removeItem(STORAGE_KEY);
  window.location.reload();
}

function updateStepStates() {
  const completed = {
    project: Boolean(state.project),
    knowledge: state.documents.length > 0,
    topic: Boolean(state.workflow?.selected_topic),
    review: state.workflow?.status === "completed",
    outputs: state.artifacts.some((item) => artifactLabels[item.artifact_type]),
    export: state.artifacts.some((item) => item.artifact_type === "export_zip"),
  };
  document.querySelectorAll(".nav-step").forEach((button) => {
    button.classList.toggle("is-complete", Boolean(completed[button.dataset.view]));
  });
}

async function checkApi() {
  const dot = document.querySelector("#apiStatusDot");
  const text = document.querySelector("#apiStatusText");
  try {
    await apiRequest("/health");
    dot.className = "status-dot is-online";
    text.textContent = "服务连接正常";
  } catch {
    dot.className = "status-dot is-offline";
    text.textContent = "服务暂时不可用";
  }
}

async function createProject(event) {
  event.preventDefault();
  hideFeedback("projectFeedback");
  const button = document.querySelector("#createProjectButton");
  const title = document.querySelector("#projectTitle").value.trim();
  if (!title) return;
  setButtonBusy(button, true, "正在创建…");
  try {
    const project = await apiRequest("/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    });
    saveProject(project);
    showFeedback(
      "projectFeedback",
      "项目已创建。可以直接开始工作流，也可以选择补充知识资料。",
      "success",
    );
    showToast("项目已创建，可以直接开始工作流");
  } catch (error) {
    showFeedback("projectFeedback", error.message, "error");
  } finally {
    setButtonBusy(button, false);
  }
}

async function restoreProject() {
  const stored = localStorage.getItem(STORAGE_KEY);
  if (!stored) return;
  try {
    const { id } = JSON.parse(stored);
    if (!id) return;
    const project = await apiRequest(`/projects/${id}`);
    saveProject(project);
  } catch {
    localStorage.removeItem(STORAGE_KEY);
  }
}

async function loadDocuments() {
  const container = document.querySelector("#knowledgeDocuments");
  container.innerHTML = '<div class="empty-compact">正在加载知识文档…</div>';
  try {
    state.documents = await apiRequest("/knowledge/documents");
    renderDocuments();
  } catch (error) {
    container.innerHTML = `<div class="empty-compact is-error">${escapeHtml(error.message)}</div>`;
  }
  updateStepStates();
}

function renderDocuments() {
  const container = document.querySelector("#knowledgeDocuments");
  if (!state.documents.length) {
    container.innerHTML = '<div class="empty-compact">知识库还是空的，请上传第一份资料。</div>';
    return;
  }
  const species = { cat: "猫", dog: "狗" };
  const lifeStage = { young: "幼年", adult: "成年", senior: "老年" };
  container.innerHTML = state.documents.slice().reverse().map((document) => `
    <article class="document-item">
      <div><span>${escapeHtml(species[document.species])} · ${escapeHtml(lifeStage[document.life_stage])}</span><h4>${escapeHtml(document.title)}</h4><p>${escapeHtml(document.source_name)}</p></div>
      <time>${new Date(document.created_at).toLocaleDateString("zh-CN")}</time>
    </article>
  `).join("");
}

async function uploadKnowledge(event) {
  event.preventDefault();
  const form = event.currentTarget;
  if (!state.project) {
    showFeedback("knowledgeFeedback", "请先创建项目。", "error");
    return;
  }
  hideFeedback("knowledgeFeedback");
  const button = document.querySelector("#uploadKnowledgeButton");
  const formData = new FormData(form);
  setButtonBusy(button, true, "正在上传并建立索引…");
  try {
    const documentRecord = await apiRequest("/knowledge/documents", { method: "POST", body: formData });
    state.documents.push(documentRecord);
    renderDocuments();
    form.reset();
    resetFileDrop();
    showFeedback("knowledgeFeedback", "文档已入库并完成分段索引。", "success");
    updateStepStates();
    showToast("知识文档上传成功");
  } catch (error) {
    showFeedback("knowledgeFeedback", error.message, "error");
  } finally {
    setButtonBusy(button, false);
  }
}

function updateFileDrop() {
  const file = document.querySelector("#knowledgeFile").files[0];
  if (!file) return resetFileDrop();
  document.querySelector("#fileDrop").classList.add("has-file");
  document.querySelector("#fileDropTitle").textContent = file.name;
  document.querySelector("#fileDropHint").textContent = `${Math.max(1, Math.round(file.size / 1024))} KB · 准备上传`;
  if (!document.querySelector("#knowledgeTitleInput").value) {
    document.querySelector("#knowledgeTitleInput").value = file.name.replace(/\.(md|txt)$/i, "");
  }
}

function resetFileDrop() {
  document.querySelector("#fileDrop").classList.remove("has-file");
  document.querySelector("#fileDropTitle").textContent = "选择 Markdown 或 TXT 文件";
  document.querySelector("#fileDropHint").textContent = "文件使用 UTF-8 编码，单次上传一份资料";
}

function parseSeedTerms(value) {
  return [...new Set(value.split(/[,，、]/).map((item) => item.trim()).filter(Boolean))].slice(0, 10);
}

async function startWorkflow(event) {
  event.preventDefault();
  if (!state.project) {
    showFeedback("workflowFeedback", "请先创建项目。", "error");
    return;
  }
  const seedTerms = parseSeedTerms(document.querySelector("#seedTerms").value);
  if (!seedTerms.length) {
    showFeedback("workflowFeedback", "请至少输入一个主题关键词。", "error");
    return;
  }
  hideFeedback("workflowFeedback");
  const button = document.querySelector("#startWorkflowButton");
  setButtonBusy(button, true, "正在生成主题…");
  try {
    state.workflow = await apiRequest(`/projects/${state.project.id}/workflow/start`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        species: document.querySelector("#workflowSpecies").value,
        life_stage: document.querySelector("#workflowLifeStage").value,
        seed_terms: seedTerms,
      }),
    });
    renderWorkflow();
    showFeedback("workflowFeedback", "候选主题已生成，请选择一个继续。", "success");
  } catch (error) {
    showFeedback("workflowFeedback", error.message, "error");
    if (error.status === 409) await loadWorkflow();
  } finally {
    setButtonBusy(button, false);
  }
}

async function loadWorkflow() {
  if (!state.project) return;
  try {
    state.workflow = await apiRequest(`/projects/${state.project.id}/workflow`);
    renderWorkflow();
    if (["waiting_review", "completed"].includes(state.workflow.status) && state.workflow.review_task_id) await loadReview();
    if (state.workflow.status === "completed") await loadCompletedContent();
  } catch (error) {
    if (error.status !== 404) showToast(error.message, "error");
  }
}

function renderWorkflow() {
  if (!state.workflow) return;
  const container = document.querySelector("#topicCandidates");
  const candidates = state.workflow.topic_candidates || [];
  if (state.workflow.status === "waiting_topic" && candidates.length) {
    container.innerHTML = candidates.map((topic, index) => `
      <article class="topic-option">
        <span>候选 ${String(index + 1).padStart(2, "0")}</span>
        <h3>${escapeHtml(topic.title)}</h3>
        <p>${escapeHtml(topic.reason)}</p>
        <button class="button button-secondary select-topic-button" type="button" data-topic-id="${escapeHtml(topic.id)}">选择这个主题</button>
      </article>
    `).join("");
    container.querySelectorAll(".select-topic-button").forEach((button) => button.addEventListener("click", selectTopic));
  } else if (state.workflow.selected_topic) {
    container.innerHTML = `<div class="selected-topic"><span>已选择主题</span><h3>${escapeHtml(state.workflow.selected_topic.title)}</h3><p>工作流状态：${escapeHtml(workflowStatusText(state.workflow.status))}</p></div>`;
  }
  document.querySelector("#workflowForm").classList.toggle("is-locked", Boolean(state.workflow));
  document.querySelectorAll("#workflowForm input, #workflowForm select, #workflowForm button").forEach((field) => { field.disabled = Boolean(state.workflow); });
  if (state.workflow.status === "failed") showFeedback("workflowFeedback", state.workflow.last_error || "工作流执行失败。", "error");
  updateStepStates();
}

function workflowStatusText(status) {
  return {
    running: "处理中",
    waiting_topic: "等待选择主题",
    waiting_review: "等待人工审核",
    completed: "已完成",
    failed: "执行失败",
  }[status] || status;
}

async function selectTopic(event) {
  const button = event.currentTarget;
  setButtonBusy(button, true, "正在检索并生成草稿…");
  try {
    state.workflow = await apiRequest(`/projects/${state.project.id}/topic/select`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic_id: button.dataset.topicId }),
    });
    renderWorkflow();
    await loadReview();
    switchView("review");
    showToast("草稿已生成，等待你的审核");
  } catch (error) {
    showFeedback("workflowFeedback", error.message, "error");
    setButtonBusy(button, false);
  }
}

async function loadReview() {
  const reviewId = state.workflow?.review_task_id;
  if (!reviewId) return;
  try {
    const [review, drafts] = await Promise.all([
      apiRequest(`/reviews/${reviewId}`),
      apiRequest(`/projects/${state.project.id}/drafts`),
    ]);
    state.review = review;
    state.drafts = drafts;
    const draftVersion = drafts.find((item) => item.id === review.draft_version_id);
    state.citations = draftVersion?.citations || [];
    renderReview();
  } catch (error) {
    showFeedback("reviewFeedback", error.message, "error");
  }
}

function listHtml(items) {
  return `<ul>${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`;
}

function renderReview() {
  if (!state.review) return;
  const draft = state.review.draft;
  document.querySelector("#reviewEmpty").hidden = true;
  document.querySelector("#reviewContent").hidden = false;
  const status = document.querySelector("#reviewStatus");
  status.textContent = {
    pending: "等待审核",
    approved: "已批准",
    rejected: "已退回",
  }[state.review.status] || state.review.status;
  status.className = `state-badge is-${state.review.status}`;
  document.querySelector("#reviewActions").hidden = state.review.status !== "pending";
  document.querySelector("#rejectForm").hidden = true;
  document.querySelector("#draftPreview").innerHTML = `
    <div class="draft-meta"><span>${draft.target_species === "cat" ? "猫" : "狗"} · ${escapeHtml(draft.life_stage)}</span><span class="risk-${escapeHtml(draft.risk_level)}">${draft.risk_level === "high" ? "高风险提示" : "一般风险"}</span></div>
    <h2>${escapeHtml(draft.title)}</h2><p class="draft-summary">${escapeHtml(draft.summary)}</p>
    <h3>问题概述</h3><p>${escapeHtml(draft.problem_overview)}</p>
    <h3>可能情况</h3>${listHtml(draft.possible_causes)}
    <h3>观察清单</h3>${listHtml(draft.checklist)}
    <h3>需要联系兽医的信号</h3>${listHtml(draft.seek_vet_signals)}
    <h3>常见误区</h3>${listHtml(draft.common_mistakes)}
    <p>${escapeHtml(draft.conclusion)}</p><p class="disclaimer">${escapeHtml(draft.disclaimer)}</p>
  `;
  const citations = document.querySelector("#citationList");
  citations.innerHTML = state.citations.length ? state.citations.map((citation, index) => `
    <article class="citation-item"><span>引用 ${index + 1}</span><h4>${escapeHtml(citation.document_title)}</h4><p>${escapeHtml(citation.excerpt)}</p><small>${escapeHtml(citation.source_name)} · ${escapeHtml(citation.source_location)}</small></article>
  `).join("") : '<div class="empty-compact is-error">没有找到引用记录，请不要批准这份草稿。</div>';
}

async function approveReview() {
  if (!state.review) return;
  const button = document.querySelector("#approveButton");
  setButtonBusy(button, true, "正在批准并生成产物…");
  hideFeedback("reviewFeedback");
  try {
    state.workflow = await apiRequest(`/reviews/${state.review.id}/approve`, { method: "POST" });
    await loadCompletedContent();
    document.querySelector("#reviewStatus").textContent = "已批准";
    document.querySelector("#reviewStatus").className = "state-badge is-approved";
    switchView("outputs");
    showToast("审核通过，三类渠道产物已生成");
  } catch (error) {
    showFeedback("reviewFeedback", error.message, "error");
  } finally {
    setButtonBusy(button, false);
  }
}

async function rejectReview(event) {
  event.preventDefault();
  if (!state.review) return;
  const button = event.currentTarget.querySelector('button[type="submit"]');
  setButtonBusy(button, true, "正在退回并重新生成…");
  hideFeedback("reviewFeedback");
  try {
    state.workflow = await apiRequest(`/reviews/${state.review.id}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rejection_type: document.querySelector("#rejectionType").value,
        feedback: document.querySelector("#rejectionFeedback").value.trim(),
      }),
    });
    document.querySelector("#rejectForm").hidden = true;
    await loadReview();
    showToast("草稿已按反馈重新生成");
  } catch (error) {
    showFeedback("reviewFeedback", error.message, "error");
  } finally {
    setButtonBusy(button, false);
  }
}

async function loadCompletedContent() {
  if (!state.project) return;
  try {
    const [drafts, artifacts] = await Promise.all([
      apiRequest(`/projects/${state.project.id}/drafts`),
      apiRequest(`/projects/${state.project.id}/artifacts`),
    ]);
    state.drafts = drafts;
    state.artifacts = artifacts;
    renderOutputs();
    renderExport();
    updateStepStates();
  } catch (error) {
    showToast(error.message, "error");
  }
}

function renderOutputs() {
  const channelArtifacts = state.artifacts.filter((item) => artifactLabels[item.artifact_type]);
  document.querySelector("#outputsEmpty").hidden = channelArtifacts.length > 0;
  document.querySelector("#outputsContent").hidden = channelArtifacts.length === 0;
  if (!channelArtifacts.length) return;
  const tabs = document.querySelector("#outputTabs");
  tabs.innerHTML = channelArtifacts.map((artifact, index) => `
    <button type="button" role="tab" class="output-tab ${index === 0 ? "is-active" : ""}" data-artifact-id="${escapeHtml(artifact.id)}" aria-selected="${index === 0}">${escapeHtml(artifactLabels[artifact.artifact_type])}</button>
  `).join("");
  tabs.querySelectorAll(".output-tab").forEach((button) => button.addEventListener("click", () => selectArtifact(button.dataset.artifactId)));
  selectArtifact(state.activeArtifactId && channelArtifacts.some((item) => item.id === state.activeArtifactId) ? state.activeArtifactId : channelArtifacts[0].id);
}

async function selectArtifact(artifactId) {
  state.activeArtifactId = artifactId;
  document.querySelectorAll(".output-tab").forEach((button) => {
    const active = button.dataset.artifactId === artifactId;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", String(active));
  });
  const preview = document.querySelector("#outputPreview");
  preview.innerHTML = '<div class="empty-compact">正在读取产物…</div>';
  const artifact = state.artifacts.find((item) => item.id === artifactId);
  if (!artifact) return;
  try {
    const content = await apiRequest(`/projects/${state.project.id}/artifacts/${artifact.id}/content`);
    if (artifact.artifact_type === "xiaohongshu") {
      preview.innerHTML = `<pre class="xhs-copy">${escapeHtml(content)}</pre>`;
    } else if (artifact.artifact_type === "wechat") {
      preview.innerHTML = '<iframe class="wechat-frame" title="微信文章预览" sandbox></iframe>';
      preview.querySelector("iframe").srcdoc = content;
    } else {
      renderCardPlan(preview, content);
    }
  } catch (error) {
    preview.innerHTML = `<div class="empty-compact is-error">${escapeHtml(error.message)}</div>`;
  }
}

function renderCardPlan(container, content) {
  const plan = typeof content === "string" ? JSON.parse(content) : content;
  container.innerHTML = `<div class="card-plan">${plan.cards.map((card) => `
    <article><span>0${escapeHtml(card.order)}</span><small>${card.is_cover ? "封面" : "内容卡片"}</small><h3>${escapeHtml(card.title)}</h3><p>${escapeHtml(card.body)}</p></article>
  `).join("")}</div>`;
}

function renderExport() {
  const ready = state.artifacts.some((item) => artifactLabels[item.artifact_type]);
  document.querySelector("#downloadExportButton").disabled = !ready;
  document.querySelector("#exportStatusTitle").textContent = ready ? "发布材料已准备好" : "等待审核通过";
  document.querySelector("#exportStatusText").textContent = ready ? "点击下载后，系统会即时生成包含内容、引用和版本清单的 ZIP。" : "完成前面的步骤后，即可下载版本明确、引用可追踪的发布包。";
}

async function downloadExport() {
  if (!state.project) return;
  const button = document.querySelector("#downloadExportButton");
  setButtonBusy(button, true, "正在打包…");
  hideFeedback("exportFeedback");
  try {
    const response = await fetch(`${API}/projects/${state.project.id}/export`, { method: "POST" });
    if (!response.ok) {
      const body = await response.json();
      throw new Error(body.detail || "导出失败");
    }
    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const filename = match?.[1] || `export-${state.project.id}.zip`;
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
    await loadCompletedContent();
    showFeedback("exportFeedback", "ZIP 已生成并开始下载。", "success");
  } catch (error) {
    showFeedback("exportFeedback", error.message, "error");
  } finally {
    setButtonBusy(button, false);
  }
}

function bindEvents() {
  document.querySelectorAll(".nav-step").forEach((button) => button.addEventListener("click", () => switchView(button.dataset.view)));
  document.querySelector("#projectForm").addEventListener("submit", createProject);
  document.querySelector("#newProjectButton").addEventListener("click", clearProject);
  document.querySelector("#addKnowledgeButton").addEventListener("click", () => switchView("knowledge"));
  document.querySelector("#startTopicFromProject").addEventListener("click", () => switchView("topic"));
  document.querySelector("#knowledgeForm").addEventListener("submit", uploadKnowledge);
  document.querySelector("#knowledgeFile").addEventListener("change", updateFileDrop);
  document.querySelector("#refreshDocumentsButton").addEventListener("click", loadDocuments);
  document.querySelector("#workflowForm").addEventListener("submit", startWorkflow);
  document.querySelector("#approveButton").addEventListener("click", approveReview);
  document.querySelector("#openRejectButton").addEventListener("click", () => { document.querySelector("#rejectForm").hidden = false; });
  document.querySelector("#cancelRejectButton").addEventListener("click", () => { document.querySelector("#rejectForm").hidden = true; });
  document.querySelector("#rejectForm").addEventListener("submit", rejectReview);
  document.querySelector("#downloadExportButton").addEventListener("click", downloadExport);
}

async function initialize() {
  bindEvents();
  const provider = window.APP_CONFIG?.llmProvider || "fake";
  document.querySelector("#providerLabel").textContent = `Provider · ${provider}`;
  document.querySelector("#footerProvider").textContent = provider;
  await checkApi();
  await restoreProject();
  await loadDocuments();
  if (state.project) await loadWorkflow();
  updateStepStates();
}

document.addEventListener("DOMContentLoaded", initialize);
