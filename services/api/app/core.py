"""Request-scoped identity and transaction. No client has database credentials."""

from decimal import Decimal
import hashlib
import json
import os
from dataclasses import dataclass
from uuid import UUID
import httpx
import jwt
import psycopg
from fastapi import Depends, Header, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


@dataclass
class Identity:
    id: UUID | None = None
    role: str = "anonymous"


def identity(authorization: str | None = Header(None)):
    if authorization is None:
        return Identity()
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        raise HTTPException(401, "Invalid session")
    base = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not base.startswith("https://") or not key:
        raise HTTPException(503, "Identity service unavailable")
    try:
        response = httpx.get(
            base + "/auth/v1/user",
            headers={"Authorization": "Bearer " + token, "apikey": key},
            timeout=5,
        )
        if response.status_code in (401, 403):
            raise HTTPException(401, "Invalid session")
        response.raise_for_status()
        user = response.json()
        # The provider has just verified this exact token. Bind its claims to
        # that response and the configured project before deriving privileges.
        claims = jwt.decode(
            token,
            options={
                "verify_signature": False,
                "verify_exp": True,
                "verify_aud": True,
                "verify_iss": True,
                "require": ["exp", "aud", "iss", "sub"],
            },
            audience="authenticated",
            issuer=base + "/auth/v1",
        )
        if claims["sub"] != user["id"]:
            raise ValueError()
        role = user.get("app_metadata", {}).get("mandi_role", "member")
        if role == "admin" and claims.get("aal") != "aal2":
            raise HTTPException(403, "Administrator MFA required")
        return Identity(UUID(user["id"]), role)
    except (ValueError, KeyError, jwt.InvalidTokenError):
        raise HTTPException(401, "Invalid session") from None
    except httpx.HTTPError:
        raise HTTPException(503, "Identity service unavailable") from None


def transaction(user=Depends(identity)):
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise HTTPException(503, "Database unavailable")
    with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=4) as db:
        db.execute("SET LOCAL ROLE mandi_request")
        db.execute("SET LOCAL search_path=mandi,pg_catalog")
        db.execute(
            "SELECT set_config('mandi.actor',%s,true),set_config('mandi.role',%s,true)",
            (str(user.id or ""), user.role),
        )
        if user.role == "member":
            enrollment = db.execute(
                "SELECT role FROM enrollments WHERE id=%s", (user.id,)
            ).fetchone()
            if enrollment:
                user.role = enrollment["role"]
                db.execute("SELECT set_config('mandi.role',%s,true)", (user.role,))
        yield db


def require(user, role=None):
    if not user.id:
        raise HTTPException(401, "Sign in required")
    if role and user.role != role:
        raise HTTPException(403, "Permission denied")


def one(cursor):
    row = cursor.fetchone()
    if row is None:
        raise HTTPException(404, "Resource unavailable")
    return row


def locked(db, listing_id):
    db.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (str(listing_id),)
    )


def replay(db, user, request: Request, key: UUID | None, payload, operation):
    if key is None:
        return operation()
    digest = hashlib.sha256(
        (
            request.method
            + request.url.path
            + json.dumps(jsonable_encoder(payload), sort_keys=True)
        ).encode()
    ).hexdigest()
    inserted = db.execute(
        "INSERT INTO requests VALUES(%s,%s,%s,NULL) ON CONFLICT DO NOTHING RETURNING key",
        (user.id, key, digest),
    ).fetchone()
    if not inserted:
        record = one(
            db.execute(
                "SELECT digest,result FROM requests WHERE actor_id=%s AND key=%s",
                (user.id, key),
            )
        )
        if record["digest"] != digest:
            raise HTTPException(409, "Key already used for another request")
        return record["result"]
    result = operation()
    db.execute(
        "UPDATE requests SET result=%s WHERE actor_id=%s AND key=%s",
        (Jsonb(jsonable_encoder(result, custom_encoder={Decimal: str})), user.id, key),
    )
    return result
