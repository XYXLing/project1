from fastapi.testclient import TestClient


def test_create_and_get_project(client: TestClient) -> None:
    create_response = client.post(
        "/api/v1/projects",
        json={"title": "猫咪呕吐科普内容"},
    )

    assert create_response.status_code == 201
    created_project = create_response.json()
    assert created_project["title"] == "猫咪呕吐科普内容"
    assert created_project["status"] == "created"
    assert created_project["selected_topic"] is None

    get_response = client.get(f"/api/v1/projects/{created_project['id']}")

    assert get_response.status_code == 200
    assert get_response.json() == created_project


def test_project_and_workflow_can_start_without_knowledge_upload(
    client: TestClient,
) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"title": "无需知识库也能先建项目"},
    ).json()

    workflow = client.post(
        f"/api/v1/projects/{project['id']}/workflow/start",
        json={
            "species": "cat",
            "life_stage": "adult",
            "seed_terms": ["呕吐"],
        },
    )

    assert workflow.status_code == 201
    assert workflow.json()["status"] == "waiting_topic"


def test_get_missing_project_returns_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/projects/missing-project")

    assert response.status_code == 404
    assert response.json() == {"detail": "Project not found"}


def test_create_project_without_title_returns_validation_error(
    client: TestClient,
) -> None:
    response = client.post("/api/v1/projects", json={})

    assert response.status_code == 422
