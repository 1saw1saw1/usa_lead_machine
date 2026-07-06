"""Maricopa Assessor Search API — optional enrichment by APN or address."""

from __future__ import annotations

from typing import Any

import requests

SEARCH_URL = "https://mcassessor.maricopa.gov/search/property/"
TIMEOUT = 30


def search_property(query: str) -> dict[str, Any] | None:
    """Search assessor portal by APN or address. Returns first match metadata."""
    response = requests.get(
        SEARCH_URL,
        params={"q": query},
        timeout=TIMEOUT,
        headers={"User-Agent": "USA-Lead-Machine/1.0"},
    )
    response.raise_for_status()
    data = response.json()
    if isinstance(data, dict):
        properties = data.get("Properties") or data.get("properties") or []
        if properties and isinstance(properties, list):
            return properties[0]
    return None


def enrich_lead(lead: dict[str, Any]) -> dict[str, Any]:
    """Enrich lead with assessor search data when APN is present."""
    apn = lead.get("apn")
    if not apn:
        return lead

    try:
        detail = search_property(apn)
    except requests.RequestException:
        return lead

    if not detail:
        return lead

    enriched = dict(lead)
    if not enriched.get("property_address"):
        enriched["property_address"] = (
            detail.get("PropertyAddress")
            or detail.get("propertyAddress")
            or enriched.get("property_address")
        )
    if not enriched.get("assessed_value"):
        val = detail.get("FullCashValue") or detail.get("fullCashValue")
        if val is not None:
            try:
                enriched["assessed_value"] = float(val)
            except (TypeError, ValueError):
                pass
    enriched["notes"] = (enriched.get("notes") or "") + " | assessor_enriched"
    return enriched
