"""Cloud entry points must keep Supabase authentication and owner isolation."""

import pytest
from conftest import TestDetector, TestVerifier, TestVision
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from shelfsight import cloud
from shelfsight.api import create_app
from shelfsight.config import ROOT, BusinessConfig, Settings


@pytest.fixture
def cloud_environment(tmp_path):
    app = create_app(
        Settings(
            cloud_mode=True,
            sandbox_mode=False,
            runtime_dir=tmp_path,
            config_path=ROOT / "app/assets/defaults.json",
            _env_file=None,
        ),
        verifier=TestVerifier(),
        detector=TestDetector(),
        vision=TestVision(),
    )
    with TestClient(app) as client:

        def login(who="a"):
            response = client.post(
                "/v1/cloud-session",
                json={"device_name": "Browser"},
                headers={"Authorization": f"Bearer identity-{who}"},
            )
            assert response.status_code == 200, response.text
            return {"Authorization": "Bearer " + response.json()["session_token"]}

        yield client, app, login
    app.state.db.close()


def start_monitoring(client, headers):
    response = client.post(
        "/v1/stores",
        headers=headers,
        json={
            "name": "Cloud store",
            "type_id": "general",
            "goal_id": "demand",
            "currency": "USD",
            "unit": "m",
            "timezone": "UTC",
            "shelf_count": 1,
            "floor": {"name": "Floor", "width": 12, "length": 9},
        },
    )
    assert response.status_code == 201, response.text
    store_id = response.json()["id"]
    data = client.get(f"/v1/stores/{store_id}/snapshot", headers=headers).json()
    calibration = client.post(
        f"/v1/stores/{store_id}/calibrations",
        headers=headers,
        json={
            "orientation": "portraitUp",
            "frame_width": 100,
            "frame_height": 100,
            "zones": [{"shelf_id": data["shelves"][0]["id"], "x": 0, "y": 0, "width": 1, "height": 1}],
        },
    )
    assert calibration.status_code == 201, calibration.text
    response = client.post(
        f"/v1/stores/{store_id}/monitoring",
        headers=headers,
        json={"calibration_id": calibration.json()["id"]},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_cloud_login_is_disabled_locally(environment):
    client, _, _, _ = environment
    assert client.post("/v1/cloud-session", json={"device_name": "Browser"}).status_code == 404


def test_cloud_configuration_is_truthful_and_does_not_mutate_defaults(cloud_environment):
    client, app, login = cloud_environment
    defaults = BusinessConfig(ROOT / "app/assets/defaults.json").public()
    headers = login()
    response = client.get("/v1/config", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["deployment"] == {"mode": "cloud", "persistence": "ephemeral_demo"}
    strings = data["strings"]["en"]
    assert "encrypted HTTPS" in strings["privacySummary"]
    assert "discarded" in strings["privacySummary"]
    assert "Anonymous tracking IDs last only" in strings["privacySummary"]
    assert "encrypted connection" in strings["monitorPrivacy"]
    for key in (
        "provider_detector",
        "monitorStarting",
        "connectionFailed",
        "sessionExpired",
        "invalidResponse",
    ):
        assert "cloud" in strings[key].lower()
    assert app.state.config.public() == defaults
    assert client.get("/v1/config", headers=headers).json() == data


def test_local_configuration_preserves_business_defaults(environment):
    client, app, pair, _ = environment
    data = client.get("/v1/config", headers=pair()).json()
    assert data["strings"] == app.state.config.data["strings"]
    assert "deployment" not in data


def test_browser_stream_ticket_is_single_use(cloud_environment):
    client, _, login = cloud_environment
    headers = login()
    session_id = start_monitoring(client, headers)
    path = f"/v1/monitoring/{session_id}/stream"
    response = client.post(f"{path}/ticket", headers=headers)
    assert response.status_code == 200
    proof = response.json()
    assert proof["expires_in"] == 30
    protocols = ["shelfsight", proof["ticket"]]
    with client.websocket_connect(path, subprotocols=protocols) as stream:
        assert stream.accepted_subprotocol == "shelfsight"
        with pytest.raises(WebSocketDisconnect) as rejected:
            with client.websocket_connect(path, subprotocols=protocols):
                pytest.fail("A consumed browser stream ticket was accepted")
        assert rejected.value.code == 1008


@pytest.mark.parametrize("other_owner", [False, True])
def test_browser_stream_ticket_rejects_wrong_session_and_owner(cloud_environment, other_owner):
    client, _, login = cloud_environment
    headers = login()
    other_headers = login("b") if other_owner else headers
    session_id = start_monitoring(client, headers)
    other_session = start_monitoring(client, other_headers)
    path = f"/v1/monitoring/{session_id}/stream"
    if other_owner:
        assert client.post(f"{path}/ticket", headers=other_headers).status_code == 404
    response = client.post(f"{path}/ticket", headers=headers)
    assert response.status_code == 200
    protocols = ["shelfsight", response.json()["ticket"]]
    with pytest.raises(WebSocketDisconnect) as rejected:
        with client.websocket_connect(
            f"/v1/monitoring/{other_session}/stream", subprotocols=protocols
        ):
            pytest.fail("A ticket for another monitoring session was accepted")
    assert rejected.value.code == 1008
    # A rejected attempt also consumes the ticket, so it cannot subsequently be replayed.
    with pytest.raises(WebSocketDisconnect) as rejected:
        with client.websocket_connect(path, subprotocols=protocols):
            pytest.fail("A previously rejected browser stream ticket was accepted")
    assert rejected.value.code == 1008


def test_cloud_login_and_static_boundaries(tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<title>ShelfSight</title>")
    app = create_app(
        Settings(
            cloud_mode=True,
            sandbox_mode=False,
            web_dir=web,
            runtime_dir=tmp_path,
            config_path=ROOT / "app/assets/defaults.json",
            _env_file=None,
        ),
        verifier=TestVerifier(),
        detector=TestDetector(),
        vision=TestVision(),
    )
    with TestClient(app) as client:
        assert client.post("/v1/cloud-session", json={"device_name": "Browser"}).status_code == 401
        assert (
            client.post(
                "/v1/cloud-session",
                json={"device_name": "Browser"},
                headers={"Authorization": "Bearer invalid"},
            ).status_code
            == 401
        )
        response = client.post(
            "/v1/cloud-session",
            json={"device_name": "Browser"},
            headers={"Authorization": "Bearer identity-a"},
        )
        assert response.status_code == 200
        token = response.json()["session_token"]
        stores = client.get("/v1/stores", headers={"Authorization": f"Bearer {token}"})
        assert stores.json() == {"items": []}
        assert "ShelfSight" in client.get("/").text
        assert client.get("/.env").status_code == 404
        assert client.get("/v1/missing").status_code == 404
    app.state.db.close()


@pytest.fixture
def sandbox_environment(tmp_path):
    # Deliberately no Supabase credentials and no verifier override: sandbox mode must boot.
    app = create_app(
        Settings(
            cloud_mode=True,
            sandbox_mode=True,
            runtime_dir=tmp_path,
            config_path=ROOT / "app/assets/defaults.json",
            supabase_url="",
            supabase_publishable_key="",
            _env_file=None,
        ),
        detector=TestDetector(),
        vision=TestVision(),
    )
    with TestClient(app) as client:
        yield client, app
    app.state.db.close()


def open_sandbox(client):
    response = client.post("/v1/sandbox-session")
    assert response.status_code == 200, response.text
    body = response.json()
    return body, {"Authorization": "Bearer " + body["session_token"]}


def test_sandbox_mode_is_opt_in(monkeypatch):
    monkeypatch.delenv("SHELFSIGHT_SANDBOX_MODE", raising=False)
    assert Settings(_env_file=None).sandbox_mode is False
    monkeypatch.setenv("SHELFSIGHT_SANDBOX_MODE", "true")
    assert Settings(_env_file=None).sandbox_mode is True


def test_public_config_reports_cloud_and_sandbox_modes(cloud_environment, sandbox_environment):
    client, _, _ = cloud_environment
    assert client.get("/v1/public-config").json() == {
        "cloud_mode": True,
        "sandbox_mode": False,
    }
    sandbox_client, _ = sandbox_environment
    assert sandbox_client.get("/v1/public-config").json() == {
        "cloud_mode": True,
        "sandbox_mode": True,
    }


def test_sandbox_session_is_hidden_when_disabled(cloud_environment):
    client, _, _ = cloud_environment
    assert client.post("/v1/sandbox-session").status_code == 404


def test_sandbox_boots_without_supabase_credentials(tmp_path):
    app = create_app(
        Settings(
            cloud_mode=True,
            sandbox_mode=True,
            runtime_dir=tmp_path,
            config_path=ROOT / "app/assets/defaults.json",
            supabase_url="",
            supabase_publishable_key="",
            _env_file=None,
        ),
        detector=TestDetector(),
        vision=TestVision(),
    )
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/v1/public-config").json()["sandbox_mode"] is True
    app.state.db.close()


def test_cloud_entrypoint_allows_credential_free_sandbox(tmp_path, monkeypatch):
    settings = Settings(
        cloud_mode=True,
        sandbox_mode=True,
        runtime_dir=tmp_path,
        supabase_url="",
        supabase_publishable_key="",
        _env_file=None,
    )
    application = object()
    monkeypatch.setattr(cloud, "Settings", lambda **kwargs: settings)
    monkeypatch.setattr(cloud, "create_app", lambda value: application)
    monkeypatch.setattr(cloud.uvicorn, "run", lambda app, **kwargs: None)
    cloud.main()


def test_cloud_entrypoint_still_requires_auth_outside_sandbox(tmp_path, monkeypatch):
    settings = Settings(
        cloud_mode=True,
        sandbox_mode=False,
        runtime_dir=tmp_path,
        supabase_url="",
        supabase_publishable_key="",
        _env_file=None,
    )
    monkeypatch.setattr(cloud, "Settings", lambda **kwargs: settings)
    with pytest.raises(ValueError):
        cloud.main()


def test_sandbox_sessions_are_unique_and_seeded(sandbox_environment):
    client, _ = sandbox_environment
    sandbox_a, headers_a = open_sandbox(client)
    sandbox_b, headers_b = open_sandbox(client)

    assert sandbox_a["owner"].startswith("sandbox_")
    assert len(sandbox_a["owner"]) == len("sandbox_") + 16
    assert sandbox_a["owner"] != sandbox_b["owner"]
    assert sandbox_a["store_id"] != sandbox_b["store_id"]
    assert sandbox_a["device_name"] == "Judge Sandbox"
    assert [store["id"] for store in client.get("/v1/stores", headers=headers_a).json()["items"]] == [
        sandbox_a["store_id"]
    ]
    assert [store["id"] for store in client.get("/v1/stores", headers=headers_b).json()["items"]] == [
        sandbox_b["store_id"]
    ]

    snapshot = client.get(f"/v1/stores/{sandbox_a['store_id']}/snapshot", headers=headers_a).json()
    store = snapshot["store"]
    assert store["name"] == "Apex Mart — Phoenix Mall, Pune"
    assert store["currency"] == "INR"
    assert store["unit"] == "m"
    assert store["timezone"] == "Asia/Kolkata"
    assert store["goal_id"] == "stockouts"
    assert [floor["name"] for floor in snapshot["floors"]] == [
        "Level 1 — FMCG & Beverages",
        "Level 2 — Personal Care & Electronics",
    ]
    assert all(floor["width_m"] == 40 and floor["length_m"] == 30 for floor in snapshot["floors"])
    assert len(snapshot["shelves"]) == 6
    assert len(snapshot["products"]) == 14
    assert len(snapshot["items"]) == 14
    positions = [(item["shelf_id"], item["row"], item["slot"]) for item in snapshot["items"]]
    assert len(positions) == len(set(positions))

    shelf_ids = {shelf["name"]: shelf["id"] for shelf in snapshot["shelves"]}
    low_bays = (
        "Aisle 1 - Bay A (Snacks)",
        "Aisle 2 - Bay B (Beverages)",
        "Aisle 3 - Bay A (Dairy & Chilled)",
    )
    for name in low_bays:
        quantities = [
            item["quantity"] for item in snapshot["items"] if item["shelf_id"] == shelf_ids[name]
        ]
        assert quantities
        assert max(quantities) <= 2
        assert sum(quantities) <= 5

    events = client.get(f"/v1/stores/{sandbox_a['store_id']}/events", headers=headers_a).json()["items"]
    visits = [event for event in events if event["type"] == "visit"]
    assert len(visits) == 12
    assert all(visit["dwell_seconds"] > 0 for visit in visits)
    assert all(visit["started_at"] < visit["ended_at"] for visit in visits)

    response = client.post(f"/v1/stores/{sandbox_a['store_id']}/decisions", headers=headers_a)
    assert response.status_code == 200, response.text
    actions = response.json()["actions"]
    assert actions and {action["type"] for action in actions} == {"RESTOCK_ALERT"}
    known_event_ids = {event["id"] for event in events}
    assert all(set(action["event_ids"]) <= known_event_ids for action in actions)


def test_sandbox_owner_cannot_read_or_delete_another_owner(sandbox_environment):
    client, _ = sandbox_environment
    sandbox_a, headers_a = open_sandbox(client)
    sandbox_b, headers_b = open_sandbox(client)
    assert sandbox_a["owner"] != sandbox_b["owner"]
    store_id = sandbox_a["store_id"]

    assert client.get(f"/v1/stores/{store_id}/snapshot", headers=headers_b).status_code == 404
    assert client.get(f"/v1/stores/{store_id}/events", headers=headers_b).status_code == 404
    assert client.post(f"/v1/stores/{store_id}/decisions", headers=headers_b).status_code == 404
    assert client.delete(f"/v1/stores/{store_id}", headers=headers_b).status_code == 404

    snapshot = client.get(f"/v1/stores/{store_id}/snapshot", headers=headers_a)
    assert snapshot.status_code == 200
    assert snapshot.json()["store"]["id"] == store_id
    assert (
        client.get(f"/v1/stores/{sandbox_b['store_id']}/snapshot", headers=headers_a).status_code == 404
    )


def test_sandbox_owner_teardown_wipes_rows_and_revokes_token(sandbox_environment):
    client, app = sandbox_environment
    sandbox_a, headers_a = open_sandbox(client)
    sandbox_b, headers_b = open_sandbox(client)

    def count_rows(table: str, owner: str) -> int:
        queries = {
            "objects": "SELECT COUNT(*) FROM objects WHERE owner=?",
            "events": "SELECT COUNT(*) FROM events WHERE owner=?",
            "device_sessions": "SELECT COUNT(*) FROM device_sessions WHERE owner=?",
        }
        return app.state.db.execute(queries[table], (owner,)).fetchone()[0]

    assert client.delete("/v1/stores", headers=headers_a).status_code == 204
    # The token is still valid after deleting data; revocation is explicit.
    assert (
        client.get(f"/v1/stores/{sandbox_a['store_id']}/snapshot", headers=headers_a).status_code == 404
    )
    assert client.delete("/v1/session", headers=headers_a).status_code == 204

    for table in ("objects", "events", "device_sessions"):
        assert count_rows(table, sandbox_a["owner"]) == 0
    for table in ("objects", "events", "device_sessions"):
        assert count_rows(table, sandbox_b["owner"]) > 0

    assert client.get("/v1/session", headers=headers_a).status_code == 401
    assert client.get("/v1/stores", headers=headers_a).status_code == 401
    assert (
        client.get(f"/v1/stores/{sandbox_b['store_id']}/snapshot", headers=headers_b).status_code == 200
    )


def test_sandbox_session_creation_is_rate_limited(sandbox_environment):
    client, _ = sandbox_environment
    for _ in range(10):
        assert client.post("/v1/sandbox-session").status_code == 200
    assert client.post("/v1/sandbox-session").status_code == 429


def test_ai_endpoint_uses_shared_ip_rate_limit(sandbox_environment):
    client, app = sandbox_environment
    sandbox, headers = open_sandbox(client)
    for _ in range(10):
        app.state.limiters["ai"].check("testclient")
    response = client.post(f"/v1/stores/{sandbox['store_id']}/decisions", headers=headers)
    assert response.status_code == 429


def test_audit_diff_uses_shared_ai_ip_rate_limit(sandbox_environment):
    import cv2
    import numpy as np

    client, app = sandbox_environment
    sandbox, headers = open_sandbox(client)
    snapshot = client.get(f"/v1/stores/{sandbox['store_id']}/snapshot", headers=headers).json()
    shelf_id = snapshot["shelves"][0]["id"]
    for _ in range(10):
        app.state.limiters["ai"].check("testclient")
    _, encoded = cv2.imencode(".jpg", np.zeros((16, 16, 3), dtype=np.uint8))
    image = encoded.tobytes()
    response = client.post(
        f"/v1/stores/{sandbox['store_id']}/shelves/{shelf_id}/audit-diff",
        headers=headers,
        files={
            "before": ("before.jpg", image, "image/jpeg"),
            "after": ("after.jpg", image, "image/jpeg"),
        },
    )
    assert response.status_code == 429
