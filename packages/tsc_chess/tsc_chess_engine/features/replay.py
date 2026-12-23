"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Move-by-move game replay controller supporting PGN loading,
first/previous/next/last stepping, and arbitrary ply jumping.
"""

from __future__ import annotations

from typing import Optional

import chess

from tsc_chess_engine.core.notation import NotationManager


class ReplayController:
    """Stateless-safe step navigator for replaying any valid chess game."""

    def __init__(self) -> None:
        self.starting_fen: str = chess.STARTING_FEN
        self.uci_moves: list[str] = []
        self.san_moves: list[str] = []
        self.headers: dict[str, str] = {}
        self._current_ply: int = 0
        self._board: chess.Board = chess.Board()

    def load_pgn(self, pgn_text: str) -> tuple[bool, str]:
        """Parse and load a PGN string for replay."""
        ok, parsed, err = NotationManager.import_pgn(pgn_text)
        if not ok or parsed is None:
            return False, err

        self.starting_fen = parsed["starting_fen"]
        self.uci_moves = parsed["uci_moves"]
        self.san_moves = parsed["san_moves"]
        self.headers = parsed["headers"]
        self.jump_to(0)
        return True, ""

    def load_moves(self, starting_fen: str, uci_moves: list[str]) -> None:
        """Load a sequence of UCI moves from a starting FEN."""
        self.starting_fen = starting_fen
        self.uci_moves = list(uci_moves)
        self.san_moves = []
        temp = chess.Board(starting_fen)
        for uci in uci_moves:
            mv = chess.Move.from_uci(uci)
            if mv in temp.legal_moves:
                self.san_moves.append(temp.san(mv))
                temp.push(mv)
        self.jump_to(0)

    @property
    def current_ply(self) -> int:
        return self._current_ply

    @property
    def total_plies(self) -> int:
        return len(self.uci_moves)

    @property
    def board(self) -> chess.Board:
        return self._board

    @property
    def last_move(self) -> Optional[chess.Move]:
        return self._board.peek() if self._board.move_stack else None

    def jump_to(self, ply: int) -> chess.Board:
        """Rebuild the exact board position at `ply` (0 = starting position)."""
        target = max(0, min(int(ply), len(self.uci_moves)))
        board = chess.Board(self.starting_fen)
        for uci in self.uci_moves[:target]:
            board.push(chess.Move.from_uci(uci))
        self._board = board
        self._current_ply = target
        return self._board

    def first(self) -> chess.Board:
        return self.jump_to(0)

    def previous(self) -> chess.Board:
        return self.jump_to(self._current_ply - 1)

    def next(self) -> chess.Board:
        return self.jump_to(self._current_ply + 1)

    def last(self) -> chess.Board:
        return self.jump_to(len(self.uci_moves))