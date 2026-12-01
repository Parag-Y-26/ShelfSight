"""Isolated demo data for the public judge sandbox.

Every sandbox owner receives a fresh multi-floor store. All seeded rows are scoped to
the generated owner, so two judges can never observe each other's data. Seeded ledger
rows are labelled ``user_input``/``user_recorded_inventory`` and never claim to be
camera observations.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from .config import BusinessConfig
from .db import Database


def _iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def _product(
    name: str,
    barcode: str,
    brand: str,
    category: str,
    net_weight: str,
    price_minor: int,
    quantity: int,
    *,
    is_veg: bool | None = True,
    manufacturer: str = "",
    shelf_life: str = "",
) -> dict:
    return {
        "name": name,
        "barcode": barcode,
        "brand": brand,
        "category": category,
        "net_weight": net_weight,
        "price_minor": price_minor,
        "currency": "INR",
        "is_veg": is_veg,
        "manufacturer": manufacturer,
        "shelf_life": shelf_life,
        "source": "sandbox_seed",
        "quantity": quantity,
    }


SHELVES = (
    {
        "floor": 0,
        "name": "Aisle 1 - Bay A (Snacks)",
        "x": 2.0,
        "y": 3.0,
        "width": 8.0,
        "length": 1.2,
        "rows": 4,
        # High-velocity bay: 4 units across three SKUs, all at or below threshold.
        "products": (
            _product(
                "Lay's Magic Masala Potato Chips 52g",
                "8901491101837",
                "Lay's",
                "Snacks & Namkeen",
                "52 g",
                2000,
                2,
                manufacturer="PepsiCo India",
                shelf_life="4 months",
            ),
            _product(
                "Kurkure Masala Munch 90g",
                "8901491100908",
                "Kurkure",
                "Snacks & Namkeen",
                "90 g",
                2000,
                1,
                manufacturer="PepsiCo India",
                shelf_life="4 months",
            ),
            _product(
                "Haldiram's Aloo Bhujia 200g",
                "8904063230017",
                "Haldiram's",
                "Snacks & Namkeen",
                "200 g",
                5500,
                1,
                manufacturer="Haldiram Foods International",
                shelf_life="6 months",
            ),
        ),
    },
    {
        "floor": 0,
        "name": "Aisle 2 - Bay B (Beverages)",
        "x": 13.0,
        "y": 3.0,
        "width": 8.0,
        "length": 1.2,
        "rows": 4,
        # High-velocity bay: 4 units across three SKUs, all at or below threshold.
        "products": (
            _product(
                "Coca-Cola Original 750ml",
                "8901764010010",
                "Coca-Cola",
                "Beverages",
                "750 ml",
                4000,
                1,
                manufacturer="Coca-Cola India",
                shelf_life="6 months",
            ),
            _product(
                "Tropicana Mixed Fruit Juice 1L",
                "8901719100209",
                "Tropicana",
                "Beverages",
                "1 L",
                11000,
                2,
                manufacturer="PepsiCo India",
                shelf_life="5 months",
            ),
            _product(
                "Bisleri Mineral Water 1L",
                "8901207001018",
                "Bisleri",
                "Beverages",
                "1 L",
                2000,
                1,
                manufacturer="Bisleri International",
                shelf_life="12 months",
            ),
        ),
    },
    {
        "floor": 0,
        "name": "Aisle 3 - Bay A (Dairy & Chilled)",
        "x": 24.0,
        "y": 3.0,
        "width": 8.0,
        "length": 1.2,
        "rows": 4,
        # High-velocity bay: 5 units across three SKUs, all at or below threshold.
        "products": (
            _product(
                "Amul Taaza Toned Milk 1L",
                "8901262010010",
                "Amul",
                "Dairy & Chilled",
                "1 L",
                5800,
                2,
                manufacturer="Gujarat Co-operative Milk Marketing Federation",
                shelf_life="2 days",
            ),
            _product(
                "Amul Butter 100g",
                "8901262170014",
                "Amul",
                "Dairy & Chilled",
                "100 g",
                6000,
                1,
                manufacturer="Gujarat Co-operative Milk Marketing Federation",
                shelf_life="6 months",
            ),
            _product(
                "Mother Dairy Classic Curd 400g",
                "8901333003030",
                "Mother Dairy",
                "Dairy & Chilled",
                "400 g",
                3500,
                2,
                manufacturer="Mother Dairy Fruit & Vegetable",
                shelf_life="7 days",
            ),
        ),
    },
    {
        "floor": 1,
        "name": "Aisle 4 - Bay C (Personal Care)",
        "x": 2.0,
        "y": 3.0,
        "width": 8.0,
        "length": 1.2,
        "rows": 4,
        "products": (
            _product(
                "Dove Cream Beauty Bathing Bar 100g",
                "8901030220019",
                "Dove",
                "Personal Care",
                "100 g",
                6500,
                18,
                manufacturer="Hindustan Unilever",
                shelf_life="24 months",
            ),
            _product(
                "Colgate Strong Teeth Toothpaste 200g",
                "8901314010136",
                "Colgate",
                "Personal Care",
                "200 g",
                12000,
                24,
                manufacturer="Colgate-Palmolive India",
                shelf_life="24 months",
            ),
        ),
    },
    {
        "floor": 1,
        "name": "Endcap 1 (Promo)",
        "x": 14.0,
        "y": 3.0,
        "width": 1.2,
        "length": 4.0,
        "rows": 3,
        "products": (
            _product(
                "Maggi 2-Minute Masala Noodles 4-Pack",
                "8901058000100",
                "Maggi",
                "Packaged Foods",
                "4 x 70 g",
                6000,
                30,
                manufacturer="Nestle India",
                shelf_life="9 months",
            ),
            _product(
                "Cadbury Dairy Milk Silk 60g",
                "8901058000131",
                "Cadbury",
                "Confectionery",
                "60 g",
                9500,
                12,
                manufacturer="Mondelez India",
                shelf_life="6 months",
            ),
        ),
    },
    {
        "floor": 1,
        "name": "Aisle 6 - Bay B (Accessories)",
        "x": 20.0,
        "y": 3.0,
        "width": 8.0,
        "length": 1.2,
        "rows": 4,
        "products": (
            _product(
                "boAt Airdopes 141 TWS Earbuds",
                "8906105000017",
                "boAt",
                "Electronics & Accessories",
                "1 unit",
                129900,
                16,
                is_veg=None,
                manufacturer="Imagine Marketing",
                shelf_life="",
            ),
        ),
    },
)

# (shelf index, minutes before seed time, dwell seconds)
VISITS = (
    (0, 150, 9.4),
    (0, 120, 11.2),
    (0, 95, 8.6),
    (0, 60, 10.1),
    (0, 30, 7.9),
    (1, 130, 12.5),
    (1, 70, 9.8),
    (2, 110, 15.1),
    (2, 35, 10.4),
    (3, 85, 19.3),
    (4, 55, 6.9),
    (5, 15, 8.2),
)

# (floor index, minutes before seed time, continuous coverage minutes)
COVERAGE = (
    (0, 15, 180),
    (1, 10, 150),
)


def seed_sandbox_store(db: Database, config: BusinessConfig, owner: str) -> dict:
    """Create one realistic mall store plus grounded ledger evidence for ``owner``."""
    now = datetime.now(UTC)
    shape = config.data["shapes"][0]["id"]
    floor_shelves: list[list[str]] = [[], []]
    with db.transaction():
        store = db.create(
            "store",
            owner,
            "",
            {
                "name": "Apex Mart — Phoenix Mall, Pune",
                "type_id": "grocery",
                "goal_id": "stockouts",
                "currency": "INR",
                "unit": "m",
                "timezone": "Asia/Kolkata",
                "settings": {},
            },
        )
        floors = [
            db.create(
                "floor",
                owner,
                store["id"],
                {
                    "name": "Level 1 — FMCG & Beverages",
                    "width": 40.0,
                    "length": 30.0,
                    "width_m": 40.0,
                    "length_m": 30.0,
                },
            ),
            db.create(
                "floor",
                owner,
                store["id"],
                {
                    "name": "Level 2 — Personal Care & Electronics",
                    "width": 40.0,
                    "length": 30.0,
                    "width_m": 40.0,
                    "length_m": 30.0,
                },
            ),
        ]
        shelves = []
        for shelf_spec in SHELVES:
            floor = floors[shelf_spec["floor"]]
            shelf = db.create(
                "shelf",
                owner,
                store["id"],
                {
                    "name": shelf_spec["name"],
                    "floor_id": floor["id"],
                    "shape": shape,
                    "x": shelf_spec["x"],
                    "y": shelf_spec["y"],
                    "width": shelf_spec["width"],
                    "length": shelf_spec["length"],
                    "rotation": 0,
                    "rows": shelf_spec["rows"],
                    "settings": {},
                },
                floor["id"],
            )
            shelves.append(shelf)
            floor_shelves[shelf_spec["floor"]].append(shelf["id"])
            for slot, product_spec in enumerate(shelf_spec["products"], start=1):
                values = dict(product_spec)
                quantity = values.pop("quantity")
                product = db.create("product", owner, store["id"], values)
                item = db.create(
                    "item",
                    owner,
                    store["id"],
                    {
                        "product_id": product["id"],
                        "shelf_id": shelf["id"],
                        "row": 1,
                        "slot": slot,
                        "quantity": quantity,
                    },
                    shelf["id"],
                )
                db.event(
                    owner,
                    store["id"],
                    "inventory_adjustment",
                    {
                        "item_id": item["id"],
                        "shelf_id": shelf["id"],
                        "product_id": product["id"],
                        "product_name": product["name"],
                        "price_minor": product["price_minor"],
                        "currency": product["currency"],
                        "delta": quantity,
                        "quantity": quantity,
                        "reason": "initial_quantity",
                        "event_type": "INITIAL_STOCK",
                        "row": 1,
                        "slot": slot,
                        "owner_uid": owner,
                        "provenance": "user_recorded_inventory",
                        "config_revision": config.data["revision"],
                        "calibration_revision": None,
                        "calibration_id": None,
                        "session_id": None,
                    },
                )
        for track_id, (shelf_index, minutes_ago, dwell_seconds) in enumerate(VISITS, start=1):
            ended = now - timedelta(minutes=minutes_ago)
            db.event(
                owner,
                store["id"],
                "visit",
                {
                    "track_id": track_id,
                    "shelf_id": shelves[shelf_index]["id"],
                    "started_at": _iso(ended - timedelta(seconds=dwell_seconds)),
                    "ended_at": _iso(ended),
                    "dwell_seconds": dwell_seconds,
                    "incomplete": False,
                    "owner_uid": owner,
                    "provenance": "user_input",
                    "config_revision": config.data["revision"],
                    "calibration_revision": None,
                    "calibration_id": None,
                    "session_id": None,
                },
            )
        for floor_index, minutes_ago, duration_minutes in COVERAGE:
            ended = now - timedelta(minutes=minutes_ago)
            db.event(
                owner,
                store["id"],
                "coverage",
                {
                    "started_at": _iso(ended - timedelta(minutes=duration_minutes)),
                    "ended_at": _iso(ended),
                    "shelf_ids": floor_shelves[floor_index],
                    "incomplete": False,
                    "owner_uid": owner,
                    "provenance": "user_input",
                    "config_revision": config.data["revision"],
                    "calibration_revision": None,
                    "calibration_id": None,
                    "session_id": None,
                },
            )
    return store
