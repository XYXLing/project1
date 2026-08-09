# Pet Content Platform

面向初学者逐步构建的宠物内容智能运营平台。当前完成阶段三：FastAPI、SQLite 项目持久化、Alembic 数据迁移和本地知识库。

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

## 测试和代码检查

```powershell
pytest
ruff check .
ruff format --check .
```

当前版本实现健康检查、内容项目创建与查询，以及本地知识上传和检索。第四阶段将加入统一 AI Provider 和离线 Fake Provider，第五阶段再接入内容工作流。
