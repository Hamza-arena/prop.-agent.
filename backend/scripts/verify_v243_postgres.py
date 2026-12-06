"""Exercise v2.4.3 PostgreSQL-only persistence guarantees against a migrated DB."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import DataSource, Listing, Media, Property, PropertyMedia


def _sqlstate(error: IntegrityError) -> str | None:
    return getattr(error.orig, "sqlstate", None) or getattr(error.orig, "pgcode", None)


def _expect_integrity_error(
    engine: Engine, statement: str, params: dict[str, object], state: str
) -> None:
    try:
        with engine.begin() as connection:
            connection.execute(text(statement), params)
    except IntegrityError as error:
        if _sqlstate(error) != state:
            raise AssertionError(
                f"Expected PostgreSQL SQLSTATE {state}, received {_sqlstate(error)}"
            ) from error
    else:
        raise AssertionError(
            f"Expected PostgreSQL SQLSTATE {state}, but the transaction committed"
        )


def _new_property(source_id: int, title: str) -> Property:
    return Property(
        source_id=source_id,
        title=title,
        property_type="house",
        price_pkr=12_345_678,
        original_area_value=5,
        original_area_unit="marla",
        area_sqft=1361.25,
        price_per_sqft=9067.0,
        raw_location_text="CI fixture",
        is_synthetic=True,
    )


def _insert_attribution(
    engine: Engine, property_id: int, media_id: int, is_primary: bool
) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO property_media "
                "(property_id, media_id, role, sort_order, is_primary) "
                "VALUES (:property_id, :media_id, 'gallery', 0, :is_primary)"
            ),
            {"property_id": property_id, "media_id": media_id, "is_primary": is_primary},
        )


def _verify_concurrent_primary_writes(
    engine: Engine, property_id: int, media_ids: tuple[int, int]
) -> None:
    barrier = Barrier(2)

    def insert_primary(media_id: int) -> str:
        try:
            with engine.begin() as connection:
                barrier.wait(timeout=15)
                connection.execute(
                    text(
                        "INSERT INTO property_media "
                        "(property_id, media_id, role, sort_order, is_primary) "
                        "VALUES (:property_id, :media_id, 'gallery', 0, TRUE)"
                    ),
                    {"property_id": property_id, "media_id": media_id},
                )
            return "committed"
        except IntegrityError as error:
            return _sqlstate(error) or "unknown_integrity_error"

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(insert_primary, media_id) for media_id in media_ids]
        results = [future.result(timeout=30) for future in futures]

    if results.count("committed") != 1 or results.count("23505") != 1:
        raise AssertionError(f"Concurrent primary writes had unexpected outcomes: {results}")

    with engine.connect() as connection:
        primary_count: int = int(connection.execute(
            text(
                "SELECT COUNT(*) FROM property_media "
                "WHERE property_id = :property_id AND is_primary IS TRUE"
            ),
            {"property_id": property_id},
        ).scalar_one())
    if primary_count != 1:
        raise AssertionError(f"Expected exactly one committed primary row, found {primary_count}")


def verify(engine: Engine) -> None:
    with engine.connect() as connection:
        if connection.dialect.name != "postgresql":
            raise RuntimeError("This verification must run against PostgreSQL")
        version = int(connection.execute(text("SHOW server_version_num")).scalar_one())
        if version < 150000:
            raise RuntimeError("v2.4.3 persistence checks require PostgreSQL 15 or newer")

    suffix = uuid4().hex
    source = DataSource(
        name=f"phase0-ci-{suffix}",
        source_type="manual",
        license_terms_note="Ephemeral Phase 0 CI fixture; not market data.",
        terms_acknowledged=True,
    )
    properties = [
        _new_property(0, f"Phase 0 fixture {suffix}-{index}")
        for index in range(4)
    ]
    media = [Media(storage_key=f"phase0-ci/{suffix}/{index}") for index in range(7)]
    property_ids: list[int] = []
    media_ids: list[int] = []
    source_id: int | None = None
    listing_id: int | None = None

    try:
        with Session(engine) as session:
            session.add(source)
            session.flush()
            source_id = source.id
            for item in properties:
                item.source_id = source.id
            session.add_all(properties)
            session.add_all(media)
            session.flush()
            property_ids = [item.id for item in properties]
            media_ids = [item.id for item in media]
            listing = Listing(
                property_id=property_ids[0],
                source_id=source.id,
                external_listing_id=f"ci-{suffix}",
                title="Phase 0 exact-money fixture",
                asking_price=Decimal("1234567.89"),
            )
            session.add(listing)
            session.flush()
            listing_id = listing.id
            session.commit()

        with Session(engine) as session:
            asking_price = session.scalar(select(Listing.asking_price).where(Listing.id == listing_id))
            if asking_price != Decimal("1234567.89"):
                raise AssertionError(f"Numeric(14,2) changed the asking price: {asking_price!r}")

        # PostgreSQL 15 NULLS NOT DISTINCT enforces duplicate attribution even for NULL source IDs.
        _insert_attribution(engine, property_ids[0], media_ids[0], True)
        _expect_integrity_error(
            engine,
            "INSERT INTO property_media "
            "(property_id, media_id, role, sort_order, is_primary) "
            "VALUES (:property_id, :media_id, 'gallery', 0, FALSE)",
            {"property_id": property_ids[0], "media_id": media_ids[0]},
            "23505",
        )
        _expect_integrity_error(
            engine,
            "INSERT INTO property_media "
            "(property_id, media_id, role, sort_order, is_primary) "
            "VALUES (:property_id, :media_id, 'gallery', 0, TRUE)",
            {"property_id": property_ids[0], "media_id": media_ids[1]},
            "23505",
        )

        # A lone non-primary row is rejected at commit by the deferred invariant trigger.
        _expect_integrity_error(
            engine,
            "INSERT INTO property_media "
            "(property_id, media_id, role, sort_order, is_primary) "
            "VALUES (:property_id, :media_id, 'gallery', 0, FALSE)",
            {"property_id": property_ids[1], "media_id": media_ids[2]},
            "23514",
        )

        # The invariant is deferred, so a transaction may assemble a gallery before its primary.
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO property_media "
                    "(property_id, media_id, role, sort_order, is_primary) "
                    "VALUES (:property_id, :media_id, 'gallery', 0, FALSE)"
                ),
                {"property_id": property_ids[2], "media_id": media_ids[3]},
            )
            connection.execute(
                text(
                    "INSERT INTO property_media "
                    "(property_id, media_id, role, sort_order, is_primary) "
                    "VALUES (:property_id, :media_id, 'gallery', 1, TRUE)"
                ),
                {"property_id": property_ids[2], "media_id": media_ids[4]},
            )

        _verify_concurrent_primary_writes(engine, property_ids[3], (media_ids[5], media_ids[6]))
    finally:
        if source_id is not None:
            with Session(engine) as session, session.begin():
                session.execute(
                    delete(PropertyMedia).where(PropertyMedia.property_id.in_(property_ids))
                )
                if listing_id is not None:
                    session.execute(delete(Listing).where(Listing.id == listing_id))
                session.execute(delete(Media).where(Media.id.in_(media_ids)))
                session.execute(delete(Property).where(Property.id.in_(property_ids)))
                session.execute(delete(DataSource).where(DataSource.id == source_id))


def main() -> None:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must point at the migrated CI PostgreSQL database")
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        verify(engine)
    finally:
        engine.dispose()
    print("PostgreSQL v2.4.3 migration invariants passed (money, uniqueness, deferred and concurrent writes).")


if __name__ == "__main__":
    main()
