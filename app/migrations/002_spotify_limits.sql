-- Each time Spotify refused more requests. The latest one also tells the app after a restart how
-- long it still has to wait.
CREATE TABLE spotify_blocks (
    id INTEGER PRIMARY KEY,
    client_id TEXT NOT NULL,
    started_at INTEGER NOT NULL,
    ends_at INTEGER NOT NULL,
    reason TEXT,  -- as given by Spotify, such as QUOTA_EXCEEDED
    requests INTEGER  -- in the 24 hours before
);

-- How many requests were sent to Spotify in each hour.
CREATE TABLE spotify_usage (
    hour INTEGER PRIMARY KEY,
    requests INTEGER NOT NULL
);
