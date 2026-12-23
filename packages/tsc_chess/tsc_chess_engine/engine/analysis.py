"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Position and full-game analysis engine powered by Stockfish.
Provides centipawn/mate evaluations, MultiPV principal variations,
common opening identification, honest move classification
(Best, Excellent, Good, Inaccuracy, Mistake, Blunder, Missed Win),
and beginner-friendly explanations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import logging
from typing import Any, Callable, Optional

import chess

from tsc_chess_engine.engine.engine_manager import EngineManager

logger = logging.getLogger("TSCChess.Analysis")


class MoveClassification(Enum):
    """Honest, threshold-based move quality labels."""

    BEST = "Best Move"
    EXCELLENT = "Excellent"
    GOOD = "Good"
    INACCURACY = "Inaccuracy"
    MISTAKE = "Mistake"
    BLUNDER = "Blunder"
    MISSED_WIN = "Missed Opportunity"


@dataclass(frozen=True)
class PositionAnalysis:
    """Single-position Stockfish evaluation result."""

    fen: str
    score_cp: Optional[int]          # Centipawns from White's perspective
    mate_in: Optional[int]           # Moves to mate (+White, -Black), or None
    score_text: str                  # e.g. '+1.45', '-0.30', 'M3', '-M2'
    best_move_uci: str
    best_move_san: str
    pv_san: list[str]
    lines: list[dict[str, Any]] = field(default_factory=list)
    opening_name: str = ""


@dataclass(frozen=True)
class MoveEvaluation:
    """Evaluation and classification of a single played move in a game."""

    ply: int
    san: str
    uci: str
    eval_before_cp: int              # From mover's perspective
    eval_after_cp: int               # From mover's perspective
    cp_loss: int                     # Centipawns lost (>= 0)
    mate_in: Optional[int]           # White POV mate score after move, if any
    best_move_san: str
    best_move_uci: str
    pv_san: list[str]
    classification: MoveClassification
    explanation: str


# Common opening prefixes (space-separated SAN) for offline opening recognition
OPENING_BOOK: dict[str, str] = {
    "e4 e5 Nf3 Nc6 Bb5": "Ruy Lopez (Spanish Opening)",
    "e4 e5 Nf3 Nc6 Bc4 Bc5": "Italian Game (Giuoco Piano)",
    "e4 e5 Nf3 Nc6 Bc4 Nf6": "Italian Game (Two Knights Defense)",
    "e4 e5 Nf3 Nc6 Bc4": "Italian Game",
    "e4 e5 Nf3 Nc6 d4": "Scotch Game",
    "e4 e5 Nf3 Nc6 Nc3 Nf6": "Four Knights Game",
    "e4 e5 Nf3 Nf6": "Petrov's Defense",
    "e4 e5 f4": "King's Gambit",
    "e4 e5 Bc4": "Bishop's Opening",
    "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6": "Sicilian Defense (Najdorf)",
    "e4 c5 Nf3 Nc6 d4": "Sicilian Defense (Open)",
    "e4 c5": "Sicilian Defense",
    "e4 e6 d4 d5": "French Defense",
    "e4 e6": "French Defense",
    "e4 c6 d4 d5": "Caro-Kann Defense",
    "e4 c6": "Caro-Kann Defense",
    "e4 d5": "Scandinavian Defense",
    "e4 Nf6": "Alekhine's Defense",
    "e4 d6 d4 Nf6 Nc3 g6": "Pirc Defense",
    "d4 d5 c4 e6": "Queen's Gambit Declined",
    "d4 d5 c4 dxc4": "Queen's Gambit Accepted",
    "d4 d5 c4 c6": "Slav Defense",
    "d4 d5 c4": "Queen's Gambit",
    "d4 d5 Bf4": "London System",
    "d4 Nf6 c4 g6 Nc3 Bg7": "King's Indian Defense",
    "d4 Nf6 c4 e6 Nc3 Bb4": "Nimzo-Indian Defense",
    "d4 Nf6 Bf4": "London System",
    "d4 f5": "Dutch Defense",
    "c4": "English Opening",
    "Nf3": "Réti Opening",
}


