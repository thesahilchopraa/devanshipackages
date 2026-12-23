"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Authoritative FIDE chess rules engine built strictly on top of python-chess.
Handles all standard movement, castling, en passant, promotion, check,
checkmate, stalemate, automatic draws, claimable draws, and material counting.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional

import chess


class TerminationReason(Enum):
    """Official FIDE and match termination reasons."""

    NONE = "In Progress"
    CHECKMATE = "Checkmate"
    STALEMATE = "Stalemate"
    INSUFFICIENT_MATERIAL = "Draw by Insufficient Material"
    SEVENTYFIVE_MOVES = "Draw by 75-Move Rule"
    FIVEFOLD_REPETITION = "Draw by Fivefold Repetition"
    FIFTY_MOVES_CLAIM = "Draw by 50-Move Rule"
    THREEFOLD_REPETITION_CLAIM = "Draw by Threefold Repetition"
    DRAW_AGREEMENT = "Draw by Agreement"
    RESIGNATION = "Resignation"
    TIMEOUT = "Time Expired (Flag Fall)"
    TIMEOUT_VS_INSUFFICIENT = "Draw (Timeout vs Insufficient Material)"


@dataclass(frozen=True)
class GameStatus:
    """Snapshot of the current rules status of a chess position."""

    is_over: bool
    result: str  # '1-0', '0-1', '1/2-1/2', or '*'
    winner: Optional[chess.Color]  # chess.WHITE, chess.BLACK, or None
    reason: TerminationReason
    is_check: bool
    can_claim_threefold: bool
    can_claim_fifty_moves: bool
    can_claim_draw: bool


