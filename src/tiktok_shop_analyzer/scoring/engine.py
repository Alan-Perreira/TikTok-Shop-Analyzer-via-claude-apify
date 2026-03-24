from __future__ import annotations

from dataclasses import asdict
from dataclasses import dataclass

from tiktok_shop_analyzer.data.models import Product


@dataclass(frozen=True, slots=True)
class ScoreWeights:
    """Central place for tuning scoring strategy."""

    popularity: float = 0.5
    price: float = 0.2
    commission: float = 0.3


@dataclass(frozen=True, slots=True)
class ScoredProduct:
    product: Product
    score: float


def _normalize(value: float, minimum: float, maximum: float) -> float:
    if maximum == minimum:
        return 0.0
    return (value - minimum) / (maximum - minimum)


def score_products(
    products: list[Product],
    weights: ScoreWeights | None = None,
) -> list[ScoredProduct]:
    """Compute opportunity score per product and return descending ranking."""
    if not products:
        return []

    weights = weights or ScoreWeights()

    prices = [p.price_eur for p in products]
    commissions = [p.commission_rate for p in products]
    popularity = [p.popularity_index for p in products]

    min_price, max_price = min(prices), max(prices)
    min_commission, max_commission = min(commissions), max(commissions)
    min_pop, max_pop = min(popularity), max(popularity)

    scored: list[ScoredProduct] = []
    for product in products:
        price_score = _normalize(product.price_eur, min_price, max_price)
        commission_score = _normalize(product.commission_rate, min_commission, max_commission)
        popularity_score = _normalize(product.popularity_index, min_pop, max_pop)

        final_score = (
            weights.popularity * popularity_score
            + weights.price * price_score
            + weights.commission * commission_score
        ) * 100

        scored.append(ScoredProduct(product=product, score=round(final_score, 2)))

    return sorted(scored, key=lambda item: item.score, reverse=True)


def scored_product_to_dict(scored_product: ScoredProduct) -> dict[str, object]:
    """Return a JSON-serializable representation of a scored product."""
    product_payload = asdict(scored_product.product)
    return {
        "product": product_payload,
        "score": scored_product.score,
    }


def top_scored_products_as_dicts(
    scored_products: list[ScoredProduct],
    limit: int = 5,
) -> list[dict[str, object]]:
    """Convert top scored products to JSON-serializable dict items."""
    return [scored_product_to_dict(item) for item in scored_products[:limit]]

