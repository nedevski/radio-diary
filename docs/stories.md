# Stories

In order of implementation. Each story ends with something that runs. It is committed locally and nothing is pushed until the owner has checked the work. The rules behind them are in [requirements.md](requirements.md).

**Every story is done when:**

- its acceptance criteria pass, with tests for the logic
- `scripts/check.sh` passes
- `docker-compose.yml` and `.env.example` match what the app needs, and [deployment.md](deployment.md) is still correct
- database changes run automatically on startup and keep existing data
- tests use the saved samples in `tests/fixtures` and never call the real services

| # | Story | Status |
|---|---|---|
| 0 | Development setup | Done |
| 1 | Container, login and pipeline | Done, not yet run on GitHub |
| 2 | Collect plays | Done |
| 3 | Song list | Done |
| 4 | Match songs with Spotify | Done, needs a check with real keys |
| 5 | Station dashboard | Done |
| 6 | Stats page and graph | Done |
| 7 | Stats insights | Done |
| 8 | Song page and favourites | Done |
| 9 | Manage stations | Done |
| 10 | Manage matches and sync health | Done, needs a check with real keys |

Deploy story 2 as soon as it works. The feeds only go back about two hours, so history starts on that day.

## 0. Development setup

As the owner, I want to open the project in a VS Code dev container, so that I can change it by hand or with AI without installing anything else.

- The dev container builds from the same `Dockerfile`, Python version and packages as the deployed image, and reads the same `.env`.
- It has its own `/data`, so development never touches real history.
- Ruff checks and formats Python. Biome checks and formats JavaScript, CSS and HTML. Both run on save.
- `scripts/check.sh` runs all linters and tests. The pipeline runs the same script in the same image.
- VS Code can run and debug the app with F5, and run the tests.

## 1. Container, login and pipeline

As the owner, I want an empty but working app on my server, so that every later story can be deployed the same way.

- The app starts with `python -m app` on port 8000. The `Dockerfile` gets a final stage without development tools, and includes a health check on `/health`, which needs no login.
- The container runs as `PUID:PGID` and writes only to `/data`.
- The app stops with a clear message if `APP_USERNAME` or `APP_PASSWORD` is missing.
- Every other page needs the login. The session survives a restart.
- If `SESSION_SECRET` is empty, one is generated and kept in `/data`.
- It works by IP and behind a reverse proxy.
- `docker-compose.dev.yml` builds and runs the app locally.
- The database is copied before a schema change and once a day.
- A pull request builds the image without pushing. A push to `main` publishes it to Docker Hub.

## 2. Collect plays

As the owner, I want plays saved automatically, so that history builds up while the rest is developed.

- `STATIONS` fills the station list on first start only.
- All active stations sync on startup and then every `SYNC_INTERVAL_MINUTES`.
- Repeated entries give one play, including across two syncs. Syncing the same feed twice adds nothing.
- A missing or changed radio ID does not create a second play.
- Cyrillic names are stored correctly.
- Gaps and errors are saved in `sync_runs`. One failing station does not affect the others.
- The container becomes unhealthy after two hours without a successful sync.
- `local_date` is correct around midnight and when the clocks change.

## 3. Song list

As the owner, I want to browse what was played, so that I can check the data and find a song I heard.

- Optional station and day filters, also readable from the URL.
- 100 plays, newest first. **Load more** adds the next 100 and stays within the day if one is set.
- New plays arriving in the meantime do not cause duplicate or missing rows.
- The last sync time is visible, with a warning when syncing fails.
- Each row shows time, station, artist, title, radio ID, ISRC and Spotify ID, plus Spotify and YouTube search links.

## 4. Match songs with Spotify

As the owner, I want songs linked to Spotify, so that I can play them and see spellings merged.

- New songs are looked up in the background, following the rules in the requirements.
- The app works without Spotify keys. Songs then stay pending.
- Rate limits and rejected keys never mark a song as unmatched. A rejected key shows a warning.
- Different spellings of the same song become one song and keep all their plays.
- Matched songs get a direct Spotify link in the song list.
- The saved samples match at least 111 of 128 songs in the first search, with no wrong matches.

## 5. Station dashboard

As the owner, I want an overview per station, so that I see at a glance what it plays.

- One dashboard per station, in the configured order. The first one is the home page.
- Last 10 songs with times, linking to the song list with that station and today.
- Top 10 for this month, this year and lifetime, side by side on a desktop and stacked on a phone. Each links to stats with the station and period. Until story 6, the links can be left out.
- Songs can be played with Spotify's embedded player, loaded only on click.

## 6. Stats page and graph

As the owner, I want plays over any period, so that I can see how things change.

- Station filter, from/to dates and the six shortcuts. The choice is kept in the URL.
- Total plays and a bar graph with daily, weekly or monthly bars, chosen by range and changeable by hand.
- Each week is its own bar, starting on Monday. Empty periods show as zero.
- Hovering shows the dates and number of plays.
- Top songs for the period, with **Load more**.
- A lifetime view of a year of data (about 650,000 plays) loads in under two seconds.

## 7. Stats insights

As the owner, I want the interesting details, so that the numbers tell me something.

- Hovering also shows different songs, top song and change from the previous bar.
- Incomplete periods and data gaps are marked.
- Top artists, songs heard for the first time and comparison with the previous period.
- Hour-by-weekday heatmap with details on hover.

## 8. Song page and favourites

As the owner, I want to follow one song, so that I know when and where it was played.

- Every play with date, time and station, with **Load more**.
- Total plays, first and last played, a plays graph and the Spotify player.
- Songs can be marked as favourites from the song page and the lists.
- The favourites page shows when and where each was last played.

## 9. Manage stations

As the owner, I want to change stations in the app, so that I don't have to touch the server.

- Add, edit, reorder, pause and delete.
- **Test** fetches the feed and shows its latest songs before saving.
- Deleting keeps the history. Adding the same mount restores the station.
- Changes apply without a restart.

## 10. Manage matches and sync health

As the owner, I want to fix the few songs the code cannot match, so that the stats are right.

- Unmatched songs, sorted by play count, with a box to paste a Spotify link.
- A wrong match can be corrected the same way. Automatic lookups never overwrite a manual one.
- Add and remove artist aliases. A new alias looks up that artist's unmatched songs again.
- Match rate, last sync, gaps and errors per station.
