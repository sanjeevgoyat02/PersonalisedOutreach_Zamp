"""The seller profile: who we are, what we sell, who we sell to, and who we never contact.
Hook relevance is meaningless without this — a funding round matters to a payroll vendor for
different reasons than to an AP-automation vendor."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel


class SellerProfile(BaseModel):
    company: str
    product: str
    one_liner: str
    value_props: list[str]
    target_personas: list[str]
    pains_we_solve: list[str]
    relevant_signal_types: list[str]
    proof_points: list[str] = []
    sender_name: str
    sender_title: str
    tone: str
    cta: str
    max_words: int = 120
    banned_phrases: list[str] = []
    competitors: list[str] = []
    existing_customers: list[str] = []
    do_not_contact_domains: list[str] = []

    def as_prompt_block(self) -> str:
        data = self.model_dump(exclude={"competitors", "existing_customers", "do_not_contact_domains"})
        # Placeholder proof points are notes to ourselves, not facts: a draft once quoted one as a real result.
        data["proof_points"] = [
            p for p in self.proof_points if not p.strip().lower().startswith("[placeholder")
        ]
        return yaml.safe_dump(data, sort_keys=False)


@lru_cache
def load_seller_profile(path: Path) -> SellerProfile:
    return SellerProfile.model_validate(yaml.safe_load(path.read_text()))


def normalise_company(name: str) -> str:
    name = name.lower()
    name = re.sub(r"[^a-z0-9 ]", " ", name)
    name = re.sub(
        r"\b(inc|llc|ltd|limited|corp|corporation|co|gmbh|plc|pvt|private|technologies|technology)\b",
        " ",
        name,
    )
    return re.sub(r"\s+", " ", name).strip()


_FILLER = {"the", "company", "companies", "group", "holdings", "holding", "and", "of"}


def same_company(a: str, b: str) -> bool:
    """Loose match for "is this the company the rep meant?": 'Goodyear' vs 'The Goodyear Tire & Rubber
    Company'. Exact-normalised equality is used for exclusion lists; this is only for role-change checks."""
    ta = set(normalise_company(a).split()) - _FILLER
    tb = set(normalise_company(b).split()) - _FILLER
    return bool(ta and tb) and (ta <= tb or tb <= ta)
