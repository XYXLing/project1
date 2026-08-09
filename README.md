# Pet Content Platform

面向初学者逐步构建的宠物内容智能运营平台。当前完成阶段五：FastAPI、SQLite、本地知识库、离线 Fake AI Provider，以及可挂起和恢复的 LangGraph 人工审核工作流。

## 环境安装

项目使用 Python 3.11 和虚拟环境：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

如果 PowerShell 阻止激活脚本，可临时执行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 启动服务

首次启动前创建或升级数据库：

```powershell
alembic upgrade head
```

然后启动 API：

```powershell
uvicorn app.main:app --reload
```

健康检查接口：`GET http://127.0.0.1:8000/api/v1/health`

API 文档：`http://127.0.0.1:8000/docs`

## 阶段二接口

创建内容项目：

```http
POST /api/v1/projects
Content-Type: application/json

{
  "title": "猫咪呕吐科普内容"
}
```

根据 ID 查询项目：

```http
GET /api/v1/projects/{project_id}
```

开发数据库保存在 `data/app.db`，该文件不会提交到 Git。

## 阶段三知识库

知识上传接口：

```http
POST /api/v1/knowledge/documents
Content-Type: multipart/form-data
```

表单字段包括 `file`、`title`、`species`、`life_stage` 和 `source_name`。目前只接受 UTF-8 编码的 `.md` 与 `.txt` 文件：

- `species`：`cat` 或 `dog`
- `life_stage`：`young`、`adult` 或 `senior`

查询已上传文档：

```http
GET /api/v1/knowledge/documents
```

原始文件保存在 `data/knowledge/`，内容会按段落切分并写入 SQLite。内部 `KnowledgeService.search()` 会按物种和生命周期过滤，再使用关键词重合分数返回前 5 条结果。

## 阶段四 Fake AI Provider

`AIProvider` 定义选题、结构化文案、小红书文案和卡片计划的统一异步接口。默认 `FakeAIProvider` 完全离线、相同输入返回相同输出，并支持以下测试模式：

- `success`：根据传入证据生成结构化文案。
- `insufficient_evidence`：模拟证据不足并拒绝生成。
- `fail_once`：第一次调用失败，后续调用恢复正常。

`ContentService.generate_draft_version()` 会加载真实知识 Chunk、调用 Provider、执行免责声明和医疗安全校验，然后新增 `DraftVersion` 和 `Citation`。重复生成只新增版本，不覆盖历史文案。

Fake Provider 本身不需要网络或模型 API Key，LangGraph 工作流通过 `ContentService` 调用它并保存带引用的文案版本。

## 阶段五 LangGraph 审核工作流

启动工作流时指定物种、生命周期和选题关键词：

```http
POST /api/v1/projects/{project_id}/workflow/start

{
  "species": "cat",
  "life_stage": "adult",
  "seed_terms": ["呕吐"]
}
```

工作流生成候选选题后会在 `wait_for_topic_selection` 挂起。使用候选选题 ID 恢复：

```http
POST /api/v1/projects/{project_id}/topic/select

{
  "topic_id": "候选选题 ID"
}
```

文案生成并校验后会在 `wait_for_review` 再次挂起。审核支持批准以及两类退回：

```http
POST /api/v1/reviews/{review_id}/approve

POST /api/v1/reviews/{review_id}/reject

{
  "rejection_type": "expression",
  "feedback": "表达需要更易懂"
}
```

- `expression`：保留原知识证据，重新生成文案。
- `fact`：重新检索知识证据，再生成文案。

流程状态保存在 SQLite Checkpointer 的 `data/checkpoints.db`。服务重启后仍可用原 `thread_id` 从选题或审核位置继续。`generate_artifacts` 在本阶段只是流程节点，第六阶段才会真正生成渠道文件。

## 测试和代码检查

```powershell
pytest
ruff check .
ruff format --check .
```

当前版本实现健康检查、内容项目创建与查询、本地知识上传检索、Fake AI 结构化生成、引用追踪、安全校验、文案版本保留和 LangGraph 人工审核闭环。第六阶段将生成渠道产物和 ZIP 导出包。
