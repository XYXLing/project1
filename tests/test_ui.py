from fastapi.testclient import TestClient


def test_dashboard_page_loads(client: TestClient) -> None:
    response = client.get("/ui")

    assert response.status_code == 200
    assert "宠物内容工作台" in response.text
    assert "/static/css/dashboard.css" in response.text
    assert "/static/js/dashboard.js" in response.text
    assert "knowledgeForm" in response.text
    assert "workflowForm" in response.text
    assert "approveButton" in response.text
    assert "downloadExportButton" in response.text
    assert "addKnowledgeButton" in response.text
    assert "知识库是独立资源" in response.text
    assert "不会生成 PNG/JPG 图片" in response.text


def test_dashboard_static_assets_load(client: TestClient) -> None:
    css_response = client.get("/static/css/dashboard.css")
    js_response = client.get("/static/js/dashboard.js")

    assert css_response.status_code == 200
    assert "--forest" in css_response.text
    assert js_response.status_code == 200
    assert "createProject" in js_response.text
