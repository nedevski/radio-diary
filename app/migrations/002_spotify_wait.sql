-- Until when Spotify asked not to be called, so that a restart does not call it too early.
CREATE TABLE spotify_wait (
    client_id TEXT PRIMARY KEY,  -- the limit belongs to the keys
    ends_at INTEGER NOT NULL  -- UTC, seconds
);