PIECE_VALUES: dict[chess.PieceType, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

PIECE_NAMES: dict[chess.PieceType, str] = {
    chess.PAWN: "Pawn",
    chess.KNIGHT: "Knight",
    chess.BISHOP: "Bishop",
    chess.ROOK: "Rook",
    chess.QUEEN: "Queen",
    chess.KING: "King",
}


class ChessRules:
    """
    Stateless helper providing authoritative FIDE rule queries
    on any python-chess Board instance.
    """

    @staticmethod
    def evaluate_status(
        board: chess.Board,
        claim_draw: bool = False,
    ) -> GameStatus:
        """
        Evaluate the full FIDE status of the given board.
        Detects checkmate, stalemate, insufficient material, 75-move rule,
        fivefold repetition, and optional 50-move / threefold claims.
        """
        is_check = board.is_check()
        can_claim_3 = board.can_claim_threefold_repetition()
        can_claim_50 = board.can_claim_fifty_moves()
        can_claim = can_claim_3 or can_claim_50

        outcome = board.outcome(claim_draw=claim_draw)
        if outcome is None:
            return GameStatus(
                is_over=False,
                result="*",
                winner=None,
                reason=TerminationReason.NONE,
                is_check=is_check,
                can_claim_threefold=can_claim_3,
                can_claim_fifty_moves=can_claim_50,
                can_claim_draw=can_claim,
            )

        term_map = {
            chess.Termination.CHECKMATE: TerminationReason.CHECKMATE,
            chess.Termination.STALEMATE: TerminationReason.STALEMATE,
            chess.Termination.INSUFFICIENT_MATERIAL: TerminationReason.INSUFFICIENT_MATERIAL,
            chess.Termination.SEVENTYFIVE_MOVES: TerminationReason.SEVENTYFIVE_MOVES,
            chess.Termination.FIVEFOLD_REPETITION: TerminationReason.FIVEFOLD_REPETITION,
            chess.Termination.FIFTY_MOVES: TerminationReason.FIFTY_MOVES_CLAIM,
            chess.Termination.THREEFOLD_REPETITION: TerminationReason.THREEFOLD_REPETITION_CLAIM,
        }
        reason = term_map.get(outcome.termination, TerminationReason.DRAW_AGREEMENT)

        return GameStatus(
            is_over=True,
            result=outcome.result(),
            winner=outcome.winner,
            reason=reason,
            is_check=is_check,
            can_claim_threefold=can_claim_3,
            can_claim_fifty_moves=can_claim_50,
            can_claim_draw=can_claim,
        )

    @staticmethod
    def has_sufficient_mating_material(board: chess.Board, color: chess.Color) -> bool:
        """
        Check whether a specific side has sufficient material to deliver checkmate
        (used for FIDE timeout vs insufficient material adjudication).
        """
        if board.pawns & board.occupied_co[color]:
            return True
        if board.rooks & board.occupied_co[color]:
            return True
        if board.queens & board.occupied_co[color]:
            return True

        knights = chess.popcount(board.knights & board.occupied_co[color])
        bishops = chess.popcount(board.bishops & board.occupied_co[color])

        # Two bishops, bishop + knight, or two+ knights (help-mate possible under FIDE)
        if (knights + bishops) >= 2:
            return True
        return False

    @staticmethod
    def get_legal_moves_from(board: chess.Board, square: chess.Square) -> list[chess.Move]:
        """Return all FIDE-legal moves originating from the given square."""
        return [m for m in board.legal_moves if m.from_square == square]

    @staticmethod
    def get_legal_destinations(board: chess.Board, square: chess.Square) -> set[chess.Square]:
        """Return the set of legal destination squares for the piece on `square`."""
        return {m.to_square for m in board.legal_moves if m.from_square == square}

    @staticmethod
    def get_capture_destinations(board: chess.Board, square: chess.Square) -> set[chess.Square]:
        """Return legal destination squares that capture an opponent piece (including en passant)."""
        return {
            m.to_square
            for m in board.legal_moves
            if m.from_square == square and board.is_capture(m)
        }

    @staticmethod
    def is_promotion_move(board: chess.Board, from_sq: chess.Square, to_sq: chess.Square) -> bool:
        """Return True if moving from `from_sq` to `to_sq` requires pawn promotion."""
        piece = board.piece_at(from_sq)
        if piece is None or piece.piece_type != chess.PAWN:
            return False
        target_rank = chess.square_rank(to_sq)
        if piece.color == chess.WHITE and target_rank == 7:
            return any(
                m.from_square == from_sq and m.to_square == to_sq and m.promotion is not None
                for m in board.legal_moves
            )
        if piece.color == chess.BLACK and target_rank == 0:
            return any(
                m.from_square == from_sq and m.to_square == to_sq and m.promotion is not None
                for m in board.legal_moves
            )
        return False

    @staticmethod
    def is_piece_pinned(board: chess.Board, square: chess.Square) -> bool:
        """Return True if the piece on `square` is pinned to its own king."""
        piece = board.piece_at(square)
        if piece is None:
            return False
        return board.is_pinned(piece.color, square)

    @staticmethod
    def get_king_square(board: chess.Board, color: chess.Color) -> Optional[chess.Square]:
        """Return the square of the specified side's king."""
        return board.king(color)

    @staticmethod
    def get_material_counts(board: chess.Board) -> dict[str, int]:
        """Calculate material point totals and net advantage for White and Black."""
        white_pts = 0
        black_pts = 0
        for piece_type, value in PIECE_VALUES.items():
            if value == 0:
                continue
            white_pts += len(board.pieces(piece_type, chess.WHITE)) * value
            black_pts += len(board.pieces(piece_type, chess.BLACK)) * value

        return {
            "white": white_pts,
            "black": black_pts,
            "advantage": white_pts - black_pts,  # Positive favors White, negative favors Black
        }

    @staticmethod
    def get_captured_pieces(board: chess.Board) -> dict[str, list[chess.PieceType]]:
        """
        Compute pieces captured by each side relative to standard starting material.
        Returns {'by_white': [...], 'by_black': [...]} sorted from highest to lowest value.
        """
        starting_counts = {
            chess.QUEEN: 1,
            chess.ROOK: 2,
            chess.BISHOP: 2,
            chess.KNIGHT: 2,
            chess.PAWN: 8,
        }
        order = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN]

        captured_by_white: list[chess.PieceType] = []
        captured_by_black: list[chess.PieceType] = []

        for pt in order:
            missing_black = max(0, starting_counts[pt] - len(board.pieces(pt, chess.BLACK)))
            missing_white = max(0, starting_counts[pt] - len(board.pieces(pt, chess.WHITE)))
            captured_by_white.extend([pt] * missing_black)
            captured_by_black.extend([pt] * missing_white)

        return {
            "by_white": captured_by_white,
            "by_black": captured_by_black,
        }