from __future__ import annotations

import csv
from pathlib import Path

from tiktok_shop_analyzer.data.models import Product


def load_products_from_csv(path: str) -> list[Product]:
    """
    Load product rows from CSV into Product objects.

    Uses stdlib csv only and skips malformed rows safely.
    """
    csv_path = Path(path)
    if not csv_path.exists():
        return []

    products: list[Product] = []
    try:
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                try:
                    products.append(
                        Product(
                            product_id=str(row["product_id"]).strip(),
                            name=str(row["name"]).strip(),
                            category=str(row["category"]).strip(),
                            price_eur=float(row["price_eur"]),
                            commission_rate=float(row["commission_rate"]),
                            popularity_index=int(row["popularity_index"]),
                        )
                    )
                except (KeyError, TypeError, ValueError):
                    print("[CSV] ligne ignoree:", row)
                    continue
    except OSError:
        return []

    return products

