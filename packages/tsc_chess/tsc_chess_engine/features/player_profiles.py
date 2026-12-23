"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Local Player Profile manager providing statistics calculation
(win percentage, favorite color, games played, preferred difficulty).
"""

from __future__ import annotations

from typing import Any

from tsc_chess_engine.database.database import DatabaseManager


class PlayerProfileManager:
    """High-level interface for managing local player profiles and stats."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    def get_active_profile(self, username: str) -> dict[str, Any]:
        raw = self.db.get_or_create_profile(username)
        return self._enrich_stats(raw)

    def list_profiles(self) -> list[dict[str, Any]]:
        return [self._enrich_stats(p) for p in self.db.get_all_profiles()]

    def create_profile(self, username: str) -> dict[str, Any]:
        return self._enrich_stats(self.db.get_or_create_profile(username))

    def delete_profile(self, profile_id: int) -> bool:
        return self.db.delete_profile(profile_id)

    @staticmethod
    def _enrich_stats(profile: dict[str, Any]) -> dict[str, Any]:
        """Compute derived performance metrics such as win % and favorite color."""
        played = int(profile.get("games_played", 0))
        wins = int(profile.get("wins", 0))
        white_g = int(profile.get("white_games", 0))
        black_g = int(profile.get("black_games", 0))

        win_pct = round((wins / played) * 100.0, 1) if played > 0 else 0.0
        if white_g > black_g:
            fav_color = "White"
        elif black_g > white_g:
            fav_color = "Black"
        else:
            fav_color = "Balanced"

        enriched = dict(profile)
        enriched["win_percentage"] = win_pct
        enriched["favorite_color"] = fav_color
        return enriched