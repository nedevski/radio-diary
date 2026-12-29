-- How many requests the app sent to each outside service, per half hour. Replaces spotify_usage,
-- which only had Spotify, per hour.
CREATE TABLE external_requests (
    started_at INTEGER NOT NULL,  -- of the half hour
    service TEXT NOT NULL,
    requests INTEGER NOT NULL,
    PRIMARY KEY (started_at, service)
) WITHOUT ROWID;
INSERT INTO external_requests SELECT hour, 'Spotify', requests FROM spotify_usage;
DROP TABLE spotify_usage;
