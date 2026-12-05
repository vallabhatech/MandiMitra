from datetime import date, datetime, timezone
from uuid import UUID
from decimal import Decimal
from typing import Annotated
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from .core import identity, transaction, one, locked, replay, require
from .models import (
    Listing,
    EditListing,
    Bid,
    BidOutput,
    LotOutput,
    ComparisonOutput,
    ListingPage,
)

router = APIRouter()
DB = Depends(transaction, scope="function")
USER = Depends(identity)
Key = Annotated[UUID | None, Header(alias="Idempotency-Key")]
public = "id,commodity_id,variety_id,market_id,quantity,quantity_unit,public_location_label,availability_from,quality_notes,status,version"
units = {"kg": 1, "quintal": 100}


def insert(db, table, fields):
    # Identifiers come exclusively from validated typed models and server literals.
    from psycopg import sql

    keys = list(fields)
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
        sql.Identifier(table),
        sql.SQL(",").join(map(sql.Identifier, keys)),
        sql.SQL(",").join(sql.Placeholder() for _ in keys),
    )
    return one(db.execute(query, list(fields.values())))


@router.post("/listings", status_code=201, response_model=LotOutput)
def create(data: Listing, request: Request, key: Key = None, db=DB, user=USER):
    require(user, "farmer")
    return replay(
        db,
        user,
        request,
        key,
        data,
        lambda: insert(db, "listings", dict(seller_id=user.id, **data.model_dump())),
    )


@router.get("/listings", response_model=ListingPage)
def discover(
    commodity_id: UUID | None = None,
    location: str = Query("", max_length=120),
    available_by: date | None = None,
    min_quantity: Decimal | None = Query(None, gt=0),
    quantity_unit: str = Query("kg", pattern="^(kg|quintal)$"),
    cursor: UUID | None = None,
    limit: int = Query(30, ge=1, le=100),
    db=DB,
):
    rows = db.execute(
        f"SELECT {public} FROM listings WHERE status='published' AND (%s::uuid IS NULL OR commodity_id=%s) AND strpos(lower(public_location_label),lower(%s))>0 AND (%s::date IS NULL OR availability_from<=%s) AND (%s::numeric IS NULL OR quantity*(CASE quantity_unit WHEN 'kg' THEN 1 ELSE 100 END)>=%s) AND (%s::uuid IS NULL OR id>%s) ORDER BY id LIMIT %s",
        (
            commodity_id,
            commodity_id,
            location,
            available_by,
            available_by,
            min_quantity,
            (min_quantity or 0) * units[quantity_unit],
            cursor,
            cursor,
            limit + 1,
        ),
    ).fetchall()
    return {
        "data": rows[:limit],
        "page": {
            "next_cursor": str(rows[limit - 1]["id"]) if len(rows) > limit else None
        },
    }


@router.get("/listings/{listing_id}", response_model=LotOutput)
def detail(listing_id: UUID, db=DB):
    return one(db.execute(f"SELECT {public} FROM listings WHERE id=%s", (listing_id,)))


@router.get("/me/listings", response_model=list[LotOutput])
def mine(db=DB, user=USER):
    require(user, "farmer")
    return db.execute(
        "SELECT * FROM listings WHERE seller_id=%s ORDER BY created_at DESC", (user.id,)
    ).fetchall()


def owned(db, user, listing_id):
    require(user, "farmer")
    locked(db, listing_id)
    return one(
        db.execute(
            "SELECT * FROM listings WHERE id=%s AND seller_id=%s", (listing_id, user.id)
        )
    )


