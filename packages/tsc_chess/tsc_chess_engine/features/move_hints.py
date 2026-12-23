"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Three-tier Move Hint System:
- Level 1 (Basic): Legal destinations for the selected piece.
- Level 2 (Strategic): Heuristic tactical/positional suggestion with plain-English idea.
- Level 3 (Engine): Full-strength Stockfish best move suggestion.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

import chess

from tsc_chess_engine.core.chess_rules import ChessRules, PIECE_NAMES, PIECE_VALUES
from tsc_chess_engine.engine.engine_manager import EngineManager


class HintLevel(Enum):
    BASIC = 1
    STRATEGIC = 2
    ENGINE = 3


@dataclass(frozen=True)
class HintResult:
    level: HintLevel
    from_square: Optional[chess.Square]
    to_square: Optional[chess.Square]
    san: str
    explanation: str
    highlight_squares: set[chess.Square]


CENTER_SQUARES = {chess.D4, chess.E4, chess.D5, chess.E5}


class MoveHintSystem:
    """Provides transparent, tiered hints without ever hiding assistance."""

    def __init__(self, engine_manager: Optional[EngineManager] = None) -> None:
        self.engine_manager = engine_manager

    def get_basic_hint(
        self, board: chess.Board, selected_square: Optional[chess.Square]
    ) -> HintResult:
        """Level 1: Show all legal moves for the selected piece."""
        if selected_square is None:
            return HintResult(
                level=HintLevel.BASIC,
                from_square=None,
                to_square=None,
                san="",
                explanation="Select one of your pieces on the board to see its legal moves.",
                highlight_squares=set(),
            )

        dests = ChessRules.get_legal_destinations(board, selected_square)
        piece = board.piece_at(selected_square)
        name = PIECE_NAMES[piece.piece_type] if piece else "Piece"
        if not dests:
            msg = f"Your {name} on {chess.square_name(selected_square)} has no legal moves right now."
        else:
            sq_list = ", ".join(sorted(chess.square_name(s) for s in dests))
            msg = f"Legal moves for {name} on {chess.square_name(selected_square)}: {sq_list}."

        return HintResult(
            level=HintLevel.BASIC,
            from_square=selected_square,
            to_square=None,
            san="",
            explanation=msg,
            highlight_squares=dests,
        )

    def get_strategic_hint(self, board: chess.Board) -> HintResult:
        """
        Level 2: Fast heuristic move suggestion (checks, winning captures,
        castling, center control, piece development) with a beginner-friendly idea.
        """
        legal_moves = list(board.legal_moves)
        if not legal_moves:
            return HintResult(
                level=HintLevel.STRATEGIC,
                from_square=None,
                to_square=None,
                san="",
                explanation="No legal moves available.",
                highlight_squares=set(),
            )

        best_move = legal_moves[0]
        best_score = -10_000
        best_reason = "Develops your position safely."

        for mv in legal_moves:
            score = 0
            reason = "Improves piece activity."
            moving_piece = board.piece_at(mv.from_square)
            captured_piece = board.piece_at(mv.to_square)

            board.push(mv)
            if board.is_checkmate():
                board.pop()
                return HintResult(
                    level=HintLevel.STRATEGIC,
                    from_square=mv.from_square,
                    to_square=mv.to_square,
                    san=board.san(mv),
                    explanation=f"Play {board.san(mv)} for immediate checkmate!",
                    highlight_squares={mv.from_square, mv.to_square},
                )
            gives_check = board.is_check()
            board.pop()

            if mv.promotion == chess.QUEEN:
                score += 900
                reason = "Promotes your pawn to a Queen!"
            elif captured_piece is not None and moving_piece is not None:
                gain = PIECE_VALUES[captured_piece.piece_type] - PIECE_VALUES[moving_piece.piece_type]
                score += 120 + (PIECE_VALUES[captured_piece.piece_type] * 25) + (gain * 20)
                reason = f"Captures opponent's {PIECE_NAMES[captured_piece.piece_type]}."
            elif board.is_castling(mv):
                score += 110
                reason = "Castles to tuck your king into safety and activate your rook."
            elif mv.to_square in CENTER_SQUARES:
                score += 65
                reason = "Controls the vital center squares of the board."
            elif moving_piece and moving_piece.piece_type in (chess.KNIGHT, chess.BISHOP):
                start_rank = 0 if moving_piece.color == chess.WHITE else 7
                if chess.square_rank(mv.from_square) == start_rank:
                    score += 55
                    reason = f"Develops your {PIECE_NAMES[moving_piece.piece_type]} into the game."

            if gives_check:
                score += 40
                reason += " Delivers check to the opponent's king."

            if score > best_score:
                best_score = score
                best_move = mv
                best_reason = reason

        san = board.san(best_move)
        return HintResult(
            level=HintLevel.STRATEGIC,
            from_square=best_move.from_square,
            to_square=best_move.to_square,
            san=san,
            explanation=f"Strategic Idea ({san}): {best_reason}",
            highlight_squares={best_move.from_square, best_move.to_square},
        )

    def get_engine_hint(self, board: chess.Board, depth: int = 14) -> HintResult:
        """Level 3: Request Stockfish's best move for the current position."""
        if self.engine_manager is None:
            raise RuntimeError("Stockfish engine manager is not configured.")

        infos = self.engine_manager.analyse_position(
            board=board, depth=depth, time_limit=0.5, multipv=1, full_strength=True
        )
        if not infos or not infos[0].get("pv"):
            raise RuntimeError("Stockfish did not return a candidate move.")

        best_move = infos[0]["pv"][0]
        san = board.san(best_move)
        return HintResult(
            level=HintLevel.ENGINE,
            from_square=best_move.from_square,
            to_square=best_move.to_square,
            san=san,
            explanation=f"Stockfish Engine Best Move: {san} ({best_move.uci()}).",
            highlight_squares={best_move.from_square, best_move.to_square},
        )