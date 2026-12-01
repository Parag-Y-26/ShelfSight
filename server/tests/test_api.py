import base64
import json
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from starlette import formparsers

from shelfsight.config import Settings
from shelfsight.providers import MAX_COPILOT_AUDIO_BYTES, GeminiVisionModel


def test_auth_pair_replay_expiry_and_revoke(environment):
    client, app, pair, detector = environment
    assert client.get("/v1/stores").status_code == 401
    secret, _ = app.state.sessions.issue_pairing()
    body = {"pairing_secret": secret, "device_name": "Owner device"}
    assert (
        client.post("/v1/pair", headers={"Authorization": "Bearer wrong"}, json=body).status_code == 401
    )
    response = client.post("/v1/pair", headers={"Authorization": "Bearer identity-a"}, json=body)
    assert response.status_code == 200
    assert (
        client.post("/v1/pair", headers={"Authorization": "Bearer identity-a"}, json=body).status_code
        == 403
    )
    headers = {"Authorization": "Bearer " + response.json()["session_token"]}
    assert client.get("/v1/session", headers=headers).status_code == 200
    assert client.delete("/v1/session", headers=headers).status_code == 204
    assert client.get("/v1/stores", headers=headers).status_code == 401
    secret, _ = app.state.sessions.issue_pairing()
    app.state.db.execute("UPDATE pairing SET expires_at=0")
    assert (
        client.post(
            "/v1/pair",
            headers={"Authorization": "Bearer identity-a"},
            json={**body, "pairing_secret": secret},
        ).status_code
        == 403
    )


def test_every_object_is_owner_scoped(store, environment):
    client, app, headers, data, detector = store
    other = environment[2]("b")
    store_id, floor_id, shelf_id = data["store"]["id"], data["floors"][0]["id"], data["shelves"][0]["id"]
    assert client.get("/v1/stores", headers=other).json() == {"items": []}
    for path in (
        f"/v1/stores/{store_id}/snapshot",
        f"/v1/stores/{store_id}/analytics",
        f"/v1/stores/{store_id}/events",
    ):
        assert client.get(path, headers=other).status_code == 404
    assert (
        client.patch(f"/v1/floors/{floor_id}", json={"name": "stolen"}, headers=other).status_code == 404
    )
    assert (
        client.patch(f"/v1/shelves/{shelf_id}", json={"name": "stolen"}, headers=other).status_code
        == 404
    )
    assert client.delete(f"/v1/stores/{store_id}", headers=other).status_code == 404
    assert (
        client.get(f"/v1/stores/{store_id}/snapshot", headers=headers).json()["store"]["name"]
        == "Willow Supplies"
    )


def test_dynamic_settings_geometry_and_validation(store):
    client, app, headers, data, detector = store
    sid, shelf = data["store"]["id"], data["shelves"][0]
    assert len(data["shelves"]) == 2
    assert (
        client.patch(
            f"/v1/stores/{sid}", headers=headers, json={"settings": {"dwell_seconds": 3, "low_stock": 7}}
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/v1/shelves/{shelf['id']}", headers=headers, json={"settings": {"low_stock": 2}}
        ).status_code
        == 200
    )
    invalid = client.patch(f"/v1/stores/{sid}", headers=headers, json={"settings": {"made_up": 9}})
    assert invalid.status_code == 422
    assert (
        client.patch(
            f"/v1/stores/{sid}", headers=headers, json={"settings": {"minimum_confidence": 2}}
        ).status_code
        == 422
    )
    geometry = {"x": 2, "y": 1, "width": 3, "length": 1, "rotation": 90}
    assert client.patch(f"/v1/shelves/{shelf['id']}", headers=headers, json=geometry).status_code == 200
    assert client.patch(f"/v1/shelves/{shelf['id']}", headers=headers, json={"x": 20}).status_code == 422
    assert (
        client.patch(
            f"/v1/floors/{data['floors'][0]['id']}", headers=headers, json={"width": 1}
        ).status_code
        == 422
    )
    assert client.patch(f"/v1/stores/{sid}", headers=headers, json={"unit": "ft"}).status_code == 200
    snapshot = client.get(f"/v1/stores/{sid}/snapshot", headers=headers).json()
    assert snapshot["floors"][0]["width"] == pytest.approx(12 / 0.3048)