@router.patch("/listings/{listing_id}", response_model=LotOutput)
def edit(listing_id: UUID, data: EditListing, db=DB, user=USER):
    row = owned(db, user, listing_id)
    if (
        row["status"] not in ("draft", "published", "paused")
        or row["version"] != data.version
    ):
        raise HTTPException(409, "Listing has changed")
    if db.execute(
        "SELECT FROM bids WHERE listing_id=%s AND status='active' AND validity_until>now() LIMIT 1",
        (listing_id,),
    ).fetchone():
        raise HTTPException(409, "Active offers refer to existing terms")
    fields = data.model_dump(exclude={"version"})
    return one(
        db.execute(
            "UPDATE listings SET "
            + ",".join(f"{k}=%s" for k in fields)
            + ",version=version+1 WHERE id=%s RETURNING *",
            (*fields.values(), listing_id),
        )
    )


def transition(db, user, listing_id, allowed, target):
    row = owned(db, user, listing_id)
    if row["status"] == target:
        return row
    if row["status"] not in allowed:
        raise HTTPException(409, "Listing state conflict")
    if target == "closed":
        settle_others(db, listing_id)
    return one(
        db.execute(
            "UPDATE listings SET status=%s,version=version+1 WHERE id=%s RETURNING *",
            (target, listing_id),
        )
    )


@router.post("/listings/{listing_id}/publish", response_model=LotOutput)
def publish(listing_id: UUID, db=DB, user=USER):
    return transition(db, user, listing_id, ("draft", "paused"), "published")


@router.post("/listings/{listing_id}/pause", response_model=LotOutput)
def pause(listing_id: UUID, db=DB, user=USER):
    return transition(db, user, listing_id, ("published",), "paused")


@router.post("/listings/{listing_id}/close", response_model=LotOutput)
def close(listing_id: UUID, db=DB, user=USER):
    return transition(
        db, user, listing_id, ("draft", "published", "paused", "awarded"), "closed"
    )


def validate_bid(data, lot):
    if lot["status"] != "published" or data.validity_until <= datetime.now(
        timezone.utc
    ):
        raise HTTPException(409, "Listing unavailable or offer expired")
    if (
        data.quantity * units[data.quantity_unit]
        != lot["quantity"] * units[lot["quantity_unit"]]
    ):
        raise HTTPException(422, "This lot requires an offer for the full quantity")


@router.post("/listings/{listing_id}/bids", status_code=201, response_model=BidOutput)
def submit(
    listing_id: UUID, data: Bid, request: Request, key: Key = None, db=DB, user=USER
):
    require(user, "buyer")

    def perform():
        locked(db, listing_id)
        lot = one(db.execute("SELECT * FROM listings WHERE id=%s", (listing_id,)))
        if lot["seller_id"] == user.id:
            raise HTTPException(403, "Cannot bid on your own lot")
        validate_bid(data, lot)
        bid = insert(
            db,
            "bids",
            dict(listing_id=listing_id, buyer_id=user.id, **data.model_dump()),
        )
        db.execute(
            "INSERT INTO conversations(listing_id,seller_id,buyer_id) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
            (listing_id, lot["seller_id"], user.id),
        )
        return bid

    return replay(db, user, request, key, data, perform)


def visible_status(row):
    if row["status"] == "active" and row["validity_until"] <= datetime.now(
        timezone.utc
    ):
        row["status"] = "expired"
    return row


@router.get("/me/bids", response_model=list[BidOutput])
def own_bids(db=DB, user=USER):
    require(user, "buyer")
    return [
        visible_status(r)
        for r in db.execute(
            "SELECT * FROM bids WHERE buyer_id=%s ORDER BY created_at DESC", (user.id,)
        )
    ]


@router.get("/listings/{listing_id}/bids", response_model=list[BidOutput])
def inbox(listing_id: UUID, db=DB, user=USER):
    require(user, "farmer")
    one(
        db.execute(
            "SELECT id FROM listings WHERE id=%s AND seller_id=%s",
            (listing_id, user.id),
        )
    )
    return [
        visible_status(r)
        for r in db.execute(
            "SELECT * FROM bids WHERE listing_id=%s ORDER BY created_at DESC",
            (listing_id,),
        )
    ]


