"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Strict move validation layer bridging UI interactions (square clicks,
drag-and-drop, UCI strings) with python-chess legal move generation.
Never trusts visual state; enforces promotion selection, turn ownership,
and game-active checks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import chess

from tsc_chess_engine.core.chess_rules import ChessRules


@dataclass(frozen=True)
class ValidationResult:
    """Outcome of attempting to validate a chess move."""

    is_valid: bool
    move: Optional[chess.Move] = None
    needs_promotion: bool = False
    error_message: str = ""


class MoveValidator:
    """Authoritative validator for all human and engine moves."""

    VALID_PROMOTIONS = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)

    @staticmethod
    def validate_move(
        board: chess.Board,
        from_square: chess.Square,
        to_square: chess.Square,
        promotion: Optional[chess.PieceType] = None,
        is_game_over: bool = False,
        clock_expired: bool = False,
    ) -> ValidationResult:
        """
        Validate a move from `from_square` to `to_square`.

        Returns:
            ValidationResult indicating whether the move is legal,
            whether a promotion dialog is required, or why it was rejected.
        """
        if is_game_over:
            return ValidationResult(
                is_valid=False,
                error_message="Game is already over. No further moves are allowed.",
            )

        if clock_expired:
            return ValidationResult(
                is_valid=False,
                error_message="Time has expired. No moves are allowed after flag fall.",
            )

        piece = board.piece_at(from_square)
        if piece is None:
            return ValidationResult(
                is_valid=False,
                error_message="No piece on the selected square.",
            )

        if piece.color != board.turn:
            return ValidationResult(
                is_valid=False,
                error_message="It is not that side's turn to move.",
            )

        # Check if this move requires pawn promotion
        if ChessRules.is_promotion_move(board, from_square, to_square):
            if promotion is None:
                return ValidationResult(
                    is_valid=False,
                    needs_promotion=True,
                    error_message="Pawn promotion piece selection required.",
                )
            if promotion not in MoveValidator.VALID_PROMOTIONS:
                return ValidationResult(
                    is_valid=False,
                    error_message="Invalid promotion piece. Choose Queen, Rook, Bishop, or Knight.",
                )
            candidate = chess.Move(from_square, to_square, promotion=promotion)
        else:
            candidate = chess.Move(from_square, to_square)

        if candidate in board.legal_moves:
            return ValidationResult(is_valid=True, move=candidate)

        # Provide a clear, beginner-friendly reason for why the move is illegal
        reason = MoveValidator._explain_rejection(board, from_square, to_square)
        return ValidationResult(is_valid=False, error_message=reason)

    @staticmethod
    def validate_uci(
        board: chess.Board,
        uci_str: str,
        is_game_over: bool = False,
        clock_expired: bool = False,
    ) -> ValidationResult:
        """Validate a UCI move string (e.g., 'e2e4', 'e7e8q')."""
        if is_game_over:
            return ValidationResult(
                is_valid=False,
                error_message="Game is already over.",
            )
        if clock_expired:
            return ValidationResult(
                is_valid=False,
                error_message="Time has expired.",
            )

        try:
            move = chess.Move.from_uci(uci_str.strip())
        except ValueError:
            return ValidationResult(
                is_valid=False,
                error_message=f"Malformed UCI move string: '{uci_str}'.",
            )

        if move in board.legal_moves:
            return ValidationResult(is_valid=True, move=move)

        return ValidationResult(
            is_valid=False,
            error_message=f"Illegal move in current position: '{uci_str}'.",
        )

    @staticmethod
    def _explain_rejection(
        board: chess.Board,
        from_square: chess.Square,
        to_square: chess.Square,
    ) -> str:
        """Generate a concise explanation for why a rejected move is illegal."""
        pseudo_move = chess.Move(from_square, to_square)
        if pseudo_move in board.pseudo_legal_moves:
            if board.is_check():
                return "Illegal move: Your king is in check and this move does not resolve it."
            return "Illegal move: This move would leave or place your king in check."

        target_piece = board.piece_at(to_square)
        moving_piece = board.piece_at(from_square)
        if target_piece is not None and moving_piece is not None:
            if target_piece.color == moving_piece.color:
                return "Illegal move: You cannot capture your own piece."

        return "Illegal move: That piece cannot legally move to the selected square."