def add_item(client, headers, data, *, name="=unsafe formula"):
    sid, shelf_id = data["store"]["id"], data["shelves"][0]["id"]
    product = client.post(
        f"/v1/stores/{sid}/products",
        headers=headers,
        json={"name": name, "price_minor": 250, "currency": "USD"},
    )
    assert product.status_code == 201, product.text
    product = product.json()
    response = client.post(
        f"/v1/shelves/{shelf_id}/items",
        headers=headers,
        json={"product_id": product["id"], "row": 1, "slot": 1, "quantity": 13},
    )
    assert response.status_code == 201, response.text
    return product, response.json()


def test_event_only_inventory_analytics_slot_collision_and_csv(store):
    client, app, headers, data, detector = store
    sid = data["store"]["id"]
    empty = client.get(f"/v1/stores/{sid}/analytics", headers=headers).json()
    assert empty["visits"] == 0 and empty["inventory"] == [] and empty["coverage_seconds"] == 0
    assert empty["capabilities"]["sales"] is False and empty["capabilities"]["pickup"] is False
    product, item = add_item(client, headers, data)
    assert (
        client.post(
            f"/v1/shelves/{item['shelf_id']}/items",
            headers=headers,
            json={"product_id": product["id"], "row": 1, "slot": 1, "quantity": 1},
        ).status_code
        == 409
    )
    assert (
        client.patch(f"/v1/items/{item['id']}", headers=headers, json={"quantity": -1}).status_code
        == 422
    )
    assert (
        client.patch(f"/v1/items/{item['id']}", headers=headers, json={"quantity": 4}).status_code == 200
    )
    result = client.get(f"/v1/stores/{sid}/analytics", headers=headers).json()
    assert result["inventory"][0]["quantity"] == 4
    assert result["visits"] == 0 and result["total_dwell_seconds"] == 0
    # Mutating an object outside event writes cannot invent analytics quantities.
    app.state.db.update("item", item["id"], "a", {"quantity": 999})
    assert (
        client.get(f"/v1/stores/{sid}/analytics", headers=headers).json()["inventory"][0]["quantity"]
        == 4
    )
    csv = client.get(f"/v1/stores/{sid}/analytics/export", headers=headers)
    assert "'=unsafe formula" in csv.text
    events = client.get(f"/v1/stores/{sid}/events", headers=headers).json()["items"]
    assert [e["delta"] for e in events] == [13, -9]
    assert all("provenance" in e and "config_revision" in e for e in events)


def test_bad_barcode_is_data_and_malformed_scan_rejected(store):
    client, app, headers, data, detector = store
    response = client.get(
        "/v1/products/lookup",
        headers=headers,
        params={"barcode": "https://localhost/private?key=secret"},
    )
    assert response.json() == {"found": False, "product": None, "source": "manual"}
    result = client.post(
        f"/v1/stores/{data['store']['id']}/scan",
        headers=headers,
        files={"file": ("bad.jpeg", b"not image", "image/jpeg")},
    )
    assert result.status_code == 422
    result = client.post(
        f"/v1/stores/{data['store']['id']}/scan",
        headers=headers,
        files={"file": ("huge.jpeg", b"x" * (5 * 1024 * 1024 + 1), "image/jpeg")},
    )
    assert result.status_code == 413


def calibration(client, headers, data):
    return client.post(
        f"/v1/stores/{data['store']['id']}/calibrations",
        headers=headers,
        json={
            "orientation": "portraitUp",
            "frame_width": 100,
            "frame_height": 100,
            "zones": [{"shelf_id": data["shelves"][0]["id"], "x": 0, "y": 0, "width": 1, "height": 1}],
        },
    )


