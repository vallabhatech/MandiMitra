from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, Request, Query
from .core import require, one, replay
from .models import Enrollment, Profile, Language, Message, Report, Resolution
from .trade import DB, USER, Key, insert

router = APIRouter()


@router.get("/reference/languages")
def languages():
    return {"en": "English", "te": "తెలుగు", "hi": "हिन्दी"}


@router.get("/reference/roles")
def roles():
    return {"farmer": "Sell produce", "buyer": "Find produce and bid"}


@router.get("/me")
def me(db=DB, user=USER):
    require(user)
    db.execute("INSERT INTO profiles(id) VALUES(%s) ON CONFLICT DO NOTHING", (user.id,))
    return dict(
        one(db.execute("SELECT * FROM profiles WHERE id=%s", (user.id,))),
        role=user.role,
    )


@router.patch("/me")
def profile(data: Profile, db=DB, user=USER):
    me(db, user)
    return one(
        db.execute(
            "UPDATE profiles SET display_name=%s,district=%s WHERE id=%s RETURNING *",
            (data.display_name, data.district, user.id),
        )
    )


@router.put("/me/language")
def language(data: Language, db=DB, user=USER):
    me(db, user)
    return one(
        db.execute(
            "UPDATE profiles SET language=%s WHERE id=%s RETURNING *",
            (data.language, user.id),
        )
    )


@router.get("/conversations")
def conversations(db=DB, user=USER):
    require(user)
    return db.execute("SELECT * FROM conversations ORDER BY id").fetchall()


@router.get("/conversations/{cid}/messages")
def history(
    cid: UUID,
    before: UUID | None = None,
    limit: int = Query(50, ge=1, le=100),
    db=DB,
    user=USER,
):
    require(user)
    one(db.execute("SELECT id FROM conversations WHERE id=%s", (cid,)))
    return db.execute(
        "SELECT * FROM messages WHERE conversation_id=%s AND (%s::uuid IS NULL OR (created_at,id)<(SELECT created_at,id FROM messages WHERE conversation_id=%s AND id=%s)) ORDER BY created_at DESC,id DESC LIMIT %s",
        (cid, before, cid, before, limit),
    ).fetchall()


@router.post("/conversations/{cid}/messages", status_code=201)
def send(cid: UUID, data: Message, request: Request, key: Key = None, db=DB, user=USER):
    require(user)
    one(db.execute("SELECT id FROM conversations WHERE id=%s", (cid,)))
    return replay(
        db,
        user,
        request,
        key,
        data,
        lambda: insert(
            db, "messages", dict(conversation_id=cid, sender_id=user.id, body=data.body)
        ),
    )


@router.get("/me/notifications")
def notifications(db=DB, user=USER):
    require(user)
    return db.execute(
        "SELECT * FROM notifications ORDER BY created_at DESC LIMIT 100"
    ).fetchall()


@router.post("/notifications/{nid}/read")
def mark_read(nid: UUID, db=DB, user=USER):
    require(user)
    return one(
        db.execute(
            "UPDATE notifications SET read_at=coalesce(read_at,now()) WHERE id=%s RETURNING *",
            (nid,),
        )
    )


@router.post("/reports", status_code=201)
def report(data: Report, request: Request, key: Key = None, db=DB, user=USER):
    require(user)
    table = {"listing": "listings", "message": "messages", "bid": "bids"}.get(
        data.target_type
    )
    if table:
        one(db.execute("SELECT id FROM " + table + " WHERE id=%s", (data.target_id,)))
    elif not db.execute(
        "SELECT FROM conversations WHERE %s IN (seller_id,buyer_id)", (data.target_id,)
    ).fetchone():
        raise HTTPException(404, "Account unavailable")
    return replay(
        db,
        user,
        request,
        key,
        data,
        lambda: insert(db, "reports", dict(reporter_id=user.id, **data.model_dump())),
    )


@router.get("/admin/reports")
def cases(db=DB, user=USER):
    require(user, "admin")
    return db.execute(
        "SELECT * FROM reports ORDER BY resolved_at NULLS FIRST,created_at LIMIT 100"
    ).fetchall()


@router.post("/admin/reports/{rid}/resolve")
def resolve(rid: UUID, data: Resolution, db=DB, user=USER):
    require(user, "admin")
    return one(
        db.execute(
            "UPDATE reports SET resolved_at=now(),resolved_by=%s,resolution=%s WHERE id=%s AND resolved_at IS NULL RETURNING *",
            (user.id, data.resolution, rid),
        )
    )


@router.post("/me/enroll")
def enroll(data: Enrollment, db=DB, user=USER):
    require(user)
    if user.role == data.role:
        return {"role": user.role}
    if user.role != "member":
        raise HTTPException(409, "Account already enrolled")
    db.execute("INSERT INTO enrollments VALUES(%s,%s)", (user.id, data.role))
    return {"role": data.role}


@router.get("/me/export")
def export_account(db=DB, user=USER):
    require(user)
    return {
        "profile": me(db, user),
        "listings": db.execute(
            "SELECT * FROM listings WHERE seller_id=%s", (user.id,)
        ).fetchall(),
        "bids": db.execute(
            "SELECT * FROM bids WHERE buyer_id=%s", (user.id,)
        ).fetchall(),
        "messages": db.execute(
            "SELECT * FROM messages WHERE sender_id=%s", (user.id,)
        ).fetchall(),
        "reports": db.execute(
            "SELECT * FROM reports WHERE reporter_id=%s", (user.id,)
        ).fetchall(),
    }


@router.get("/admin/operations")
def operations(db=DB, user=USER):
    require(user, "admin")
    return one(db.execute("SELECT operations_summary() AS summary"))["summary"]


@router.post("/me/requests/{kind}", status_code=201)
def account_request(
    kind: Literal["deletion", "appeal"], data: Resolution, db=DB, user=USER
):
    require(user)
    return insert(
        db,
        "account_requests",
        dict(owner_id=user.id, kind=kind, reason=data.resolution),
    )


@router.get("/me/requests")
def own_requests(db=DB, user=USER):
    require(user)
    return db.execute(
        "SELECT * FROM account_requests WHERE owner_id=%s ORDER BY created_at DESC",
        (user.id,),
    ).fetchall()


@router.get("/admin/account-requests")
def account_cases(db=DB, user=USER):
    require(user, "admin")
    return db.execute(
        "SELECT * FROM account_requests ORDER BY reviewed_at NULLS FIRST,created_at LIMIT 100"
    ).fetchall()


@router.post("/admin/account-requests/{rid}/review")
def review_account_case(rid: UUID, data: Resolution, db=DB, user=USER):
    require(user, "admin")
    return one(
        db.execute(
            "UPDATE account_requests SET status='reviewed',resolution=%s,reviewed_by=%s,reviewed_at=now() WHERE id=%s AND status='pending' RETURNING *",
            (data.resolution, user.id, rid),
        )
    )
