from __future__ import annotations

import unittest
from tests.test_base import CloudAxisTestCase


class TestAuthApi(CloudAxisTestCase):
    """Authentication and session lifecycle integration tests."""

    async def test_login_success_all_roles(self):
        roles_creds = [
            ("admin@cloudaxis.com", "AdminPass123!", "admin"),
            ("engineer@cloudaxis.com", "EngPass123!", "engineer"),
            ("manager@cloudaxis.com", "MgrPass123!", "manager"),
            ("viewer@cloudaxis.com", "ViewPass123!", "viewer"),
        ]
        for email, password, expected_role in roles_creds:
            token, refresh, user = await self.login(email, password)
            self.assertIsNotNone(token, f"Login failed for {email}")
            self.assertIsNotNone(refresh, f"Missing refresh token for {email}")
            self.assertIsNotNone(user, f"Missing user object for {email}")
            self.assertEqual(user["role"].lower(), expected_role)

    async def test_login_invalid_credentials(self):
        resp = await self.client.post("/api/v1/auth/login", json={"email": "admin@cloudaxis.com", "password": "WrongPassword!"})
        self.assertEqual(resp.status_code, 401)
        data = resp.json()
        self.assertTrue(data.get("error"))

    async def test_login_nonexistent_email(self):
        resp = await self.client.post("/api/v1/auth/login", json={"email": "nonexistent@cloudaxis.com", "password": "Password123!"})
        self.assertEqual(resp.status_code, 401)

    async def test_public_registration_pins_viewer_role(self):
        # Even if attacker requests admin role, registration must force viewer
        payload = {
            "name": "New Developer",
            "email": "newdev@cloudaxis.com",
            "password": "Password123!",
            "role_name": "admin",
            "roleName": "admin",
        }
        resp = await self.client.post("/api/v1/auth/register", json=payload)
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertIn("user", data)
        self.assertEqual(data["user"]["role"].lower(), "viewer")

    async def test_public_registration_duplicate_email(self):
        payload = {
            "name": "Duplicate User",
            "email": "admin@cloudaxis.com",
            "password": "Password123!",
        }
        resp = await self.client.post("/api/v1/auth/register", json=payload)
        self.assertIn(resp.status_code, [409, 422])

    async def test_token_refresh_lifecycle(self):
        _, refresh_token, _ = await self.login("engineer@cloudaxis.com", "EngPass123!")
        self.assertIsNotNone(refresh_token)

        resp = await self.client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("access_token", data)
        self.assertIn("refresh_token", data)

    async def test_token_refresh_invalid_token(self):
        resp = await self.client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid.tampered.token"})
        self.assertEqual(resp.status_code, 401)

    async def test_logout_endpoint(self):
        _, refresh_token, _ = await self.login("viewer@cloudaxis.com", "ViewPass123!")
        resp = await self.client.post("/api/v1/auth/logout", json={"refresh_token": refresh_token})
        self.assertEqual(resp.status_code, 204)

    async def test_auth_me_endpoint(self):
        # 1. Without token -> 401
        r_unauth = await self.client.get("/api/v1/auth/me")
        self.assertEqual(r_unauth.status_code, 401)

        # 2. With token -> 200
        token, _, _ = await self.login("manager@cloudaxis.com", "MgrPass123!")
        r_auth = await self.client.get("/api/v1/auth/me", headers=self.auth_headers(token))
        self.assertEqual(r_auth.status_code, 200)
        user_data = r_auth.json()
        self.assertEqual(user_data["email"], "manager@cloudaxis.com")
        self.assertEqual(user_data["role"].lower(), "manager")

    async def test_inactive_account_rejected_across_lifecycle(self):
        admin_token, _, _ = await self.login("admin@cloudaxis.com", "AdminPass123!")

        # 1. Create a target user via admin
        create_resp = await self.client.post(
            "/api/v1/users/",
            headers=self.auth_headers(admin_token),
            json={
                "name": "Deactivation Target",
                "email": "target_deactivate@cloudaxis.com",
                "password": "Password123!",
                "roleName": "viewer",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        target_uid = create_resp.json()["id"]

        # 2. Login to get tokens before deactivation
        user_token, user_refresh, _ = await self.login("target_deactivate@cloudaxis.com", "Password123!")
        self.assertIsNotNone(user_token)

        # 3. Deactivate user via admin
        deact_resp = await self.client.put(
            f"/api/v1/users/{target_uid}",
            headers=self.auth_headers(admin_token),
            json={"isActive": False},
        )
        self.assertEqual(deact_resp.status_code, 200)
        self.assertFalse(deact_resp.json()["isActive"])

        # 4. Verify login is blocked (401)
        r_login = await self.client.post(
            "/api/v1/auth/login",
            json={"email": "target_deactivate@cloudaxis.com", "password": "Password123!"},
        )
        self.assertEqual(r_login.status_code, 401)

        # 5. Verify refresh is blocked (401)
        r_ref = await self.client.post("/api/v1/auth/refresh", json={"refresh_token": user_refresh})
        self.assertEqual(r_ref.status_code, 401)

        # 6. Verify existing bearer token is rejected (401)
        r_bearer = await self.client.get("/api/v1/auth/me", headers=self.auth_headers(user_token))
        self.assertEqual(r_bearer.status_code, 401)


if __name__ == "__main__":
    unittest.main()