def test_overlap_calibration_and_cross_store_rejected(store):
    client, app, headers, data, detector = store
    body = {
        "orientation": "portraitUp",
        "frame_width": 100,
        "frame_height": 100,
        "zones": [
            {"shelf_id": shelf["id"], "x": 0, "y": 0, "width": 0.7, "height": 0.7}
            for shelf in data["shelves"]
        ],
    }
    result = client.post(f"/v1/stores/{data['store']['id']}/calibrations", headers=headers, json=body)
    assert result.status_code == 422
    assert calibration(client, headers, data).status_code == 201


def test_websocket_idempotency_finalization_and_orientation(store):
    client, app, headers, data, detector = store
    sid = data["store"]["id"]
    assert (
        client.patch(
            f"/v1/stores/{sid}", headers=headers, json={"settings": {"dwell_seconds": 0}}
        ).status_code
        == 200
    )
    cal = calibration(client, headers, data).json()
    response = client.post(
        f"/v1/stores/{sid}/monitoring", headers=headers, json={"calibration_id": cal["id"]}
    )
    assert response.status_code == 201, response.text
    session = response.json()
    ok, encoded = cv2.imencode(".jpg", np.zeros((100, 100, 3), dtype=np.uint8))
    image = base64.b64encode(encoded).decode()
    frame = {
        "type": "frame",
        "session_id": session["id"],
        "sequence": 1,
        "captured_at_ms": int(time.time() * 1000) - 300,
        "orientation": "portraitUp",
        "width": 100,
        "height": 100,
        "image_base64": image,
    }
    with client.websocket_connect(f"/v1/monitoring/{session['id']}/stream", headers=headers) as ws:
        ws.send_json(frame)
        ack = ws.receive_json()
        assert ack["type"] == "ack" and len(ack["tracks"]) == 1
        ws.send_json(frame)
        assert ws.receive_json()["duplicate"] is True
        ws.send_json({**frame, "sequence": 2, "captured_at_ms": frame["captured_at_ms"] + 200})
        ack = ws.receive_json()
        assert ack["stats"]["frames"] == 2 and ack["stats"]["cloud_requests"] == 0
    stopped = client.post(f"/v1/monitoring/{session['id']}/stop", headers=headers)
    assert stopped.json()["status"] == "interrupted"
    assert (
        client.post(f"/v1/monitoring/{session['id']}/stop", headers=headers).json()["id"]
        == session["id"]
    )
    events = client.get(f"/v1/stores/{sid}/events", headers=headers).json()["items"]
    assert len([event for event in events if event["type"] == "visit"]) == 1
    result = client.get(f"/v1/stores/{sid}/analytics", headers=headers).json()
    assert result["visits"] == 1 and result["coverage_seconds"] == pytest.approx(0.2)
    assert result["total_dwell_seconds"] == pytest.approx(0.2)
    new = client.post(
        f"/v1/stores/{sid}/monitoring", headers=headers, json={"calibration_id": cal["id"]}
    ).json()
    with client.websocket_connect(f"/v1/monitoring/{new['id']}/stream", headers=headers) as ws:
        ws.send_json({**frame, "session_id": new["id"], "orientation": "landscapeLeft"})
        error = ws.receive_json()
        assert error["type"] == "error" and "recalibrate" in error["detail"]


def test_analytics_interval_clipping_union_and_date_boundaries(store):
    client, app, headers, data, detector = store
    db, sid, shelf = app.state.db, data["store"]["id"], data["shelves"][0]["id"]
    for start, end in (
        ("2026-10-21T23:59:58Z", "2026-10-22T00:00:03Z"),
        ("2026-10-22T00:00:01Z", "2026-10-22T00:00:04Z"),
    ):
        db.event("a", sid, "coverage", {"started_at": start, "ended_at": end, "shelf_ids": [shelf]})
    db.event(
        "a",
        sid,
        "visit",
        {
            "shelf_id": shelf,
            "started_at": "2026-10-21T23:59:59Z",
            "ended_at": "2026-10-22T00:00:02Z",
            "dwell_seconds": 3,
        },
    )
    params = {"start": "2026-10-22T00:00:00Z", "end": "2026-10-23T00:00:00Z"}
    result = client.get(f"/v1/stores/{sid}/analytics", headers=headers, params=params).json()
    assert (
        result["coverage_seconds"] == 4 and result["total_dwell_seconds"] == 2 and result["visits"] == 1
    )
    assert result["shelves"][0]["exposure_seconds"] == 4
    assert (
        client.get(
            f"/v1/stores/{sid}/analytics",
            headers=headers,
            params={"start": "2026-10-22", "end": params["end"]},
        ).status_code
        == 422
    )


