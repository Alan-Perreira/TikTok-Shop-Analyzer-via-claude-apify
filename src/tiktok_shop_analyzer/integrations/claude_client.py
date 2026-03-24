from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Literal
from urllib import error as urllib_error
from urllib import request as urllib_request


@dataclass(frozen=True, slots=True)
class ClaudeEnrichment:
    """Represents Claude business enrichment for a product."""

    confidence: int
    market_fit_note: str
    risk_note: str
    recommendation: str


class ClaudeAPIError(RuntimeError):
    """Raised when Anthropic API calls fail in real mode."""


ClaudeMode = Literal["auto", "real", "mock"]


class ClaudeClient:
    """
    Claude gateway with auto/mock/real mode.

    - auto: use real API when key exists, otherwise local mode
    - real: force Anthropic API usage
    - mock: always local mode
    """

    def __init__(
        self,
        mode: ClaudeMode | None = None,
        api_key: str | None = None,
        model: str = "claude-3-5-haiku-latest",
        timeout_seconds: int = 12,
        max_retries: int = 2,
        cache_path: str | None = None,
    ) -> None:
        env_mode = os.getenv("CLAUDE_MODE", "auto").strip().lower()
        resolved_mode = mode or (env_mode if env_mode in {"auto", "real", "mock"} else "auto")
        self._mode = resolved_mode
        self._api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._cache_path = Path(cache_path) if cache_path else Path(".cache") / "claude_enrichment_cache.json"
        self._cache: dict[str, dict[str, object]] = self._load_cache()

    def can_use_real_api(self) -> bool:
        """Expose runtime real-mode availability for hybrid pipeline decisions."""
        return self._resolve_runtime_mode() == "real"

    def clear_cache(self) -> None:
        """Reset in-memory and persisted cache manually."""
        self._cache = {}
        self._save_cache()

    def enrich_product(self, product_payload: dict[str, object]) -> ClaudeEnrichment:
        """Compatibility wrapper that enriches a single product."""
        product_id = str(product_payload.get("product_id", "")).strip()
        if not product_id:
            product_id = "single-item"
        result = self.enrich_batch([product_payload])
        return result.get(product_id) or self.enrich_local(product_payload)

    def enrich_local(self, product_payload: dict[str, object]) -> ClaudeEnrichment:
        """Local deterministic fallback used by hybrid mode and no-key mode."""
        return self._mock_enrich(product_payload)

    def enrich_batch(self, products: list[dict[str, object]]) -> dict[str, ClaudeEnrichment]:
        """
        Enrich many products in one API call.

        Cache key is SHA256(name_price_commission). Only products missing in cache
        are sent to Claude. Results are mapped back using product_id.
        """
        if not products:
            return {}

        runtime_mode = self._resolve_runtime_mode()
        if runtime_mode == "mock":
            return {str(p.get("product_id", "")): self._mock_enrich(p) for p in products}

        product_by_id: dict[str, dict[str, object]] = {}
        result: dict[str, ClaudeEnrichment] = {}
        to_fetch: list[dict[str, object]] = []

        for product in products:
            product_id = str(product.get("product_id", "")).strip()
            if not product_id:
                continue
            product_by_id[product_id] = product
            fingerprint = self._build_cache_fingerprint(product)
            cached = self._cache_get_by_hash(fingerprint)
            if cached is not None:
                result[product_id] = cached
            else:
                to_fetch.append(product)

        if not to_fetch:
            return result

        try:
            fetched = self._real_enrich_batch(to_fetch)
        except ClaudeAPIError:
            if self._mode == "auto":
                # In auto mode preserve stability via local fallback.
                for product in to_fetch:
                    pid = str(product.get("product_id", "")).strip()
                    if pid:
                        result[pid] = self._mock_enrich(product)
                return result
            raise

        for product_id, enrichment in fetched.items():
            source_product = product_by_id.get(product_id)
            if source_product is None:
                continue
            fingerprint = self._build_cache_fingerprint(source_product)
            self._cache_set_by_hash(fingerprint, source_product, enrichment)
            result[product_id] = enrichment

        return result

    def _resolve_runtime_mode(self) -> Literal["real", "mock"]:
        if self._mode == "mock":
            return "mock"
        if self._mode == "real":
            return "real"
        if self._api_key:
            return "real"
        return "mock"

    def _mock_enrich(self, product_payload: dict[str, object]) -> ClaudeEnrichment:
        name = str(product_payload.get("name", "Produit"))
        category = str(product_payload.get("category", "General"))
        price = float(product_payload.get("price", 0.0))
        commission_rate = float(product_payload.get("commission_rate", 0.0))
        local_score = float(product_payload.get("local_score", 50.0))
        variant = _stable_variant(name, category)

        confidence = min(99, max(35, int(local_score * 0.7 + commission_rate * 100)))

        if price < 20:
            market_fit_note = "Potentiel viral eleve avec preuve visuelle immediate et prix d'impulsion."
        elif price < 40:
            market_fit_note = "Potentiel viral moyen-haut si la demo montre une transformation en direct."
        else:
            market_fit_note = "Potentiel viral conditionnel car le prix exige des preuves sociales rapides."

        if local_score < 45:
            risk_note = "Risque TikTok: hook faible si le benefice n'apparait pas avant 3 secondes."
        elif commission_rate < 0.11:
            risk_note = "Risque business: commission faible, besoin de gros volume pour rentabiliser."
        else:
            risk_note = "Risque modere si les creatives sont renouvelees regulierement."

        hook_options = [
            f"Hook 0-3s: 'Regarde {name} regler ce probleme en quelques secondes.'",
            f"Hook 0-3s: 'Tu utilises encore l'ancienne methode? Test {name} maintenant.'",
            f"Hook 0-3s: 'Pourquoi {name} devient viral sur TikTok Shop aujourd'hui.'",
        ]
        script_options = [
            "Script court: probleme -> demo brute -> resultat visible -> CTA panier.",
            "Script court: question choc -> test live -> preuve avant/apres -> offre limitee.",
            "Script court: objection prix -> comparaison -> benefice concret -> CTA.",
        ]
        recommendation = f"{hook_options[variant]} {script_options[variant]}"

        return ClaudeEnrichment(
            confidence=confidence,
            market_fit_note=market_fit_note,
            risk_note=risk_note,
            recommendation=recommendation,
        )

    def _real_enrich_batch(self, products: list[dict[str, object]]) -> dict[str, ClaudeEnrichment]:
        if not self._api_key:
            raise ClaudeAPIError("ANTHROPIC_API_KEY is required for real mode.")

        prompt = self._build_batch_prompt(products)
        body = {
            "model": self._model,
            "max_tokens": max(300, 140 * len(products)),
            "temperature": 0,
            "messages": [{"role": "user", "content": prompt}],
        }

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response_payload = self._post_messages(body)
                text = self._extract_response_text(response_payload)
                return parse_claude_batch_response(text)
            except (ClaudeAPIError, ValueError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    break
                time.sleep(0.5 * (attempt + 1))

        raise ClaudeAPIError(f"Anthropic batch enrichment failed after retries: {last_error}")

    def _post_messages(self, body: dict[str, object]) -> dict[str, object]:
        request_body = json.dumps(body).encode("utf-8")
        req = urllib_request.Request(
            url="https://api.anthropic.com/v1/messages",
            data=request_body,
            headers={
                "content-type": "application/json",
                "x-api-key": self._api_key or "",
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )

        try:
            with urllib_request.urlopen(req, timeout=self._timeout_seconds) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw)
        except urllib_error.HTTPError as exc:
            body_text = exc.read().decode("utf-8", errors="replace")
            raise ClaudeAPIError(f"Anthropic HTTP error {exc.code}: {body_text}") from exc
        except urllib_error.URLError as exc:
            raise ClaudeAPIError(f"Anthropic network error: {exc}") from exc

    def _extract_response_text(self, response_payload: dict[str, object]) -> str:
        content = response_payload.get("content")
        if not isinstance(content, list):
            raise ClaudeAPIError("Invalid response: missing content blocks.")

        text_parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text_value = block.get("text")
                if isinstance(text_value, str):
                    text_parts.append(text_value)

        text = "\n".join(text_parts).strip()
        if not text:
            raise ClaudeAPIError("Invalid response: empty text content.")
        return text

    def _build_batch_prompt(self, products: list[dict[str, object]]) -> str:
        compact = []
        for product in products:
            compact.append(
                {
                    "product_id": product.get("product_id"),
                    "name": product.get("name"),
                    "price": product.get("price"),
                    "commission_rate": product.get("commission_rate"),
                    "popularity_index": product.get("popularity_index"),
                }
            )

        compact_json = json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
        schema = '[{"product_id":"","confidence":0,"market_fit_note":"","risk_note":"","recommendation":""}]'
        return (
            "JSON array only. No text around. "
            f"Schema:{schema}. "
            "Each item must match input product_id and be concrete for TikTok FR. "
            "recommendation must include hook 0-3s and short script idea. "
            f"in:{compact_json}"
        )

    def _build_cache_fingerprint(self, product_payload: dict[str, object]) -> str:
        name = str(product_payload.get("name", "")).strip()
        price = float(product_payload.get("price", product_payload.get("price_eur", 0.0)))
        commission = float(product_payload.get("commission_rate", 0.0))
        source = f"{name}_{price}_{commission}"
        return hashlib.sha256(source.encode("utf-8")).hexdigest()

    def _cache_get_by_hash(self, fingerprint: str) -> ClaudeEnrichment | None:
        entry = self._cache.get(fingerprint)
        if not isinstance(entry, dict):
            return None
        enrichment_raw = entry.get("enrichment")
        if not isinstance(enrichment_raw, dict):
            return None
        return _deserialize_enrichment(enrichment_raw)

    def _cache_set_by_hash(
        self,
        fingerprint: str,
        product_payload: dict[str, object],
        enrichment: ClaudeEnrichment,
    ) -> None:
        self._cache[fingerprint] = {
            "product_id": str(product_payload.get("product_id", "")),
            "name": str(product_payload.get("name", "")),
            "price": float(product_payload.get("price", 0.0)),
            "commission_rate": float(product_payload.get("commission_rate", 0.0)),
            "enrichment": _serialize_enrichment(enrichment),
        }
        self._save_cache()

    def _load_cache(self) -> dict[str, dict[str, object]]:
        if not self._cache_path.exists():
            return {}
        try:
            raw = self._cache_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if not isinstance(data, dict):
                return {}
            cleaned: dict[str, dict[str, object]] = {}
            for key, value in data.items():
                if isinstance(key, str) and isinstance(value, dict):
                    cleaned[key] = value
            return cleaned
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_cache(self) -> None:
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self._cache, ensure_ascii=False, indent=2)
            self._cache_path.write_text(payload, encoding="utf-8")
        except OSError:
            # Cache failures are non-critical for ranking pipeline.
            return


