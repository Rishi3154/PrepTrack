PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Only a SHA-256 hash of each token is stored, so a leaked database can't be used to log in.
CREATE TABLE IF NOT EXISTS tokens (
    token_hash TEXT    PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS problems (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title         TEXT    NOT NULL,
    url           TEXT,
    pattern       TEXT    NOT NULL,
    difficulty    TEXT    NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    -- SM-2 scheduling state
    ease          REAL    NOT NULL DEFAULT 2.5,
    interval_days INTEGER NOT NULL DEFAULT 0,
    repetitions   INTEGER NOT NULL DEFAULT 0,
    due_on        TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, title)
);
CREATE INDEX IF NOT EXISTS idx_problems_user_due ON problems (user_id, due_on);
CREATE INDEX IF NOT EXISTS idx_problems_user_pattern ON problems (user_id, pattern);

CREATE TABLE IF NOT EXISTS attempts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    problem_id   INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
    attempted_on TEXT    NOT NULL,
    quality      INTEGER NOT NULL CHECK (quality BETWEEN 0 AND 5),
    minutes      INTEGER NOT NULL CHECK (minutes >= 0),
    solved       INTEGER NOT NULL CHECK (solved IN (0, 1)),
    notes        TEXT
);
CREATE INDEX IF NOT EXISTS idx_attempts_problem_day ON attempts (problem_id, attempted_on);

CREATE TABLE IF NOT EXISTS stories (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT    NOT NULL,
    situation  TEXT    NOT NULL,
    task       TEXT    NOT NULL,
    action     TEXT    NOT NULL,
    result     TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Each story can answer questions from several behavioral themes (teamwork, conflict, failure...).
CREATE TABLE IF NOT EXISTS story_themes (
    story_id INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    theme    TEXT    NOT NULL,
    PRIMARY KEY (story_id, theme)
);

CREATE TABLE IF NOT EXISTS applications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    company    TEXT    NOT NULL,
    role       TEXT    NOT NULL,
    stage      TEXT    NOT NULL,
    applied_on TEXT    NOT NULL,
    notes      TEXT,
    updated_at TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_applications_user ON applications (user_id);

-- Every stage change is recorded, so the pipeline view counts how far each application got.
CREATE TABLE IF NOT EXISTS application_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    stage          TEXT    NOT NULL,
    changed_on     TEXT    NOT NULL
);
