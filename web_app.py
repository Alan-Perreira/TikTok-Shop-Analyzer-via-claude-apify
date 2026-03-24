from __future__ import annotations

import csv
import os
from pathlib import Path
from datetime import datetime

from flask import Flask, jsonify, redirect, render_template, request, url_for

from tiktok_shop_analyzer.integrations.claude_client import ClaudeClient
from tiktok_shop_analyzer.main import get_top_products_payload


def _load_dotenv() -> None:
    env_path = Path(".env")
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()
app = Flask(__name__)
cache_admin = ClaudeClient()


def _get_csv_source_path() -> Path:
    return Path(__file__).resolve().parent / "data" / "sources" / "products_fr.csv"


def _score_color_class(score: float) -> str:
    if score >= 70:
        return "score-green"
    if score >= 45:
        return "score-orange"
    return "score-red"


def _build_products_view_model() -> list[dict[str, object]]:
    products = get_top_products_payload()
    sorted_products = sorted(
        products,
        key=lambda item: float(item.get("local_score", 0.0)),
        reverse=True,
    )

    for idx, item in enumerate(sorted_products, start=1):
        item["rank"] = idx
        item["score_color"] = _score_color_class(float(item.get("local_score", 0.0)))
    return sorted_products


def _render_dashboard(refreshed: bool = False) -> str:
    return render_template(
        "index.html",
        products=_build_products_view_model(),
        refreshed=refreshed,
        refreshed_at=datetime.now().strftime("%H:%M:%S"),
    )


@app.route("/", methods=["GET"])
def index() -> str:
    return _render_dashboard(refreshed=False)


@app.route("/refresh", methods=["POST"])
def refresh() -> str:
    # Re-run the pipeline on demand without restarting the server.
    return _render_dashboard(refreshed=True)


@app.route("/clear-cache", methods=["POST"])
def clear_cache() -> str:
    """Manual reset for Claude JSON cache."""
    cache_admin.clear_cache()
    return redirect(url_for("index"))


@app.route("/update-products", methods=["POST"])
def update_products():
    """
    Update CSV source from external payload.

    Expected JSON body:
    {"products": [{"product_id": "...", "name": "...", ...}]}
    """
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"status": "error", "message": "Invalid JSON body."}), 400

    products = payload.get("products")
    if not isinstance(products, list):
        return jsonify({"status": "error", "message": "Field 'products' must be a list."}), 400

    csv_path = _get_csv_source_path()
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "product_id",
        "name",
        "category",
        "price_eur",
        "commission_rate",
        "popularity_index",
    ]

    try:
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for product in products:
                if not isinstance(product, dict):
                    continue
                writer.writerow(
                    {
                        "product_id": str(product.get("product_id", "")).strip(),
                        "name": str(product.get("name", "")).strip(),
                        "category": str(product.get("category", "")).strip(),
                        "price_eur": float(product.get("price_eur", 0.0)),
                        "commission_rate": float(product.get("commission_rate", 0.0)),
                        "popularity_index": int(product.get("popularity_index", 0)),
                    }
                )
    except (OSError, ValueError, TypeError) as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    # Force re-enrichment after data update.
    cache_admin.clear_cache()
    return jsonify({"status": "ok", "count": len(products)})


if __name__ == "__main__":
    app.run(debug=True)

