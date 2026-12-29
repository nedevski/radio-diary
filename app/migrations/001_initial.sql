-- Times are UTC in milliseconds. plays -> radio_names -> songs separates what the radio
-- called a song from the song itself. See docs/requirements.md.

CREATE TABLE stations (
    id INTEGER PRIMARY KEY,
    mount TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    sort_order INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    deleted_at INTEGER,
    last_entry_at INTEGER
);

CREATE TABLE songs (
    id TEXT NOT NULL PRIMARY KEY,  -- a GUID that sorts by creation time
    artist TEXT NOT NULL,
    title TEXT NOT NULL,
    main_artist TEXT NOT NULL,
    artist_key TEXT NOT NULL,
    title_key TEXT NOT NULL,
    isrc TEXT UNIQUE,
    spotify_id TEXT,
    deezer_id INTEGER,  -- for songs that were matched by hand and are not on Spotify
    cover_url TEXT,
    match_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (match_status IN ('pending', 'matched', 'unmatched', 'manual')),
    match_score REAL,
    next_lookup_at INTEGER,
    failed_lookups INTEGER NOT NULL DEFAULT 0,  -- in a row, without an answer
    favorited_at INTEGER,
    created_at INTEGER NOT NULL
);
CREATE INDEX songs_spotify_id ON songs (spotify_id);
CREATE INDEX songs_keys ON songs (artist_key, title_key);
CREATE INDEX songs_status ON songs (match_status, next_lookup_at);

CREATE TABLE radio_names (
    id INTEGER PRIMARY KEY,
    song_id TEXT NOT NULL REFERENCES songs (id),
    artist_raw TEXT NOT NULL,
    title_raw TEXT NOT NULL,
    match_key TEXT NOT NULL UNIQUE
);
CREATE INDEX radio_names_song ON radio_names (song_id);

CREATE TABLE station_song_ids (
    station_id INTEGER NOT NULL REFERENCES stations (id),
    radio_id TEXT NOT NULL,
    radio_name_id INTEGER NOT NULL REFERENCES radio_names (id),
    PRIMARY KEY (station_id, radio_id)
) WITHOUT ROWID;

CREATE TABLE plays (
    id INTEGER PRIMARY KEY,
    station_id INTEGER NOT NULL REFERENCES stations (id),
    radio_name_id INTEGER NOT NULL REFERENCES radio_names (id),
    radio_id TEXT,
    started_at INTEGER NOT NULL,
    local_date TEXT NOT NULL,
    local_hour INTEGER NOT NULL,
    duration_s REAL,
    UNIQUE (station_id, started_at)
);
CREATE INDEX plays_station_date ON plays (station_id, local_date);
CREATE INDEX plays_date ON plays (local_date);
CREATE INDEX plays_started ON plays (started_at);
CREATE INDEX plays_name ON plays (radio_name_id, started_at);

CREATE TABLE artist_aliases (
    artist_key TEXT PRIMARY KEY,
    radio_artist TEXT NOT NULL,
    search_artist TEXT NOT NULL
);

CREATE TABLE sync_runs (
    id INTEGER PRIMARY KEY,
    station_id INTEGER NOT NULL REFERENCES stations (id),
    ran_at INTEGER NOT NULL,
    ok INTEGER NOT NULL,
    new_plays INTEGER NOT NULL DEFAULT 0,
    gap_from INTEGER,
    gap_to INTEGER,
    error TEXT
);
CREATE INDEX sync_runs_station ON sync_runs (station_id, ran_at);

-- Sessions that were logged out before they expired. Their cookies no longer work.
CREATE TABLE ended_sessions (
    id TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL  -- UTC, seconds
);
