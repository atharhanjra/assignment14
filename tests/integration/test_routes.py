"""
Integration tests for the user and calculation routes.

These send real HTTP requests to the app with TestClient and use the real
PostgreSQL database. Locally, start it first with: docker compose up -d db
"""

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.models.user import User
from app.security import verify_password
from main import app

client = TestClient(app)

USER = {"username": "alice", "email": "alice@example.com", "password": "secret123"}


@pytest.fixture(autouse=True)
def fresh_tables():
    """Give every test empty tables."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def register_alice():
    """Register the test user and return their id."""
    return client.post("/users/register", json=USER).json()["id"]


# ---------- User routes ----------

def test_register_user():
    """Registering returns 201 and the user, but never the password."""
    response = client.post("/users/register", json=USER)
    assert response.status_code == 201
    data = response.json()
    assert data["username"] == "alice"
    assert data["email"] == "alice@example.com"
    assert "password" not in data
    assert "password_hash" not in data


def test_register_saves_hashed_password():
    """The database stores a hash, not the plain password."""
    client.post("/users/register", json=USER)
    db = SessionLocal()
    user = db.query(User).filter(User.username == "alice").first()
    db.close()
    assert user.password_hash != "secret123"
    assert verify_password("secret123", user.password_hash)


@pytest.mark.parametrize("second_user", [
    {"username": "alice", "email": "other@example.com", "password": "secret123"},
    {"username": "bob", "email": "alice@example.com", "password": "secret123"},
])
def test_register_duplicate(second_user):
    """A duplicate username or email returns 400."""
    client.post("/users/register", json=USER)
    response = client.post("/users/register", json=second_user)
    assert response.status_code == 400
    assert response.json()["error"] == "Username or email already registered"


@pytest.mark.parametrize("changes", [
    {"email": "not-an-email"},
    {"password": "short"},
    {"username": "ab"},
])
def test_register_invalid_data(changes):
    """Invalid registration data is rejected with 400."""
    response = client.post("/users/register", json={**USER, **changes})
    assert response.status_code == 400
    assert "error" in response.json()


def test_login_success_returns_token():
    """The right email and password return a JWT and the user."""
    client.post("/users/register", json=USER)
    response = client.post("/users/login", json={"email": "alice@example.com", "password": "secret123"})
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert data["access_token"]
    assert data["user"]["username"] == "alice"


@pytest.mark.parametrize("credentials", [
    {"email": "alice@example.com", "password": "wrongpass"},
    {"email": "nobody@example.com", "password": "secret123"},
])
def test_login_failure(credentials):
    """A wrong password or unknown email returns 401."""
    client.post("/users/register", json=USER)
    response = client.post("/users/login", json=credentials)
    assert response.status_code == 401
    assert response.json()["error"] == "Invalid email or password"


def test_me_with_valid_token():
    """/users/me returns the logged-in user when given their token."""
    client.post("/users/register", json=USER)
    token = client.post(
        "/users/login", json={"email": "alice@example.com", "password": "secret123"}
    ).json()["access_token"]
    response = client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["username"] == "alice"


@pytest.mark.parametrize("headers, expected_error", [
    ({}, "Not authenticated"),
    ({"Authorization": "Bearer not-a-real-token"}, "Invalid or expired token"),
])
def test_me_without_valid_token(headers, expected_error):
    """/users/me returns 401 without a valid token."""
    response = client.get("/users/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == expected_error


@pytest.mark.parametrize("path", ["/register", "/login", "/dashboard"])
def test_pages_load(path):
    """The register and login pages are served."""
    response = client.get(path)
    assert response.status_code == 200
    assert "<form" in response.text


# ---------- Calculation routes (BREAD) ----------

def auth_headers(username="alice"):
    """Register and log in a user, and return the header that carries their token."""
    user = {"username": username, "email": f"{username}@example.com", "password": "secret123"}
    client.post("/users/register", json=user)
    token = client.post(
        "/users/login", json={"email": user["email"], "password": "secret123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def add(headers, a=2, b=3, calc_type="Add"):
    """Add a calculation as the user whose token is in headers."""
    return client.post("/calculations", json={"a": a, "b": b, "type": calc_type}, headers=headers)


def test_full_bread_flow():
    """Add, read, browse, edit, and delete one calculation."""
    headers = auth_headers()

    # Add
    response = add(headers)
    assert response.status_code == 201
    calc = response.json()
    assert calc["result"] == 5
    calc_id = calc["id"]

    # Read
    response = client.get(f"/calculations/{calc_id}", headers=headers)
    assert response.status_code == 200
    assert response.json()["type"] == "Add"

    # Browse
    response = client.get("/calculations", headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1

    # Edit (and check the change was saved)
    response = client.put(
        f"/calculations/{calc_id}", json={"a": 4, "b": 5, "type": "Multiply"}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["result"] == 20
    assert client.get(f"/calculations/{calc_id}", headers=headers).json()["result"] == 20

    # Delete
    response = client.delete(f"/calculations/{calc_id}", headers=headers)
    assert response.status_code == 204
    assert client.get(f"/calculations/{calc_id}", headers=headers).status_code == 404


def test_browse_empty():
    """Browse returns an empty list for a user with no calculations."""
    response = client.get("/calculations", headers=auth_headers())
    assert response.status_code == 200
    assert response.json() == []


def test_browse_only_shows_own_calculations():
    """Each user only sees their own calculations."""
    alice = auth_headers("alice")
    bob = auth_headers("bob")
    add(alice, 1, 1)
    add(alice, 2, 2)
    add(bob, 3, 3)
    assert len(client.get("/calculations", headers=alice).json()) == 2
    bob_calcs = client.get("/calculations", headers=bob).json()
    assert len(bob_calcs) == 1
    assert bob_calcs[0]["result"] == 6


def test_delete_does_not_affect_other_calculations():
    """Deleting one calculation leaves the others alone."""
    headers = auth_headers()
    first_id = add(headers, 1, 1).json()["id"]
    second_id = add(headers, 2, 2).json()["id"]
    client.delete(f"/calculations/{first_id}", headers=headers)
    remaining = client.get("/calculations", headers=headers).json()
    assert [calc["id"] for calc in remaining] == [second_id]


@pytest.mark.parametrize("calc_type, a, b, expected", [
    ("Add", 2, 3, 5),
    ("Sub", 10, 4, 6),
    ("Multiply", 4, 5, 20),
    ("Divide", 10, 4, 2.5),
])
def test_add_each_type(calc_type, a, b, expected):
    """Every calculation type is computed and saved correctly."""
    response = add(auth_headers(), a, b, calc_type)
    assert response.status_code == 201
    assert response.json()["result"] == expected


@pytest.mark.parametrize("bad_data", [
    {"a": 1, "b": 2, "type": "Modulus"},   # not an allowed type
    {"a": 1, "b": 0, "type": "Divide"},    # dividing by zero
    {"a": "abc", "b": 2, "type": "Add"},   # not a number
    {"a": 1, "type": "Add"},               # missing b
])
def test_add_invalid_data(bad_data):
    """Invalid calculation data is rejected with 400 and nothing is saved."""
    headers = auth_headers()
    response = client.post("/calculations", json=bad_data, headers=headers)
    assert response.status_code == 400
    assert "error" in response.json()
    assert client.get("/calculations", headers=headers).json() == []


def test_add_ignores_user_id_in_request():
    """The owner comes from the token, so a user can't add to someone else's account."""
    alice = auth_headers("alice")
    bob = auth_headers("bob")
    bob_id = client.get("/users/me", headers=bob).json()["id"]
    response = client.post(
        "/calculations", json={"a": 1, "b": 2, "type": "Add", "user_id": bob_id}, headers=alice
    )
    assert response.status_code == 201
    assert response.json()["user_id"] != bob_id
    assert client.get("/calculations", headers=bob).json() == []


@pytest.mark.parametrize("method, path", [
    ("get", "/calculations"),
    ("get", "/calculations/1"),
    ("put", "/calculations/1"),
    ("post", "/calculations"),
    ("delete", "/calculations/1"),
])
def test_routes_require_login(method, path):
    """Every calculation route returns 401 without a token."""
    if method in ("put", "post"):
        response = getattr(client, method)(path, json={"a": 1, "b": 2, "type": "Add"})
    else:
        response = getattr(client, method)(path)
    assert response.status_code == 401
    assert response.json()["error"] == "Not authenticated"


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_missing_calculation_returns_404(method):
    """Read, Edit, and Delete return 404 for an id that doesn't exist."""
    headers = auth_headers()
    if method == "put":
        response = client.put(
            "/calculations/999", json={"a": 1, "b": 2, "type": "Add"}, headers=headers
        )
    else:
        response = getattr(client, method)("/calculations/999", headers=headers)
    assert response.status_code == 404
    assert response.json()["error"] == "Calculation not found"


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_cannot_access_another_users_calculation(method):
    """A user can't read, edit, or delete someone else's calculation."""
    alice = auth_headers("alice")
    bob = auth_headers("bob")
    calc_id = add(alice).json()["id"]
    if method == "put":
        response = client.put(
            f"/calculations/{calc_id}", json={"a": 9, "b": 9, "type": "Add"}, headers=bob
        )
    else:
        response = getattr(client, method)(f"/calculations/{calc_id}", headers=bob)
    assert response.status_code == 404
    # Alice's calculation is unchanged
    assert client.get(f"/calculations/{calc_id}", headers=alice).json()["result"] == 5


def test_edit_with_invalid_data():
    """Editing with invalid data is rejected and the calculation is unchanged."""
    headers = auth_headers()
    calc_id = add(headers).json()["id"]
    response = client.put(
        f"/calculations/{calc_id}", json={"a": 1, "b": 0, "type": "Divide"}, headers=headers
    )
    assert response.status_code == 400
    assert client.get(f"/calculations/{calc_id}", headers=headers).json()["result"] == 5