"""알림 라우팅 규칙·채널 CRUD — 관리자 게이트·update/delete·채널 upsert·404. 비PHI."""


def _mk_rule(client, admin_headers, name="r1", **kw):
    return client.post("/api/v1/alert-rules",
                       json={"name": name, "match_type": "*", "match_severity": "*",
                             "channels": ["c"], **kw}, headers=admin_headers)


def test_admin_only_gate(client, doctor_headers, admin_headers):
    assert client.get("/api/v1/alert-rules", headers=doctor_headers).status_code == 403
    assert client.get("/api/v1/alert-channels", headers=doctor_headers).status_code == 403
    assert client.get("/api/v1/alert-rules", headers=admin_headers).status_code == 200


def test_rule_update_delete(client, admin_headers):
    rid = _mk_rule(client, admin_headers, name="patients", match_type="patient_*").json()["data"]["id"]
    # list 반영
    lst = client.get("/api/v1/alert-rules", headers=admin_headers).json()
    assert lst["meta"]["count"] == 1 and lst["data"][0]["matchType"] == "patient_*"
    # update
    up = client.put(f"/api/v1/alert-rules/{rid}",
                    json={"name": "patients", "match_type": "device_*", "match_severity": "high",
                          "channels": ["c", "d"]}, headers=admin_headers)
    assert up.status_code == 200
    assert up.json()["data"]["matchType"] == "device_*"
    assert up.json()["data"]["matchSeverity"] == "high"
    # delete
    d = client.delete(f"/api/v1/alert-rules/{rid}", headers=admin_headers)
    assert d.status_code == 200 and d.json()["data"]["deleted"] is True
    assert client.get("/api/v1/alert-rules", headers=admin_headers).json()["meta"]["count"] == 0


def test_rule_update_delete_404(client, admin_headers):
    body = {"name": "x", "match_type": "*", "match_severity": "*", "channels": []}
    assert client.put("/api/v1/alert-rules/nope", json=body, headers=admin_headers).status_code == 404
    assert client.delete("/api/v1/alert-rules/nope", headers=admin_headers).status_code == 404


def test_channel_upsert_list_delete(client, admin_headers):
    # create
    c1 = client.post("/api/v1/alert-channels",
                     json={"name": "slack", "target": "TWIN_CH_SLACK"}, headers=admin_headers)
    assert c1.status_code == 201
    # upsert(동일 name) → 갱신
    c2 = client.post("/api/v1/alert-channels",
                     json={"name": "slack", "target": "TWIN_CH_NTFY", "enabled": False},
                     headers=admin_headers)
    assert c2.status_code == 201
    lst = client.get("/api/v1/alert-channels", headers=admin_headers).json()
    assert lst["meta"]["count"] == 1                       # upsert(중복 생성 아님)
    ch = lst["data"][0]
    assert ch["target"] == "TWIN_CH_NTFY" and ch["enabled"] is False  # 참조키만 노출
    # delete
    assert client.delete("/api/v1/alert-channels/slack", headers=admin_headers).status_code == 200
    assert client.delete("/api/v1/alert-channels/slack", headers=admin_headers).status_code == 404


def test_dispatches_empty_nonphi(client, admin_headers):
    r = client.get("/api/v1/alert-rules/dispatches", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["meta"]["count"] == 0
    assert "비PHI" in r.json()["meta"]["note"]
