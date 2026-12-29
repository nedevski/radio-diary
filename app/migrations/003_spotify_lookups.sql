-- Whether the songs of a station are looked up on Spotify by themselves.
ALTER TABLE stations ADD COLUMN spotify_lookups INTEGER NOT NULL DEFAULT 1;
