"""Phase 3 tests: hard-filter-first search, map search, detail/listings, and multi-source set_primary."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v2.properties import _entity_uuid
from app.core.config import Settings
from app.db.base import Base
from app.db.models.geo import City
from app.db.models.inventory import Listing, Media, PropertyMedia
from app.db.models.listings import DataSource, Property
from app.main import create_app
from app.services.property_media import (
    backfill_missing_primary_media,
    count_primary_rows_for_property,
    count_properties_with_zero_primary_media,
    set_primary_media,
)


def _setup_app() -> tuple[TestClient, sessionmaker]:  # type: ignore[type-arg]
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)

    app = create_app(
        Settings(
            app_env="test",
            secret_key="test-secret-key-at-least-32-characters-long",
            database_url="sqlite:///:memory:",
            llm_provider="none",
        )
    )
    app.state.engine = engine
    return TestClient(app), factory


def test_hard_filters_before_ranking_and_property_detail_endpoints() -> None:
    client, factory = _setup_app()
    now = datetime.now(UTC)
    with factory() as db:
        lahore = City(name="Lahore", province="Punjab", country="Pakistan", status="active")
        karachi = City(name="Karachi", province="Sindh", country="Pakistan", status="active")
        db.add_all([lahore, karachi])
        db.flush()

        src = DataSource(
            name="Test Source",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add(src)
        db.flush()

        # Matches text strongly ("DHA Phase 6 Luxury House") but OVER budget (50M > 20M)
        p_expensive = Property(
            source_id=src.id,
            city_id=lahore.id,
            title="DHA Phase 6 Luxury House",
            description="DHA Phase 6 Luxury House",
            property_type="house",
            purpose="sale",
            price_pkr=50_000_000,
            original_area_value=10.0,
            original_area_unit="marla",
            area_sqft=2722.5,
            price_per_sqft=18365.47,
            bedrooms=5,
            bathrooms=6,
            raw_location_text="DHA Phase 6, Lahore",
            latitude=31.47,
            longitude=74.45,
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        # Within budget (18M <= 20M)
        p_affordable = Property(
            source_id=src.id,
            city_id=lahore.id,
            title="5 Marla House DHA",
            description="Corner house in Lahore",
            property_type="house",
            purpose="sale",
            price_pkr=18_000_000,
            original_area_value=5.0,
            original_area_unit="marla",
            area_sqft=1361.25,
            price_per_sqft=13223.14,
            bedrooms=3,
            bathrooms=4,
            raw_location_text="DHA Phase 5, Lahore",
            latitude=31.46,
            longitude=74.41,
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        # Different city (Karachi)
        p_karachi = Property(
            source_id=src.id,
            city_id=karachi.id,
            title="DHA Karachi House",
            description="Clifton / DHA",
            property_type="house",
            purpose="sale",
            price_pkr=15_000_000,
            original_area_value=5.0,
            original_area_unit="marla",
            area_sqft=1361.25,
            price_per_sqft=11019.28,
            bedrooms=3,
            bathrooms=3,
            raw_location_text="DHA Karachi",
            latitude=24.81,
            longitude=67.03,
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        db.add_all([p_expensive, p_affordable, p_karachi])
        db.flush()

        db.add(
            Listing(
                property_id=p_affordable.id,
                source_id=src.id,
                external_listing_id="LHR-2",
                title=p_affordable.title,
                asking_price=Decimal("18000000.00"),
                currency="PKR",
                status="active",
                fetched_at=now,
                updated_at=now,
            )
        )
        db.commit()
        affordable_uuid = _entity_uuid("property", p_affordable.id)

    # Hard filters: city=Lahore & price_max_pkr=20000000 must exclude p_expensive and p_karachi
    r_search = client.get(
        "/api/v1/properties",
        params={"q": "DHA Phase 6 Luxury House", "city_name": "Lahore", "price_max_pkr": "20000000"},
    )
    assert r_search.status_code == 200
    data = r_search.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == str(affordable_uuid)

    # Unresolved city constraint must NOT be silently dropped
    r_unknown_city = client.get("/api/v1/properties", params={"city_name": "Atlantis"})
    assert r_unknown_city.status_code == 200
    assert r_unknown_city.json()["total"] == 0

    # Map search bounds around Lahore
    r_map = client.get(
        "/api/v1/properties/search/map",
        params={"min_lat": "31.0", "max_lat": "32.0", "min_lng": "74.0", "max_lng": "75.0"},
    )
    assert r_map.status_code == 200
    assert r_map.json()["total"] == 2

    # Detail & Listings
    r_det = client.get(f"/api/v1/properties/{affordable_uuid}")
    assert r_det.status_code == 200
    assert r_det.json()["listing_count"] == 1

    r_list = client.get(f"/api/v1/properties/{affordable_uuid}/listings")
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1


def test_property_media_set_primary_multisource_and_backfill() -> None:
    _, factory = _setup_app()
    now = datetime.now(UTC)
    with factory() as db:
        src1 = DataSource(
            name="Source 1",
            source_type="manual",
            license_terms_note="Internal",
            terms_acknowledged=True,
            is_enabled=True,
        )
        src2 = DataSource(
            name="Source 2",
            source_type="licensed_api",
            license_terms_note="Licensed",
            terms_acknowledged=True,
            is_enabled=True,
        )
        db.add_all([src1, src2])
        db.flush()

        prop = Property(
            source_id=src1.id,
            title="Multi-source House",
            property_type="house",
            purpose="sale",
            price_pkr=25_000_000,
            original_area_value=10.0,
            original_area_unit="marla",
            area_sqft=2722.5,
            price_per_sqft=9182.74,
            raw_location_text="DHA Lahore",
            is_canonical=True,
            status="available",
            last_updated=now,
        )
        db.add(prop)
        db.flush()

        l1 = Listing(
            property_id=prop.id,
            source_id=src1.id,
            external_listing_id="S1-1",
            title=prop.title,
            asking_price=Decimal("25000000.00"),
            fetched_at=now,
            updated_at=now,
        )
        l2 = Listing(
            property_id=prop.id,
            source_id=src2.id,
            external_listing_id="S2-1",
            title=prop.title,
            asking_price=Decimal("25000000.00"),
            fetched_at=now,
            updated_at=now,
        )
        db.add_all([l1, l2])
        db.flush()

        m1 = Media(storage_key="k1.jpg", checksum="c1", content_type="image/jpeg", size_bytes=1024)
        m2 = Media(storage_key="k2.jpg", checksum="c2", content_type="image/jpeg", size_bytes=2048)
        db.add_all([m1, m2])
        db.flush()

        pm1 = PropertyMedia(
            property_id=prop.id,
            media_id=m1.id,
            source_listing_id=l1.id,
            role="gallery",
            sort_order=0,
            is_primary=False,
        )
        pm2 = PropertyMedia(
            property_id=prop.id,
            media_id=m2.id,
            source_listing_id=l2.id,
            role="gallery",
            sort_order=1,
            is_primary=False,
        )
        db.add_all([pm1, pm2])
        db.commit()

        # Before backfill: 1 property with media has 0 primary
        assert count_properties_with_zero_primary_media(db) == 1
        assert backfill_missing_primary_media(db) == 1
        db.commit()
        assert count_properties_with_zero_primary_media(db) == 0
        assert count_primary_rows_for_property(db, property_id=prop.id) == 1

        # Multi-source set_primary: promote pm2 (from listing 2) over pm1 (from listing 1)
        promoted = set_primary_media(db, property_media_id=pm2.id)
        db.commit()
        assert promoted.is_primary is True
        db.refresh(pm1)
        assert pm1.is_primary is False
        assert count_primary_rows_for_property(db, property_id=prop.id) == 1
