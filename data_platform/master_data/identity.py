"""Canonical organization identifiers for Ask Bhalo.

Pattern:
    bhalo:org:on:<kind>:<stable-slug>

Kind is a governed entity class, not a publisher namespace:
    electricity-distributor
    natural-gas-distributor
    electricity-transmitter
    energy-regulator

Ask Bhalo generates the canonical ID. OEB licence numbers are stored separately
when the publisher actually publishes them. Do not mint fake OEB identifiers.
"""

from __future__ import annotations

import re
from html import unescape

KIND_ELECTRICITY_DISTRIBUTOR = "electricity-distributor"
KIND_NATURAL_GAS_DISTRIBUTOR = "natural-gas-distributor"
KIND_ELECTRICITY_TRANSMITTER = "electricity-transmitter"
KIND_ENERGY_REGULATOR = "energy-regulator"


def slugify_org(name: str) -> str:
    text = unescape(name or "")
    text = text.replace("&gt;", ">").replace("&lt;", "<")
    text = text.replace(">=", " gte ").replace("<=", " lte ").replace(">", " gt ").replace("<", " lt ")
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:80] or "unnamed"


def organization_canonical_id(kind: str, name: str) -> str:
    return f"bhalo:org:on:{kind}:{slugify_org(name)}"


def normalize_org_name(value: str) -> str:
    text = unescape(value or "")
    text = text.replace("&gt;", ">").replace("&lt;", "<").replace("\xa0", " ")
    text = text.replace(".", " ").replace(",", " ")
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = re.sub(r"\b(incorporated|inc|limited|ltd|corporation|corp|company|co)\b\.?", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text
