import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4
from fastapi import HTTPException
from PIL import Image
from fastapi.testclient import TestClient
from services.api.app.main import app
from services.api.app.safety import clean_image
from services.api.app.core import identity


class Boundary(unittest.TestCase):
    def test_file_signature(self):
        with self.assertRaises(HTTPException):
            clean_image(b"invalid")
        stream = io.BytesIO()
        Image.new("RGB", (4, 4)).save(stream, "PNG")
        self.assertTrue(clean_image(stream.getvalue()).startswith(b"\xff\xd8"))

    def test_request_size(self):
        with TestClient(app) as client:
            r = client.post("/api/v1/listings", content=b"x" * 33000)
            self.assertEqual(r.status_code, 413)
            self.assertEqual(r.json()["error"]["request_id"], r.headers["X-Request-ID"])

    def test_session_claims(self):
        import jwt
        import httpx

        user = str(uuid4())
        issuer = "https://synthetic.invalid/auth/v1"
        claims = dict(
            sub=user,
            exp=datetime.now(timezone.utc) + timedelta(minutes=1),
            aud="authenticated",
            iss=issuer,
        )
        token = jwt.encode(claims, "x" * 40)
        response = httpx.Response(
            200,
            request=httpx.Request("GET", issuer + "/user"),
            json={
                "id": user,
                "app_metadata": {},
                "user_metadata": {"mandi_role": "admin"},
            },
        )
        with (
            patch.dict(
                "os.environ",
                SUPABASE_URL="https://synthetic.invalid",
                SUPABASE_PUBLISHABLE_KEY="fixture",
            ),
            patch("httpx.get", return_value=response),
        ):
            self.assertEqual(identity("Bearer " + token).role, "member")
            bad = jwt.encode(dict(claims, aud="wrong-project"), "x" * 40)
            with self.assertRaises(HTTPException) as e:
                identity("Bearer " + bad)
            self.assertEqual(e.exception.status_code, 401)
            response.read()

    def test_route_contract(self):
        schema = app.openapi()["paths"]
        for path in [
            "prices",
            "prices/series",
            "markets/compare",
            "forecasts",
            "me",
            "me/bids",
            "me/listings",
            "reports",
            "devices/push-tokens",
            "admin/reports",
        ]:
            self.assertIn("/api/v1/" + path, schema)
        self.assertNotIn("protected_token", json.dumps(schema))
