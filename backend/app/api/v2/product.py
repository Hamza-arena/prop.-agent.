"""FastAPI v2.4.3 Product Experience router: SavedSearches, Watchlists, Notifications, Reports/Versions, Feed."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v2.deps import SessionPrincipal, get_db, require_csrf, require_v2_permission
from app.contracts.requests import (
    NotificationPatchRequest,
    NotificationPreferencesPatchRequest,
    RecommendationRequest,
    ReportCreateRequest,
    SavedSearchCreateRequest,
    WatchlistCreateRequest,
    WatchlistItemCreateRequest,
    WatchlistPatchRequest,
)
from app.contracts.responses import (
    NotificationListResponse,
    NotificationPreferencesResponse,
    NotificationResponse,
    OperationStatusResponse,
    PropertySummaryResponse,
    RecommendationItemResponse,
    RecommendationResponse,
    ReportListResponse,
    ReportResponse,
    ReportSectionResponse,
    ReportVersionListResponse,
    ReportVersionResponse,
    SavedPropertyResponse,
    SavedSearchListResponse,
    SavedSearchResponse,
    WatchlistDetailResponse,
    WatchlistListResponse,
    WatchlistResponse,
)
from app.db.models.agents import Report
from app.db.models.canonical import ReportVersion, UserPreference, Watchlist
from app.db.models.engagement import SavedProperty, SavedSearch
from app.db.models.listings import Property
from app.db.models.system import Notification

router = APIRouter(prefix="/api/v1", tags=["Product Experience"])

_ALL_HUMAN_ROLES: tuple[str, ...] = ("user", "data_curator", "model_operator", "admin")


def _prod_uuid(kind: str, raw_id: int) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_DNS, f"propagent:{kind}:{raw_id}")


def _resolve_property(db: Session, prop_uuid: uuid.UUID) -> Property:
    for row in db.scalars(select(Property)).all():
        if _prod_uuid("property", row.id) == prop_uuid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Property not found.")


def _resolve_owned_saved_search(db: Session, sid: uuid.UUID, user_id: int) -> SavedSearch:
    for row in db.scalars(select(SavedSearch).where(SavedSearch.user_id == user_id)).all():
        if _prod_uuid("saved_search", row.id) == sid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved search not found.")


def _resolve_owned_watchlist(db: Session, wid: uuid.UUID, user_id: int) -> Watchlist:
    for row in db.scalars(select(Watchlist).where(Watchlist.user_id == user_id)).all():
        if _prod_uuid("watchlist", row.id) == wid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found.")


def _resolve_owned_notification(db: Session, nid: uuid.UUID, user_id: int) -> Notification:
    for row in db.scalars(select(Notification).where(Notification.user_id == user_id)).all():
        if _prod_uuid("notification", row.id) == nid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found.")


def _resolve_owned_report(db: Session, rid: uuid.UUID, user_id: int) -> Report:
    for row in db.scalars(
        select(Report).where((Report.owner_user_id == user_id) | (Report.user_id == user_id))
    ).all():
        if _prod_uuid("report", row.id) == rid:
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")


# --- Saved Searches ---


@router.post(
    "/saved-searches",
    response_model=SavedSearchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_saved_search(
    payload: SavedSearchCreateRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> SavedSearchResponse:
    filters_dict: dict[str, Any] = {
        k: str(v) if isinstance(v, (Decimal, uuid.UUID)) else v
        for k, v in payload.filters.model_dump(exclude_none=True).items()
    }
    row = SavedSearch(
        user_id=principal.user.id,
        name=payload.name,
        filters_json=filters_dict,
        is_active=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return SavedSearchResponse(
        id=_prod_uuid("saved_search", row.id),
        name=row.name,
        filters=row.filters_json,
        is_active=row.is_active,
        created_at=row.created_at,
    )


@router.get("/saved-searches", response_model=SavedSearchListResponse)
def list_saved_searches(
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> SavedSearchListResponse:
    rows = list(
        db.scalars(
            select(SavedSearch)
            .where(SavedSearch.user_id == principal.user.id)
            .order_by(SavedSearch.id.desc())
        ).all()
    )
    items = [
        SavedSearchResponse(
            id=_prod_uuid("saved_search", r.id),
            name=r.name,
            filters=r.filters_json,
            is_active=r.is_active,
            created_at=r.created_at,
        )
        for r in rows
    ]
    return SavedSearchListResponse(items=items, total=len(items))


@router.delete("/saved-searches/{search_id}", response_model=OperationStatusResponse)
def delete_saved_search(
    search_id: uuid.UUID,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> OperationStatusResponse:
    row = _resolve_owned_saved_search(db, search_id, principal.user.id)
    db.delete(row)
    db.commit()
    return OperationStatusResponse(
        status="completed",
        message="Saved search deleted.",
        trace_id=request.state.trace_id,
    )


# --- Watchlists ---


@router.post("/watchlists", response_model=WatchlistResponse, status_code=status.HTTP_201_CREATED)
def create_watchlist(
    payload: WatchlistCreateRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> WatchlistResponse:
    wl = Watchlist(user_id=principal.user.id, name=payload.name)
    db.add(wl)
    db.commit()
    db.refresh(wl)
    return WatchlistResponse(
        id=_prod_uuid("watchlist", wl.id),
        name=wl.name,
        item_count=0,
        created_at=wl.created_at,
        updated_at=getattr(wl, "updated_at", wl.created_at),
    )


@router.get("/watchlists", response_model=WatchlistListResponse)
def list_watchlists(
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> WatchlistListResponse:
    rows = list(
        db.scalars(
            select(Watchlist).where(Watchlist.user_id == principal.user.id).order_by(Watchlist.id.desc())
        ).all()
    )
    items: list[WatchlistResponse] = []
    for wl in rows:
        cnt = len(
            db.scalars(select(SavedProperty.id).where(SavedProperty.watchlist_id == wl.id)).all()
        )
        items.append(
            WatchlistResponse(
                id=_prod_uuid("watchlist", wl.id),
                name=wl.name,
                item_count=cnt,
                created_at=wl.created_at,
                updated_at=getattr(wl, "updated_at", wl.created_at),
            )
        )
    return WatchlistListResponse(items=items, total=len(items))


@router.get("/watchlists/{watchlist_id}", response_model=WatchlistDetailResponse)
def get_watchlist_detail(
    watchlist_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> WatchlistDetailResponse:
    wl = _resolve_owned_watchlist(db, watchlist_id, principal.user.id)
    saved = list(
        db.scalars(
            select(SavedProperty)
            .where(SavedProperty.watchlist_id == wl.id)
            .order_by(SavedProperty.id.desc())
        ).all()
    )
    items = [
        SavedPropertyResponse(
            id=_prod_uuid("saved_property", sp.id),
            property_id=_prod_uuid("property", sp.property_id),
            watchlist_id=watchlist_id,
            created_at=sp.created_at,
        )
        for sp in saved
    ]
    return WatchlistDetailResponse(
        id=watchlist_id,
        name=wl.name,
        item_count=len(items),
        created_at=wl.created_at,
        updated_at=getattr(wl, "updated_at", wl.created_at),
        items=items,
    )


@router.patch("/watchlists/{watchlist_id}", response_model=WatchlistResponse)
def patch_watchlist(
    watchlist_id: uuid.UUID,
    payload: WatchlistPatchRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> WatchlistResponse:
    wl = _resolve_owned_watchlist(db, watchlist_id, principal.user.id)
    if payload.name is not None:
        wl.name = payload.name
    db.commit()
    db.refresh(wl)
    cnt = len(db.scalars(select(SavedProperty.id).where(SavedProperty.watchlist_id == wl.id)).all())
    return WatchlistResponse(
        id=watchlist_id,
        name=wl.name,
        item_count=cnt,
        created_at=wl.created_at,
        updated_at=getattr(wl, "updated_at", wl.created_at),
    )


@router.post(
    "/watchlists/{watchlist_id}/items",
    response_model=SavedPropertyResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_watchlist_item(
    watchlist_id: uuid.UUID,
    payload: WatchlistItemCreateRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> SavedPropertyResponse:
    wl = _resolve_owned_watchlist(db, watchlist_id, principal.user.id)
    prop = _resolve_property(db, payload.property_id)
    sp = SavedProperty(
        user_id=principal.user.id,
        property_id=prop.id,
        watchlist_id=wl.id,
        notes=payload.notes,
    )
    db.add(sp)
    db.commit()
    db.refresh(sp)
    return SavedPropertyResponse(
        id=_prod_uuid("saved_property", sp.id),
        property_id=payload.property_id,
        watchlist_id=watchlist_id,
        created_at=sp.created_at,
    )


# --- Notifications & Preferences ---


@router.get("/notifications", response_model=NotificationListResponse)
def list_notifications(
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    rows = list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == principal.user.id)
            .order_by(Notification.id.desc())
        ).all()
    )
    items = [
        NotificationResponse(
            id=_prod_uuid("notification", n.id),
            event_type=n.channel,
            message=f"{n.title}: {n.body}".strip(": "),
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows
    ]
    return NotificationListResponse(items=items, total=len(items))


@router.get("/notifications/preferences", response_model=NotificationPreferencesResponse)
def get_notification_preferences(
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> NotificationPreferencesResponse:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user.id))
    meta = ((pref.persona_preferences or {}).get("notifications", {})) if pref else {}
    return NotificationPreferencesResponse(
        in_app_enabled=bool(meta.get("in_app_enabled", True)),
        email_enabled=bool(meta.get("email_enabled", True)),
        price_change_alerts=bool(meta.get("price_change_alerts", True)),
        research_updates=bool(meta.get("research_updates", True)),
    )


@router.patch("/notifications/preferences", response_model=NotificationPreferencesResponse)
def patch_notification_preferences(
    payload: NotificationPreferencesPatchRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> NotificationPreferencesResponse:
    pref = db.scalar(select(UserPreference).where(UserPreference.user_id == principal.user.id))
    if pref is None:
        pref = UserPreference(user_id=principal.user.id)
        db.add(pref)
        db.flush()
    persona = dict(pref.persona_preferences or {})
    meta = dict(persona.get("notifications", {}))
    for field in ("in_app_enabled", "email_enabled", "price_change_alerts", "research_updates"):
        val = getattr(payload, field)
        if val is not None:
            meta[field] = val
    persona["notifications"] = meta
    pref.persona_preferences = persona
    db.commit()
    return NotificationPreferencesResponse(
        in_app_enabled=bool(meta.get("in_app_enabled", True)),
        email_enabled=bool(meta.get("email_enabled", True)),
        price_change_alerts=bool(meta.get("price_change_alerts", True)),
        research_updates=bool(meta.get("research_updates", True)),
    )


@router.patch("/notifications/{notification_id}", response_model=NotificationResponse)
def patch_notification(
    notification_id: uuid.UUID,
    payload: NotificationPatchRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    n = _resolve_owned_notification(db, notification_id, principal.user.id)
    n.is_read = payload.is_read
    db.commit()
    db.refresh(n)
    return NotificationResponse(
        id=notification_id,
        event_type=n.channel,
        message=f"{n.title}: {n.body}".strip(": "),
        is_read=n.is_read,
        created_at=n.created_at,
    )


# --- Reports with Versioning ---


def _build_report_response(rep: Report, ver: ReportVersion | None) -> ReportResponse:
    sections_raw = (ver.payload_json or {}).get("sections", []) if ver else []
    sections = [
        ReportSectionResponse(title=str(s.get("title", "")), content=str(s.get("content", "")))
        for s in sections_raw
        if isinstance(s, dict)
    ]
    return ReportResponse(
        id=_prod_uuid("report", rep.id),
        title=rep.title,
        status="complete",
        sections=sections,
        generated_at=ver.created_at if ver else rep.created_at,
        limitations=[
            "Research report summarizes available asking-price listings and model estimates.",
            "Better Investment Decisions — not guaranteed returns or legal advice.",
        ],
    )


@router.post("/reports", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportCreateRequest,
    principal: SessionPrincipal = Depends(require_v2_permission("reports:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ReportResponse:
    title = payload.title or "Market Research Report"
    rep = Report(
        user_id=principal.user.id,
        owner_user_id=principal.user.id,
        title=title,
        format="html",
        storage_path=f"s3://propagent-reports/{principal.user.id}/{uuid.uuid4()}.html",
        evidence_ids=[],
    )
    db.add(rep)
    db.flush()

    prop_ids = payload.property_ids or []
    sections_payload = [
        {
            "title": "Executive Summary",
            "content": f"Generated property research analysis for {len(prop_ids)} properties.",
        }
    ]
    ver = ReportVersion(
        report_id=rep.id,
        version=1,
        payload_json={"sections": sections_payload, "property_ids": [str(x) for x in prop_ids]},
    )
    db.add(ver)
    db.commit()
    db.refresh(rep)
    db.refresh(ver)
    return _build_report_response(rep, ver)


@router.get("/reports", response_model=ReportListResponse)
def list_reports(
    principal: SessionPrincipal = Depends(require_v2_permission("reports:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> ReportListResponse:
    rows = list(
        db.scalars(
            select(Report)
            .where((Report.owner_user_id == principal.user.id) | (Report.user_id == principal.user.id))
            .order_by(Report.id.desc())
        ).all()
    )
    items: list[ReportResponse] = []
    for rep in rows:
        ver = db.scalar(
            select(ReportVersion)
            .where(ReportVersion.report_id == rep.id)
            .order_by(ReportVersion.version.desc())
        )
        items.append(_build_report_response(rep, ver))
    return ReportListResponse(items=items, total=len(items))


@router.post(
    "/reports/{report_id}/versions",
    response_model=ReportVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_report_version(
    report_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("reports:write", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ReportVersionResponse:
    rep = _resolve_owned_report(db, report_id, principal.user.id)
    latest = db.scalar(
        select(ReportVersion)
        .where(ReportVersion.report_id == rep.id)
        .order_by(ReportVersion.version.desc())
    )
    next_ver = (latest.version + 1) if latest else 1
    ver = ReportVersion(
        report_id=rep.id,
        version=next_ver,
        payload_json={
            "sections": [
                {"title": f"Revision v{next_ver}", "content": "Refreshed valuation and comparable snapshot."}
            ]
        },
    )
    db.add(ver)
    db.commit()
    db.refresh(ver)
    return ReportVersionResponse(
        id=_prod_uuid("report_version", ver.id),
        report_id=report_id,
        version=ver.version,
        created_at=ver.created_at,
    )


@router.get("/reports/{report_id}/versions", response_model=ReportVersionListResponse)
def list_report_versions(
    report_id: uuid.UUID,
    principal: SessionPrincipal = Depends(require_v2_permission("reports:read", _ALL_HUMAN_ROLES)),
    db: Session = Depends(get_db),
) -> ReportVersionListResponse:
    rep = _resolve_owned_report(db, report_id, principal.user.id)
    rows = list(
        db.scalars(
            select(ReportVersion)
            .where(ReportVersion.report_id == rep.id)
            .order_by(ReportVersion.version.asc())
        ).all()
    )
    items = [
        ReportVersionResponse(
            id=_prod_uuid("report_version", v.id),
            report_id=report_id,
            version=v.version,
            created_at=v.created_at,
        )
        for v in rows
    ]
    return ReportVersionListResponse(items=items, total=len(items))


# --- Personalized Feed / Recommendations ---


@router.post("/recommendations", response_model=RecommendationResponse)
def get_personalized_recommendations(
    payload: RecommendationRequest,
    request: Request,
    principal: SessionPrincipal = Depends(require_v2_permission("properties:read", _ALL_HUMAN_ROLES)),
    _: None = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> RecommendationResponse:
    assert principal.user.id > 0
    stmt = select(Property).where(
        Property.is_canonical.is_(True),
        Property.status.in_(("available", "active")),
        Property.purpose == payload.criteria.purpose,
    )
    if payload.criteria.budget_max_pkr is not None:
        stmt = stmt.where(Property.price_pkr <= int(payload.criteria.budget_max_pkr))
    if payload.criteria.property_types:
        stmt = stmt.where(Property.property_type.in_(payload.criteria.property_types))

    candidate_set = set(payload.candidate_property_ids)
    all_rows = list(db.scalars(stmt.order_by(Property.last_updated.desc())).all())
    rows = [r for r in all_rows if _prod_uuid("property", r.id) in candidate_set]
    items: list[RecommendationItemResponse] = []
    for idx, prop in enumerate(rows, start=1):
        unit_val: Literal["marla", "kanal", "sq_ft", "sq_yd"] = (
            prop.original_area_unit  # type: ignore[assignment]
            if prop.original_area_unit in {"marla", "kanal", "sq_ft", "sq_yd"}
            else "marla"
        )
        ptype_val: Literal["house", "plot", "apartment", "commercial", "mixed_use"] = (
            prop.property_type  # type: ignore[assignment]
            if prop.property_type in {"house", "plot", "apartment", "commercial", "mixed_use"}
            else "house"
        )
        summary = PropertySummaryResponse(
            id=_prod_uuid("property", prop.id),
            city_id=_prod_uuid("city", prop.city_id or 1),
            title=prop.title,
            purpose="rent" if prop.purpose == "rent" else "sale",
            property_type=ptype_val,
            asking_price_pkr=Decimal(str(prop.price_pkr)),
            area_value=Decimal(str(prop.original_area_value)),
            area_unit=unit_val,
            freshness_status="fresh",
        )
        items.append(
            RecommendationItemResponse(
                property=summary,
                rank=idx,
                score=Decimal(str(round(max(0.5, 0.98 - (idx - 1) * 0.05), 2))),
                explanation=[f"Matches {prop.purpose} criteria in {prop.raw_location_text}."],
            )
        )
    return RecommendationResponse(
        items=items,
        applied_hard_filters={
            "purpose": payload.criteria.purpose,
            "budget_max_pkr": str(payload.criteria.budget_max_pkr)
            if payload.criteria.budget_max_pkr
            else None,
        },
        trace_id=request.state.trace_id,
    )
