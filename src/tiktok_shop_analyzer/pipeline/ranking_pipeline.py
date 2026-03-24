from __future__ import annotations

from dataclasses import dataclass

from tiktok_shop_analyzer.data.repository import get_products
from tiktok_shop_analyzer.integrations.claude_client import ClaudeClient
from tiktok_shop_analyzer.scoring.engine import ScoredProduct, score_products


@dataclass(frozen=True, slots=True)
class EnrichedRankedProduct:
    """Final ranked item after local scoring and Claude enrichment."""

    rank: int
    product_id: str
    name: str
    category: str
    local_score: float
    price_eur: float
    commission_rate: float
    commission_euros: float
    popularity_index: int
    claude_confidence: int
    market_fit_note: str
    risk_note: str
    recommendation: str
    ai_source: str


def build_top10_enriched_ranking(claude_client: ClaudeClient | None = None) -> list[EnrichedRankedProduct]:
    """
    End-to-end pipeline:
    1) load mock products
    2) compute local score
    3) keep top 10
    4) enrich each product with Claude
    5) return final enriched ranking
    """
    return build_enriched_ranking(top_n=10, claude_client=claude_client)


def build_enriched_ranking(
    top_n: int,
    claude_client: ClaudeClient | None = None,
) -> list[EnrichedRankedProduct]:
    """
    Build an enriched ranking limited to top_n locally-scored products.

    Useful for low-cost smoke tests (e.g. top_n=3) and future CLI options.
    """
    if top_n <= 0:
        return []

    claude_client = claude_client or ClaudeClient()
    products = get_products()
    scored_products = score_products(products)
    return _enrich_top_scored_products(scored_products[:top_n], claude_client)


def get_top10_enriched_ranking_payload(
    claude_client: ClaudeClient | None = None,
) -> list[dict[str, object]]:
    """Return enriched top-10 ranking as JSON-serializable dictionaries."""
    ranking = build_top10_enriched_ranking(claude_client=claude_client)
    return [
        {
            "rank": item.rank,
            "product_id": item.product_id,
            "name": item.name,
            "category": item.category,
            "local_score": item.local_score,
            "price_eur": item.price_eur,
            "commission_rate": item.commission_rate,
            "commission_euros": item.commission_euros,
            "popularity_index": item.popularity_index,
            "claude_confidence": item.claude_confidence,
            "market_fit_note": item.market_fit_note,
            "risk_note": item.risk_note,
            "recommendation": item.recommendation,
            "ai_source": item.ai_source,
        }
        for item in ranking
    ]


def _enrich_top_scored_products(
    top_scored_products: list[ScoredProduct],
    claude_client: ClaudeClient,
) -> list[EnrichedRankedProduct]:
    """
    Hybrid mode:
    - local_score >= 60: Claude real batch (with cache by hash)
    - local_score < 60: local deterministic enrichment
    """
    enriched: list[EnrichedRankedProduct] = []
    candidate_payloads: list[dict[str, object]] = []

    for scored in top_scored_products:
        product = scored.product
        local_score = float(scored.score)
        payload = {
            "product_id": product.product_id,
            "name": product.name,
            "category": product.category,
            "price": product.price_eur,
            "commission_rate": product.commission_rate,
            "popularity_index": product.popularity_index,
            "local_score": local_score,
        }
        if local_score >= 60 and claude_client.can_use_real_api():
            candidate_payloads.append(payload)

    batch_results = claude_client.enrich_batch(candidate_payloads) if candidate_payloads else {}

    for rank, scored in enumerate(top_scored_products, start=1):
        product = scored.product
        local_score = float(scored.score)
        payload = {
            "product_id": product.product_id,
            "name": product.name,
            "category": product.category,
            "price": product.price_eur,
            "commission_rate": product.commission_rate,
            "popularity_index": product.popularity_index,
            "local_score": local_score,
        }

        if local_score >= 60 and product.product_id in batch_results:
            claude = batch_results[product.product_id]
            ai_source = "AI"
        else:
            claude = claude_client.enrich_local(payload)
            ai_source = "local"
        enriched.append(
            EnrichedRankedProduct(
                rank=rank,
                product_id=product.product_id,
                name=product.name,
                category=product.category,
                local_score=local_score,
                price_eur=product.price_eur,
                commission_rate=product.commission_rate,
                commission_euros=round(product.price_eur * product.commission_rate, 2),
                popularity_index=product.popularity_index,
                claude_confidence=claude.confidence,
                market_fit_note=claude.market_fit_note,
                risk_note=claude.risk_note,
                recommendation=claude.recommendation,
                ai_source=ai_source,
            )
        )
    return enriched

