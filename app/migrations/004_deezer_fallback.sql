-- Deezer identifies songs while Spotify cannot be used. Spotify adds its ID later.
ALTER TABLE songs ADD COLUMN weak INTEGER NOT NULL DEFAULT 0;  -- may be another version
ALTER TABLE songs ADD COLUMN deezer_checked_at INTEGER;  -- not found there; waits for Spotify
CREATE INDEX songs_deezer_id ON songs (deezer_id);