def parse_claude_batch_response(raw_text: str) -> dict[str, ClaudeEnrichment]:
    """Strictly parse Claude JSON array response and map by product_id."""
    text = raw_text.strip()
    if not text:
        raise ValueError("Claude response is empty.")
    if not text.startswith("[") or not text.endswith("]"):
        raise ValueError("Claude response must be a raw JSON array.")

    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("Claude response root must be a list.")

    result: dict[str, ClaudeEnrichment] = {}
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Each Claude batch item must be an object.")
        expected = {"product_id", "confidence", "market_fit_note", "risk_note", "recommendation"}
        if set(item.keys()) != expected:
            raise ValueError("Claude batch item schema mismatch.")

        product_id = item["product_id"]
        if not isinstance(product_id, str) or not product_id.strip():
            raise ValueError("Field 'product_id' must be a non-empty string.")

        enrichment = _deserialize_enrichment(item)
        if enrichment is None:
            raise ValueError("Invalid enrichment payload in Claude batch response.")
        result[product_id.strip()] = enrichment

    return result


def parse_claude_enrichment_response(raw_text: str) -> ClaudeEnrichment:
    """
    Strict parser for one enrichment object.

    Kept for compatibility and cache deserialization.
    """
    text = raw_text.strip()
    if not text:
        raise ValueError("Claude response is empty.")
    if not text.startswith("{") or not text.endswith("}"):
        raise ValueError("Claude response must be raw JSON object only.")

    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("Claude response must be a JSON object.")

    expected_keys = {"confidence", "market_fit_note", "risk_note", "recommendation"}
    received_keys = set(data.keys())
    if expected_keys.issubset(received_keys):
        confidence_raw = data["confidence"]
        market_fit_note = data["market_fit_note"]
        risk_note = data["risk_note"]
        recommendation = data["recommendation"]
    else:
        raise ValueError("Claude response must contain all required keys.")

    if not isinstance(confidence_raw, int):
        raise ValueError("Field 'confidence' must be an integer.")
    if confidence_raw < 0 or confidence_raw > 99:
        raise ValueError("Field 'confidence' must be between 0 and 99.")

    for key, value in {
        "market_fit_note": market_fit_note,
        "risk_note": risk_note,
        "recommendation": recommendation,
    }.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Field '{key}' must be a non-empty string.")

    total_sentences = _count_sentences(
        f"{market_fit_note.strip()} {risk_note.strip()} {recommendation.strip()}"
    )
    if total_sentences < 3 or total_sentences > 4:
        raise ValueError("Text fields must contain 3 to 4 sentences total.")

    recommendation_lower = recommendation.lower()
    if "hook" not in recommendation_lower:
        raise ValueError("Field 'recommendation' must include a hook for first 3 seconds.")
    if "script" not in recommendation_lower:
        raise ValueError("Field 'recommendation' must include a short script idea.")

    return ClaudeEnrichment(
        confidence=confidence_raw,
        market_fit_note=market_fit_note.strip(),
        risk_note=risk_note.strip(),
        recommendation=recommendation.strip(),
    )


def _count_sentences(text: str) -> int:
    chunks = [item.strip() for item in re.split(r"[.!?]+", text) if item.strip()]
    return len(chunks)


def _stable_variant(name: str, category: str) -> int:
    seed = f"{name}|{category}"
    total = sum(ord(char) for char in seed)
    return total % 3


def _serialize_enrichment(enrichment: ClaudeEnrichment) -> dict[str, object]:
    return {
        "confidence": enrichment.confidence,
        "market_fit_note": enrichment.market_fit_note,
        "risk_note": enrichment.risk_note,
        "recommendation": enrichment.recommendation,
    }


def _deserialize_enrichment(payload: dict[str, object]) -> ClaudeEnrichment | None:
    clone = dict(payload)
    clone.pop("product_id", None)
    try:
        return parse_claude_enrichment_response(json.dumps(clone, ensure_ascii=False))
    except ValueError:
        return None

