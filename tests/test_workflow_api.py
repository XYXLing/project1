from fastapi.testclient import TestClient


def create_project(client: TestClient, title: str = "工作流测试项目") -> str:
    response = client.post("/api/v1/projects", json={"title": title})
    assert response.status_code == 201
    return response.json()["id"]


def upload_cat_knowledge(client: TestClient, content: str) -> str:
    response = client.post(
        "/api/v1/knowledge/documents",
        files={"file": ("cat.md", content.encode("utf-8"), "text/markdown")},
        data={
            "title": "成年猫症状知识",
            "species": "cat",
            "life_stage": "adult",
            "source_name": "测试来源",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def start_workflow(
    client: TestClient,
    project_id: str,
    seed_term: str = "呕吐",
) -> dict[str, object]:
    response = client.post(
        f"/api/v1/projects/{project_id}/workflow/start",
        json={
            "species": "cat",
            "life_stage": "adult",
            "seed_terms": [seed_term],
        },
    )
    assert response.status_code == 201
    return response.json()


def select_first_topic(
    client: TestClient,
    project_id: str,
    started: dict[str, object],
) -> dict[str, object]:
    topics = started["topic_candidates"]
    assert isinstance(topics, list) and topics
    response = client.post(
        f"/api/v1/projects/{project_id}/topic/select",
        json={"topic_id": topics[0]["id"]},
    )
    assert response.status_code == 200
    return response.json()


def test_full_workflow_pauses_and_resumes_through_api(client: TestClient) -> None:
    project_id = create_project(client)
    upload_cat_knowledge(
        client,
        "成年猫出现呼吸困难时应立即就医，并记录呼吸变化和精神状态。",
    )

    started = start_workflow(client, project_id, "呼吸困难")
    assert started["status"] == "waiting_topic"
    assert started["current_step"] == "wait_for_topic_selection"

    waiting_review = select_first_topic(client, project_id, started)
    assert waiting_review["status"] == "waiting_review"
    assert waiting_review["current_step"] == "wait_for_review"
    assert waiting_review["draft_version_id"] is not None
    assert waiting_review["review_task_id"] is not None

    review_response = client.get(f"/api/v1/reviews/{waiting_review['review_task_id']}")
    assert review_response.status_code == 200
    review = review_response.json()
    assert review["status"] == "pending"
    assert review["draft"]["risk_level"] == "high"
    assert review["draft"]["claims"][0]["chunk_ids"]

    approve_response = client.post(
        f"/api/v1/reviews/{waiting_review['review_task_id']}/approve"
    )
    assert approve_response.status_code == 200
    completed = approve_response.json()
    assert completed["status"] == "completed"
    assert completed["current_step"] == "complete"

    get_response = client.get(f"/api/v1/projects/{project_id}/workflow")
    assert get_response.status_code == 200
    assert get_response.json()["status"] == "completed"

    duplicate_approval = client.post(
        f"/api/v1/reviews/{waiting_review['review_task_id']}/approve"
    )
    assert duplicate_approval.status_code == 409


def test_insufficient_evidence_cannot_complete(client: TestClient) -> None:
    project_id = create_project(client, "证据不足项目")
    started = start_workflow(client, project_id, "不存在的知识")

    topics = started["topic_candidates"]
    assert isinstance(topics, list) and topics
    response = client.post(
        f"/api/v1/projects/{project_id}/topic/select",
        json={"topic_id": topics[0]["id"]},
    )

    assert response.status_code == 422
    workflow_response = client.get(f"/api/v1/projects/{project_id}/workflow")
    workflow = workflow_response.json()
    assert workflow["status"] == "failed"
    assert workflow["current_step"] != "complete"
    assert "No matching knowledge evidence" in workflow["last_error"]
