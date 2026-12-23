"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Interactive Beginner Piece Inspector.
When a player clicks any piece on the board, this module computes all
FIDE-legal destinations, capture targets, king-safety/pin warnings,
and special rule explanations directly from python-chess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import chess

from tsc_chess_engine.core.chess_rules import ChessRules, PIECE_NAMES, PIECE_VALUES


@dataclass(frozen=True)
class PieceInfoCard:
    """Structured beginner-friendly card for an inspected piece."""

    square_name: str
    piece_name: str
    color_name: str
    point_value: str
    movement_summary: str
    special_rules: str
    legal_squares: list[str]
    capture_targets: list[str]
    king_safety_note: str
    is_current_turn: bool


_MOVEMENT_DESCRIPTIONS: dict[chess.PieceType, str] = {
    chess.KING: "Moves 1 square in any direction (horizontal, vertical, or diagonal).",
    chess.QUEEN: "Moves any number of unobstructed squares horizontally, vertically, or diagonally.",
    chess.ROOK: "Moves any number of unobstructed squares horizontally or vertically.",
    chess.BISHOP: "Moves any number of unobstructed squares diagonally.",
    chess.KNIGHT: "Moves in an L-shape (2 squares in one direction, then 1 square perpendicular) and can jump over pieces.",
    chess.PAWN: "Moves 1 square forward (or 2 squares from its starting rank) and captures 1 square diagonally forward.",
}

_SPECIAL_RULES: dict[chess.PieceType, str] = {
    chess.KING: "Cannot move onto an attacked square. Can castle with an unmoved rook if the path is clear and safe.",
    chess.QUEEN: "Cannot jump over other pieces. Most powerful attacking and defending piece.",
    chess.ROOK: "Cannot jump over other pieces. Participates in castling with the king.",
    chess.BISHOP: "Cannot jump over other pieces. Always stays on its starting square color.",
    chess.KNIGHT: "The only piece that can jump over friendly and opponent pieces.",
    chess.PAWN: "Cannot move backward. Can capture en passant in special cases and promotes upon reaching the last rank.",
}


class BeginnerAssistant:
    """Generates accurate, real-time piece explanations from the live board."""

    @staticmethod
    def inspect_square(board: chess.Board, square: chess.Square) -> Optional[PieceInfoCard]:
        """
        Inspect the piece on `square` (works even when it is not that side's turn,
        without executing any move or mutating the board).
        """
        piece = board.piece_at(square)
        if piece is None:
            return None

        is_current_turn = piece.color == board.turn

        # Evaluate legal moves for this piece's side without modifying the real board
        eval_board = board if is_current_turn else board.copy()
        if not is_current_turn:
            eval_board.turn = piece.color

        legal_moves = ChessRules.get_legal_moves_from(eval_board, square)
        legal_squares = sorted({chess.square_name(m.to_square) for m in legal_moves})

        capture_targets: list[str] = []
        seen_captures: set[str] = set()
        for mv in legal_moves:
            if eval_board.is_capture(mv):
                target_sq_name = chess.square_name(mv.to_square)
                if eval_board.is_en_passant(mv):
                    label = f"Pawn on {target_sq_name} (En Passant)"
                else:
                    captured = eval_board.piece_at(mv.to_square)
                    cap_name = PIECE_NAMES[captured.piece_type] if captured else "Piece"
                    label = f"{cap_name} on {target_sq_name}"
                if label not in seen_captures:
                    seen_captures.add(label)
                    capture_targets.append(label)

        # Build context-aware special notes
        special_notes = [_SPECIAL_RULES[piece.piece_type]]
        if piece.piece_type == chess.PAWN:
            if any(m.promotion is not None for m in legal_moves):
                special_notes.append("Promotion available! Reaching the last rank lets you choose Q, R, B, or N.")
            if any(eval_board.is_en_passant(m) for m in legal_moves):
                special_notes.append("En Passant capture is legally available right now!")
        elif piece.piece_type == chess.KING:
            if any(eval_board.is_castling(m) for m in legal_moves):
                special_notes.append("Castling is legally available right now!")

        # King safety / pin warning
        if eval_board.is_check():
            if legal_moves:
                safety_note = "Your king is in CHECK! Highlighted moves help resolve the check."
            else:
                safety_note = "Your king is in CHECK, and this piece cannot resolve it."
        elif ChessRules.is_piece_pinned(eval_board, square):
            safety_note = (
                "PIN WARNING: This piece is pinned to your king. "
                "It can only move along the pin line so your king stays safe."
            )
        elif not legal_moves:
            safety_note = "No legal moves available right now (blocked or protecting the king)."
        else:
            safety_note = "Safe to move to any highlighted square without exposing your king."

        val_str = "Priceless (Game ends if checkmated)" if piece.piece_type == chess.KING else f"Approximately {PIECE_VALUES[piece.piece_type]} points"

        return PieceInfoCard(
            square_name=chess.square_name(square).upper(),
            piece_name=PIECE_NAMES[piece.piece_type].upper(),
            color_name="White" if piece.color == chess.WHITE else "Black",
            point_value=val_str,
            movement_summary=_MOVEMENT_DESCRIPTIONS[piece.piece_type],
            special_rules=" ".join(special_notes),
            legal_squares=legal_squares,
            capture_targets=capture_targets,
            king_safety_note=safety_note,
            is_current_turn=is_current_turn,
        )