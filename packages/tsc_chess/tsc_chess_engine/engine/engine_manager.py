"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Single-process Stockfish UCI engine manager with auto-discovery,
resource controls (Threads, Hash), thread-safe locking, and honest
error reporting when Stockfish is not installed.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import os
from pathlib import Path
import shutil
import sys
import threading
from typing import Any, Optional

import chess
import chess.engine

from tsc_chess_engine.engine.difficulty import DifficultyProfile

logger = logging.getLogger("TSCChess.EngineManager")


@dataclass(frozen=True)
class EngineStatus:
    """Current availability and metadata of the Stockfish UCI engine."""

    available: bool
    engine_name: str
    binary_path: str
    error_message: str = ""


class EngineManager:
    """
    Manages a single persistent Stockfish UCI subprocess.
    Ensures we never spawn duplicate Stockfish processes and never fake
    engine responses if Stockfish is missing or fails to start.
    """

    INSTALL_INSTRUCTIONS = (
        "Stockfish chess engine was not found on your system.\n\n"
        "To enable Computer Opponents and Position Analysis:\n"
        "1. Download Stockfish from https://stockfishchess.org/download/\n"
        "2. Extract the archive and place stockfish.exe inside:\n"
        "   TSC-Chess/engines/stockfish.exe  (or add it to your system PATH)\n"
        "3. Or select the binary in Settings -> Engine -> Stockfish Path."
    )

    def __init__(
        self,
        base_dir: Path,
        configured_path: str = "",
        threads: int = 2,
        hash_mb: int = 64,
    ) -> None:
        self.base_dir = Path(base_dir)
        self._configured_path = configured_path.strip()
        self._threads = max(1, min(int(threads), os.cpu_count() or 2))
        self._hash_mb = max(16, min(int(hash_mb), 1024))

        self._lock = threading.RLock()
        self._engine: Optional[chess.engine.SimpleEngine] = None
        self._resolved_path: Optional[Path] = None
        self._engine_name: str = ""
        self._last_error: str = ""

    # -----------------------------------------------------------------------
    # Discovery & Lifecycle
    # -----------------------------------------------------------------------

    def discover_binary(self, override_path: Optional[str] = None) -> Optional[Path]:
        """Locate a valid Stockfish executable from config, local folders, or PATH."""
        candidates: list[Path] = []

        if override_path and override_path.strip():
            candidates.append(Path(override_path.strip()))
        elif self._configured_path:
            candidates.append(Path(self._configured_path))

        # Local project engines/ directory
        engines_dir = self.base_dir / "engines"
        if engines_dir.exists():
            for pattern in ("*stockfish*.exe", "*stockfish*"):
                for match in sorted(engines_dir.glob(pattern)):
                    if match.is_file():
                        candidates.append(match)

        # System PATH lookups
        for exe_name in ("stockfish", "stockfish.exe", "stockfish-windows-x86-64-avx2.exe"):
            found = shutil.which(exe_name)
            if found:
                candidates.append(Path(found))

        # Common macOS / Linux package manager locations
        for sys_path in (
            Path("/usr/games/stockfish"),
            Path("/usr/bin/stockfish"),
            Path("/usr/local/bin/stockfish"),
            Path("/opt/homebrew/bin/stockfish"),
        ):
            if sys_path.exists():
                candidates.append(sys_path)

        for candidate in candidates:
            if candidate.exists() and candidate.is_file():
                return candidate

        return None

    def start(self, override_path: Optional[str] = None) -> EngineStatus:
        """Start the persistent Stockfish UCI process if not already running."""
        with self._lock:
            if self._engine is not None:
                return EngineStatus(
                    available=True,
                    engine_name=self._engine_name,
                    binary_path=str(self._resolved_path or ""),
                )

            binary = self.discover_binary(override_path)
            if binary is None:
                self._last_error = self.INSTALL_INSTRUCTIONS
                logger.warning("Stockfish binary not found.")
                return EngineStatus(
                    available=False,
                    engine_name="",
                    binary_path="",
                    error_message=self._last_error,
                )

            try:
                popen_kwargs: dict[str, Any] = {}
                # Prevent console window flash on Windows
                if sys.platform == "win32":
                    import subprocess
                    popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

                engine = chess.engine.SimpleEngine.popen_uci(str(binary), **popen_kwargs)
                self._engine = engine
                self._resolved_path = binary
                self._engine_name = engine.id.get("name", "Stockfish")
                self._last_error = ""

                self._apply_resource_options()
                logger.info("Started UCI engine '%s' from %s", self._engine_name, binary)

                return EngineStatus(
                    available=True,
                    engine_name=self._engine_name,
                    binary_path=str(binary),
                )
            except Exception as exc:
                self._engine = None
                self._resolved_path = None
                self._last_error = f"Failed to launch Stockfish at '{binary}': {exc}"
                logger.error(self._last_error)
                return EngineStatus(
                    available=False,
                    engine_name="",
                    binary_path=str(binary),
                    error_message=self._last_error,
                )

    def stop(self) -> None:
        """Gracefully terminate the Stockfish subprocess."""
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.quit()
                except Exception as exc:
                    logger.warning("Error quitting Stockfish cleanly: %s", exc)
                    try:
                        self._engine.close()
                    except Exception:
                        pass
                finally:
                    self._engine = None
                    logger.info("Stockfish engine stopped.")

    def restart(
        self,
        new_path: Optional[str] = None,
        threads: Optional[int] = None,
        hash_mb: Optional[int] = None,
    ) -> EngineStatus:
        """Restart Stockfish with updated path or resource limits."""
        with self._lock:
            self.stop()
            if new_path is not None:
                self._configured_path = new_path.strip()
            if threads is not None:
                self._threads = max(1, min(int(threads), os.cpu_count() or 2))
            if hash_mb is not None:
                self._hash_mb = max(16, min(int(hash_mb), 1024))
            return self.start()

    @property
    def status(self) -> EngineStatus:
        """Return current availability status without spawning a new process."""
        with self._lock:
            return EngineStatus(
                available=self._engine is not None,
                engine_name=self._engine_name,
                binary_path=str(self._resolved_path or ""),
                error_message=self._last_error,
            )

    # -----------------------------------------------------------------------
    # Configuration Helpers
    # -----------------------------------------------------------------------

    def _apply_resource_options(self) -> None:
        """Apply safe CPU thread and hash table limits to Stockfish."""
        if self._engine is None:
            return
        options: dict[str, Any] = {}
        if "Threads" in self._engine.options:
            options["Threads"] = self._threads
        if "Hash" in self._engine.options:
            options["Hash"] = self._hash_mb
        if options:
            try:
                self._engine.configure(options)
            except chess.engine.EngineError as exc:
                logger.warning("Could not apply engine resource options: %s", exc)

    def apply_difficulty(self, profile: DifficultyProfile) -> None:
        """Configure Stockfish UCI strength options to match `profile`."""
        with self._lock:
            if self._engine is None:
                return
            options: dict[str, Any] = {}
            if "Skill Level" in self._engine.options:
                options["Skill Level"] = profile.skill_level
            if "UCI_LimitStrength" in self._engine.options:
                options["UCI_LimitStrength"] = profile.limit_strength
            if (
                profile.limit_strength
                and profile.uci_elo is not None
                and "UCI_Elo" in self._engine.options
            ):
                elo_opt = self._engine.options["UCI_Elo"]
                clamped_elo = max(elo_opt.min or 1320, min(profile.uci_elo, elo_opt.max or 3190))
                options["UCI_Elo"] = clamped_elo

            if options:
                try:
                    self._engine.configure(options)
                except chess.engine.EngineError as exc:
                    logger.warning("Could not apply difficulty options (%s): %s", profile.name, exc)

    def reset_full_strength(self) -> None:
        """Restore full Stockfish strength for accurate analysis and Level 3 hints."""
        with self._lock:
            if self._engine is None:
                return
            options: dict[str, Any] = {}
            if "Skill Level" in self._engine.options:
                options["Skill Level"] = 20
            if "UCI_LimitStrength" in self._engine.options:
                options["UCI_LimitStrength"] = False
            if options:
                try:
                    self._engine.configure(options)
                except chess.engine.EngineError as exc:
                    logger.warning("Could not reset engine to full strength: %s", exc)

    # -----------------------------------------------------------------------
    # Engine Queries (Thread-Safe)
    # -----------------------------------------------------------------------

    def analyse_position(
        self,
        board: chess.Board,
        depth: Optional[int] = 15,
        time_limit: Optional[float] = 0.6,
        multipv: int = 1,
        full_strength: bool = True,
    ) -> list[chess.engine.InfoDict]:
        """
        Analyse a position and return MultiPV InfoDict entries.
        Raises RuntimeError if Stockfish is unavailable.
        """
        with self._lock:
            if self._engine is None:
                st = self.start()
                if not st.available or self._engine is None:
                    raise RuntimeError(st.error_message or self.INSTALL_INSTRUCTIONS)

            if full_strength:
                self.reset_full_strength()

            limit = chess.engine.Limit(depth=depth, time=time_limit)
            legal_count = board.legal_moves.count()
            effective_multipv = max(1, min(multipv, legal_count)) if legal_count > 0 else 1

            result = self._engine.analyse(board, limit, multipv=effective_multipv)
            if isinstance(result, list):
                return result
            return [result]

    def play_best_move(
        self,
        board: chess.Board,
        profile: DifficultyProfile,
    ) -> chess.engine.PlayResult:
        """Request a single legal move from Stockfish configured to `profile`."""
        with self._lock:
            if self._engine is None:
                st = self.start()
                if not st.available or self._engine is None:
                    raise RuntimeError(st.error_message or self.INSTALL_INSTRUCTIONS)

            self.apply_difficulty(profile)
            limit = chess.engine.Limit(
                depth=profile.search_depth,
                time=profile.move_time_sec,
            )
            return self._engine.play(board, limit)