def test_validation_never_echoes_secrets(environment):
    client, app, pair, detector = environment
    secret = "confidential-invalid-secret"  # noqa: S105 - test-only malformed input, not a credential.
    result = client.post(
        "/v1/pair", json={"pairing_secret": secret, "device_name": "", "secret": secret}
    )
    assert result.status_code == 422
    assert secret not in result.text


@pytest.mark.parametrize("shelf_override", [None, 2.0])
def test_coverage_respects_store_and_shelf_gap_thresholds(store, shelf_override):
    client, _, headers, data, _ = store
    store_id = data["store"]["id"]
    shelf_id = data["shelves"][0]["id"]
    assert (
        client.patch(
            f"/v1/stores/{store_id}",
            headers=headers,
            json={"settings": {"coverage_gap_seconds": 0.5}},
        ).status_code
        == 200
    )
    if shelf_override is not None:
        assert (
            client.patch(
                f"/v1/shelves/{shelf_id}",
                headers=headers,
                json={"settings": {"coverage_gap_seconds": shelf_override}},
            ).status_code
            == 200
        )
    cal = calibration(client, headers, data).json()
    response = client.post(
        f"/v1/stores/{store_id}/monitoring",
        headers=headers,
        json={"calibration_id": cal["id"]},
    )
    assert response.status_code == 201, response.text
    session_id = response.json()["id"]
    _, encoded = cv2.imencode(".jpg", np.zeros((100, 100, 3), dtype=np.uint8))
    frame = {
        "type": "frame",
        "session_id": session_id,
        "sequence": 1,
        "captured_at_ms": int(time.time() * 1000) - 2000,
        "orientation": "portraitUp",
        "width": 100,
        "height": 100,
        "image_base64": base64.b64encode(encoded).decode(),
    }
    with client.websocket_connect(f"/v1/monitoring/{session_id}/stream", headers=headers) as ws:
        ws.send_json(frame)
        assert ws.receive_json()["type"] == "ack"
        ws.send_json({**frame, "sequence": 2, "captured_at_ms": frame["captured_at_ms"] + 1000})
        assert ws.receive_json()["type"] == "ack"
    summary = client.get(f"/v1/stores/{store_id}/analytics", headers=headers).json()
    expected = 1.0 if shelf_override is not None else 0.0
    assert summary["coverage_seconds"] == expected
    shelf = next(s for s in summary["shelves"] if s["shelf_id"] == shelf_id)
    assert shelf["exposure_seconds"] == expected


def test_abandoned_monitoring_start_expires_without_blocking_restart(store, monkeypatch):
    client, app, headers, data, _ = store
    store_id = data["store"]["id"]
    cal = calibration(client, headers, data).json()
    clock = [1000.0]
    monkeypatch.setattr(
        "shelfsight.api.time",
        SimpleNamespace(monotonic=lambda: clock[0], time=time.time, perf_counter=time.perf_counter),
    )
    path = f"/v1/stores/{store_id}/monitoring"
    first = client.post(path, headers=headers, json={"calibration_id": cal["id"]})
    assert first.status_code == 201
    assert client.post(path, headers=headers, json={"calibration_id": cal["id"]}).status_code == 409
    clock[0] += 600
    second = client.post(path, headers=headers, json={"calibration_id": cal["id"]})
    assert second.status_code == 201, second.text
    assert second.json()["id"] != first.json()["id"]
    previous = app.state.db.get("monitoring", first.json()["id"], "a")
    assert previous["status"] == "interrupted"
    assert first.json()["id"] not in app.state.runtimes
    with client.websocket_connect(f"/v1/monitoring/{second.json()['id']}/stream", headers=headers):
        clock[0] += 600
        assert client.post(path, headers=headers, json={"calibration_id": cal["id"]}).status_code == 409


