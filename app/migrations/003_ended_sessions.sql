-- Sessions that were logged out before they expired. Their cookies no longer work.
CREATE TABLE ended_sessions (
    id TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL  -- UTC, seconds
);
