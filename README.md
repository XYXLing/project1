# Pet Content Platform

阶段一：FastAPI 最小应用。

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

```powershell
uvicorn app.main:app --reload
```

健康检查接口：`GET http://127.0.0.1:8000/api/v1/health`

API 文档：`http://127.0.0.1:8000/docs`

## 测试和代码检查

```powershell
pytest
ruff check .
ruff format --check .
```

当前版本只包含健康检查接口，后续阶段再逐步加入 SQLite、知识库和内容工作流。
