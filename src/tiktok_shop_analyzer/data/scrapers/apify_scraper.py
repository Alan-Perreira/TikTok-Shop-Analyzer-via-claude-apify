from __future__ import annotations

import json
from urllib import error as urllib_error
from urllib import request as urllib_request

from tiktok_shop_analyzer.data.models import Product


def fetch_tiktok_products_fr(api_token: str) -> list[Product]:
    """
    Fetch TikTok FR products from Apify run-sync endpoint.

    Returns an empty list on missing token, network failure, parse failure,
    or empty payload.
    """
    token = api_token.strip()
    if not token:
        return []

    url = (
        "https://api.apify.com/v2/acts/clockworks~tiktok-creative-center-scraper/"
        f"run-sync-get-dataset-items?token={token}"
    )
    body = {
        "country": "FR",
        "category": "all",
        "period": "7",
        "maxItems": 25,
    }

    print("[Apify] Lancement scraper TikTok FR...")
    try:
        req = urllib_request.Request(
            url=url,
            data=json.dumps(body).encode("utf-8"),
            headers={"content-type": "application/json"},
            method="POST",
        )
        with urllib_request.urlopen(req, timeout=60) as response:
            raw = response.read().decode("utf-8")
        payload = json.loads(raw)
    except (urllib_error.URLError, urllib_error.HTTPError, OSError, json.JSONDecodeError) as exc:
        print(f"[Apify] ERREUR — {exc}")
        return []

    if not isinstance(payload, list) or not payload:
        print("[Apify] ERREUR — reponse vide ou non parseable")
        return []

    sold_values: list[float] = []
    for item in payload:
        if isinstance(item, dict):
            score_candidate = _to_float(item.get("popularityScore"))
            sold_candidate = _to_float(item.get("soldCount"))
            if score_candidate is not None:
                sold_values.append(score_candidate)
            elif sold_candidate is not None:
                sold_values.append(sold_candidate)

    min_raw = min(sold_values) if sold_values else None
    max_raw = max(sold_values) if sold_values else None

    products: list[Product] = []
    for idx, item in enumerate(payload):
        if not isinstance(item, dict):
            continue

        name = _pick_name(item)
        if not name:
            continue

        price_value = _to_float(item.get("price"))
        commission_raw = _to_float(item.get("commissionRate"))
        popularity_raw = _to_float(item.get("popularityScore"))
        if popularity_raw is None:
            popularity_raw = _to_float(item.get("soldCount"))

        if commission_raw is None:
            commission_rate = 0.10
        elif commission_raw > 1:
            commission_rate = commission_raw / 100.0
        else:
            commission_rate = commission_raw

        popularity_index = _normalize_to_range(popularity_raw, min_raw, max_raw, 60, 95, default=75)

        products.append(
            Product(
                product_id=f"APF-{idx + 101}",
                name=name,
                category=str(item.get("category") or "General"),
                price_eur=price_value if price_value is not None else 0.0,
                commission_rate=commission_rate,
                popularity_index=popularity_index,
            )
        )

    if not products:
        print("[Apify] ERREUR — aucun produit mappe")
        return []

    print(f"[Apify] OK — {len(products)} produits recuperes")
    return products


def _pick_name(item: dict[str, object]) -> str:
    for key in ("productName", "name", "title"):
        value = item.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _to_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalize_to_range(
    value: float | None,
    minimum: float | None,
    maximum: float | None,
    out_min: int,
    out_max: int,
    default: int,
) -> int:
    if value is None or minimum is None or maximum is None:
        return default
    if maximum <= minimum:
        return default
    normalized = (value - minimum) / (maximum - minimum)
    clamped = max(0.0, min(1.0, normalized))
    mapped = out_min + clamped * (out_max - out_min)
    return int(round(mapped))

