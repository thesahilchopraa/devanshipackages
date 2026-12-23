"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Calibrated Stockfish difficulty presets from Beginner to Maximum Strength.
Every tier maps to genuine UCI strength parameters (Skill Level, UCI_LimitStrength,
UCI_Elo, search depth, move time, and controlled MultiPV human-like variety)
so playing strength scales authentically across all 7 levels.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DifficultyProfile:
    """Real Stockfish UCI configuration for a difficulty tier."""

    name: str
    description: str
    estimated_elo: str
    skill_level: int                 # Stockfish UCI Skill Level (0..20)
    limit_strength: bool             # Whether to enable UCI_LimitStrength
    uci_elo: Optional[int]           # Target UCI_Elo (Stockfish supports ~1320..3190)
    search_depth: Optional[int]      # Ply depth cap (None = time-bound only)
    move_time_sec: float             # Thinking time limit in seconds
    multipv: int                     # Candidate lines considered for variety
    blunder_probability: float       # Controlled sub-optimal pick chance (Beginner/Easy)
    explain_mistakes: bool           # Enable post-move beginner coaching feedback


DIFFICULTY_ORDER: list[str] = [
    "Beginner",
    "Easy",
    "Medium",
    "Hard",
    "Expert",
    "Master",
    "Maximum Strength",
]

DIFFICULTY_LEVELS: dict[str, DifficultyProfile] = {
    "Beginner": DifficultyProfile(
        name="Beginner",
        description="Very forgiving opponent for absolute beginners. Explains major mistakes after moves.",
        estimated_elo="~600–800",
        skill_level=0,
        limit_strength=True,
        uci_elo=1320,
        search_depth=1,
        move_time_sec=0.05,
        multipv=5,
        blunder_probability=0.45,
        explain_mistakes=True,
    ),
    "Easy": DifficultyProfile(
        name="Easy",
        description="Basic tactical awareness with occasional weaker moves for casual learning.",
        estimated_elo="~1000–1200",
        skill_level=3,
        limit_strength=True,
        uci_elo=1350,
        search_depth=3,
        move_time_sec=0.10,
        multipv=4,
        blunder_probability=0.22,
        explain_mistakes=False,
    ),
    "Medium": DifficultyProfile(
        name="Medium",
        description="Balanced casual club opponent with solid tactics and positional awareness.",
        estimated_elo="~1450–1600",
        skill_level=8,
        limit_strength=True,
        uci_elo=1550,
        search_depth=6,
        move_time_sec=0.25,
        multipv=3,
        blunder_probability=0.08,
        explain_mistakes=False,
    ),
    "Hard": DifficultyProfile(
        name="Hard",
        description="Strong tactical and positional play requiring careful planning.",
        estimated_elo="~1850–2000",
        skill_level=13,
        limit_strength=True,
        uci_elo=1950,
        search_depth=10,
        move_time_sec=0.50,
        multipv=2,
        blunder_probability=0.02,
        explain_mistakes=False,
    ),
    "Expert": DifficultyProfile(
        name="Expert",
        description="Advanced multi-move calculations with strong defensive and attacking play.",
        estimated_elo="~2200–2350",
        skill_level=17,
        limit_strength=True,
        uci_elo=2300,
        search_depth=14,
        move_time_sec=0.85,
        multipv=1,
        blunder_probability=0.0,
        explain_mistakes=False,
    ),
    "Master": DifficultyProfile(
        name="Master",
        description="High-level master engine play with deep tactical precision.",
        estimated_elo="~2600–2750",
        skill_level=19,
        limit_strength=True,
        uci_elo=2700,
        search_depth=18,
        move_time_sec=1.30,
        multipv=1,
        blunder_probability=0.0,
        explain_mistakes=False,
    ),
    "Maximum Strength": DifficultyProfile(
        name="Maximum Strength",
        description="Full unthrottled Stockfish strength within your hardware's capabilities.",
        estimated_elo="3000+",
        skill_level=20,
        limit_strength=False,
        uci_elo=None,
        search_depth=None,
        move_time_sec=2.00,
        multipv=1,
        blunder_probability=0.0,
        explain_mistakes=False,
    ),
}


def get_difficulty_profile(name: str) -> DifficultyProfile:
    """Return the calibrated DifficultyProfile for `name` (defaults to Medium)."""
    return DIFFICULTY_LEVELS.get(name, DIFFICULTY_LEVELS["Medium"])