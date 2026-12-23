"""
TSC CHESS — Powered by TheDevanshiChopra
Created by TSC

Atomic configuration and game save/load manager.
Uses temporary-file write + os.replace() to prevent silent data corruption
on unexpected crashes or power loss.
"""

from __future__ import annotations

import copy
import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

from tsc_chess_engine.core.game_state import GameState
from tsc_chess_engine.core.notation import NotationManager

logger = logging.getLogger("TSCChess.SaveManager")


DEFAULT_CONFIG: dict[str, Any] = {
    "app": {
        "name": "TSC Chess",
        "platform": "TheDevanshiChopra",
        "creator": "TSC",
        "version": "1.0.0",
        "language": "en",
    },
    "appearance": {
        "ui_mode": "dark",
        "board_theme": "Classic Wood",
        "piece_style": "Classic",
        "show_coordinates": True,
        "animations_enabled": True,
        "animation_duration_ms": 180,
        "highlight_legal_moves": True,
        "highlight_captures": True,
        "highlight_last_move": True,
        "highlight_check": True,
        "highlight_selected": True,
        "colors": {
            "selected": "#FACC15",
            "legal_move": "#22C55E",
            "legal_capture": "#EF4444",
            "last_move": "#3B82F6",
            "check_outline": "#DC2626",
            "hint_arrow": "#A855F7",
        },
    },
    "audio": {
        "sound_enabled": True,
        "volume": 0.75,
    },
    "gameplay": {
        "default_mode": "computer",
        "default_player_color": "white",
        "move_confirmation": False,
        "auto_queen_promotion": False,
        "allow_takeback_casual": True,
        "allow_takeback_computer": True,
        "allow_takeback_competitive": False,
        "show_beginner_inspector": True,
        "hints_enabled_competitive": False,
        "active_profile": "Player 1",
    },
    "clock": {
        "default_preset": "Rapid 10+0",
        "presets": {
            "Bullet 1+0": {"base_seconds": 60, "increment_seconds": 0, "delay_seconds": 0},
            "Bullet 2+1": {"base_seconds": 120, "increment_seconds": 1, "delay_seconds": 0},
            "Blitz 3+0": {"base_seconds": 180, "increment_seconds": 0, "delay_seconds": 0},
            "Blitz 3+2": {"base_seconds": 180, "increment_seconds": 2, "delay_seconds": 0},
            "Blitz 5+0": {"base_seconds": 300, "increment_seconds": 0, "delay_seconds": 0},
            "Rapid 10+0": {"base_seconds": 600, "increment_seconds": 0, "delay_seconds": 0},
            "Rapid 10+5": {"base_seconds": 600, "increment_seconds": 5, "delay_seconds": 0},
            "Rapid 15+10": {"base_seconds": 900, "increment_seconds": 10, "delay_seconds": 0},
            "Classical 30+0": {"base_seconds": 1800, "increment_seconds": 0, "delay_seconds": 0},
            "Classical 60+0": {"base_seconds": 3600, "increment_seconds": 0, "delay_seconds": 0},
            "Unlimited": {"base_seconds": 0, "increment_seconds": 0, "delay_seconds": 0},
        },
    },
    "engine": {
        "stockfish_path": "",
        "default_difficulty": "Medium",
        "threads": 2,
        "hash_mb": 64,
        "thinking_delay_ms": 350,
        "analysis_depth": 16,
        "analysis_multipv": 3,
    },
}


