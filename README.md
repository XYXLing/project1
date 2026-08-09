# Pet Content Platform

面向初学者逐步构建的宠物内容智能运营平台。当前完成阶段二：FastAPI、SQLite 项目持久化和 Alembic 数据迁移。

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

## 测试和代码检查

```powershell
pytest
ruff check .
ruff format --check .
```

当前版本实现健康检查和内容项目的创建、查询。知识库和内容工作流将在后续阶段加入。
