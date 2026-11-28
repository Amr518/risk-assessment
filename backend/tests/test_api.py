import unittest
from fastapi.testclient import TestClient
from main import app, init_db

class TestFullstackBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = TestClient(app)

    def test_dashboard_data(self):
        res = self.client.get("/api/data")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ready")

    def test_records_crud(self):
        res = self.client.get("/api/records")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(len(res.json()), 1)

if __name__ == "__main__":
    unittest.main()
