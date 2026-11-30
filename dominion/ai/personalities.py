"""Personality weight tables for the utility planner."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PersonalityWeights:
    need: float
    opportunity: float
    risk: float
    expand: float
    defend: float
    attack: float
    tech: float
    trade: float
    wonder: float


PERSONALITIES: dict[str, PersonalityWeights] = {
    "aggressive": PersonalityWeights(
        need=1.0, opportunity=1.5, risk=0.6, expand=0.8, defend=0.7,
        attack=1.8, tech=0.8, trade=0.4, wonder=0.4),
    "expansionist": PersonalityWeights(
        need=1.2, opportunity=1.2, risk=0.9, expand=1.8, defend=0.9,
        attack=0.8, tech=1.0, trade=0.8, wonder=0.6),
    "builder": PersonalityWeights(
        need=1.0, opportunity=1.0, risk=1.2, expand=1.0, defend=1.0,
        attack=0.6, tech=1.5, trade=0.8, wonder=1.8),
    "diplomat": PersonalityWeights(
        need=1.0, opportunity=0.9, risk=1.1, expand=0.9, defend=1.0,
        attack=0.6, tech=1.1, trade=1.8, wonder=0.8),
}


def weights_for(personality: str) -> PersonalityWeights:
    return PERSONALITIES.get(personality, PERSONALITIES["expansionist"])
