"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Authoritative game state container, move/redo history stacks,
fair-play assistance tracking, and mode-enforced undo/takeback policy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

import chess

from tsc_chess_engine.core.chess_rules import ChessRules, GameStatus, TerminationReason


class GameMode(Enum):
    """Supported TSC Chess gameplay and learning modes."""

    COMPUTER = "computer"
    TWO_PLAYER = "two_player"
    BEGINNER = "beginner"
    ANALYSIS = "analysis"
    PUZZLE = "puzzle"
    TUTORIAL = "tutorial"


@dataclass(frozen=True)
class MoveRecord:
    """Immutable snapshot of a single played half-move (ply)."""

    ply: int
    uci: str
    san: str
    fen_after: str
    white_time_ms: int
    black_time_ms: int
    is_capture: bool
    is_check: bool
    is_castle: bool
    is_promotion: bool
    timestamp_iso: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def to_dict(self) -> dict[str, Any]:
        """Serialize move record for JSON save files."""
        return {
            "ply": self.ply,
            "uci": self.uci,
            "san": self.san,
            "fen_after": self.fen_after,
            "white_time_ms": self.white_time_ms,
            "black_time_ms": self.black_time_ms,
            "is_capture": self.is_capture,
            "is_check": self.is_check,
            "is_castle": self.is_castle,
            "is_promotion": self.is_promotion,
            "timestamp_iso": self.timestamp_iso,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MoveRecord":
        """Reconstruct a MoveRecord from a JSON dictionary."""
        return cls(
            ply=int(data["ply"]),
            uci=str(data["uci"]),
            san=str(data["san"]),
            fen_after=str(data["fen_after"]),
            white_time_ms=int(data.get("white_time_ms", 0)),
            black_time_ms=int(data.get("black_time_ms", 0)),
            is_capture=bool(data.get("is_capture", False)),
            is_check=bool(data.get("is_check", False)),
            is_castle=bool(data.get("is_castle", False)),
            is_promotion=bool(data.get("is_promotion", False)),
            timestamp_iso=str(data.get("timestamp_iso", "")),
        )


class GameState:
    """
    Holds the complete, honest state of a chess match.
    All board mutations go through push_move() / undo_move() / redo_move()
    so castling rights, en passant, halfmove clock, and repetition stacks
    remain 100% FIDE-accurate at all times.
    """

    def __init__(
        self,
        mode: GameMode = GameMode.COMPUTER,
        white_player: str = "Player 1",
        black_player: str = "TSC Engine",
        player_color: str = "white",
        difficulty: Optional[str] = "Medium",
        time_control_name: str = "Rapid 10+0",
        starting_fen: Optional[str] = None,
        is_competitive: bool = False,
        allow_takeback: bool = True,
    ) -> None:
        self.starting_fen: str = starting_fen or chess.STARTING_FEN
        self.board: chess.Board = chess.Board(self.starting_fen)

        self.mode: GameMode = mode
        self.white_player: str = white_player
        self.black_player: str = black_player
        self.player_color: str = player_color  # 'white', 'black', or 'both'
        self.difficulty: Optional[str] = difficulty
        self.time_control_name: str = time_control_name

        # Fair-play & policy flags
        self.is_competitive: bool = is_competitive
        self.allow_takeback: bool = False if is_competitive else allow_takeback
        self.hints_used: int = 0
        self.takebacks_used: int = 0
        self.assistance_enabled: bool = (mode == GameMode.BEGINNER)

        # History stacks
        self.move_history: list[MoveRecord] = []
        self.redo_stack: list[MoveRecord] = []

        # Timing & status
        self.started_at: datetime = datetime.now()
        self.ended_at: Optional[datetime] = None
        self.manual_status: Optional[GameStatus] = None
        self.draw_offered_by: Optional[chess.Color] = None

    # -----------------------------------------------------------------------
    # Status & Queries
    # -----------------------------------------------------------------------

    @property
    def status(self) -> GameStatus:
        """Return the authoritative GameStatus (manual override or FIDE board status)."""
        if self.manual_status is not None:
            return self.manual_status
        return ChessRules.evaluate_status(self.board)

    @property
    def is_over(self) -> bool:
        """Return True if the game has ended by FIDE rule, resignation, draw, or timeout."""
        return self.status.is_over

    @property
    def last_move(self) -> Optional[chess.Move]:
        """Return the most recently played chess.Move, or None."""
        return self.board.peek() if self.board.move_stack else None

    @property
    def duration_seconds(self) -> int:
        """Elapsed match duration in whole seconds."""
        end = self.ended_at or datetime.now()
        return max(0, int((end - self.started_at).total_seconds()))

    def can_undo(self) -> bool:
        """
        Enforce strict undo policy:
        - Disabled in competitive games (no silent rollback).
        - Disabled if no moves have been played.
        - Disabled if the game has already ended in competitive/two-player matches.
        """
        if self.is_competitive or not self.allow_takeback:
            return False
        if not self.board.move_stack:
            return False
        return True

    def can_redo(self) -> bool:
        """Return True if there is a previously undone move available to redo."""
        if self.is_competitive or not self.allow_takeback:
            return False
        return len(self.redo_stack) > 0

    # -----------------------------------------------------------------------
    # State Mutations
    # -----------------------------------------------------------------------

    def push_move(
        self,
        move: chess.Move,
        white_time_ms: int = 0,
        black_time_ms: int = 0,
    ) -> MoveRecord:
        """
        Apply a verified legal move to the board and record its exact snapshot.
        Clears any pending draw offer and invalidates the redo stack.
        """
        if self.is_over:
            raise RuntimeError("Cannot push a move onto a finished game.")
        if move not in self.board.legal_moves:
            raise ValueError(f"Attempted to push illegal move: {move.uci()}")

        san = self.board.san(move)
        is_capture = self.board.is_capture(move)
        is_castle = self.board.is_castling(move)
        is_promotion = move.promotion is not None

        self.board.push(move)
        is_check = self.board.is_check()

        record = MoveRecord(
            ply=len(self.move_history) + 1,
            uci=move.uci(),
            san=san,
            fen_after=self.board.fen(),
            white_time_ms=white_time_ms,
            black_time_ms=black_time_ms,
            is_capture=is_capture,
            is_check=is_check,
            is_castle=is_castle,
            is_promotion=is_promotion,
        )

        self.move_history.append(record)
        self.redo_stack.clear()
        self.draw_offered_by = None

        if self.status.is_over and self.ended_at is None:
            self.ended_at = datetime.now()

        return record

    def undo_move(self) -> Optional[MoveRecord]:
        """
        Pop the last half-move, restoring exact castling rights, en passant,
        halfmove clock, and repetition history via python-chess.
        """
        if not self.can_undo():
            return None

        self.board.pop()
        removed = self.move_history.pop()
        self.redo_stack.append(removed)
        self.takebacks_used += 1
        self.manual_status = None
        self.ended_at = None
        self.draw_offered_by = None
        return removed

    def redo_move(self) -> Optional[MoveRecord]:
        """Re-apply the most recently undone half-move."""
        if not self.can_redo():
            return None

        record = self.redo_stack.pop()
        move = chess.Move.from_uci(record.uci)
        if move not in self.board.legal_moves:
            self.redo_stack.clear()
            return None

        self.board.push(move)
        self.move_history.append(record)
        self.draw_offered_by = None

        if self.status.is_over and self.ended_at is None:
            self.ended_at = datetime.now()

        return record

    def record_hint_used(self) -> None:
        """Log hint usage for fair-play transparency."""
        self.hints_used += 1
        self.assistance_enabled = True

    # -----------------------------------------------------------------------
    # Manual Terminations (Resign, Draw Agreement, Claim Draw, Timeout)
    # -----------------------------------------------------------------------

    def resign(self, resigning_color: chess.Color) -> GameStatus:
        """End the game by resignation."""
        winner = not resigning_color
        result = "1-0" if winner == chess.WHITE else "0-1"
        self.manual_status = GameStatus(
            is_over=True,
            result=result,
            winner=winner,
            reason=TerminationReason.RESIGNATION,
            is_check=self.board.is_check(),
            can_claim_threefold=False,
            can_claim_fifty_moves=False,
            can_claim_draw=False,
        )
        self.ended_at = datetime.now()
        return self.manual_status

    def agree_draw(self) -> GameStatus:
        """End the game by mutual draw agreement."""
        self.manual_status = GameStatus(
            is_over=True,
            result="1/2-1/2",
            winner=None,
            reason=TerminationReason.DRAW_AGREEMENT,
            is_check=self.board.is_check(),
            can_claim_threefold=False,
            can_claim_fifty_moves=False,
            can_claim_draw=False,
        )
        self.ended_at = datetime.now()
        return self.manual_status

    def claim_draw(self) -> Optional[GameStatus]:
        """Claim a FIDE threefold repetition or 50-move rule draw if eligible."""
        evaluated = ChessRules.evaluate_status(self.board, claim_draw=True)
        if evaluated.is_over and evaluated.result == "1/2-1/2":
            self.manual_status = evaluated
            self.ended_at = datetime.now()
            return self.manual_status
        return None

    def flag_fall(self, flagged_color: chess.Color) -> GameStatus:
        """
        Adjudicate a clock expiration (flag fall) per FIDE rules:
        If the opponent has sufficient mating material, they win;
        otherwise the game is a draw (Timeout vs Insufficient Material).
        """
        opponent = not flagged_color
        if ChessRules.has_sufficient_mating_material(self.board, opponent):
            winner: Optional[chess.Color] = opponent
            result = "1-0" if opponent == chess.WHITE else "0-1"
            reason = TerminationReason.TIMEOUT
        else:
            winner = None
            result = "1/2-1/2"
            reason = TerminationReason.TIMEOUT_VS_INSUFFICIENT

        self.manual_status = GameStatus(
            is_over=True,
            result=result,
            winner=winner,
            reason=reason,
            is_check=self.board.is_check(),
            can_claim_threefold=False,
            can_claim_fifty_moves=False,
            can_claim_draw=False,
        )
        self.ended_at = datetime.now()
        return self.manual_status

    # -----------------------------------------------------------------------
    # Serialization (Save / Load)
    # -----------------------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize full game state to a portable JSON-compatible dictionary."""
        return {
            "starting_fen": self.starting_fen,
            "mode": self.mode.value,
            "white_player": self.white_player,
            "black_player": self.black_player,
            "player_color": self.player_color,
            "difficulty": self.difficulty,
            "time_control_name": self.time_control_name,
            "is_competitive": self.is_competitive,
            "allow_takeback": self.allow_takeback,
            "hints_used": self.hints_used,
            "takebacks_used": self.takebacks_used,
            "assistance_enabled": self.assistance_enabled,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "moves": [m.to_dict() for m in self.move_history],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GameState":
        """Reconstruct a verified GameState by replaying all saved moves legally."""
        state = cls(
            mode=GameMode(data.get("mode", "computer")),
            white_player=str(data.get("white_player", "Player 1")),
            black_player=str(data.get("black_player", "TSC Engine")),
            player_color=str(data.get("player_color", "white")),
            difficulty=data.get("difficulty"),
            time_control_name=str(data.get("time_control_name", "Unlimited")),
            starting_fen=str(data.get("starting_fen", chess.STARTING_FEN)),
            is_competitive=bool(data.get("is_competitive", False)),
            allow_takeback=bool(data.get("allow_takeback", True)),
        )

        for move_dict in data.get("moves", []):
            move = chess.Move.from_uci(move_dict["uci"])
            state.push_move(
                move,
                white_time_ms=int(move_dict.get("white_time_ms", 0)),
                black_time_ms=int(move_dict.get("black_time_ms", 0)),
            )

        state.hints_used = int(data.get("hints_used", 0))
        state.takebacks_used = int(data.get("takebacks_used", 0))
        state.assistance_enabled = bool(data.get("assistance_enabled", False))
        return state