def test_revocation_only_stops_monitors_created_by_that_device(store, environment):
    client, app, headers, data, _ = store
    other_device = environment[2]()
    store_id = data["store"]["id"]
    cal = calibration(client, headers, data).json()
    session = client.post(
        f"/v1/stores/{store_id}/monitoring",
        headers=headers,
        json={"calibration_id": cal["id"]},
    ).json()
    with client.websocket_connect(f"/v1/monitoring/{session['id']}/stream", headers=headers):
        assert client.delete("/v1/session", headers=other_device).status_code == 204
        assert app.state.db.get("monitoring", session["id"], "a")["status"] == "active"
        assert client.get("/v1/session", headers=headers).status_code == 200
        assert client.delete("/v1/session", headers=headers).status_code == 204
        assert app.state.db.get("monitoring", session["id"], "a")["status"] == "interrupted"


@pytest.mark.parametrize("interval", [5000, 6000])
def test_capture_interval_must_fit_frame_timeout(store, interval):
    client, _, headers, data, _ = store
    store_id = data["store"]["id"]
    shelf_id = data["shelves"][0]["id"]
    for path in (f"/v1/stores/{store_id}", f"/v1/shelves/{shelf_id}"):
        response = client.patch(
            path,
            headers=headers,
            json={"settings": {"monitoring_interval_ms": interval}},
        )
        assert response.status_code == 422, response.text


def _setup_copilot_fake(app, monkeypatch, reply_factory):
    calls = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            calls.append({"model": model, "contents": list(contents), "config": config})
            return SimpleNamespace(text=json.dumps(reply_factory(contents)))

    class FakeClient:
        def __init__(self, *, api_key, http_options):
            self.api_key = api_key
            self.http_options = http_options
            self.models = FakeModels()

        def close(self):
            pass

    monkeypatch.setattr("google.genai.Client", FakeClient)
    app.state.gemini_copilot = GeminiVisionModel(
        Settings(
            gemini_api_key="test-gemini-key",
            gemini_model="gemini-2.5-flash",
            _env_file=None,
        ),
        app.state.config,
    )
    return calls


