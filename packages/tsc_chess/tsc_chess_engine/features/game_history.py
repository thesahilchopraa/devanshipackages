"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Game History manager bridging ChessGame completions with SQLite persistence.
"""

from __future__ import annotations

from typing import Any, Optional

import chess

from tsc_chess_engine.core.game_state import GameState
from tsc_chess_engine.core.notation import NotationManager
from tsc_chess_engine.database.database import DatabaseManager


class GameHistoryManager:
    """Saves completed games and retrieves filterable match archives."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db = db_manager

    def record_completed_game(self, profile_id: int, state: GameState) -> int:
        """Persist a finished game and update the active player's profile stats."""
        pgn_str = NotationManager.export_pgn(state)
        status = state.status

        game_data = {
            "profile_id": profile_id,
            "mode": state.mode.value,
            "white_player": state.white_player,
            "black_player": state.black_player,
            "player_color": state.player_color,
            "difficulty": state.difficulty,
            "time_control": state.time_control_name,
            "result": status.result,
            "termination_reason": status.reason.value,
            "duration_seconds": state.duration_seconds,
            "total_moves": len(state.move_history),
            "pgn": pgn_str,
            "final_fen": state.board.fen(),
            "hints_used": state.hints_used,
            "takebacks_used": state.takebacks_used,
            "is_best_game": 0,
        }
        game_id = self.db.save_game(game_data)

        # Update profile win/loss/draw stats
        outcome = self._determine_profile_outcome(state)
        self.db.update_profile_stats(
            profile_id=profile_id,
            outcome=outcome,
            player_color=state.player_color,
            difficulty=state.difficulty,
            time_control=state.time_control_name,
        )
        return game_id

    @staticmethod
    def _determine_profile_outcome(state: GameState) -> str:
        status = state.status
        if status.winner is None:
            return "draw"
        if state.player_color == "white":
            return "win" if status.winner == chess.WHITE else "loss"
        if state.player_color == "black":
            return "win" if status.winner == chess.BLACK else "loss"
        return "draw"

    def get_recent_games(self, profile_id: int, limit: int = 50) -> list[dict[str, Any]]:
        return self.db.get_games(profile_id=profile_id, limit=limit)

    def get_best_games(self, profile_id: int, limit: int = 25) -> list[dict[str, Any]]:
        return self.db.get_games(profile_id=profile_id, only_best=True, limit=limit)

    def toggle_best_game(self, game_id: int, is_best: bool) -> None:
        self.db.toggle_best_game(game_id, is_best)

    def delete_game(self, game_id: int) -> bool:
        return self.db.delete_game(game_id)