@router.get(
    "/listings/{listing_id}/offer-comparison", response_model=list[ComparisonOutput]
)
def compare(listing_id: UUID, db=DB, user=USER):
    rows = inbox(listing_id, db, user)
    for row in rows:
        row["buyer_verification"] = db.execute(
            "SELECT check_label,reviewer_label,reviewed_at FROM verifications WHERE user_id=%s",
            (row["buyer_id"],),
        ).fetchone()
        gross = (
            row["offered_price"]
            * row["quantity"]
            * units[row["quantity_unit"]]
            / units[row["price_unit"]]
        )
        costs = ["transport_cost", "handling_cost"]
        row.update(
            gross=gross,
            estimated_net=gross - sum(row[k] or 0 for k in costs),
            excluded_unknown_costs=[k for k in costs if row[k] is None],
        )
    return rows


def active_bid(db, user, bid_id, owner):
    require(user, "buyer" if owner else "farmer")
    lot = one(db.execute("SELECT listing_id FROM bids WHERE id=%s", (bid_id,)))[
        "listing_id"
    ]
    locked(db, lot)
    bid = one(db.execute("SELECT * FROM bids WHERE id=%s", (bid_id,)))
    if owner and bid["buyer_id"] != user.id:
        raise HTTPException(404, "Offer unavailable")
    if not owner:
        owned(db, user, lot)
    if visible_status(bid)["status"] != "active":
        raise HTTPException(409, "Offer is no longer active")
    return bid


def settle_others(db, listing_id):
    db.execute(
        "UPDATE bids SET status=CASE WHEN validity_until<=clock_timestamp() THEN 'expired' ELSE 'superseded' END WHERE listing_id=%s AND status='active'",
        (listing_id,),
    )


@router.post("/bids/{bid_id}/accept", response_model=BidOutput)
def accept(bid_id: UUID, db=DB, user=USER):
    bid = active_bid(db, user, bid_id, False)
    if not db.execute(
        "UPDATE listings SET status='awarded',version=version+1 WHERE id=%s AND status='published' RETURNING id",
        (bid["listing_id"],),
    ).fetchone():
        raise HTTPException(409, "Listing is unavailable")
    result = db.execute(
        "UPDATE bids SET status='accepted' WHERE id=%s AND validity_until>clock_timestamp() RETURNING *",
        (bid_id,),
    ).fetchone()
    if not result:
        raise HTTPException(409, "Offer expired")
    settle_others(db, bid["listing_id"])
    return result


@router.post("/bids/{bid_id}/decline", response_model=BidOutput)
def decline(bid_id: UUID, db=DB, user=USER):
    active_bid(db, user, bid_id, False)
    return one(
        db.execute(
            "UPDATE bids SET status='declined' WHERE id=%s RETURNING *", (bid_id,)
        )
    )


@router.post("/bids/{bid_id}/withdraw", response_model=BidOutput)
def withdraw(bid_id: UUID, db=DB, user=USER):
    active_bid(db, user, bid_id, True)
    return one(
        db.execute(
            "UPDATE bids SET status='withdrawn' WHERE id=%s RETURNING *", (bid_id,)
        )
    )


@router.patch("/bids/{bid_id}", response_model=BidOutput)
def revise(bid_id: UUID, data: Bid, db=DB, user=USER):
    bid = active_bid(db, user, bid_id, True)
    lot = one(db.execute("SELECT * FROM listings WHERE id=%s", (bid["listing_id"],)))
    validate_bid(data, lot)
    fields = data.model_dump()
    return one(
        db.execute(
            "UPDATE bids SET "
            + ",".join(f"{k}=%s" for k in fields)
            + " WHERE id=%s RETURNING *",
            (*fields.values(), bid_id),
        )
    )


@router.get("/bids/{bid_id}", response_model=BidOutput)
def bid_detail(bid_id: UUID, db=DB, user=USER):
    require(user)
    return visible_status(one(db.execute("SELECT * FROM bids WHERE id=%s", (bid_id,))))
