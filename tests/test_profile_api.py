import time
import unittest

from backend import create_app
from backend.db import get_db


class ProfileApiSmokeTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

        stamp = int(time.time() * 1000)
        self.email = f"profile_smoke_{stamp}@example.com"
        self.password = "secret123"

    def test_profile_endpoints_smoke(self):
        with self.app.app_context():
            db = get_db()
            db.users.delete_many({"email": self.email})

        signup_payload = {
            "name": "Profile Smoke",
            "email": self.email,
            "password": self.password,
        }
        signup_res = self.client.post("/signup", json=signup_payload)
        self.assertEqual(signup_res.status_code, 201, signup_res.get_data(as_text=True))

        login_payload = {
            "email": self.email,
            "password": self.password,
        }
        login_res = self.client.post("/login", json=login_payload)
        self.assertEqual(login_res.status_code, 200, login_res.get_data(as_text=True))

        stats_res = self.client.get("/api/profile/stats")
        self.assertEqual(stats_res.status_code, 200, stats_res.get_data(as_text=True))

        activity_res = self.client.get("/api/profile/activity")
        self.assertEqual(activity_res.status_code, 200, activity_res.get_data(as_text=True))

        update_payload = {
            "name": "Profile Smoke Updated",
            "email": self.email,
            "bio": "smoke test bio",
        }
        update_res = self.client.post("/api/profile/update", json=update_payload)
        self.assertEqual(update_res.status_code, 200, update_res.get_data(as_text=True))

        change_password_payload = {
            "current_password": self.password,
            "new_password": "secret1234",
        }
        change_password_res = self.client.post(
            "/api/profile/change-password",
            json=change_password_payload,
        )
        self.assertEqual(change_password_res.status_code, 200, change_password_res.get_data(as_text=True))

        sessions_res = self.client.get("/api/profile/sessions")
        self.assertEqual(sessions_res.status_code, 200, sessions_res.get_data(as_text=True))

        delete_res = self.client.delete("/api/profile/delete")
        self.assertEqual(delete_res.status_code, 200, delete_res.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
