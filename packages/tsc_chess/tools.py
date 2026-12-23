"""
TSC CHESS v1.1.0 — Native Devanshi AI Implant
Runs 100% inside Devanshi AI (no PySide6 / no separate desktop window).
Exposes:
  - handle_action(action, payload) for ui/index.html
  - get_context() for Devanshi AI live awareness
  - PACKAGE_TOOLS for Devanshi AI Brain / Voice control
"""

from __future__ import annotations

import json
import os
import random
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

_PKG_DIR = Path(__file__).resolve().parent
if str(_PKG_DIR) not in sys.path:
    sys.path.insert(0, str(_PKG_DIR))

import chess

from tsc_chess_engine.core.chess_rules import ChessRules, PIECE_NAMES, PIECE_VALUES
from tsc_chess_engine.core.game_state import GameMode, GameState
from tsc_chess_engine.core.move_validator import MoveValidator
from tsc_chess_engine.core.notation import NotationManager
from tsc_chess_engine.core.save_manager import SaveManager
from tsc_chess_engine.database.database import DatabaseManager
from tsc_chess_engine.engine.analysis import AnalysisEngine
from tsc_chess_engine.engine.difficulty import DIFFICULTY_ORDER, get_difficulty_profile
from tsc_chess_engine.engine.engine_manager import EngineManager
from tsc_chess_engine.features.beginner_assistant import BeginnerAssistant
from tsc_chess_engine.features.game_history import GameHistoryManager
from tsc_chess_engine.features.move_hints import MoveHintSystem
from tsc_chess_engine.features.player_profiles import PlayerProfileManager
from tsc_chess_engine.features.puzzles import PuzzleManager
from tsc_chess_engine.features.tutorials import TutorialManager

_ENGINE_ROOT = _PKG_DIR / "tsc_chess_engine"
_DB_PATH = _ENGINE_ROOT / "database" / "tsc_chess.db"
_SCHEMA_PATH = _ENGINE_ROOT / "database" / "schema.sql"

_LOCK = threading.RLock()

# ------------------------------------------------------------------------------
# PURE-PYTHON FIDE CLOCK (NO Qt DEPENDENCY)
# ------------------------------------------------------------------------------

CLOCK_PRESETS: dict[str, tuple[int, int]] = {
    "Bullet 1+0": (60, 0),
    "Bullet 2+1": (120, 1),
    "Blitz 3+0": (180, 0),
    "Blitz 3+2": (180, 2),
    "Blitz 5+0": (300, 0),
    "Rapid 10+0": (600, 0),
    "Rapid 10+5": (600, 5),
    "Rapid 15+10": (900, 10),
    "Classical 30+0": (1800, 0),
    "Unlimited": (0, 0),
}


class NativeClock:
    def __init__(self, preset_name: str = "Rapid 10+0") -> None:
        self.reset(preset_name)

    def reset(self, preset_name: str = "Rapid 10+0") -> None:
        self.preset_name = preset_name if preset_name in CLOCK_PRESETS else "Unlimited"
        base_s, inc_s = CLOCK_PRESETS[self.preset_name]
        self.is_unlimited = base_s <= 0
        self.white_ms = base_s * 1000
        self.black_ms = base_s * 1000
        self.increment_ms = inc_s * 1000
        self.active_color: Optional[chess.Color] = None
        self.last_mono: float = time.monotonic()

    def _sync(self) -> Optional[chess.Color]:
        if self.is_unlimited or self.active_color is None:
            return None
        now = time.monotonic()
        elapsed = int((now - self.last_mono) * 1000)
        self.last_mono = now
        if elapsed <= 0:
            return None
        if self.active_color == chess.WHITE:
            self.white_ms = max(0, self.white_ms - elapsed)
            if self.white_ms == 0:
                self.active_color = None
                return chess.WHITE
        else:
            self.black_ms = max(0, self.black_ms - elapsed)
            if self.black_ms == 0:
                self.active_color = None
                return chess.BLACK
        return None

    def on_move_committed(self, moved_color: chess.Color, next_color: chess.Color) -> Optional[chess.Color]:
        if self.is_unlimited:
            return None
        flagged = self._sync()
        if flagged is not None:
            return flagged
        if self.active_color == moved_color:
            if moved_color == chess.WHITE:
                self.white_ms += self.increment_ms
            else:
                self.black_ms += self.increment_ms
        self.active_color = next_color
        self.last_mono = time.monotonic()
        return None

    def stop(self) -> None:
        self._sync()
        self.active_color = None

    def snapshot(self) -> dict[str, Any]:
        flagged = self._sync()
        return {
            "preset": self.preset_name,
            "is_unlimited": self.is_unlimited,
            "white_ms": self.white_ms,
            "black_ms": self.black_ms,
            "white_text": self.fmt(self.white_ms, self.is_unlimited),
            "black_text": self.fmt(self.black_ms, self.is_unlimited),
            "flagged": ("white" if flagged == chess.WHITE else "black" if flagged == chess.BLACK else ""),
        }

    @staticmethod
    def fmt(ms: int, unlimited: bool) -> str:
        if unlimited:
            return "∞"
        sec = max(0, ms) // 1000
        m, s = divmod(sec, 60)
        return f"{m:02d}:{s:02d}"


