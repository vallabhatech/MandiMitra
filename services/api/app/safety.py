import hashlib
import io
import os
from uuid import UUID, uuid4
from typing import Literal
from cryptography.fernet import Fernet
from PIL import Image, ImageOps, UnidentifiedImageError
import httpx
from fastapi import APIRouter, Request, Response, HTTPException
from pydantic import Field
from .models import Model, Resolution
from .trade import DB, USER, owned, insert
from .core import require, one, locked

router = APIRouter()


class Device(Model):
    token: str = Field(min_length=16, max_length=4096)
    platform: Literal["android", "web"]


@router.post("/devices/push-tokens")
def register(data: Device, db=DB, user=USER):
    require(user)
    key = os.getenv("DEVICE_ENCRYPTION_KEY")
    if not key:
        raise HTTPException(503, "Push registration unavailable")
    digest = hashlib.sha256(data.token.encode()).hexdigest()
    encrypted = Fernet(key).encrypt(data.token.encode()).decode()
    return one(
        db.execute(
            "INSERT INTO device_tokens(user_id,token_hash,protected_token,platform) VALUES(%s,%s,%s,%s) ON CONFLICT(token_hash) DO UPDATE SET protected_token=excluded.protected_token,updated_at=now() RETURNING id,platform",
            (user.id, digest, encrypted, data.platform),
        )
    )


@router.delete("/devices/push-tokens/{device_id}")
def disable(device_id: UUID, db=DB, user=USER):
    require(user)
    return one(
        db.execute("DELETE FROM device_tokens WHERE id=%s RETURNING id", (device_id,))
    )


@router.put("/blocks/{other}")
def block(other: UUID, db=DB, user=USER):
    require(user)
    one(
        db.execute(
            "SELECT id FROM conversations WHERE %s IN (seller_id,buyer_id) LIMIT 1",
            (other,),
        )
    )
    db.execute(
        "INSERT INTO blocks VALUES(%s,%s) ON CONFLICT DO NOTHING", (user.id, other)
    )
    return {"blocked": True}


@router.delete("/blocks/{other}")
def unblock(other: UUID, db=DB, user=USER):
    require(user)
    db.execute(
        "DELETE FROM blocks WHERE owner_id=%s AND blocked_id=%s", (user.id, other)
    )
    return {"blocked": False}


@router.post("/admin/listings/{listing_id}/pause")
def moderate(listing_id: UUID, data: Resolution, db=DB, user=USER):
    require(user, "admin")
    locked(db, listing_id)
    lot = one(
        db.execute(
            "UPDATE listings SET status='paused',moderation_hold=true,version=version+1 WHERE id=%s AND status='published' RETURNING id,status",
            (listing_id,),
        )
    )
    insert(
        db,
        "moderation",
        dict(actor_id=user.id, listing_id=listing_id, reason=data.resolution),
    )
    return lot


def storage(media_id):
    base = os.getenv("SUPABASE_URL", "")
    key = os.getenv("STORAGE_SERVICE_KEY")
    if not base.startswith("https://") or not key:
        raise HTTPException(503, "Photo storage unavailable")
    return base.rstrip("/") + "/storage/v1/object/mandi-private/" + str(
        media_id
    ) + ".jpg", {"apikey": key, "Authorization": "Bearer " + key}


def clean_image(blob):
    try:
        with Image.open(io.BytesIO(blob)) as image:
            if (
                image.format not in ("JPEG", "PNG", "WEBP")
                or image.width * image.height > 12_000_000
            ):
                raise ValueError()
            image.thumbnail((1600, 1600))
            clean = ImageOps.exif_transpose(image).convert("RGB")
            out = io.BytesIO()
            clean.save(out, "JPEG", quality=85)
            return out.getvalue()
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        raise HTTPException(422, "Unsupported or damaged photo") from None


@router.post("/listings/{listing_id}/media")
async def upload(listing_id: UUID, request: Request, db=DB, user=USER):
    row = owned(db, user, listing_id)
    if row["status"] != "draft":
        raise HTTPException(409, "Add photos to a draft")
    if (
        db.execute(
            "SELECT count(*) AS n FROM media WHERE listing_id=%s", (listing_id,)
        ).fetchone()["n"]
        >= 6
    ):
        raise HTTPException(409, "Photo limit reached")
    image = clean_image(await request.body())
    mid = uuid4()
    url, headers = storage(mid)
    # Insert first. Upload failure rolls back the reference and leaves the draft intact.
    insert(db, "media", dict(id=mid, listing_id=listing_id))
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            result = await client.post(
                url, headers={**headers, "Content-Type": "image/jpeg"}, content=image
            )
            result.raise_for_status()
        except httpx.HTTPError:
            raise HTTPException(503, "Upload failed. Retry from your draft.") from None
    return {"id": mid}


@router.get("/listings/{listing_id}/media")
def photos(listing_id: UUID, db=DB):
    one(db.execute("SELECT id FROM listings WHERE id=%s", (listing_id,)))
    return db.execute(
        "SELECT id FROM media WHERE listing_id=%s ORDER BY created_at", (listing_id,)
    ).fetchall()


@router.get("/media/{mid}")
def photo(mid: UUID, db=DB):
    one(db.execute("SELECT id FROM media WHERE id=%s", (mid,)))
    url, headers = storage(mid)
    try:
        result = httpx.get(url, headers=headers, timeout=10)
        result.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(503, "Photo unavailable") from None
    return Response(result.content, media_type="image/jpeg")


@router.post("/admin/listings/{listing_id}/release")
def release(listing_id: UUID, data: Resolution, db=DB, user=USER):
    require(user, "admin")
    locked(db, listing_id)
    lot = one(
        db.execute(
            "UPDATE listings SET moderation_hold=false,version=version+1 WHERE id=%s AND moderation_hold RETURNING id,status",
            (listing_id,),
        )
    )
    insert(
        db,
        "moderation",
        dict(actor_id=user.id, listing_id=listing_id, reason=data.resolution),
    )
    return lot


class Verification(Model):
    check_label: str = Field(min_length=1, max_length=120)
    reviewer_label: str = Field(min_length=1, max_length=120)


@router.put("/admin/accounts/{uid}/verification")
def verify(uid: UUID, data: Verification, db=DB, user=USER):
    require(user, "admin")
    return one(
        db.execute(
            "INSERT INTO verifications(user_id,check_label,reviewer_label,reviewed_by) VALUES(%s,%s,%s,%s) ON CONFLICT(user_id) DO UPDATE SET check_label=excluded.check_label,reviewer_label=excluded.reviewer_label,reviewed_by=excluded.reviewed_by,reviewed_at=now() RETURNING user_id,check_label,reviewer_label,reviewed_at",
            (uid, data.check_label, data.reviewer_label, user.id),
        )
    )


class Rename(Model):
    name: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=500)


@router.patch("/admin/references/{kind}/{rid}")
def rename(
    kind: Literal["markets", "commodities", "varieties"],
    rid: UUID,
    data: Rename,
    db=DB,
    user=USER,
):
    require(user, "admin")
    if not db.execute("SELECT id FROM " + kind + " WHERE id=%s", (rid,)).fetchone():
        raise HTTPException(404, "Reference unavailable")
    db.execute(
        "SELECT rename_reference(%s,%s,%s,%s)", (kind, rid, data.name, data.reason)
    )
    return {"id": rid, "name": data.name}


@router.get("/admin/audit")
def audit(db=DB, user=USER):
    require(user, "admin")
    return db.execute("SELECT * FROM audit_history(100)").fetchall()
