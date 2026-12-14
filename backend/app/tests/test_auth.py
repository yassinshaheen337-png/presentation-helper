from __future__ import annotations

from app.tests.conftest import register


def test_register_login_logout_flow(client):
    data = register(client, "flow@example.edu", name="Dr. Flow")
    assert data["email"] == "flow@example.edu"
    assert data["workspace_id"]
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["display_name"] == "Dr. Flow"

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401

    bad = client.post(
        "/api/v1/auth/login", json={"email": "flow@example.edu", "password": "wrong-password"}
    )
    assert bad.status_code == 401

    good = client.post(
        "/api/v1/auth/login",
        json={"email": "FLOW@example.edu", "password": "correct-horse-battery"},
    )
    assert good.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200


def test_duplicate_email_rejected(client):
    register(client, "dupe@example.edu")
    again = client.post(
        "/api/v1/auth/register",
        json={
            "email": "dupe@example.edu",
            "password": "another-long-password",
            "display_name": "Other",
            "locale": "ar",
        },
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "email_taken"


def test_weak_password_rejected(client):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "weak@example.edu", "password": "short", "display_name": "X", "locale": "en"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_input"


def test_profile_update_and_admin_guard(client, professor):
    updated = client.patch(
        "/api/v1/auth/profile",
        json={
            "academic_title": "Associate Professor",
            "institution": "University of Test",
            "department": "Biology",
            "preferred_language": "ar",
            "bio": "",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["profile"]["institution"] == "University of Test"
    assert client.get("/api/v1/admin/overview").status_code == 403


def test_admin_can_view_overview(client):
    register(client, "admin@example.edu", name="Owner")
    overview = client.get("/api/v1/admin/overview")
    assert overview.status_code == 200
    payload = overview.json()
    assert payload["storage"]["book_count"] >= 0
    assert any(user["role"] == "owner" for user in payload["users"])
