-- TSC CHESS — Powered by TheDevanshiChopra
-- Created by TSC
-- SQLite Database Schema (v1.0)

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ---------------------------------------------------------------------------
-- 1. Application Metadata & Schema Versioning
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO app_metadata (key, value) VALUES ('schema_version', '1.0');
INSERT OR IGNORE INTO app_metadata (key, value) VALUES ('brand', 'TSC Chess');

-- ---------------------------------------------------------------------------
-- 2. Local Player Profiles
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    games_played INTEGER NOT NULL DEFAULT 0 CHECK (games_played >= 0),
    wins INTEGER NOT NULL DEFAULT 0 CHECK (wins >= 0),
    losses INTEGER NOT NULL DEFAULT 0 CHECK (losses >= 0),
    draws INTEGER NOT NULL DEFAULT 0 CHECK (draws >= 0),
    white_games INTEGER NOT NULL DEFAULT 0 CHECK (white_games >= 0),
    black_games INTEGER NOT NULL DEFAULT 0 CHECK (black_games >= 0),
    preferred_difficulty TEXT NOT NULL DEFAULT 'Medium',
    preferred_time_control TEXT NOT NULL DEFAULT 'Rapid 10+0',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Ensure a default local profile exists on first launch
INSERT OR IGNORE INTO profiles (username) VALUES ('Player 1');

-- ---------------------------------------------------------------------------
-- 3. Completed & Saved Game History
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    mode TEXT NOT NULL,                      -- 'computer', 'two_player', 'beginner'
    white_player TEXT NOT NULL,
    black_player TEXT NOT NULL,
    player_color TEXT NOT NULL,              -- 'white', 'black', 'both'
    difficulty TEXT DEFAULT NULL,            -- e.g., 'Beginner' .. 'Maximum Strength'
    time_control TEXT NOT NULL DEFAULT 'Unlimited',
    result TEXT NOT NULL,                    -- '1-0', '0-1', '1/2-1/2', '*'
    termination_reason TEXT NOT NULL,        -- e.g., 'Checkmate', 'Resignation', 'Timeout'
    duration_seconds INTEGER NOT NULL DEFAULT 0 CHECK (duration_seconds >= 0),
    total_moves INTEGER NOT NULL DEFAULT 0 CHECK (total_moves >= 0),
    pgn TEXT NOT NULL,
    final_fen TEXT NOT NULL,
    hints_used INTEGER NOT NULL DEFAULT 0 CHECK (hints_used >= 0),
    takebacks_used INTEGER NOT NULL DEFAULT 0 CHECK (takebacks_used >= 0),
    is_best_game INTEGER NOT NULL DEFAULT 0 CHECK (is_best_game IN (0, 1)),
    played_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_games_profile_date ON games(profile_id, played_at DESC);
CREATE INDEX IF NOT EXISTS idx_games_mode ON games(mode);
CREATE INDEX IF NOT EXISTS idx_games_result ON games(result);

-- ---------------------------------------------------------------------------
-- 4. Learning Center Lesson Progress
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lesson_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    lesson_id INTEGER NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    quiz_score INTEGER NOT NULL DEFAULT 0 CHECK (quiz_score >= 0),
    completed_at TEXT DEFAULT NULL,
    UNIQUE (profile_id, lesson_id),
    FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_lesson_progress_profile ON lesson_progress(profile_id);

-- ---------------------------------------------------------------------------
-- 5. Tactical Puzzle History & Progress
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS puzzle_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER NOT NULL,
    puzzle_id TEXT NOT NULL,
    category TEXT NOT NULL,
    difficulty_rating INTEGER NOT NULL DEFAULT 1000,
    solved INTEGER NOT NULL DEFAULT 0 CHECK (solved IN (0, 1)),
    attempts INTEGER NOT NULL DEFAULT 1 CHECK (attempts >= 1),
    hints_used INTEGER NOT NULL DEFAULT 0 CHECK (hints_used >= 0),
    solved_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (profile_id, puzzle_id),
    FOREIGN KEY (profile_id) REFERENCES profiles(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_puzzle_progress_profile ON puzzle_progress(profile_id, category);