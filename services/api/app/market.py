from datetime import date, datetime, timezone
import os
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Query, HTTPException
from .trade import DB

router = APIRouter()


@router.get("/markets")
def markets(
    name: str = Query("", max_length=100),
    state: str = Query("", max_length=100),
    district: str = Query("", max_length=100),
    db=DB,
):
    return db.execute(
        "SELECT * FROM markets WHERE strpos(lower(name),lower(%s))>0 AND strpos(lower(state),lower(%s))>0 AND strpos(lower(district),lower(%s))>0 ORDER BY state,district,name LIMIT 200",
        (name, state, district),
    ).fetchall()


@router.get("/commodities")
def crops(name: str = Query("", max_length=100), db=DB):
    return db.execute(
        "SELECT * FROM commodities WHERE strpos(lower(name),lower(%s))>0 ORDER BY name LIMIT 200",
        (name,),
    ).fetchall()


@router.get("/commodities/{commodity_id}/varieties")
def varieties(commodity_id: UUID, db=DB):
    return db.execute(
        "SELECT id,name FROM varieties WHERE commodity_id=%s ORDER BY name",
        (commodity_id,),
    ).fetchall()


def observations(db, filters, start, end, limit, cursor):
    if start and end and start > end:
        raise HTTPException(422, "Invalid date range")
    where = ["TRUE"]
    params = []
    for key, value in filters.items():
        if value is not None:
            where.append("o." + key + "=%s")
            params.append(value)
    for clause, value in [
        ("o.observation_date >= %s", start),
        ("o.observation_date <= %s", end),
    ]:
        if value is not None:
            where.append(clause)
            params.append(value)
    if cursor:
        try:
            day, ident = cursor.split("/")
            params.extend([date.fromisoformat(day), UUID(ident)])
        except ValueError:
            raise HTTPException(422, "Invalid cursor") from None
        where.append("(o.observation_date,o.id)<(%s,%s)")
    rows = db.execute(
        """SELECT o.id AS observation_id,to_jsonb(m) AS market,to_jsonb(c) AS commodity,
    o.variety_id,v.name AS variety,o.grade,o.observation_date,o.min_price::text,o.max_price::text,o.modal_price::text,
    o.price_unit,o.currency,o.source,o.retrieved_at,o.quality FROM observations o
    JOIN markets m ON m.id=o.market_id JOIN commodities c ON c.id=o.commodity_id LEFT JOIN varieties v ON v.id=o.variety_id WHERE """
        + " AND ".join(where)
        + " ORDER BY o.observation_date DESC,o.id DESC LIMIT %s",
        (*params, limit + 1),
    ).fetchall()
    today = datetime.now(timezone.utc).date()
    for r in rows:
        r["freshness"] = (
            "stale"
            if (today - r["observation_date"]).days
            > int(os.getenv("PRICE_STALE_DAYS", "3"))
            else "current"
        )
    following = None
    if len(rows) > limit:
        last = rows[limit - 1]
        following = f"{last['observation_date']}/{last['observation_id']}"
    return {"data": rows[:limit], "page": {"next_cursor": following}}


@router.get("/prices")
@router.get("/prices/series")
def prices(
    market_id: UUID | None = None,
    commodity_id: UUID | None = None,
    variety_id: UUID | None = None,
    grade: str | None = Query(None, max_length=100),
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    limit: int = Query(30, ge=1, le=365),
    cursor: str | None = Query(None, max_length=64),
    db=DB,
):
    return observations(
        db,
        dict(
            market_id=market_id,
            commodity_id=commodity_id,
            variety_id=variety_id,
            grade=grade,
        ),
        start,
        end,
        limit,
        cursor,
    )


@router.get("/markets/compare")
def compare(
    commodity_id: UUID,
    market_id: Annotated[list[UUID], Query(min_length=2, max_length=8)],
    on: date,
    variety_id: UUID,
    grade: str = Query(min_length=1, max_length=100),
    price_unit: str = Query(pattern="^(kg|quintal)$"),
    db=DB,
):
    result = []
    for market in dict.fromkeys(market_id):
        group = observations(
            db,
            dict(
                market_id=market,
                commodity_id=commodity_id,
                variety_id=variety_id,
                grade=grade,
                price_unit=price_unit,
                currency="INR",
            ),
            on,
            on,
            100,
            None,
        )
        result.append({"market_id": market, "observations": group["data"]})
    return result


@router.get("/forecasts")
def forecast(
    market_id: UUID, commodity_id: UUID, horizon_days: int = Query(1, ge=1, le=7)
):
    return {
        "data": None,
        "quality_status": "unavailable",
        "reason": "No approved model for this market, commodity and horizon.",
    }