# ------------------------------------------------------------------------------
# BUILT-IN OFFLINE AI FALLBACK (WORKS EVEN WITHOUT STOCKFISH)
# ------------------------------------------------------------------------------

_AI_VAL = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 20000,
}

_CENTER = {chess.D4, chess.E4, chess.D5, chess.E5}


def _eval_board(board: chess.Board) -> int:
    if board.is_checkmate():
        return -99999 if board.turn == chess.WHITE else 99999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    score = 0
    for sq, p in board.piece_map().items():
        val = _AI_VAL[p.piece_type]
        if sq in _CENTER:
            val += 20
        score += val if p.color == chess.WHITE else -val
    return score


def _minimax(board: chess.Board, depth: int, alpha: int, beta: int, maximizing: bool, deadline: float) -> int:
    if depth == 0 or board.is_game_over() or time.monotonic() >= deadline:
        return _eval_board(board)
    moves = list(board.legal_moves)
    moves.sort(key=lambda m: (board.is_capture(m), m.promotion is not None), reverse=True)
    if maximizing:
        best = -10**9
        for mv in moves:
            board.push(mv)
            val = _minimax(board, depth - 1, alpha, beta, False, deadline)
            board.pop()
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if beta <= alpha:
                break
        return best
    else:
        best = 10**9
        for mv in moves:
            board.push(mv)
            val = _minimax(board, depth - 1, alpha, beta, True, deadline)
            board.pop()
            if val < best:
                best = val
            if best < beta:
                beta = best
            if beta <= alpha:
                break
        return best


def _fallback_ai_move(board: chess.Board, difficulty: str) -> Optional[chess.Move]:
    legal = list(board.legal_moves)
    if not legal:
        return None
    diff = (difficulty or "Medium").strip()
    if diff == "Beginner" and random.random() < 0.50:
        return random.choice(legal)
    if diff == "Easy" and random.random() < 0.25:
        return random.choice(legal)

    depth = 1 if diff in ("Beginner", "Easy") else (2 if diff == "Medium" else 3)
    budget = 0.25 if depth == 1 else (0.75 if depth == 2 else 1.4)
    maximizing = board.turn == chess.WHITE
    deadline = time.monotonic() + budget

    legal.sort(key=lambda m: (board.is_capture(m), m.promotion is not None), reverse=True)
    best_score = -10**9 if maximizing else 10**9
    best_moves: list[chess.Move] = []
    for mv in legal:
        board.push(mv)
        val = _minimax(board, depth - 1, -10**9, 10**9, not maximizing, deadline)
        board.pop()
        if maximizing:
            if val > best_score:
                best_score, best_moves = val, [mv]
            elif val == best_score:
                best_moves.append(mv)
        else:
            if val < best_score:
                best_score, best_moves = val, [mv]
            elif val == best_score:
                best_moves.append(mv)
    return random.choice(best_moves) if best_moves else legal[0]