class SaveManager:
    """Manages atomic reads and writes for config.json, game saves, and PGN files."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = Path(base_dir)
        self.config_path = self.base_dir / "config.json"
        self.saves_dir = self.base_dir / "saves"
        self.saves_dir.mkdir(parents=True, exist_ok=True)

    # -----------------------------------------------------------------------
    # Configuration Persistence
    # -----------------------------------------------------------------------

    def load_config(self) -> dict[str, Any]:
        """
        Load config.json and deep-merge with DEFAULT_CONFIG so missing keys
        never cause KeyErrors. Creates config.json if it does not exist.
        """
        config = copy.deepcopy(DEFAULT_CONFIG)

        if not self.config_path.exists():
            self.save_config(config)
            return config

        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._deep_merge(config, raw)
            else:
                logger.warning("config.json root was not a JSON object; using defaults.")
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Failed to read config.json (%s); restoring defaults.", exc)
            self._backup_corrupted_file(self.config_path)
            self.save_config(config)

        return config

    def save_config(self, config: dict[str, Any]) -> None:
        """Atomically write configuration to config.json."""
        self._atomic_write_json(self.config_path, config)

    # -----------------------------------------------------------------------
    # Game Save / Load (.tscsave JSON)
    # -----------------------------------------------------------------------

    def save_game_file(
        self,
        filepath: Path,
        state: GameState,
        white_time_ms: int = 0,
        black_time_ms: int = 0,
    ) -> None:
        """Atomically save a live or completed GameState to disk."""
        payload = {
            "format": "tsc_chess_save_v1",
            "brand": "TSC Chess",
            "white_time_ms": int(white_time_ms),
            "black_time_ms": int(black_time_ms),
            "state": state.to_dict(),
        }
        self._atomic_write_json(Path(filepath), payload)
        logger.info("Game saved to %s", filepath)

    def load_game_file(
        self, filepath: Path
    ) -> tuple[bool, Optional[GameState], dict[str, int], str]:
        """
        Safely load and validate a .tscsave file.
        Returns (success, game_state, clock_times_dict, error_message).
        """
        path = Path(filepath)
        if not path.exists():
            return False, None, {}, f"Save file not found: {path}"

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return False, None, {}, f"Could not read save file: {exc}"

        if not isinstance(data, dict) or data.get("format") != "tsc_chess_save_v1":
            return False, None, {}, "Invalid or unsupported TSC Chess save file format."

        try:
            state = GameState.from_dict(data["state"])
            clock_times = {
                "white_time_ms": int(data.get("white_time_ms", 0)),
                "black_time_ms": int(data.get("black_time_ms", 0)),
            }
            return True, state, clock_times, ""
        except Exception as exc:
            logger.error("Failed to reconstruct saved game: %s", exc)
            return False, None, {}, f"Corrupted or illegal move in save file: {exc}"

    # -----------------------------------------------------------------------
    # PGN File Export / Import
    # -----------------------------------------------------------------------

    def export_pgn_file(self, filepath: Path, state: GameState) -> None:
        """Atomically export the current game as a standard .pgn file."""
        pgn_text = NotationManager.export_pgn(state)
        self._atomic_write_text(Path(filepath), pgn_text)
        logger.info("PGN exported to %s", filepath)

    def import_pgn_file(self, filepath: Path) -> tuple[bool, Optional[dict[str, Any]], str]:
        """Safely read and validate a .pgn file from disk."""
        path = Path(filepath)
        if not path.exists():
            return False, None, f"PGN file not found: {path}"

        try:
            pgn_text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return False, None, f"Could not read PGN file: {exc}"

        return NotationManager.import_pgn(pgn_text)

    # -----------------------------------------------------------------------
    # Atomic I/O Helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _atomic_write_json(target: Path, data: dict[str, Any]) -> None:
        text = json.dumps(data, indent=2, ensure_ascii=False)
        SaveManager._atomic_write_text(target, text)

    @staticmethod
    def _atomic_write_text(target: Path, content: str) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_path = target.with_suffix(target.suffix + ".tmp")
        try:
            with open(temp_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(temp_path, target)
        except Exception:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass
            raise

    @staticmethod
    def _backup_corrupted_file(path: Path) -> None:
        try:
            corrupted = path.with_suffix(path.suffix + ".corrupted")
            os.replace(path, corrupted)
        except OSError:
            pass

    @staticmethod
    def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> None:
        """Recursively merge `override` into `base` in-place."""
        for key, value in override.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                SaveManager._deep_merge(base[key], value)
            else:
                base[key] = value