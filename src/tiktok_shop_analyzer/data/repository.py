from __future__ import annotations

from .models import Product
from .loaders.csv_loader import load_products_from_csv
from .scrapers.apify_scraper import fetch_tiktok_products_fr
import os
from pathlib import Path


def get_products() -> list[Product]:
    """
    Main product loader with ordered fallback:
    1) Apify if APIFY_TOKEN is available
    2) Local CSV source
    3) Embedded mock list
    """
    api_token = os.getenv("APIFY_TOKEN", "").strip()
    if api_token:
        products = fetch_tiktok_products_fr(api_token)
        if products:
            print(f"[DataSource] apify: {len(products)} produits")
            return products
        print("[DataSource] apify: echec -> fallback CSV")

    csv_path = Path("data/sources/products_fr.csv")
    if csv_path.exists():
        products = load_products_from_csv(str(csv_path))
        if products:
            print(f"[DataSource] csv: {len(products)} produits")
            return products
        print("[DataSource] csv: vide -> fallback mock")

    print("[DataSource] mock: fallback")
    return _get_mock_products()


def _get_mock_products() -> list[Product]:
    """Last-resort product source used when external and CSV sources fail."""
    return [
        Product("FR-001", "Mini Blender Portable", "Cuisine", 29.90, 0.12, 84),
        Product("FR-002", "Lampe LED Bureau RGB", "Maison", 24.90, 0.15, 77),
        Product("FR-003", "Correcteur Posture Smart", "Sante", 39.99, 0.18, 69),
        Product("FR-004", "Set AirPods Cleaner Pro", "Tech", 14.99, 0.20, 88),
        Product("FR-005", "Organisateur Maquillage 360", "Beaute", 19.90, 0.16, 81),
        Product("FR-006", "Tapis Fitness Pliable", "Sport", 44.90, 0.10, 72),
        Product("FR-007", "Mousseur Lait USB", "Cuisine", 17.50, 0.14, 75),
        Product("FR-008", "Mini Projecteur Mobile", "Tech", 89.00, 0.08, 67),
        Product("FR-009", "Rouleau Anti-Peluches Pro", "Maison", 12.90, 0.22, 79),
        Product("FR-010", "Brosse Nettoyage Electrique", "Maison", 27.90, 0.19, 83),
        Product("FR-011", "Kit Manucure UV Compact", "Beaute", 34.50, 0.17, 74),
        Product("FR-012", "Gourde Sport Isotherme", "Sport", 21.00, 0.13, 80),
    ]

