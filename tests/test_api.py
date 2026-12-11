from agentbench.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health_and_local_discovery_contracts():
    assert client.get("/api/health").json()["status"] == "ok"
    assert isinstance(client.get("/api/hardware").json()["disk_free_bytes"], int)
    assert {item["id"] for item in client.get("/api/runtimes").json()} == {
        "llama.cpp",
        "MLX-LM",
        "ONNX Runtime GenAI",
    }


def test_empty_experiment_matrix_is_rejected():
    response = client.post("/api/experiments/validate", json={"name": "bad"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "MATRIX_EMPTY"


def test_policy_reports_insufficient_evidence():
    response = client.post(
        "/api/policies/evaluate",
        json={"policy": {"minimum_task_count": 4}, "evidence": {"task_count": 3}},
    )
    assert response.status_code == 200
    assert response.json()["verdict"] == "INSUFFICIENT EVIDENCE"


def test_synthetic_policy_cannot_return_meets_policy():
    response = client.post(
        "/api/policies/evaluate",
        json={
            "policy": {
                "minimum_task_success_rate": 0.9,
                "minimum_tool_call_accuracy": 0.9,
                "minimum_task_count": 2,
            },
            "evidence": {
                "task_success_rate": 0.95,
                "tool_call_accuracy": 0.95,
                "malformed_call_rate": 0,
                "task_count": 10,
                "classification": "synthetic",
            },
        },
    )
    assert response.status_code == 200
    assert response.json()["verdict"] == "CONDITIONAL"
    assert response.json()["measured"] is False


def test_measured_policy_requires_confidence_bounds_and_sample_counts():
    response = client.post(
        "/api/policies/evaluate",
        json={
            "policy": {
                "minimum_task_success_rate": 0.9,
                "minimum_tool_call_accuracy": 0.9,
                "minimum_task_count": 2,
            },
            "evidence": {
                "task_success_rate": 1.0,
                "tool_call_accuracy": 1.0,
                "malformed_call_rate": 0.0,
                "false_invocation_rate": 0.0,
                "task_count": 10,
                "classification": "measured",
            },
        },
    )
    result = response.json()
    assert result["verdict"] == "BELOW THRESHOLD"
    assert result["measured"] is True
    assert any("requires valid" in check.get("reason", "") for check in result["checks"])
