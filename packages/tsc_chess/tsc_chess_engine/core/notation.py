"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Safe PGN and FEN parsing, validation, sanitization, and export utilities.
Protects against malformed inputs, oversized files, and header injection.
"""

from __future__ import annotations

from datetime import datetime
import io
import re
from typing import Any, Optional

import chess
import chess.pgn

from tsc_chess_engine.core.game_state import GameState

MAX_PGN_BYTES = 512 * 1024  # 512 KB safety limit for imported PGN files
MAX_FEN_LENGTH = 128


class NotationManager:
    """Handles all FEN and PGN import, export, validation, and SAN formatting."""

    # -----------------------------------------------------------------------
    # FEN Validation & Parsing
    # -----------------------------------------------------------------------

    @staticmethod
    def validate_fen(fen_str: str) -> tuple[bool, Optional[chess.Board], str]:
        """
        Safely validate a FEN string.
        Returns (is_valid, board_or_none, error_message).
        """
        if not isinstance(fen_str, str):
            return False, None, "FEN must be a text string."

        cleaned = fen_str.strip()
        if not cleaned:
            return False, None, "FEN string is empty."
        if len(cleaned) > MAX_FEN_LENGTH:
            return False, None, "FEN string exceeds maximum valid length."

        try:
            board = chess.Board(cleaned)
        except ValueError as exc:
            return False, None, f"Invalid FEN syntax: {exc}"

        if not board.is_valid():
            status_flags = board.status()
            return (
                False,
                None,
                f"Illegal chess position in FEN (status code: {status_flags}).",
            )

        return True, board, ""

    @staticmethod
    def get_fen(board: chess.Board) -> str:
        """Return the standard FEN string of the given board."""
        return board.fen()

    # -----------------------------------------------------------------------
    # PGN Export
    # -----------------------------------------------------------------------

    @staticmethod
    def export_pgn(state: GameState, event_name: str = "TSC Chess Match") -> str:
        """Export a GameState to a standards-compliant PGN string."""
        game = chess.pgn.Game()

        game.headers["Event"] = NotationManager._sanitize_header(event_name)
        game.headers["Site"] = "TSC Chess (TheDevanshiChopra)"
        game.headers["Date"] = state.started_at.strftime("%Y.%m.%d")
        game.headers["Round"] = "-"
        game.headers["White"] = NotationManager._sanitize_header(state.white_player)
        game.headers["Black"] = NotationManager._sanitize_header(state.black_player)
        game.headers["Result"] = state.status.result
        game.headers["TimeControl"] = NotationManager._sanitize_header(state.time_control_name)
        game.headers["Termination"] = state.status.reason.value

        if state.starting_fen != chess.STARTING_FEN:
            game.headers["SetUp"] = "1"
            game.headers["FEN"] = state.starting_fen

        if state.assistance_enabled or state.hints_used > 0 or state.takebacks_used > 0:
            game.headers["Annotator"] = (
                f"TSC Chess (Hints: {state.hints_used}, Takebacks: {state.takebacks_used})"
            )

        board = chess.Board(state.starting_fen)
        node: chess.pgn.GameNode = game
        for record in state.move_history:
            move = chess.Move.from_uci(record.uci)
            if move in board.legal_moves:
                board.push(move)
                node = node.add_variation(move)

        exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
        return game.accept(exporter)

    # -----------------------------------------------------------------------
    # PGN Import (Safe & Validated)
    # -----------------------------------------------------------------------

    @staticmethod
    def import_pgn(pgn_text: str) -> tuple[bool, Optional[dict[str, Any]], str]:
        """
        Safely parse a PGN string into verified headers, starting FEN, and UCI move list.
        Never executes arbitrary code and rejects illegal moves.
        """
        if not isinstance(pgn_text, str):
            return False, None, "PGN content must be text."

        if len(pgn_text.encode("utf-8", errors="ignore")) > MAX_PGN_BYTES:
            return False, None, "PGN file exceeds the 512 KB safety limit."

        cleaned = pgn_text.strip()
        if not cleaned:
            return False, None, "PGN text is empty."

        try:
            stream = io.StringIO(cleaned)
            game = chess.pgn.read_game(stream)
        except Exception as exc:
            return False, None, f"Failed to parse PGN: {exc}"

        if game is None:
            return False, None, "No valid chess game found in PGN."

        if game.errors:
            first_err = str(game.errors[0])
            return False, None, f"PGN contains invalid or illegal moves: {first_err}"

        starting_fen = game.headers.get("FEN", chess.STARTING_FEN)
        fen_ok, board, fen_err = NotationManager.validate_fen(starting_fen)
        if not fen_ok or board is None:
            return False, None, f"Invalid starting FEN in PGN: {fen_err}"

        uci_moves: list[str] = []
        san_moves: list[str] = []
        for move in game.mainline_moves():
            if move not in board.legal_moves:
                return False, None, f"Illegal move encountered in PGN: {move.uci()}"
            san_moves.append(board.san(move))
            uci_moves.append(move.uci())
            board.push(move)

        parsed = {
            "headers": {
                "Event": game.headers.get("Event", "Imported Game"),
                "Site": game.headers.get("Site", "Unknown"),
                "Date": game.headers.get("Date", datetime.now().strftime("%Y.%m.%d")),
                "White": game.headers.get("White", "White"),
                "Black": game.headers.get("Black", "Black"),
                "Result": game.headers.get("Result", "*"),
                "TimeControl": game.headers.get("TimeControl", "Unlimited"),
            },
            "starting_fen": starting_fen,
            "uci_moves": uci_moves,
            "san_moves": san_moves,
            "final_fen": board.fen(),
        }
        return True, parsed, ""

    # -----------------------------------------------------------------------
    # UI Formatting Helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def format_move_pairs(san_moves: list[str], start_move_number: int = 1) -> list[tuple[int, str, str]]:
        """
        Group a flat list of SAN half-moves into numbered (move_num, white_san, black_san) rows
        for clean display in the sidebar move history table.
        """
        rows: list[tuple[int, str, str]] = []
        move_num = start_move_number
        idx = 0
        total = len(san_moves)

        while idx < total:
            white_san = san_moves[idx]
            black_san = san_moves[idx + 1] if (idx + 1) < total else ""
            rows.append((move_num, white_san, black_san))
            move_num += 1
            idx += 2

        return rows

    @staticmethod
    def _sanitize_header(value: str) -> str:
        """Strip control characters and quotes that could corrupt PGN header tags."""
        cleaned = re.sub(r'[\r\n\t"]', " ", str(value)).strip()
        return cleaned[:80] if cleaned else "Unknown"