# ------------------------------------------------------------------------------
# NATIVE RUNTIME SINGLETON
# ------------------------------------------------------------------------------

class NativeTSCChessRuntime:
    def __init__(self) -> None:
        self.save_mgr = SaveManager(_ENGINE_ROOT)
        self.config = self.save_mgr.load_config()

        self.db = DatabaseManager(db_path=_DB_PATH, schema_path=_SCHEMA_PATH)
        self.db.initialize()

        self.profile_mgr = PlayerProfileManager(self.db)
        self.history_mgr = GameHistoryManager(self.db)
        self.tutorial_mgr = TutorialManager()
        self.puzzle_mgr = PuzzleManager()

        eng_cfg = self.config.get("engine", {})
        self.engine_mgr = EngineManager(
            base_dir=_ENGINE_ROOT,
            configured_path=eng_cfg.get("stockfish_path", ""),
            threads=eng_cfg.get("threads", 2),
            hash_mb=eng_cfg.get("hash_mb", 64),
        )
        self.stockfish_status = self.engine_mgr.start()
        self.analysis_engine = AnalysisEngine(self.engine_mgr)
        self.hint_system = MoveHintSystem(self.engine_mgr if self.stockfish_status.available else None)

        active_name = self.config.get("gameplay", {}).get("active_profile", "Player 1")
        self.active_profile = self.profile_mgr.get_active_profile(active_name)

        self.clock = NativeClock("Rapid 10+0")
        self.state = GameState(
            mode=GameMode.COMPUTER,
            white_player=self.active_profile["username"],
            black_player="Devanshi AI",
            player_color="white",
            difficulty="Medium",
            time_control_name="Rapid 10+0",
        )
        self._recorded_current_game = False

        # Active puzzle session state
        self.puzzle_id: Optional[str] = None
        self.puzzle_board: Optional[chess.Board] = None
        self.puzzle_step: int = 0
        self.puzzle_hints: int = 0

    def _choose_ai_move(self) -> Optional[chess.Move]:
        if self.stockfish_status.available:
            try:
                prof = get_difficulty_profile(self.state.difficulty or "Medium")
                res = self.engine_mgr.play_best_move(self.state.board, prof)
                if res.move and res.move in self.state.board.legal_moves:
                    return res.move
            except Exception:
                pass
        return _fallback_ai_move(self.state.board, self.state.difficulty or "Medium")

    def _is_ai_turn(self) -> bool:
        if self.state.is_over:
            return False
        if self.state.mode not in (GameMode.COMPUTER, GameMode.BEGINNER):
            return False
        human_white = self.state.player_color == "white"
        return (self.state.board.turn == chess.BLACK) if human_white else (self.state.board.turn == chess.WHITE)

    def _record_if_finished(self) -> None:
        if self.state.is_over and not self._recorded_current_game and len(self.state.move_history) > 0:
            self.clock.stop()
            try:
                self.history_mgr.record_completed_game(self.active_profile["id"], self.state)
                self.active_profile = self.profile_mgr.get_active_profile(self.active_profile["username"])
                self._recorded_current_game = True
            except Exception:
                pass

    def _board_matrix(self, board: chess.Board) -> list[list[str]]:
        mat = []
        for rank in range(7, -1, -1):
            row = []
            for file_idx in range(8):
                p = board.piece_at(chess.square(file_idx, rank))
                row.append(p.symbol() if p else "")
            mat.append(row)
        return mat

    def snapshot(self, message: str = "") -> dict[str, Any]:
        clk = self.clock.snapshot()
        if clk["flagged"] and not self.state.is_over:
            self.state.flag_fall(chess.WHITE if clk["flagged"] == "white" else chess.BLACK)
            self._record_if_finished()

        board = self.state.board
        status = self.state.status
        legal_by_from: dict[str, list[str]] = {}
        if not status.is_over:
            for mv in board.legal_moves:
                legal_by_from.setdefault(chess.square_name(mv.from_square), []).append(mv.uci())

        king_sq = board.king(board.turn) if status.is_check else None
        caps = ChessRules.get_captured_pieces(board)
        mat = ChessRules.get_material_counts(board)
        san_list = [m.san for m in self.state.move_history]
        opening = AnalysisEngine.identify_opening(san_list)

        return {
            "ok": True,
            "fen": board.fen(),
            "board": self._board_matrix(board),
            "mode": self.state.mode.value,
            "white_player": self.state.white_player,
            "black_player": self.state.black_player,
            "player_color": self.state.player_color,
            "difficulty": self.state.difficulty or "Medium",
            "turn": "white" if board.turn == chess.WHITE else "black",
            "is_over": status.is_over,
            "result": status.result,
            "reason": status.reason.value,
            "in_check": status.is_check,
            "check_square": chess.square_name(king_sq) if king_sq is not None else "",
            "can_claim_draw": status.can_claim_draw,
            "can_undo": self.state.can_undo(),
            "can_redo": self.state.can_redo(),
            "last_move": self.state.last_move.uci() if self.state.last_move else "",
            "moves": [{"ply": m.ply, "san": m.san, "uci": m.uci} for m in self.state.move_history],
            "move_count": len(self.state.move_history),
            "legal_by_from": legal_by_from,
            "captured_by_white": [PIECE_NAMES[p] for p in caps["by_white"]],
            "captured_by_black": [PIECE_NAMES[p] for p in caps["by_black"]],
            "material_advantage": mat["advantage"],
            "opening": opening,
            "clock": clk,
            "stockfish_available": self.stockfish_status.available,
            "engine_name": self.stockfish_status.engine_name or "Built-in Offline Minimax AI",
            "theme": self.config.get("appearance", {}).get("board_theme", "Classic Wood"),
            "active_profile": self.active_profile,
            "message": message,
        }

    # --- Actions ---

    def new_game(
        self,
        mode: str = "computer",
        player_color: str = "white",
        difficulty: str = "Medium",
        time_control: str = "Rapid 10+0",
        white_player: str = "",
        black_player: str = "",
        is_competitive: bool = False,
    ) -> dict[str, Any]:
        m_enum = GameMode(mode) if mode in [m.value for m in GameMode] else GameMode.COMPUTER
        p_col = "both" if m_enum == GameMode.TWO_PLAYER else ("black" if str(player_color).lower().startswith("b") else "white")
        diff = difficulty if difficulty in DIFFICULTY_ORDER else "Medium"
        tc = time_control if time_control in CLOCK_PRESETS else "Rapid 10+0"

        w_name = white_player.strip() or (self.active_profile["username"] if p_col != "black" else "Devanshi AI")
        b_name = black_player.strip() or ("Player 2" if m_enum == GameMode.TWO_PLAYER else ("Devanshi AI" if p_col != "black" else self.active_profile["username"]))

        self.clock.reset(tc)
        self.state = GameState(
            mode=m_enum,
            white_player=w_name,
            black_player=b_name,
            player_color=p_col,
            difficulty=diff if m_enum != GameMode.TWO_PLAYER else None,
            time_control_name=tc,
            is_competitive=bool(is_competitive),
            allow_takeback=not bool(is_competitive),
        )
        self._recorded_current_game = False

        ai_note = ""
        if self._is_ai_turn():
            ai_mv = self._choose_ai_move()
            if ai_mv:
                self.state.push_move(ai_mv, self.clock.white_ms, self.clock.black_ms)
                self.clock.on_move_committed(chess.WHITE, chess.BLACK)
                ai_note = f" Devanshi AI opened with {self.state.move_history[-1].san}."

        return self.snapshot(
            f"New {m_enum.value.replace('_', ' ').title()} game started ({tc}).{ai_note}"
        )

    def make_move(self, move_uci: str) -> dict[str, Any]:
        if self.state.is_over:
            return {**self.snapshot(), "ok": False, "message": "Game is already over. Start a new game."}

        clean = re.sub(r"[^a-h1-8qrbn]", "", str(move_uci or "").strip().lower())
        if len(clean) == 4:
            # Auto-queen if promotion needed via voice/CLI
            from_sq = chess.parse_square(clean[:2])
            to_sq = chess.parse_square(clean[2:4])
            if ChessRules.is_promotion_move(self.state.board, from_sq, to_sq):
                clean += "q"

        res = MoveValidator.validate_uci(self.state.board, clean, is_game_over=self.state.is_over)
        if not res.is_valid or res.move is None:
            return {**self.snapshot(), "ok": False, "message": res.error_message or f"Illegal move: {move_uci}"}

        moved_color = self.state.board.turn
        rec = self.state.push_move(res.move, self.clock.white_ms, self.clock.black_ms)
        self.clock.on_move_committed(moved_color, self.state.board.turn)
        self._record_if_finished()

        ai_san = ""
        if not self.state.is_over and self._is_ai_turn():
            ai_mv = self._choose_ai_move()
            if ai_mv:
                ai_col = self.state.board.turn
                ai_rec = self.state.push_move(ai_mv, self.clock.white_ms, self.clock.black_ms)
                ai_san = ai_rec.san
                self.clock.on_move_committed(ai_col, self.state.board.turn)
                self._record_if_finished()

        if self.state.is_over:
            msg = f"Played {rec.san}" + (f", AI played {ai_san}" if ai_san else "") + f" — {self.state.status.reason.value} ({self.state.status.result})."
        elif ai_san:
            chk = " Check!" if self.state.status.is_check else ""
            msg = f"You played {rec.san}. Devanshi AI replied {ai_san}.{chk}"
        else:
            msg = f"Played {rec.san}."

        snap = self.snapshot(msg)
        snap["player_san"] = rec.san
        snap["ai_san"] = ai_san
        return snap

    def undo(self) -> dict[str, Any]:
        if not self.state.can_undo():
            return {**self.snapshot(), "ok": False, "message": "Undo not available right now."}
        steps = 2 if (self.state.mode in (GameMode.COMPUTER, GameMode.BEGINNER) and len(self.state.move_history) >= 2) else 1
        for _ in range(steps):
            self.state.undo_move()
        self._recorded_current_game = False
        return self.snapshot("Last turn undone.")

    def redo(self) -> dict[str, Any]:
        if not self.state.can_redo():
            return {**self.snapshot(), "ok": False, "message": "Nothing to redo."}
        self.state.redo_move()
        return self.snapshot("Move redone.")

    def resign(self) -> dict[str, Any]:
        if self.state.is_over:
            return self.snapshot("Game already finished.")
        col = chess.WHITE if self.state.player_color == "white" else (chess.BLACK if self.state.player_color == "black" else self.state.board.turn)
        self.state.resign(col)
        self._record_if_finished()
        return self.snapshot(f"Game resigned ({self.state.status.result}).")

    def claim_draw(self) -> dict[str, Any]:
        if self.state.claim_draw() is not None:
            self._record_if_finished()
            return self.snapshot(f"Draw claimed ({self.state.status.reason.value}).")
        return {**self.snapshot(), "ok": False, "message": "No claimable FIDE draw right now."}

    def inspect_square(self, sq_name: str) -> dict[str, Any]:
        try:
            sq = chess.parse_square(sq_name.strip().lower())
        except Exception:
            return {"ok": False, "message": "Invalid square."}
        card = BeginnerAssistant.inspect_square(self.state.board, sq)
        if card is None:
            return {"ok": True, "card": None}
        return {
            "ok": True,
            "card": {
                "square": card.square_name,
                "piece": card.piece_name,
                "color": card.color_name,
                "value": card.point_value,
                "movement": card.movement_summary,
                "special": card.special_rules,
                "legal_squares": card.legal_squares,
                "captures": card.capture_targets,
                "safety": card.king_safety_note,
            },
        }

    def get_hint(self, level: int = 2) -> dict[str, Any]:
        if self.state.is_over:
            return {"ok": False, "message": "Game is already over."}
        try:
            if level == 3 and self.stockfish_status.available:
                res = self.hint_system.get_engine_hint(self.state.board)
            else:
                res = self.hint_system.get_strategic_hint(self.state.board)
            self.state.record_hint_used()
            return {
                "ok": True,
                "san": res.san,
                "from_sq": chess.square_name(res.from_square) if res.from_square is not None else "",
                "to_sq": chess.square_name(res.to_square) if res.to_square is not None else "",
                "message": res.explanation,
            }
        except Exception as exc:
            return {"ok": False, "message": f"Hint error: {exc}"}

    def set_theme(self, theme_name: str) -> dict[str, Any]:
        self.config.setdefault("appearance", {})["board_theme"] = theme_name
        self.save_mgr.save_config(self.config)
        return self.snapshot(f"Board theme switched to {theme_name}.")

    # --- Lessons (23) ---

    def list_lessons(self) -> dict[str, Any]:
        prog = self.db.get_lesson_progress(self.active_profile["id"])
        items = []
        for l in self.tutorial_mgr.get_all_lessons():
            items.append({
                "id": l.lesson_id,
                "title": l.title,
                "category": l.category,
                "summary": l.summary,
                "instructions": l.instructions,
                "fen": l.practice_fen,
                "board": self._board_matrix(chess.Board(l.practice_fen)),
                "quiz_question": l.quiz_question,
                "quiz_options": l.quiz_options,
                "completed": prog.get(l.lesson_id, {}).get("completed", 0) == 1,
            })
        return {"ok": True, "lessons": items, "completed_count": sum(1 for x in items if x["completed"])}

    def check_lesson_move(self, lesson_id: int, uci: str) -> dict[str, Any]:
        lesson = self.tutorial_mgr.get_lesson(int(lesson_id))
        if not lesson:
            return {"ok": False, "message": "Lesson not found."}
        clean = re.sub(r"[^a-h1-8qrbn]", "", str(uci or "").lower())
        if lesson.expected_uci.startswith(clean) and len(lesson.expected_uci) == 5:
            clean = lesson.expected_uci
        if self.tutorial_mgr.verify_practice_move(lesson, clean):
            b = chess.Board(lesson.practice_fen)
            b.push(chess.Move.from_uci(clean))
            self.db.record_lesson_progress(self.active_profile["id"], lesson.lesson_id, True, 1)
            return {"ok": True, "solved": True, "board": self._board_matrix(b), "message": f"Lesson {lesson.lesson_id} practice move solved!"}
        return {"ok": True, "solved": False, "message": "Not the target move — read the lesson instruction and try again."}

    def check_lesson_quiz(self, lesson_id: int, answer_index: int) -> dict[str, Any]:
        lesson = self.tutorial_mgr.get_lesson(int(lesson_id))
        if not lesson:
            return {"ok": False, "message": "Lesson not found."}
        correct = int(answer_index) == lesson.quiz_correct_index
        if correct:
            self.db.record_lesson_progress(self.active_profile["id"], lesson.lesson_id, True, 1)
        return {"ok": True, "correct": correct, "message": "Correct! Lesson completed." if correct else "Not quite — try another option."}

    # --- Puzzles (10 Categories) ---

    def list_puzzles(self, category: str = "All") -> dict[str, Any]:
        prog = self.db.get_puzzle_progress(self.active_profile["id"])
        puzzles = self.puzzle_mgr.get_puzzles(category)
        return {
            "ok": True,
            "categories": self.puzzle_mgr.get_categories(),
            "puzzles": [
                {
                    "id": p.puzzle_id,
                    "title": p.title,
                    "category": p.category,
                    "rating": p.difficulty_rating,
                    "solved": prog.get(p.puzzle_id, {}).get("solved", 0) == 1,
                }
                for p in puzzles
            ],
        }

    def start_puzzle(self, puzzle_id: str = "") -> dict[str, Any]:
        p = self.puzzle_mgr.get_puzzle_by_id(puzzle_id) if puzzle_id else (self.puzzle_mgr.get_puzzles("All")[0] if self.puzzle_mgr.get_puzzles("All") else None)
        if not p:
            return {"ok": False, "message": "Puzzle not found."}
        self.puzzle_id = p.puzzle_id
        self.puzzle_board = chess.Board(p.fen)
        self.puzzle_step = 0
        self.puzzle_hints = 0
        return {
            "ok": True,
            "puzzle": {
                "id": p.puzzle_id,
                "title": p.title,
                "category": p.category,
                "rating": p.difficulty_rating,
                "turn": "white" if self.puzzle_board.turn == chess.WHITE else "black",
                "board": self._board_matrix(self.puzzle_board),
                "hint": p.hint,
                "solved": False,
            },
            "message": f"Puzzle '{p.title}' ({p.category}) loaded.",
        }

    def move_puzzle(self, uci: str) -> dict[str, Any]:
        if not self.puzzle_id or self.puzzle_board is None:
            return {"ok": False, "message": "No active puzzle."}
        p = self.puzzle_mgr.get_puzzle_by_id(self.puzzle_id)
        if not p or self.puzzle_step >= len(p.solution_uci):
            return {"ok": True, "solved": True, "message": "Puzzle already solved!"}

        expected = p.solution_uci[self.puzzle_step]
        clean = re.sub(r"[^a-h1-8qrbn]", "", str(uci or "").lower())
        if expected.startswith(clean) and len(expected) == 5:
            clean = expected

        if clean != expected:
            return {"ok": True, "correct": False, "solved": False, "board": self._board_matrix(self.puzzle_board), "message": "Not the best move — try again!"}

        self.puzzle_board.push(chess.Move.from_uci(clean))
        self.puzzle_step += 1

        if self.puzzle_step < len(p.solution_uci):
            reply = chess.Move.from_uci(p.solution_uci[self.puzzle_step])
            self.puzzle_board.push(reply)
            self.puzzle_step += 1
            return {"ok": True, "correct": True, "solved": False, "board": self._board_matrix(self.puzzle_board), "message": "Good move! Find the next continuation."}

        self.db.record_puzzle_attempt(self.active_profile["id"], p.puzzle_id, p.category, p.difficulty_rating, True, self.puzzle_hints)
        return {"ok": True, "correct": True, "solved": True, "board": self._board_matrix(self.puzzle_board), "message": f"Solved! {p.explanation}"}

    # --- Profiles & History ---

    def get_history_and_profiles(self) -> dict[str, Any]:
        return {
            "ok": True,
            "active_profile": self.active_profile,
            "profiles": self.profile_mgr.list_profiles(),
            "games": self.history_mgr.get_recent_games(self.active_profile["id"], limit=30),
        }

    def switch_or_create_profile(self, username: str) -> dict[str, Any]:
        name = str(username or "").strip()
        if not name:
            return {"ok": False, "message": "Username required."}
        self.active_profile = self.profile_mgr.get_active_profile(name)
        self.config.setdefault("gameplay", {})["active_profile"] = self.active_profile["username"]
        self.save_mgr.save_config(self.config)
        return self.get_history_and_profiles()


