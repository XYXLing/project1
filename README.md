# Pet Content Platform

面向初学者逐步构建的宠物内容智能运营平台。当前完成 FastAPI、SQLite、本地知识库、离线 Fake AI Provider、可选 Doubao Provider、LangGraph 人工审核工作流、完整管理页面，以及审核后多渠道内容生成和 ZIP 导出。

当前仍然不需要 LLM API Key。项目使用确定性的 `FakeAIProvider`，便于先验证完整业务链路和自动化测试。

## 环境安装

项目使用 Python 3.11 和虚拟环境：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

如果 PowerShell 阻止激活脚本，可在当前终端临时执行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 启动服务

首次启动或代码更新后，先升级数据库：

```powershell
alembic upgrade head
uvicorn app.main:app --reload
```

- 健康检查：`GET http://127.0.0.1:8000/api/v1/health`
- 管理页面：`http://127.0.0.1:8000/ui`
- Swagger 文档：`http://127.0.0.1:8000/docs`

## 管理页面

打开 `http://127.0.0.1:8000/ui` 后，可以在同一个页面完成整条内容流程：

1. 创建并记住当前内容项目；这一步不要求先上传知识。
2. 如有资料，点击“添加知识资料”上传 Markdown 或 TXT 文档，知识库可在多个项目间复用。
3. 选择物种、生命阶段和关键词，启动 LangGraph 工作流。
4. 从候选主题中选择一个方向；没有匹配证据时，系统会在检索阶段提示补充知识。
5. 查看结构化草稿和真实引用，批准或按表达/事实问题退回。
6. 预览小红书文本、微信 HTML 和三张卡片计划。
7. 下载包含渠道内容、引用和清单的 ZIP。当前阶段不会生成 PNG/JPG 图片。

页面刷新后会根据本地保存的项目 ID 从后端恢复工作流状态。桌面端使用侧栏导航，移动端自动切换为横向步骤导航。页面显示当前 Provider；默认 `fake` 不产生 API 费用，切换 `doubao` 后生成步骤会调用真实模型。

## 核心使用流程

### 1. 创建项目

```http
POST /api/v1/projects
Content-Type: application/json

{
  "title": "猫咪呕吐科普内容"
}
```

项目查询：`GET /api/v1/projects/{project_id}`。

### 2. 上传本地知识文档

```http
POST /api/v1/knowledge/documents
Content-Type: multipart/form-data
```

表单字段包括 `file`、`title`、`species`、`life_stage` 和 `source_name`。当前只接受 UTF-8 编码的 `.md` 和 `.txt` 文件。

- `species`：`cat` 或 `dog`
- `life_stage`：`young`、`adult` 或 `senior`
- 文档列表：`GET /api/v1/knowledge/documents`

原始文件保存到 `data/knowledge/`，内容按段落切分后写入 SQLite，并通过关键词重合度检索。

### 3. 启动工作流并选择主题

```http
POST /api/v1/projects/{project_id}/workflow/start

{
  "species": "cat",
  "life_stage": "adult",
  "seed_terms": ["呕吐"]
}
```

工作流生成候选主题后，在 `wait_for_topic_selection` 暂停。使用候选主题 ID 恢复：

```http
POST /api/v1/projects/{project_id}/topic/select

{
  "topic_id": "候选主题 ID"
}
```

### 4. 人工审核

草稿生成后，工作流在 `wait_for_review` 暂停：

```http
POST /api/v1/reviews/{review_id}/approve
```

也可以退回修改：

```http
POST /api/v1/reviews/{review_id}/reject

{
  "rejection_type": "expression",
  "feedback": "表达需要更容易理解"
}
```

- `expression`：保留原知识证据，重新生成文案。
- `fact`：重新检索知识证据，再生成文案。

### 5. 查看草稿、产物并导出

审核通过后，工作流自动生成：

- `xiaohongshu.txt`：小红书文案、话题标签和免责声明。
- `wechat.html`：带引用来源的微信公众号 HTML，动态内容自动转义。
- `card-plan.json`：固定三张卡片的内容计划。

相关接口：

```http
GET  /api/v1/projects/{project_id}/drafts
GET  /api/v1/projects/{project_id}/artifacts
POST /api/v1/projects/{project_id}/export
```

导出的 ZIP 还包含 `citations.json` 和 `manifest.json`，可以追踪草稿使用的真实知识片段。生成文件位于 `data/generated/`，ZIP 位于 `data/exports/`，这些运行时文件不会提交到 Git。

## Fake AI Provider

`AIProvider` 定义选题、结构化草稿、小红书文案和卡片计划的统一异步接口。默认 `FakeAIProvider` 完全离线、相同输入返回相同输出，并支持成功、证据不足和首次失败等测试模式。

`AIProvider` 定义选题、结构化草稿、小红书文案和卡片计划的统一异步接口。`FakeAIProvider` 用于离线开发和自动化测试；`DoubaoAIProvider` 使用火山方舟 OpenAI 兼容 Responses API。两者都接收同样的本地 RAG 证据，因此知识检索、引用、安全校验、审核、产物和导出流程不需要重写。

豆包 Provider 的 RAG 提示词位于 `app/prompts/`，会把真实 `chunk_id`、知识片段内容、物种和生命阶段传给模型；模型返回后，`ContentService` 和 `validate_draft()` 会再次检查免责声明、引用 ID 和安全表达。

默认配置仍是离线模式：

```env
LLM_PROVIDER=fake
```

确认真实 API 可用后，在本地 `.env` 中切换：

```env
LLM_PROVIDER=doubao
DOUBAO_MODEL=doubao-seed-2-0-pro-260215
DOUBAO_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
```

同时确保当前终端存在 `DOUBAO_API_KEY`。不要把真实 Key 写入 Git 仓库。

## 豆包 API 可行性测试

项目提供独立的、可选的豆包 Responses API 连通性检查。它不会替换默认的离线 `FakeAIProvider`，也不会把 API Key 写入代码。

```powershell
python -m pip install -e ".[llm]"
$env:DOUBAO_API_KEY = "你的豆包 API Key"
$env:DOUBAO_MODEL = "doubao-seed-2-0-pro-260215"
python scripts/test_doubao_api.py
```

如果还要测试多模态图片输入：

```powershell
python scripts/test_doubao_api.py --image-url "https://ark-project.tos-cn-beijing.volces.com/doc_image/ark_demo_img_1.png"
```

成功时会输出 `豆包 API 调用成功` 和模型返回文本；失败时只显示错误原因，不会打印 API Key。自动化测试使用模拟 SDK，不会产生真实 API 费用。

## 测试和代码检查

```powershell
pytest
ruff check .
ruff format --check .
alembic check
```