def test_floor_copilot_text_audio_citation_stripping_and_owner_isolation(
    store, environment, monkeypatch
):
    client, app, headers_a, data_a, _ = store
    store_a = data_a["store"]["id"]
    shelf_a = data_a["shelves"][0]
    add_item(client, headers_a, data_a, name="Owner A Biscuit")

    visit_a = app.state.db.event(
        "a",
        store_a,
        "visit",
        {
            "shelf_id": shelf_a["id"],
            "started_at": "2026-10-22T10:00:00Z",
            "ended_at": "2026-10-22T10:00:12Z",
            "dwell_seconds": 12.0,
        },
    )
    audit_a = app.state.db.event(
        "a",
        store_a,
        "planogram_audit",
        {
            "shelf_id": shelf_a["id"],
            "summary": "Row 1 slot 1 verified",
        },
    )

    # Create a separate store for Owner B to prove strict cross-tenant isolation.
    headers_b = environment[2]("b")
    store_b_resp = client.post(
        "/v1/stores",
        headers=headers_b,
        json={
            "name": "Secret Rival Store",
            "type_id": "grocery",
            "goal_id": "stockouts",
            "currency": "INR",
            "unit": "m",
            "timezone": "Asia/Kolkata",
            "shelf_count": 1,
            "floor": {"name": "Rival Floor", "width": 10, "length": 10},
        },
    )
    assert store_b_resp.status_code == 201
    store_b = store_b_resp.json()["id"]
    audit_b = app.state.db.event(
        "b",
        store_b,
        "planogram_audit",
        {"summary": "Owner B confidential audit"},
    )

    calls = _setup_copilot_fake(
        app,
        monkeypatch,
        lambda _contents: {
            "answer": "Shelf 1 needs urgent restocking.",
            "cited_event_ids": [visit_a["id"], "hallucinated-evt-999", audit_b["id"]],
            "work_order_title": "Morning Shift Restock",
            "tasks": [
                {
                    "priority": "P1_URGENT",
                    "floor_name": data_a["floors"][0]["name"],
                    "shelf_name": shelf_a["name"],
                    "sku_name": "Owner A Biscuit",
                    "current_qty": 13,
                    "action": "Restock 12 units from backroom",
                    "cited_event_ids": [audit_a["id"], "fake-task-evt", audit_b["id"]],
                }
            ],
        },
    )

    # 1. Cross-owner isolation: Owner B receives 404 and Gemini is never called.
    forbidden = client.post(
        f"/v1/stores/{store_a}/copilot",
        headers=headers_b,
        data={"language": "en", "question": "Show inventory"},
    )
    assert forbidden.status_code == 404
    assert calls == []

    # 2. Text query path + hallucinated / foreign event ID stripping.
    text_resp = client.post(
        f"/v1/stores/{store_a}/copilot",
        headers=headers_a,
        data={"language": "hi", "question": "कौन सा शेल्फ रीस्टॉक करना है?"},
    )
    assert text_resp.status_code == 200, text_resp.text
    body = text_resp.json()
    assert body["work_order_title"] == "Morning Shift Restock"
    assert body["cited_event_ids"] == [visit_a["id"], audit_a["id"]]
    assert body["tasks"][0]["cited_event_ids"] == [audit_a["id"]]
    assert "hallucinated-evt-999" not in body["shift_ticket_text"]
    assert audit_b["id"] not in body["shift_ticket_text"]
    assert visit_a["id"] in body["shift_ticket_text"]
    assert "[P1_URGENT]" in body["shift_ticket_text"]

    prompt_sent = str(calls[0]["contents"][0])
    assert calls[0]["model"] == "gemini-2.5-flash"
    assert "Hindi" in prompt_sent
    assert "Owner A Biscuit" in prompt_sent
    assert "Secret Rival Store" not in prompt_sent
    assert audit_b["id"] not in prompt_sent

    # 3. Multimodal audio query path attaches Part.from_bytes in memory.
    sample_audio = b"webm-opus-voice-note-bytes"
    audio_resp = client.post(
        f"/v1/stores/{store_a}/copilot",
        headers=headers_a,
        data={"language": "mr"},
        files={"audio": ("shift.webm", sample_audio, "audio/webm;codecs=opus")},
    )
    assert audio_resp.status_code == 200, audio_resp.text
    assert len(calls) == 2
    audio_contents = calls[1]["contents"]
    assert "Marathi" in str(audio_contents[0])
    audio_part = audio_contents[-1]
    assert audio_part.inline_data.data == sample_audio
    assert audio_part.inline_data.mime_type == "audio/webm"


