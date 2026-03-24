from __future__ import annotations

import json

from tiktok_shop_analyzer.pipeline.ranking_pipeline import (
    build_top10_enriched_ranking,
    get_top10_enriched_ranking_payload,
)


def display_enriched_ranking() -> None:
    ranking = build_top10_enriched_ranking()

    print("\n=== TikTok Shop France - Classement enrichi final (Top 10) ===\n")
    for result in ranking:
        print(
            f"{result.rank:>2}. {result.name:<30} "
            f"| Score local: {result.local_score:>6.2f} "
            f"| Confiance Claude: {result.claude_confidence:>2}/99 "
            f"| Prix: {result.price_eur:>6.2f} EUR "
            f"| Commission: {result.commission_rate*100:>5.1f}% "
            f"| Popularite: {result.popularity_index:>3}"
        )


def get_top_products_payload() -> list[dict[str, object]]:
    """Return enriched top-10 ranked products as JSON-serializable dictionaries."""
    return get_top10_enriched_ranking_payload()


def main() -> None:
    display_enriched_ranking()
    payload = get_top_products_payload()
    print("\n=== Export JSON (classement enrichi top 10) ===\n")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

