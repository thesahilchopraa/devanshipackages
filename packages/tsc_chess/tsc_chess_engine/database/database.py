"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Thread-safe SQLite Data Access Layer (DAL).
Handles schema initialization, integrity verification, automatic backups,
and parameterized CRUD operations for profiles, games, lessons, and puzzles.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import logging
from pathlib import Path
import shutil
import sqlite3
import threading
from typing import Any, Generator, Optional

logger = logging.getLogger("TSCChess.Database")


class DatabaseManager:
    """Manages all local SQLite persistence for TSC Chess."""

    def __init__(self, db_path: Path, schema_path: Path) -> None:
        self.db_path = Path(db_path)
        self.schema_path = Path(schema_path)
        self.backup_dir = self.db_path.parent / "backups"
        self._lock = threading.RLock()
        self._conn: Optional[sqlite3.Connection] = None

    # -----------------------------------------------------------------------
    # Lifecycle & Safety
    # -----------------------------------------------------------------------

    def initialize(self) -> None:
        """Open connection, verify integrity, and apply schema.sql."""
        with self._lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.backup_dir.mkdir(parents=True, exist_ok=True)

            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=15.0,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")

            if not self._check_integrity():
                logger.error("Database integrity check failed. Attempting recovery...")
                self._recover_from_backup()

            if self.schema_path.exists():
                schema_sql = self.schema_path.read_text(encoding="utf-8")
                self._conn.executescript(schema_sql)
                self._conn.commit()
            else:
                raise FileNotFoundError(
                    f"Database schema file not found: {self.schema_path}"
                )

            self.create_backup(max_backups=5)
            logger.info("Database initialized successfully at %s", self.db_path)

    def _check_integrity(self) -> bool:
        """Run SQLite PRAGMA quick_check to detect silent corruption."""
        if self._conn is None:
            return False
        try:
            row = self._conn.execute("PRAGMA quick_check;").fetchone()
            return row is not None and row[0] == "ok"
        except sqlite3.DatabaseError as exc:
            logger.error("SQLite integrity error: %s", exc)
            return False

    def create_backup(self, max_backups: int = 5) -> Optional[Path]:
        """Create a safe timestamped backup of the SQLite database."""
        with self._lock:
            if not self.db_path.exists() or self._conn is None:
                return None

            self._conn.commit()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = self.backup_dir / f"tsc_chess_{timestamp}.db.bak"

            try:
                backup_conn = sqlite3.connect(str(backup_path))
                with backup_conn:
                    self._conn.backup(backup_conn)
                backup_conn.close()
            except sqlite3.Error as exc:
                logger.warning("SQLite online backup failed: %s", exc)
                return None

            # Prune old backups
            backups = sorted(
                self.backup_dir.glob("tsc_chess_*.db.bak"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            for old_backup in backups[max_backups:]:
                try:
                    old_backup.unlink()
                except OSError:
                    pass

            return backup_path

    def _recover_from_backup(self) -> None:
        """Restore the most recent valid backup if corruption is detected."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None

        corrupted_copy = self.db_path.with_suffix(".corrupted")
        if self.db_path.exists():
            shutil.move(str(self.db_path), str(corrupted_copy))

        backups = sorted(
            self.backup_dir.glob("tsc_chess_*.db.bak"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if backups:
            shutil.copy2(str(backups[0]), str(self.db_path))
            logger.info("Restored database from backup: %s", backups[0].name)

        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=15.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Cursor, None, None]:
        """Context manager providing atomic, thread-safe transactions."""
        with self._lock:
            if self._conn is None:
                raise RuntimeError("DatabaseManager is not initialized.")
            cursor = self._conn.cursor()
            try:
                yield cursor
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            finally:
                cursor.close()

    def close(self) -> None:
        """Close the SQLite connection cleanly."""
        with self._lock:
            if self._conn is not None:
                self._conn.commit()
                self._conn.close()
                self._conn = None
                logger.info("Database connection closed.")

    # -----------------------------------------------------------------------
    # Profiles CRUD
    # -----------------------------------------------------------------------

    def get_or_create_profile(self, username: str) -> dict[str, Any]:
        """Fetch a profile by username, creating it if it does not exist."""
        clean_name = username.strip() or "Player 1"
        with self.transaction() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO profiles (username) VALUES (?)",
                (clean_name,),
            )
            cur.execute(
                "SELECT * FROM profiles WHERE username = ? COLLATE NOCASE",
                (clean_name,),
            )
            row = cur.fetchone()
            return dict(row)

    def get_all_profiles(self) -> list[dict[str, Any]]:
        """Return all local player profiles ordered by creation date."""
        with self.transaction() as cur:
            cur.execute("SELECT * FROM profiles ORDER BY id ASC")
            return [dict(r) for r in cur.fetchall()]

    def update_profile_stats(
        self,
        profile_id: int,
        outcome: str,
        player_color: str,
        difficulty: Optional[str] = None,
        time_control: Optional[str] = None,
    ) -> None:
        """
        Update win/loss/draw and color counters for a profile.
        outcome: 'win', 'loss', or 'draw'
        player_color: 'white', 'black', or 'both'
        """
        win_inc = 1 if outcome == "win" else 0
        loss_inc = 1 if outcome == "loss" else 0
        draw_inc = 1 if outcome == "draw" else 0
        white_inc = 1 if player_color == "white" else 0
        black_inc = 1 if player_color == "black" else 0

        with self.transaction() as cur:
            cur.execute(
                """
                UPDATE profiles
                SET games_played = games_played + 1,
                    wins = wins + ?,
                    losses = losses + ?,
                    draws = draws + ?,
                    white_games = white_games + ?,
                    black_games = black_games + ?,
                    preferred_difficulty = COALESCE(?, preferred_difficulty),
                    preferred_time_control = COALESCE(?, preferred_time_control),
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    win_inc,
                    loss_inc,
                    draw_inc,
                    white_inc,
                    black_inc,
                    difficulty,
                    time_control,
                    profile_id,
                ),
            )

    def delete_profile(self, profile_id: int) -> bool:
        """Delete a profile (cannot delete if it is the last remaining profile)."""
        with self.transaction() as cur:
            cur.execute("SELECT COUNT(*) FROM profiles")
            if cur.fetchone()[0] <= 1:
                return False
            cur.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
            return cur.rowcount > 0

    # -----------------------------------------------------------------------
    # Games CRUD
    # -----------------------------------------------------------------------

    def save_game(self, game_data: dict[str, Any]) -> int:
        """Insert a completed game record and return its new ID."""
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO games (
                    profile_id, mode, white_player, black_player, player_color,
                    difficulty, time_control, result, termination_reason,
                    duration_seconds, total_moves, pgn, final_fen,
                    hints_used, takebacks_used, is_best_game
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    game_data["profile_id"],
                    game_data["mode"],
                    game_data["white_player"],
                    game_data["black_player"],
                    game_data["player_color"],
                    game_data.get("difficulty"),
                    game_data.get("time_control", "Unlimited"),
                    game_data["result"],
                    game_data["termination_reason"],
                    int(game_data.get("duration_seconds", 0)),
                    int(game_data.get("total_moves", 0)),
                    game_data["pgn"],
                    game_data["final_fen"],
                    int(game_data.get("hints_used", 0)),
                    int(game_data.get("takebacks_used", 0)),
                    int(game_data.get("is_best_game", 0)),
                ),
            )
            return int(cur.lastrowid)

    def get_games(
        self,
        profile_id: Optional[int] = None,
        mode: Optional[str] = None,
        only_best: bool = False,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query saved games with optional filtering."""
        clauses: list[str] = []
        params: list[Any] = []

        if profile_id is not None:
            clauses.append("profile_id = ?")
            params.append(profile_id)
        if mode:
            clauses.append("mode = ?")
            params.append(mode)
        if only_best:
            clauses.append("is_best_game = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)

        with self.transaction() as cur:
            cur.execute(
                f"SELECT * FROM games {where_sql} ORDER BY played_at DESC, id DESC LIMIT ?",
                params,
            )
            return [dict(r) for r in cur.fetchall()]

    def get_game_by_id(self, game_id: int) -> Optional[dict[str, Any]]:
        """Fetch a single game by ID."""
        with self.transaction() as cur:
            cur.execute("SELECT * FROM games WHERE id = ?", (game_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def toggle_best_game(self, game_id: int, is_best: bool) -> None:
        """Mark or unmark a game as a favorite / best game."""
        with self.transaction() as cur:
            cur.execute(
                "UPDATE games SET is_best_game = ? WHERE id = ?",
                (1 if is_best else 0, game_id),
            )

    def delete_game(self, game_id: int) -> bool:
        """Delete a game record by ID."""
        with self.transaction() as cur:
            cur.execute("DELETE FROM games WHERE id = ?", (game_id,))
            return cur.rowcount > 0

    # -----------------------------------------------------------------------
    # Lesson & Puzzle Progress CRUD
    # -----------------------------------------------------------------------

    def record_lesson_progress(
        self, profile_id: int, lesson_id: int, completed: bool, quiz_score: int = 0
    ) -> None:
        """Upsert completion status and quiz score for a Learning Center lesson."""
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO lesson_progress (profile_id, lesson_id, completed, quiz_score, completed_at)
                VALUES (?, ?, ?, ?, CASE WHEN ? = 1 THEN datetime('now') ELSE NULL END)
                ON CONFLICT(profile_id, lesson_id) DO UPDATE SET
                    completed = MAX(lesson_progress.completed, excluded.completed),
                    quiz_score = MAX(lesson_progress.quiz_score, excluded.quiz_score),
                    completed_at = COALESCE(lesson_progress.completed_at, excluded.completed_at)
                """,
                (profile_id, lesson_id, 1 if completed else 0, quiz_score, 1 if completed else 0),
            )

    def get_lesson_progress(self, profile_id: int) -> dict[int, dict[str, Any]]:
        """Return a mapping of lesson_id -> progress dict for a profile."""
        with self.transaction() as cur:
            cur.execute(
                "SELECT * FROM lesson_progress WHERE profile_id = ?",
                (profile_id,),
            )
            return {int(r["lesson_id"]): dict(r) for r in cur.fetchall()}

    def record_puzzle_attempt(
        self,
        profile_id: int,
        puzzle_id: str,
        category: str,
        difficulty_rating: int,
        solved: bool,
        hints_used: int = 0,
    ) -> None:
        """Upsert a tactical puzzle attempt."""
        with self.transaction() as cur:
            cur.execute(
                """
                INSERT INTO puzzle_progress (
                    profile_id, puzzle_id, category, difficulty_rating, solved, attempts, hints_used
                ) VALUES (?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(profile_id, puzzle_id) DO UPDATE SET
                    solved = MAX(puzzle_progress.solved, excluded.solved),
                    attempts = puzzle_progress.attempts + 1,
                    hints_used = puzzle_progress.hints_used + excluded.hints_used,
                    solved_at = datetime('now')
                """,
                (
                    profile_id,
                    puzzle_id,
                    category,
                    difficulty_rating,
                    1 if solved else 0,
                    hints_used,
                ),
            )

    def get_puzzle_progress(self, profile_id: int) -> dict[str, dict[str, Any]]:
        """Return a mapping of puzzle_id -> progress dict for a profile."""
        with self.transaction() as cur:
            cur.execute(
                "SELECT * FROM puzzle_progress WHERE profile_id = ?",
                (profile_id,),
            )
            return {str(r["puzzle_id"]): dict(r) for r in cur.fetchall()}