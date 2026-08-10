const views = {
  project: {
    title: "先建立一个内容项目",
    summary: "项目是整条内容工作流的容器。创建后，页面会记住它，方便你继续下一步。",
  },
  knowledge: {
    title: "给内容准备可靠的知识",
    summary: "上传本地资料并标注适用对象，让每条健康信息都有来源可查。",
  },
  topic: {
    title: "从证据中找到合适的主题",
    summary: "提供关键词，工作流会生成候选方向，并等待你做出选择。",
  },
  review: {
    title: "让人做最后的判断",
    summary: "在发布前检查表达、风险提醒与引用依据，可以批准，也可以带着反馈退回。",
  },
  outputs: {
    title: "把草稿适配到不同渠道",
    summary: "同一份批准草稿会生成小红书、微信文章和三张内容卡片计划。",
  },
  export: {
    title: "交付一份可追踪的发布包",
    summary: "下载渠道文件、引用记录和版本清单，完整保留内容依据。",
  },
};

function switchView(viewName) {
  const view = views[viewName];
  if (!view) return;

  document.querySelectorAll(".nav-step").forEach((button) => {
    const active = button.dataset.view === viewName;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  document.querySelectorAll(".view-panel").forEach((panel) => {
    panel.classList.toggle("is-active", panel.id === `view-${viewName}`);
  });
  document.querySelector("#pageTitle").textContent = view.title;
  document.querySelector("#pageSummary").textContent = view.summary;
}

function showFeedback(message, type) {
  const feedback = document.querySelector("#projectFeedback");
  feedback.textContent = message;
  feedback.className = `feedback is-${type}`;
  feedback.hidden = false;
}

function showProject(project) {
  const chip = document.querySelector("#projectChip");
  document.querySelector("#projectChipTitle").textContent = project.title;
  chip.hidden = false;
  localStorage.setItem("petContentProject", JSON.stringify(project));
}

async function checkApi() {
  const dot = document.querySelector("#apiStatusDot");
  const text = document.querySelector("#apiStatusText");
  try {
    const response = await fetch("/api/v1/health");
    if (!response.ok) throw new Error("health check failed");
    dot.classList.add("is-online");
    text.textContent = "服务连接正常";
  } catch {
    dot.classList.add("is-offline");
    text.textContent = "服务暂时不可用";
  }
}

async function createProject(event) {
  event.preventDefault();
  const button = document.querySelector("#createProjectButton");
  const title = document.querySelector("#projectTitle").value.trim();
  if (!title) return;

  button.disabled = true;
  button.textContent = "正在创建";
  try {
    const response = await fetch("/api/v1/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "项目创建失败");
    showProject(data);
    showFeedback("项目已创建。你可以继续准备知识资料。", "success");
  } catch (error) {
    showFeedback(error.message || "项目创建失败，请稍后重试。", "error");
  } finally {
    button.disabled = false;
    button.textContent = "创建项目";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-step").forEach((button) => {
    button.addEventListener("click", () => switchView(button.dataset.view));
  });
  document.querySelector("#projectForm").addEventListener("submit", createProject);

  const savedProject = localStorage.getItem("petContentProject");
  if (savedProject) {
    try {
      showProject(JSON.parse(savedProject));
    } catch {
      localStorage.removeItem("petContentProject");
    }
  }
  checkApi();
});