def test_floor_copilot_input_bounds_fail_closed_and_rate_limit(store, monkeypatch):
    client, app, headers, data, _ = store
    store_id = data["store"]["id"]

    # Unconfigured Gemini fails closed with 503.
    unconfigured = client.post(
        f"/v1/stores/{store_id}/copilot",
        headers=headers,
        data={"language": "en", "question": "Any low stock?"},
    )
    assert unconfigured.status_code == 503

    _setup_copilot_fake(
        app,
        monkeypatch,
        lambda _contents: {
            "answer": "All stocked.",
            "cited_event_ids": [],
            "work_order_title": "Shift Check",
            "tasks": [],
        },
    )

    assert (
        client.post(
            f"/v1/stores/{store_id}/copilot",
            headers=headers,
            data={"language": "fr", "question": "Bonjour"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/stores/{store_id}/copilot",
            headers=headers,
            data={"language": "en", "question": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/v1/stores/{store_id}/copilot",
            headers=headers,
            data={"language": "en"},
            files={"audio": ("too-big.webm", b"x" * (MAX_COPILOT_AUDIO_BYTES + 1), "audio/webm")},
        ).status_code
        == 413
    )

    ai_limiter = app.state.limiters["ai"]
    while len(ai_limiter.entries["copilot:a"]) < ai_limiter.limit:
        ai_limiter.check("copilot:a")
    assert (
        client.post(
            f"/v1/stores/{store_id}/copilot",
            headers=headers,
            data={"language": "en", "question": "Check stock"},
        ).status_code
        == 429
    )


def _audit_payload():
    return {
        "items": [
            {
                "sku_name": "Cola 500ml",
                "brand": "Acme",
                "before_facings": 4,
                "after_facings": 0,
                "delta": -4,
                "status": "out_of_shelf",
            },
            {
                "sku_name": "Salted Chips",
                "brand": None,
                "before_facings": 2,
                "after_facings": 1,
                "delta": -1,
                "status": "misplaced",
            },
            {
                "sku_name": "Mineral Water",
                "brand": "Clear",
                "before_facings": 3,
                "after_facings": 5,
                "delta": 2,
                "status": "restocked",
            },
        ],
        "out_of_shelf_count": 1,
        "misplaced_count": 1,
        "restock_priority": ["Cola 500ml", "Mineral Water"],
        "reasoning_summary": "Cola is out of shelf and chips are misplaced; water was restocked.",
    }


def _audit_upload():
    ok, encoded = cv2.imencode(".jpg", np.zeros((64, 64, 3), dtype=np.uint8))
    assert ok
    image = encoded.tobytes()
    files = {
        "before": ("before.jpg", image, "image/jpeg"),
        "after": ("after.jpg", image, "image/jpeg"),
    }
    return image, files


def test_audit_diff_is_owner_scoped(store, environment):
    client, app, _, data, _ = store
    other = environment[2]("b")
    _, files = _audit_upload()
    response = client.post(
        f"/v1/stores/{data['store']['id']}/shelves/{data['shelves'][0]['id']}/audit-diff",
        headers=other,
        files=files,
    )
    assert response.status_code == 404
    assert app.state.vision_providers["injected"].audit_calls == []


def test_audit_diff_returns_structured_output_and_event_citation(store):
    client, app, headers, data, _ = store
    vision = app.state.vision_providers["injected"]
    vision.available = True
    vision.audit_result = _audit_payload()
    image, files = _audit_upload()
    shelf = data["shelves"][0]
    response = client.post(
        f"/v1/stores/{data['store']['id']}/shelves/{shelf['id']}/audit-diff",
        headers=headers,
        files=files,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["out_of_shelf_count"] == 1
    assert body["misplaced_count"] == 1
    assert body["restock_priority"] == ["Cola 500ml", "Mineral Water"]
    assert body["items"][0]["status"] == "out_of_shelf"
    assert body["shelf_id"] == shelf["id"]
    assert body["event_id"]
    assert vision.audit_calls == [(image, image, shelf["name"])]

    events = client.get(f"/v1/stores/{data['store']['id']}/events", headers=headers).json()["items"]
    audit = next(event for event in events if event["type"] == "planogram_audit")
    assert audit["id"] == body["event_id"]
    assert audit["shelf_id"] == shelf["id"]
    assert audit["out_of_shelf_count"] == 1
    assert audit["misplaced_count"] == 1
    assert audit["summary"] == body["reasoning_summary"]
    assert "items" not in audit
    assert "restock_priority" not in audit


def test_audit_diff_persists_zero_raw_image_bytes(store, tmp_path):
    client, app, headers, data, _ = store
    vision = app.state.vision_providers["injected"]
    vision.available = True
    vision.audit_result = _audit_payload()
    image, files = _audit_upload()
    response = client.post(
        f"/v1/stores/{data['store']['id']}/shelves/{data['shelves'][0]['id']}/audit-diff",
        headers=headers,
        files=files,
    )
    assert response.status_code == 200, response.text

    app.state.db.execute("PRAGMA wal_checkpoint(FULL)")
    database = (tmp_path / "test.sqlite3").read_bytes()
    for marker in (
        image,
        base64.b64encode(image),
        b"data:image",
        b"image_base64",
        b"before_image",
        b"after_image",
    ):
        assert marker not in database

    row = app.state.db.execute(
        "SELECT data FROM events WHERE kind='planogram_audit'"
    ).fetchone()
    payload = json.loads(row["data"])
    assert payload["out_of_shelf_count"] == 1
    assert payload["misplaced_count"] == 1
    assert payload["summary"] == _audit_payload()["reasoning_summary"]
    assert "items" not in payload
    assert "restock_priority" not in payload


def _large_jpeg():
    rng = np.random.default_rng(7)
    noise = rng.integers(0, 256, (1200, 1200, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", noise, [cv2.IMWRITE_JPEG_QUALITY, 95])
    assert ok
    return encoded.tobytes()


def _planogram_audit_events(client, data, headers):
    events = client.get(f"/v1/stores/{data['store']['id']}/events", headers=headers).json()["items"]
    return [event for event in events if event["type"] == "planogram_audit"]


def test_audit_diff_keeps_large_bay_photos_in_memory(store, monkeypatch):
    client, app, headers, data, _ = store
    vision = app.state.vision_providers["injected"]
    vision.available = True
    vision.audit_result = _audit_payload()
    image = _large_jpeg()
    assert 1024 * 1024 < len(image) <= app.state.config.data["limits"]["max_image_bytes"]

    spool_sizes = []
    real_spooled = formparsers.SpooledTemporaryFile

    def recording_spooled(*args, **kwargs):
        spool_sizes.append(kwargs["max_size"])
        return real_spooled(*args, **kwargs)

    monkeypatch.setattr(formparsers, "SpooledTemporaryFile", recording_spooled)
    shelf = data["shelves"][0]
    response = client.post(
        f"/v1/stores/{data['store']['id']}/shelves/{shelf['id']}/audit-diff",
        headers=headers,
        files={
            "before": ("before.jpg", image, "image/jpeg"),
            "after": ("after.jpg", image, "image/jpeg"),
        },
    )
    assert response.status_code == 200, response.text
    assert vision.audit_calls == [(image, image, shelf["name"])]
    accepted_body_limit = app.state.config.data["limits"]["max_image_bytes"] * 2 + 65536
    assert spool_sizes and all(size >= accepted_body_limit for size in spool_sizes)


def test_audit_diff_does_not_fall_back_when_injected_provider_cannot_audit(store, monkeypatch):
    client, app, headers, data, _ = store
    app.state.vision_providers["injected"] = SimpleNamespace(
        available=True, reason="Scan-only test provider", scan=lambda image: []
    )
    calls = []

    def spy_audit(*args, **kwargs):
        calls.append((args, kwargs))
        return _audit_payload()

    monkeypatch.setattr(app.state.gemini_copilot, "available", True, raising=False)
    monkeypatch.setattr(app.state.gemini_copilot, "reason", "Gemini spy", raising=False)
    monkeypatch.setattr(app.state.gemini_copilot, "audit_bay_diff", spy_audit, raising=False)
    _, files = _audit_upload()
    response = client.post(
        f"/v1/stores/{data['store']['id']}/shelves/{data['shelves'][0]['id']}/audit-diff",
        headers=headers,
        files=files,
    )
    assert response.status_code == 503, response.text
    assert calls == []
    assert _planogram_audit_events(client, data, headers) == []


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda payload: payload["items"][0].__setitem__("delta", -3), id="delta"),
        pytest.param(lambda payload: payload.__setitem__("out_of_shelf_count", 2), id="counts"),
        pytest.param(
            lambda payload: payload.__setitem__("restock_priority", ["Unknown SKU"]),
            id="priority",
        ),
    ],
)
def test_audit_diff_rejects_inconsistent_audit_output(store, mutate):
    client, app, headers, data, _ = store
    vision = app.state.vision_providers["injected"]
    vision.available = True
    payload = _audit_payload()
    mutate(payload)
    vision.audit_result = payload
    _, files = _audit_upload()
    response = client.post(
        f"/v1/stores/{data['store']['id']}/shelves/{data['shelves'][0]['id']}/audit-diff",
        headers=headers,
        files=files,
    )
    assert response.status_code == 502, response.text
    assert _planogram_audit_events(client, data, headers) == []