class AnalysisEngine:
    """Performs live position analysis and post-game move classification."""

    def __init__(self, engine_manager: EngineManager) -> None:
        self.engine_manager = engine_manager

    # -----------------------------------------------------------------------
    # Opening Identification
    # -----------------------------------------------------------------------

    @staticmethod
    def identify_opening(san_moves: list[str]) -> str:
        """Match the longest known opening prefix for a list of SAN moves."""
        if not san_moves:
            return "Starting Position"

        # Check longest prefixes first (up to first 12 plies)
        max_len = min(len(san_moves), 12)
        for length in range(max_len, 0, -1):
            key = " ".join(san_moves[:length])
            if key in OPENING_BOOK:
                return OPENING_BOOK[key]
        return ""

    # -----------------------------------------------------------------------
    # Single Position Analysis
    # -----------------------------------------------------------------------

    def analyse_position(
        self,
        board: chess.Board,
        depth: int = 16,
        time_limit: float = 0.65,
        multipv: int = 3,
        san_history: Optional[list[str]] = None,
    ) -> PositionAnalysis:
        """
        Analyse a single board position at full Stockfish strength.
        Returns White-perspective evaluation, best move, and MultiPV lines.
        """
        opening = self.identify_opening(san_history or [])

        if board.is_game_over():
            score_text = "Checkmate" if board.is_checkmate() else "0.00 (Draw)"
            return PositionAnalysis(
                fen=board.fen(),
                score_cp=0,
                mate_in=0 if board.is_checkmate() else None,
                score_text=score_text,
                best_move_uci="",
                best_move_san="",
                pv_san=[],
                lines=[],
                opening_name=opening,
            )

        infos = self.engine_manager.analyse_position(
            board=board,
            depth=depth,
            time_limit=time_limit,
            multipv=multipv,
            full_strength=True,
        )

        lines: list[dict[str, Any]] = []
        for info in infos:
            pv = info.get("pv") or []
            score_obj = info.get("score")
            cp, mate, text = self._format_white_score(score_obj)
            pv_san = self._pv_to_san(board, pv, max_plies=8)
            lines.append(
                {
                    "score_cp": cp,
                    "mate_in": mate,
                    "score_text": text,
                    "best_uci": pv[0].uci() if pv else "",
                    "best_san": pv_san[0] if pv_san else "",
                    "pv_san": pv_san,
                    "depth": info.get("depth", depth),
                }
            )

        top = lines[0] if lines else {}
        return PositionAnalysis(
            fen=board.fen(),
            score_cp=top.get("score_cp"),
            mate_in=top.get("mate_in"),
            score_text=top.get("score_text", "0.00"),
            best_move_uci=top.get("best_uci", ""),
            best_move_san=top.get("best_san", ""),
            pv_san=top.get("pv_san", []),
            lines=lines,
            opening_name=opening,
        )

    # -----------------------------------------------------------------------
    # Full-Game Move-by-Move Analysis
    # -----------------------------------------------------------------------

    def analyse_game(
        self,
        starting_fen: str,
        uci_moves: list[str],
        depth: int = 12,
        time_per_move: float = 0.18,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> list[MoveEvaluation]:
        """
        Evaluate every move in a completed game and classify each move honestly.
        progress_callback(current_ply, total_plies) is called after each move if provided.
        """
        board = chess.Board(starting_fen)
        evaluations: list[MoveEvaluation] = []
        total = len(uci_moves)

        for idx, uci_str in enumerate(uci_moves):
            move = chess.Move.from_uci(uci_str)
            if move not in board.legal_moves:
                logger.warning("Stopping game analysis at illegal move '%s'", uci_str)
                break

            mover_color = board.turn
            played_san = board.san(move)

            # 1. Evaluate position BEFORE the played move
            before_infos = self.engine_manager.analyse_position(
                board=board,
                depth=depth,
                time_limit=time_per_move,
                multipv=1,
                full_strength=True,
            )
            before_info = before_infos[0] if before_infos else {}
            before_pv = before_info.get("pv") or []
            best_move = before_pv[0] if before_pv else move
            best_san = board.san(best_move) if best_move in board.legal_moves else played_san
            pv_san = self._pv_to_san(board, before_pv, max_plies=6)

            eval_before = self._score_for_color(before_info.get("score"), mover_color)

            # 2. Push played move and evaluate position AFTER
            board.push(move)

            if board.is_checkmate():
                eval_after = 10000
                white_mate: Optional[int] = 0
            elif board.is_game_over():
                eval_after = 0
                white_mate = None
            else:
                after_infos = self.engine_manager.analyse_position(
                    board=board,
                    depth=depth,
                    time_limit=time_per_move,
                    multipv=1,
                    full_strength=True,
                )
                after_info = after_infos[0] if after_infos else {}
                eval_after = self._score_for_color(after_info.get("score"), mover_color)
                _, white_mate, _ = self._format_white_score(after_info.get("score"))

            cp_loss = max(0, eval_before - eval_after)
            classification = self._classify_move(
                played_move=move,
                best_move=best_move,
                eval_before=eval_before,
                eval_after=eval_after,
                cp_loss=cp_loss,
            )
            explanation = self._build_explanation(
                classification=classification,
                played_san=played_san,
                best_san=best_san,
                cp_loss=cp_loss,
            )

            evaluations.append(
                MoveEvaluation(
                    ply=idx + 1,
                    san=played_san,
                    uci=uci_str,
                    eval_before_cp=eval_before,
                    eval_after_cp=eval_after,
                    cp_loss=cp_loss,
                    mate_in=white_mate,
                    best_move_san=best_san,
                    best_move_uci=best_move.uci(),
                    pv_san=pv_san,
                    classification=classification,
                    explanation=explanation,
                )
            )

            if progress_callback is not None:
                progress_callback(idx + 1, total)

        return evaluations

    # -----------------------------------------------------------------------
    # Classification & Beginner-Friendly Explanations
    # -----------------------------------------------------------------------

    @staticmethod
    def _classify_move(
        played_move: chess.Move,
        best_move: chess.Move,
        eval_before: int,
        eval_after: int,
        cp_loss: int,
    ) -> MoveClassification:
        """
        Classify a move using balanced centipawn-loss thresholds so ordinary
        reasonable moves are never unfairly labeled as blunders.
        """
        if played_move == best_move or cp_loss <= 15:
            return MoveClassification.BEST
        if eval_before >= 400 and eval_after <= 120 and cp_loss >= 280:
            return MoveClassification.MISSED_WIN
        if cp_loss <= 45:
            return MoveClassification.EXCELLENT
        if cp_loss <= 95:
            return MoveClassification.GOOD
        if cp_loss <= 180:
            return MoveClassification.INACCURACY
        if cp_loss <= 320:
            return MoveClassification.MISTAKE
        return MoveClassification.BLUNDER

    @staticmethod
    def _build_explanation(
        classification: MoveClassification,
        played_san: str,
        best_san: str,
        cp_loss: int,
    ) -> str:
        """Generate a clear, beginner-friendly explanation for a classified move."""
        pawns = cp_loss / 100.0
        if classification == MoveClassification.BEST:
            return f"{played_san} is the strongest move in this position."
        if classification == MoveClassification.EXCELLENT:
            return f"{played_san} is a strong move, nearly as good as {best_san}."
        if classification == MoveClassification.GOOD:
            return f"{played_san} is a solid, playable move. {best_san} was slightly sharper."
        if classification == MoveClassification.INACCURACY:
            return (
                f"{played_san} is a slight inaccuracy (-{pawns:.1f} pawns). "
                f"{best_san} would have kept a better position."
            )
        if classification == MoveClassification.MISTAKE:
            return (
                f"{played_san} is a mistake (-{pawns:.1f} pawns) that hands initiative "
                f"to your opponent. {best_san} was much stronger."
            )
        if classification == MoveClassification.MISSED_WIN:
            return (
                f"{played_san} missed a winning opportunity. "
                f"Playing {best_san} would have kept a decisive advantage."
            )
        return (
            f"{played_san} is a blunder (-{pawns:.1f} pawns) that drops material or "
            f"creates a serious threat. {best_san} was needed here."
        )

    # -----------------------------------------------------------------------
    # Score & PV Helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _format_white_score(
        score_obj: Optional[chess.engine.PovScore],
    ) -> tuple[Optional[int], Optional[int], str]:
        """Convert a PovScore into (white_cp, white_mate_in, display_text)."""
        if score_obj is None:
            return 0, None, "0.00"

        white_score = score_obj.white()
        if white_score.is_mate():
            mate_val = white_score.mate()
            if mate_val is None:
                return 0, None, "0.00"
            sign = "" if mate_val > 0 else "-"
            return (10000 if mate_val > 0 else -10000), mate_val, f"{sign}M{abs(mate_val)}"

        cp = white_score.score()
        if cp is None:
            return 0, None, "0.00"
        return cp, None, f"{cp / 100:+.2f}"

    @staticmethod
    def _score_for_color(
        score_obj: Optional[chess.engine.PovScore],
        color: chess.Color,
    ) -> int:
        """Return integer centipawns from `color`'s perspective (clamped for mate)."""
        if score_obj is None:
            return 0
        val = score_obj.pov(color).score(mate_score=10000)
        return int(val) if val is not None else 0

    @staticmethod
    def _pv_to_san(
        board: chess.Board,
        pv: list[chess.Move],
        max_plies: int = 8,
    ) -> list[str]:
        """Safely convert a principal variation of UCI moves into SAN strings."""
        temp = board.copy()
        san_list: list[str] = []
        for mv in pv[:max_plies]:
            if mv not in temp.legal_moves:
                break
            san_list.append(temp.san(mv))
            temp.push(mv)
        return san_list