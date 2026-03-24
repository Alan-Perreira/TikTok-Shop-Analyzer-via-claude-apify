from __future__ import annotations

import json

from tiktok_shop_analyzer.integrations.claude_client import ClaudeClient
from tiktok_shop_analyzer.pipeline.ranking_pipeline import build_enriched_ranking


def run_claude_smoke_test(top_n: int = 3) -> list[dict[str, object]]:
    """
    Low-cost Claude integration check.

    Only enriches top_n products (default 3) to validate API connectivity quickly.
    """
    client = ClaudeClient()
    ranking = build_enriched_ranking(top_n=top_n, claude_client=client)
    return [
        {
            "rank": item.rank,
            "product_id": item.product_id,
            "name": item.name,
            "local_score": item.local_score,
            "claude_confidence": item.claude_confidence,
            "market_fit_note": item.market_fit_note,
            "risk_note": item.risk_note,
            "recommendation": item.recommendation,
        }
        for item in ranking
    ]


def main() -> None:
    payload = run_claude_smoke_test(top_n=3)
    print("\n=== Claude Smoke Test (Top 3) ===\n")
    for item in payload:
        print(
            f"{item['rank']:>2}. {item['name']:<30} "
            f"| Score local: {float(item['local_score']):>6.2f} "
            f"| Confiance Claude: {int(item['claude_confidence']):>2}/99"
        )

    print("\n=== JSON Smoke Test (Top 3) ===\n")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

