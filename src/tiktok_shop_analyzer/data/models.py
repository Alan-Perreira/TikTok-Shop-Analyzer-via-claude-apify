from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Product:
    """Represents a TikTok Shop product candidate."""

    product_id: str
    name: str
    category: str
    price_eur: float
    commission_rate: float
    popularity_index: int