_RT: Optional[NativeTSCChessRuntime] = None


def _rt() -> NativeTSCChessRuntime:
    global _RT
    with _LOCK:
        if _RT is None:
            _RT = NativeTSCChessRuntime()
        return _RT


# ==============================================================================
# DEVANSHI PACKAGE INTERFACE (handle_action + get_context + PACKAGE_TOOLS)
# ==============================================================================

def handle_action(action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    act = (action or "state").strip().lower()
    data = payload or {}
    with _LOCK:
        rt = _rt()
        if act in ("state", "status"):
            return rt.snapshot("TSC Chess ready.")
        if act == "new_game":
            return rt.new_game(
                mode=str(data.get("mode") or "computer"),
                player_color=str(data.get("player_color") or "white"),
                difficulty=str(data.get("difficulty") or "Medium"),
                time_control=str(data.get("time_control") or "Rapid 10+0"),
                white_player=str(data.get("white_player") or ""),
                black_player=str(data.get("black_player") or ""),
                is_competitive=bool(data.get("is_competitive", False)),
            )
        if act == "move":
            return rt.make_move(str(data.get("move") or data.get("uci") or ""))
        if act == "undo":
            return rt.undo()
        if act == "redo":
            return rt.redo()
        if act == "resign":
            return rt.resign()
        if act == "claim_draw":
            return rt.claim_draw()
        if act == "inspect":
            return rt.inspect_square(str(data.get("square") or ""))
        if act == "hint":
            return rt.get_hint(int(data.get("level") or 2))
        if act == "set_theme":
            return rt.set_theme(str(data.get("theme") or "Classic Wood"))
        if act == "lessons":
            return rt.list_lessons()
        if act == "lesson_move":
            return rt.check_lesson_move(int(data.get("lesson_id") or 1), str(data.get("uci") or ""))
        if act == "lesson_quiz":
            return rt.check_lesson_quiz(int(data.get("lesson_id") or 1), int(data.get("answer_index") or 0))
        if act == "puzzles":
            return rt.list_puzzles(str(data.get("category") or "All"))
        if act == "start_puzzle":
            return rt.start_puzzle(str(data.get("puzzle_id") or ""))
        if act == "puzzle_move":
            return rt.move_puzzle(str(data.get("uci") or ""))
        if act == "history":
            return rt.get_history_and_profiles()
        if act == "set_profile":
            return rt.switch_or_create_profile(str(data.get("username") or ""))
        if act == "export_pgn":
            return {"ok": True, "pgn": NotationManager.export_pgn(rt.state)}
        return {"ok": False, "message": f"Unknown TSC Chess action: '{act}'."}


def get_context() -> dict[str, Any]:
    """Live data hook so Devanshi AI Brain always knows the active chess game & profile stats."""
    with _LOCK:
        rt = _rt()
        st = rt.state
        prof = rt.active_profile
        return {
            "mode": st.mode.value,
            "turn": "white" if st.board.turn == chess.WHITE else "black",
            "move_count": len(st.move_history),
            "last_move": st.move_history[-1].san if st.move_history else "",
            "in_check": st.status.is_check,
            "is_over": st.is_over,
            "result": st.status.result,
            "fen": st.board.fen(),
            "profile": prof["username"],
            "games_played": prof["games_played"],
            "wins": prof["wins"],
            "summary": (
                f"Active {st.mode.value} game ({st.white_player} vs {st.black_player}), "
                f"{len(st.move_history)} plies played, {'white' if st.board.turn == chess.WHITE else 'black'} to move, "
                f"status={st.status.reason.value}. Profile '{prof['username']}': {prof['games_played']}G/{prof['wins']}W."
            ),
        }


# --- Devanshi AI Brain Tools ---

def tsc_chess_new_game(mode: str = "computer", player_color: str = "white", difficulty: str = "Medium", time_control: str = "Rapid 10+0") -> str:
    """Starts a new native TSC Chess game inside Devanshi AI."""
    return handle_action("new_game", {"mode": mode, "player_color": player_color, "difficulty": difficulty, "time_control": time_control})["message"]


def tsc_chess_move(move_uci: str) -> str:
    """Plays a chess move in UCI notation (e.g., 'e2e4', 'g1f3', 'e7e8q') in TSC Chess and gets Devanshi AI's reply."""
    return handle_action("move", {"move": move_uci})["message"]


def tsc_chess_hint(level: int = 2) -> str:
    """Gives a strategic (level=2) or Stockfish engine (level=3) chess hint for the current board."""
    return handle_action("hint", {"level": level})["message"]


def tsc_chess_undo() -> str:
    """Undoes the last chess turn in TSC Chess."""
    return handle_action("undo")["message"]


def tsc_chess_resign() -> str:
    """Resigns the current TSC Chess game."""
    return handle_action("resign")["message"]


def tsc_chess_stats() -> str:
    """Returns the active TSC Chess player's SQLite profile stats, completed lessons, and solved puzzles."""
    ctx = get_context()
    with _LOCK:
        rt = _rt()
        less = rt.list_lessons()["completed_count"]
        puz = sum(1 for p in rt.list_puzzles("All")["puzzles"] if p["solved"])
    return (
        f"TSC Chess Profile '{ctx['profile']}': {ctx['games_played']} games ({ctx['wins']} wins), "
        f"{less}/23 lessons completed, {puz} puzzles solved. {ctx['summary']}"
    )


PACKAGE_TOOLS = [
    tsc_chess_new_game,
    tsc_chess_move,
    tsc_chess_hint,
    tsc_chess_undo,
    tsc_chess_resign,
    tsc_chess_stats,
]
