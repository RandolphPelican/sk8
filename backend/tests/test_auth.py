from httpx import AsyncClient


async def test_register_user(client: AsyncClient):
    """Test user registration"""
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "test_user",
            "email": "test@example.com",
            "password": "testpass123",
            "stance": "regular", "accept_terms": True
        }
    )
    
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


async def test_register_duplicate_username(client: AsyncClient):
    """Test registering with duplicate username"""
    user_data = {
        "username": "duplicate",
        "email": "test1@example.com",
        "password": "testpass123",
        "stance": "regular", "accept_terms": True
    }
    
    # Register first time
    await client.post("/api/v1/auth/register", json=user_data)
    
    # Try to register again with same username
    user_data["email"] = "test2@example.com"
    response = await client.post("/api/v1/auth/register", json=user_data)
    
    assert response.status_code == 400
    assert "already registered" in response.json()["detail"].lower()


async def test_login(client: AsyncClient):
    """Test user login"""
    # Register user
    await client.post(
        "/api/v1/auth/register",
        json={
            "username": "login_test",
            "email": "login@example.com",
            "password": "testpass123",
            "stance": "goofy", "accept_terms": True
        }
    )
    
    # Login
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "login_test",
            "password": "testpass123"
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data


async def test_login_invalid_credentials(client: AsyncClient):
    """Test login with wrong password"""
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "username": "nonexistent",
            "password": "wrongpass"
        }
    )
    
    assert response.status_code == 401


async def test_get_current_user(client: AsyncClient):
    """Test getting current user info"""
    # Register and get token
    reg_response = await client.post(
        "/api/v1/auth/register",
        json={
            "username": "me_test",
            "email": "me@example.com",
            "password": "testpass123",
            "stance": "regular", "accept_terms": True
        }
    )
    token = reg_response.json()["access_token"]
    
    # Get current user
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "me_test"
    assert data["stance"] == "regular"
    assert data["wins"] == 0
    assert data["losses"] == 0


async def test_usernames_ignore_capitals(client: AsyncClient):
    """No look-alike accounts, and a capital typed at login still gets you in."""
    first = {"username": "Tony", "email": "Tony@Example.com", "password": "testpass123",
             "stance": "regular", "accept_terms": True}
    assert (await client.post("/api/v1/auth/register", json=first)).status_code == 201

    copycat = await client.post("/api/v1/auth/register", json={**first, "username": "tONY", "email": "x@y.com"})
    assert copycat.status_code == 400
    same_mailbox = await client.post("/api/v1/auth/register", json={**first, "username": "other", "email": "tony@example.COM"})
    assert same_mailbox.status_code == 400

    login = await client.post("/api/v1/auth/login", json={"username": "tony", "password": "testpass123"})
    assert login.status_code == 200
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.json()["username"] == "Tony"  # shown the way it was typed
    assert me.json()["email"] == "tony@example.com"


async def test_forged_token_rejected(client: AsyncClient):
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.token"})
    assert resp.status_code == 401
