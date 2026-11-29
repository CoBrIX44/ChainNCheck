from fastapi.testclient import TestClient

from tests.conftest import register


def test_health(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "sqlite"}


def test_api_prefix_routing(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "sqlite"}

    reg = client.post(
        "/api/auth/register",
        json={"email": "api@x.in", "name": "api", "password": "s3cret-pass", "role": "reviewer"},
    )
    assert reg.status_code == 201
    assert client.get("/api/auth/me").json()["email"] == "api@x.in"


def test_normalize_database_url_for_supabase():
    from app.config import normalize_database_url

    assert (
        normalize_database_url(
            "postgres://postgres.ref:pw@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true&sslmode=require&supa=base-pooler.x"
        )
        == "postgresql+psycopg://postgres.ref:pw@aws-0-ap-northeast-1.pooler.supabase.com:6543/postgres?sslmode=require"
    )
    assert normalize_database_url("sqlite:///./chainncheck.db") == "sqlite:///./chainncheck.db"


def test_first_user_is_admin_and_others_cannot_self_assign_admin(client: TestClient):
    assert register(client, "a@x.in").json()["role"] == "admin"
    assert register(client, "b@x.in", role="admin").status_code == 403
    assert register(client, "c@x.in", role="approver").json()["role"] == "approver"


def test_duplicate_email_rejected(client: TestClient):
    register(client, "a@x.in")
    assert register(client, "A@x.in").status_code == 409


def test_login_me_logout(client: TestClient):
    register(client, "a@x.in")
    client.cookies.clear()
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json={"email": "a@x.in", "password": "wrong-pass"}).status_code == 401
    assert client.post("/auth/login", json={"email": "a@x.in", "password": "s3cret-pass"}).status_code == 200
    assert client.get("/auth/me").json()["email"] == "a@x.in"
    client.post("/auth/logout")
    client.cookies.clear()
    assert client.get("/auth/me").status_code == 401


def test_tampered_token_rejected(client: TestClient):
    register(client, "a@x.in")
    client.cookies.clear()
    client.cookies.set("cnc_session", "not.a.jwt")
    assert client.get("/auth/me").status_code == 401


def test_project_membership_guard(client: TestClient):
    register(client, "admin@x.in")  # first → admin
    client.cookies.clear()

    register(client, "rev1@x.in")
    p = client.post("/projects", json={"name": "Devgarh–Kanakpur 4-laning", "nh_number": "NH-1099"})
    assert p.status_code == 201
    pid = p.json()["id"]
    assert [x["id"] for x in client.get("/projects").json()] == [pid]
    client.cookies.clear()

    register(client, "rev2@x.in")
    assert client.get(f"/projects/{pid}").status_code == 404  # not a member
    assert client.get("/projects").json() == []
    client.cookies.clear()

    client.post("/auth/login", json={"email": "admin@x.in", "password": "s3cret-pass"})
    assert client.get(f"/projects/{pid}").status_code == 200  # admin sees all


def test_approver_cannot_create_project(client: TestClient):
    register(client, "admin@x.in")
    client.cookies.clear()
    register(client, "ap@x.in", role="approver")
    assert client.post("/projects", json={"name": "X"}).status_code == 403
