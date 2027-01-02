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
| 1 | Container, login and pipeline | Done |
| 2 | Collect plays | Done |
| 3 | Song list | Done |
| 4 | Match songs with Spotify | Done, needs a check with real keys |
| 5 | Station dashboard | Done |
| 6 | Stats page and graph | Done |
| 7 | Stats insights | Done |
| 8 | Song page and favourites | Done |
| 9 | Manage stations | Done |
| 10 | Manage matches and sync health | Done, needs a check with real keys |
| 11 | Save album art locally | Optional, planned (to do) |
| 12 | Match songs by hand | Done |
| 13 | Public read-only access | Done, needs a check behind the real proxy |
| 14 | Polish before going public | Done |
| 15 | Debug page | Done |
| 16 | New name and footer | Done |
| 17 | Station logos | Done |
| 18 | Spotify lookups per station | Potential, only if Spotify blocks the app again |
| 19 | Graphs of outside requests | Done |
| 20 | Deezer while Spotify is blocked | Done, needs a check once Spotify can be used again |
| 21 | Match status in the song list | Done |
| 22 | More statuses, and menus for the filters | Done |
| 23 | Search in the song list | Done |
| 24 | One admin page | Done |
| 25 | All stations on the home page | Done |
| 26 | Stats by date, and graphs on the admin page | Done |
| 27 | Larger header on the song page | Done |
| 28 | Favourites in the user menu | Done |
| 29 | Clearer home page | Done |
| 30 | Larger saved covers | Done |
| 31 | Top songs as a timeline | Done |
| 32 | Music time per station | Done |
| 33 | Clearer page names and logo | Done |
| 34 | Quicker filters | Done |
| 35 | Review before the release | Done, needs a check by the owner |
| 36 | Artist links | Done, needs a check by the owner |
| 37 | Image on GitHub | Done, needs a check after the first push |
| 38 | Previews of shared links | Done, needs a check on Facebook |
| 39 | Visitor statistics with Umami | Done, needs a check with the real Umami |
| 40 | Bulgarian and English | Done, the owner checks the Bulgarian texts |
| 41 | Stats for today | Done |
| 42 | Player that plays | Done, needs a check on a real phone |
| 43 | Timeline on smaller screens | Done, needs a check by the owner |
| 44 | Spotify block and one station on Match songs | Done, needs a check by the owner |
| 45 | New login page | Done |
| 46 | Wider songs on the home page | Done, needs a check by the owner |
| 47 | Colored Spotify and YouTube icons | Done, the owner decides if the colors stay |
| 48 | Dark pages only | Done, needs a check by the owner |
| 49 | Notes behind the pages | Done, needs a check by the owner |
| 50 | Fancier page for a wrong address | Done, needs a check by the owner |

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
- The app runs as `99:100` and writes only to `/data`. The container starts as root only to give the data folder to that user, so a folder created by Docker works.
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
- Top songs for the period, 30 at a time, with **Load more**.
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

## 11. Save album art locally

> **To do: planned, optional, not started.** Do not implement it until the owner decides to. Until then, [requirements.md](requirements.md) describes the app as it is.

As the owner, I want small cover images saved on my server, so that songs have art without loading it from another service.

**Today.** Matched songs already have covers. `songs.cover_url` holds the link to an image of 300 px on Spotify or 250 px on Deezer (see [story 30](#30-larger-saved-covers)), and the browser loads it from there. Unmatched songs show a music icon. This story is only worth doing to get art for unmatched songs, or to stop depending on those links.

**Acceptance criteria**

- Covers are fetched in the background for new and existing songs, at most one lookup per second. This never delays syncing or matching, and works without Spotify keys.
- Lookup order: ISRC, then artist and title with the same rules as Spotify matches, then the artist's picture, then the music icon.
- Images are resized to fit 200×200 and saved as WebP in `/data/covers`, with a target of 10 KB or less each.
- Files are named `{song id}-{artist}-{title}.webp`, in lowercase Latin letters and shortened if long, such as `123-david-bowie-heroes.webp`. Artist pictures are shared between songs: `artist-david-bowie.webp`.
- The database stores only the filename. Changing the song's name later does not break the link.
- Correcting or removing a match fetches the art again. Merging songs keeps one cover. Files that no song uses are deleted.
- If nothing is found, retry monthly. Network errors and rate limits are retried sooner and do not count as "not found".
- A missing file is fetched again.
- Covers need the login. Pages no longer load images from Spotify.

**Source: Deezer**

Spotify's images cannot be used. Its [terms](https://developer.spotify.com/terms) allow only temporary caching of cover art, not permanent copies. Checked on 2026-12-29, without a key:

| Request | Result |
|---|---|
| `https://api.deezer.com/track/isrc:<ISRC>` | The track with that ISRC |
| `https://api.deezer.com/search?q=<artist title>&limit=<n>` | Tracks in `data`, also for Cyrillic searches. Empty if nothing is found |

- An unknown ISRC returns HTTP 200 with `{"error": {"type": "DataException", "message": "no data", "code": 800}}`. Check the body, not only the status.
- In search results, `album.cover_medium` and `artist.picture_medium` are 250 px JPEGs, enough to resize to 200 px.
- Not checked: Deezer's terms, which need a login to read, its rate limits, and how many of our songs it finds.
- Alternative: [Cover Art Archive](https://musicbrainz.org/doc/Cover_Art_Archive/API). It needs no key and has 250 px images, but needs a MusicBrainz lookup first and may know fewer Bulgarian songs.

**Disk space for 5,000 songs**

| Images | Space | Based on |
|---|---|---|
| 200 px WebP | Up to 50 MB | The 10 KB target |
| 300 px WebP | 100 to 130 MB | An estimate, not tested |
| 300 px JPEG, not compressed further | 190 MB | 60 Spotify covers, 38 KB on average |

200 px was the owner's choice when the largest cover in the app was 88 px. The song page now shows it at up to 250 px, so decide on the size again.

**What to change**

- Database: a new migration that adds the filename and the next retry time to `songs`, and drops `cover_url`.
- `app/links.py`: `apply_track`, `merge` and `unlink` set or remove the cover. Delete files only after the transaction has succeeded.
- A new background thread for covers, started and stopped with the others in `app/main.py`.
- An address that serves the files. It needs the login by default. Do not put it under `/static/`, which is public.
- `app/main.py`: remove the addresses of the covers from the `Content-Security-Policy`.
- `cover_url` is also used in `app/spotify.py`, `app/deezer.py`, `app/tracks.py`, `app/queries.py`, `app/static/js/songs.js`, `app/static/js/pages/song.js` and the tests.
- `requirements.txt`: add Pillow, for resizing.
- `requirements.md`: the database, the number of background threads (now two), and where covers come from.
- `deployment.md`: covers are not in the database backups, but are downloaded again.
- No new settings are expected.

**Decide before starting**

1. Is Deezer acceptable, after reading its terms?
2. Without an album cover, show the artist's picture or only the music icon? The criteria above assume the picture.
3. Should a wrong cover be replaceable by hand? The criteria above leave it out.

## 12. Match songs by hand

As the owner, I want to pick the right song from a list of suggestions, so that I can work through the unidentified songs quickly and without mistakes.

**Matching page**

- **Match songs** in the user menu opens `/match`. It replaces the list of unmatched songs on the admin page.
- It lists unidentified songs, grouped by station and then the most played first, with how many are left. Without working Spotify keys, it also lists the songs that are still pending.
- Each station has a button with its number of unidentified songs, which hides or shows it. The browser remembers the choice. This keeps BG Radio, which will always have many, out of the way.
- A song is listed once, under the station that plays it most. It is hidden only if no visible station plays it.
- One song is open at a time, with its suggestions already loaded. After saving, the next one opens, so each song takes two clicks: select and confirm.
- **Skip** goes to the next song and changes nothing.
- **No match** is for jingles, shows and songs that cannot be found. The song leaves the list and is never looked up automatically again. Its plays still count, and it can still be matched from the song page.

**Picker**

- It shows the radio's artist and title, and up to 10 suggestions with cover, artist, title, album, year if known, length, ISRC and a link to listen.
- Suggestions come from Spotify and Deezer. Results with the same ISRC are shown once. The most similar come first, and none are hidden for being below the limit. Results for a typed search keep the order of the services.
- The search text can be changed and searched again. A Spotify link can still be pasted.
- Selecting a suggestion only highlights it. Nothing is saved until **Confirm**, which names the selected song. No suggestion is selected in advance.
- It works with the keyboard and on a phone.
- If one service fails or has no keys, the other's suggestions are still shown, with a message.

**Saving**

- The match is saved as set by hand, with its ISRC, and automatic lookups never change it.
- All radio spellings of an unidentified song get the match, and so do all their past and future plays. If the match is already a known song, the two are merged and favourites are kept.
- When a wrong match is corrected, only the chosen radio spelling moves, as now.
- A Deezer song is looked up on Spotify by its ISRC. If Spotify has it, the song gets the Spotify link and player. If not, it is saved with its ISRC, cover and a Deezer link, and counts as identified everywhere, including the match rate.
- If Spotify cannot be reached during that lookup, the Deezer song is saved as it is, and gets its Spotify ID later (story 20).

**Other pages**

- Unidentified songs have a match button in the song list, dashboard, stats and favourites, and on the song page. It opens the same picker without leaving the page, and the row updates after saving.
- Songs that already have a match do not get the button in lists. **Wrong song?** on the song page opens the same picker.

**Technical notes**

- Spotify and Deezer both return the ISRC in search results. Deezer needs no key (checked 2026-12-29), so there are no new settings. YouTube stays a link for listening, not a source.
- New column `songs.deezer_id`. A song is identified if it has a Spotify or a Deezer ID, also for merging and the match rate.
- The content security policy allows cover images from Deezer.
- Does not depend on story 11. If that is done first, the saved song gets a local cover, and both use the same Deezer client.
- Deezer's terms have not been checked, as noted in story 11.
- Searches by hand use the same Spotify limit of one call per second. Deezer is only called for the open song, the one after it on the matching page, and when confirming a match.
- Tests use saved Spotify and Deezer answers and cover merging, a Deezer song with and without a Spotify version, **No match**, and one service failing.

## 13. Public read-only access

As the owner, I want to open the app to the internet, so that anyone can look at the stations, songs and stats while only I can change anything.

**Who can do what**

| | Visitor | Owner, logged in |
|---|---|---|
| Stations (`/`), Songs (`/plays`), Stats (`/stats`) and the song page (`/song`) | Yes | Yes |
| Links to Spotify, Deezer and YouTube | Yes | Yes |
| Play in the app | No | Yes |
| Match, **Wrong song?**, `/match` and suggestions | No | Yes |
| Favourites: page, stars and changes | No | Yes |
| Admin page, stations, aliases and sync health | No | Yes |

**Public pages, when not logged in**

- There are no match buttons, **Wrong song?** buttons, stars or play buttons. Covers are plain images.
- Everything else works as usual: links to the song page and to other sites, filters, periods and **Load more**.
- **Log in** replaces the user menu.

**Header, when logged in**

- **Favourites** moves out of the page menu to the right side, between the sync status and the user menu. It is only a star icon, with "Favourites" as its tooltip and accessible name, and it is marked when that page is open.

**Access**

- The server decides on every request. Without a valid session, a protected API address returns 401 and changes nothing, and a protected page redirects to the login.
- Everything needs the login unless it is on a short list of public addresses, which only allow reading. A new address is therefore protected until someone adds it to the list.
- Controls that need the login are not added to the page for visitors. They are not hidden with CSS. This is only for clarity: the protection is on the server.
- After logging in, the owner returns to the same page.
- If the session ends while a page is open, the next protected action asks for the login.
- Public answers leave out what visitors do not need: the username, which songs are favourites, station mounts, and the details of sync and Spotify errors.
- Public access is a setting that is off by default, so existing installations stay private after an update.

**Protection for the internet**

- Login attempts are limited, also when many arrive at once. The limit must not let a stranger lock the owner out.
- Public addresses have a request limit, and expensive stats are cached for a short time, so that visitors cannot slow down the app or the sync.
- Limits per visitor need the real IP address. The app only believes forwarded headers from a private address, where the reverse proxy is.
- The app only answers at its own domain name, set by `APP_DOMAIN`.
- Visitors can never cause a call to Spotify, Deezer or the radio feeds.
- Requests that change something are refused if they come from another site, in addition to the current `SameSite=Lax` cookie.
- Logging out ends the session on the server, so a copied cookie stops working too.
- Answers that depend on the login are never stored by a shared cache, such as a CDN.
- Request bodies have a size limit, and errors never show internal details.
- Public access is only offered over HTTPS through the reverse proxy. The app's own port is not opened to the internet.

**Technical notes**

- `app/access.py` decides about every request and has the list of public addresses. `app/limits.py` counts requests and finds the visitor's address.
- Tests go through all of the app's addresses without a login, and fail if one outside the list answers.
- Sessions got an ID, so everyone has to log in once after this update.
- The player is Spotify's own embedded player and does not use the app's Spotify keys. It is for the owner only by choice, so only the button is left out.
- If story 11 is done, its covers must be readable by visitors.

**Decided**

- One app with a public view, not a second app. The login stays in `.env`.
- The login page is reachable from the internet, with strict limits. The owner did not choose between this and a VPN.
- The reverse proxy is Nginx Proxy Manager. The owner chose one setting with the domain name instead of the proxy's address. With Cloudflare in front, visitors would share limits.
- Showing the data publicly is fine for the owner. The terms of Spotify, Deezer and the radio feed have not been checked.

## 14. Polish before going public

From the code review of 2026-12-29. Where it differs from an earlier story, this one is newer.

As the owner, I want the problems from the review fixed and the images numbered, so that I can open the app to the internet and know which version is running.

**Login lock**

- After 5 wrong logins in a row, nobody can log in for 30 minutes. The attempts are counted together, whatever address they come from. This replaces the limit of 10 attempts per address.
- A successful login sets the count back to zero. So does the end of a lock.
- A wrong login says "Wrong username or password", without how many attempts are left.
- From the fifth wrong attempt until the lock ends, every attempt, also with the right password, says that logging in is locked and to try again later.
- Attempts during a lock are refused without checking the password, and do not make the lock longer.
- The server log says when a lock starts, and which address caused it.
- Browsers that are already logged in keep working, and so do the public pages.
- Any password is accepted, also a short one.
- Known and accepted: a stranger can keep the login locked with 5 wrong attempts every 30 minutes. Restarting the app ends a lock.

**Visitors cannot slow each other down**

- Cached answers are sent at once. They never wait for a slow request.
- Unknown parameters, such as `?x=1`, do not get around the cache.
- Several visitors asking for the same thing at once cause one calculation.
- One visitor can have one calculation running at a time, so the other places stay free for others.
- Test: while one address sends as many different stats requests as it may, another visitor gets a cached answer without waiting.

**Unknown addresses**

- An address that does not exist gives a short "not found" page with status 404, or JSON under `/api/`. This is the same with and without a login.
- An address that exists and needs the login still redirects to it, or returns 401. A new address is still protected until it is on the public list.
- `/foo/bar` no longer redirects forever. The page also looks right there, although the app uses relative links.

**GUIDs for songs**

- `songs.id` is a GUID, such as `01a2c29b-57f0-70e7-a45e-52fc643c25c9`, in the database, the API and the addresses (`/song?id=…`). Version 7 is used, which sorts by creation time, so songs are still looked up in the order they arrived.
- Something that is not a GUID gets a normal "not found" message instead of error 500.
- Stations, plays and radio names keep numbers. Numbers over 15 digits are refused with a normal message.
- Measured with 650,000 plays: lifetime stats take 1.2 seconds instead of 1.0. That is within the limit of 2 seconds.

**One clean database schema**

- The app is not deployed yet, so the three migration files become one, with the GUIDs and the number of failed matching attempts. Later changes get new migration files again.
- The data on the owner's computer was moved over once: 5 stations, 319 songs and 340 plays on 2026-12-29, with their matches, spellings and sync history. The app container is stopped for this, which the owner has approved.
- The rows are copied straight from the old database to the new one. There is no CSV file, and no script is added to the project.
- Before the app starts again, the number of rows in each table and the plays per song are compared.
- The old database and its backups were deleted after checking that every station, play, radio ID and sync is in the new database.
- The dev container has no database yet, so there is nothing to move.

**Matching attempts**

- If looking up a song fails unexpectedly, the next song gets its turn.
- The song is tried again after an hour and then after a day. After 3 failed attempts it counts as unmatched: it is listed on the matching page and retried monthly.
- Nothing is shown on the pages. The log gets one line per failure.
- One unreadable track in Spotify's answer is left out, and the other results are still used.
- Rate limits, rejected keys and Spotify being down do not count as failed attempts, as they are not about the song. Otherwise one outage would mark every new song as unmatched.

**Entries dated in the future**

- Entries dated later than the server's time are left for the next sync, without the current tolerance of 10 minutes. A radio clock that runs ahead then no longer causes later songs to be skipped.
- Test: an entry 9 minutes ahead, followed by two normal plays. All three are saved once, in the right order.

**Dashboard after midnight**

- An open dashboard moves to the new day by itself: the month and year titles, the lists and the links. Midnight is that of the app's timezone, `TZ` in `.env`, also in a browser elsewhere.
- The sync time and the warnings in the header are also updated with every refresh.
- A tab that was asleep at midnight catches up when it is opened again.

**`APP_DOMAIN` is optional**

- If it is set, the app only answers at that name. If it is empty, everything works at any address, including `PUBLIC_ACCESS=true`, which currently refuses to start without it.
- It is empty in `.env.example`, so copying the file gives a working app.

**Image versions**

- Every push to `main` that publishes an image gives it two tags: the next version (`0.1`, `0.2`, `0.3` and so on) and `latest`. Both are the same image.
- The number is GitHub's own count of publishing runs, so nothing has to be kept or edited by hand. A build that fails uses up its number.
- Pull requests move to their own workflow, so they do not use up numbers. Both use the same checks.
- The commit is saved in the image as a label, instead of as a tag.
- Renaming the publishing workflow file starts the count again and would replace old versions. Say so in the file.
- `deployment.md`: go back to an older version by its number.

**Session key**

- An empty `session.secret` counts as missing, and a new one is made. The file is written completely before it gets its name, so a crash cannot leave it empty.

**Container limits**

- `docker-compose.yml` removes all extra privileges, makes the file system read-only except `/data` and a temporary folder, and sets a maximum for memory and for the size of the logs.
- Checked with the real container: syncing, matching, the daily backup and the health check still work.

**Left as it is**

- Correcting a match to another version with the same artist and title does not change the track if the song has several radio spellings.
- The image name is in both `docker-compose.yml` and the pipeline.
- The speed of the stats. With generated data, lifetime stats took 1 second for one year and 3 seconds for three years. Story 35 made them faster.
- The GitHub Actions stay at their major version, such as `v4`. The owner decided against pinning them to exact commits.

## 15. Debug page

As the owner, I want to see why something does not work, so that I do not have to search the container's log.

- **Debug** is in the menu under the username. The page and its data need the login.
- Every time Spotify blocks the app, the start, end, reason and the number of requests in the 24 hours before are saved in the database.
- The app remembers after a restart how long Spotify asked to wait.
- An open page updates itself every 10 seconds, without reloading.
- It has two tabs, **Stats** and **System**.
- **Stats** starts with the number of songs: all, matched, to be matched by hand, waiting to be matched, marked as having no match, and with a Spotify link. Below them are the songs that wait for Spotify.
- **Stats** also shows the requests to Spotify and Deezer, and how many songs are pending on Spotify with the most requests they can take. **System** shows Spotify's blocks, failed syncs and gaps, the size of the database and its backups, and the latest log lines.
- It never shows passwords or keys.

**Decided**

- Background searches run at one per second, without a daily maximum. The page shows how many requests led to a block.

## 16. New name and footer

As the owner, I want the product to be called Radio Diary, and a footer that says where the code is and which version is running.

- The name is the same everywhere: the pages, documentation, container, image and GitHub repository.
- Every page, also the login and "Page not found", ends with "Radio Diary · © 2026 · Check it out on nedevski/radio-diary · version 0.1 (29 Dec 2026)".
- The path has the GitHub icon and links to `https://github.com/nedevski/radio-diary`. It replaced "Built by @nedevski" when the repository became public. The year changes by itself.
- The pipeline sets the version, the same as the image's tag, and the date of the build. An image built any other way shows "local build".

**Decided**

- Visitors can see the version too.

## 17. Station logos

As the owner, I want to see the logos of the radio stations, so that I recognise them at a glance.

- The five default stations have a logo with the same square shape, saved in the app and named after the mount.
- The logos are next to the names of the stations on the dashboard, the song list, the song page, Favourites, Match songs and Admin.
- A station without a logo only shows its name.

## 18. Spotify lookups per station

As the owner, I want to leave out stations whose songs are too obscure for Spotify, so that they do not use up its quota.

Not planned yet. Only do this if Spotify blocks the app again.

**The switch**

- Each station has a switch on the admin page, **Look up songs on Spotify**. The list shows which stations have it off.
- It is only about automatic lookups on Spotify, including the monthly retry. Collecting plays, linking to saved songs and matching by hand keep working.
- A song is only skipped if every station that has played it has the switch off.
- Songs that already have a match keep it.
- Skipped songs do not count as waiting. They are on the Match songs page.
- Turning the switch on puts the skipped songs back in the queue.

**Linking to saved songs**

- Skipped songs are compared with the identified songs in the database, also those of other stations. This also works while Spotify blocks the app.
- They are the same song if the cleaned title is the same and an artist is at least 90% similar.
- Example: `MIRO X ELIZABET - ПОГЛЕДЪТ ТИ В МЕН` on Radio City and `МИРО И ЕЛИЗАБЕТ - ПОГЛЕДЪТ ТИ В МЕН.` on BG Radio. Today they are only linked because Spotify gives the same track for both. The same spelling is already linked without Spotify.
- A song that was marked as having no match is not linked again.

**First start**

- `:no-spotify` after a mount in `STATIONS` turns the switch off. BG Radio has it in `.env.example`: `BG Radio:BG_RADIOAAC_L:no-spotify`.
- It only counts on first start, like the rest of `STATIONS`. Existing databases keep the switch on for all stations until the owner changes it.

## 19. Graphs of outside requests

As the owner, I want to see how many requests the app sends to other services, so that I can tell what leads to a block by Spotify.

- The debug page has two small graphs without any controls: the last 24 hours per half hour, and the last 7 days per 6 hours.
- Each bar is split into Spotify and Deezer. Requests to the radio feeds are saved too, but not shown.
- Below each graph is the total, and the total of each service shown. The week also has the average per day and the number of times Spotify blocked the app.
- The database has one row per service and half hour, and keeps 30 days: at most 4,320 rows.

**Decided**

- Each request is counted at once, in the half hour it was sent. Saving the count after each sync would lose it if the app restarts in between, and the bars would depend on `SYNC_INTERVAL_MINUTES`.
- Only requests that were sent count, so not those held back while Spotify blocks the app. Requests for a Spotify token, about one an hour, are left out.
- Until there is a full week of counts, the average is over the days there are.
- Other programs that use the same Spotify key are not counted.

## 20. Deezer while Spotify is blocked

As the owner, I want songs identified by Deezer while Spotify blocks the app, so that a block does not stop the matching, and Spotify's quota goes to the songs that need it most.

**While Spotify cannot be used**

- New songs are looked up on Deezer, and get their ISRC, cover and Deezer ID. The rules are in [requirements.md](requirements.md#while-spotify-cannot-be-used).
- Live versions, remixes and tracks with an odd length are avoided. If there is nothing better, the match is marked as weak.
- Songs matched by hand with Deezer are saved too, and get their Spotify ID later.

**Spotify links on demand**

- When the owner opens or plays a song that has an ISRC but no Spotify ID, the app looks it up in the background and saves it.
- If Spotify cannot be used, playing opens a search for the ISRC on Spotify's site instead.
- Everyone sees that search as the link of such songs, also visitors. Only the owner can play songs in the app, and visitors never cause a lookup.

**When Spotify can be used again**

- First the songs without a match, then the weak ones, and then the missing Spotify IDs, the most played first.
- If two songs turn out to be the same, they are merged, and an open song page moves to the right one.
- The debug page shows how many songs wait for each step.

**Decided**

- The app does not limit its requests to Spotify. Long blocks are fine, and the debug page shows them.
- Deezer's terms have not been checked. The owner accepts this.
- Songs that Spotify did not find are not looked up on Deezer: it found none of 31.

## 21. Match status in the song list

As the owner, I want to see and filter the status of each match in the song list, so that I can find and fix the songs that need me.

- Each play has a dot left of the time, in the colors listed in [requirements.md](requirements.md#pages). Complete songs have none.
- The owner can filter by status, together with station and day. The filter is in the address. Visitors only see the dots, and the server refuses the filter for them.
- Weak matches can be checked with the match button: keep the match, choose another song or mark it as having no match. This applies to all radio spellings of the song.
- A weak match stays weak until Spotify's search by name or the owner confirms it. Matches that lost the mark before this story do not get it back.
- Songs that wait to be looked up have no match button.
- The IDs and their switch are gone from the song list. A **Refresh** button takes their place. The IDs stay on the song page.
- The numbers on the debug page link to the song list with the filter filled in.

## 22. More statuses, and menus for the filters

As the owner, I want to see why a song is waiting, and filters that look the same in every browser.

- Songs that Deezer did not find wait for Spotify, and look different from those that are looked up soon. Neither has a match button.
- A lookup that failed with an error is shown while it is tried again. After the third time, the song has failed and gets a match button. Songs that failed before this story still look as if they were not found.
- The status filter shows the shapes, and the station filter the logos.
- Days are dd/mm/yyyy, and weeks start on Monday. Changed in story 34: they are dd-mm-yyyy.
- The debug page has the number of songs for each status.

## 23. Search in the song list

As the owner or a visitor, I want to find an artist or song by typing a part of its name in Cyrillic or Latin letters, so that I can see when it was played.

- The search field is above the filters on Songs, and works together with station, day and status. The rules are in [requirements.md](requirements.md#searching).
- From two characters, a list below the field suggests up to 2 artists and 6 songs. It can be used with the mouse and the keyboard.
- Choosing an artist or a song shows its plays in the song list. **Enter** without choosing shows the plays of everything that matches the text.
- The search is in the address, so it can be bookmarked and shared.
- The browser waits 250 ms after the last letter, cancels requests that are no longer needed, and remembers the answers until the page is closed.

**Decided**

- Spelling by sound (`куин` for Queen) and typos are not supported. They need a dictionary or give many wrong results.
- The names are compared in Python, without a search table that has to be kept up to date. With 650,000 plays and 20,000 names, suggestions took about 250 ms, and the first search after a start about 900 ms.

## 24. One admin page

As the owner, I want everything about running the app on one page, so that I do not have to choose between Admin and Debug.

- The debug page is now the admin page, at `/admin`. It has the tabs **Stats**, **Stations** and **System**, and opens on Stats.
- **Stations** is the old admin page: the stations, sync health and artist names.
- **Debug** is gone from the menu, and `/debug` does not exist any more. Earlier stories still use the old names.
- Stations does not update itself, so nothing changes while the owner is editing.

## 25. All stations on the home page

As the owner or a visitor, I want the home page to show the songs of all stations, so that I do not have to open them one by one.

- The first tab is **All Stations**, and it is the home page. The other tabs are the stations, as before. Changed later: the tab is called **All**, so that the tabs fit on one line at 1280 pixels.
- It shows the last played songs of all stations, with the logo of the station between the time and the star. The tabs of the stations do not show the logo.
- The top 10s of the month, year and lifetime count the plays on all stations together, and the links open Songs and Stats for all stations.
- All tabs show the last 12 songs, on wide screens in two columns of six with a line between them.
- A station's address is `/station/1`. The old `/?station=1` still opens the station.

## 26. Stats by date, and graphs on the admin page

As the owner, I want one filter that everything on the stats page follows, and the graphs about the app in one place.

- The shortcuts on Stats only fill in the two dates, and everything on the page follows the dates and the station. **Year to date** is new.
- Top songs has 20 songs in two columns of 10. **Load more** adds 20 more below them. Changed in story 31: they are a timeline.
- The graph of plays moves from Stats to the admin page, to the new tab **Graphs**, with the same filters. The graphs of requests to other services move there from the tab Stats, and keep their fixed periods.
- Plays by weekday and hour moves from Stats to the song page, and counts only that song.

**Decided**

- The address has the dates and not the shortcut, so a bookmark does not move forward each day.
- The grid of a song shows the number of plays. An average per hour would be close to zero almost everywhere.
- The filters do not change the graphs of requests, which are not counted per station and are only kept for 30 days.
- Visitors do not see the graph of all plays any more, as the admin page needs the login.

## 27. Larger header on the song page

As the owner or a visitor, I want the song page to start with a large cover and title, so that I see at once which song it is.

- A song's address is `/song/<GUID>`. The old `/song?id=<GUID>` still opens the song, and changes to the new address.
- The cover, title and artist are larger. The cover is up to 250 pixels, the size of the images from Deezer.
- At 1920 × 1080, everything is in one row: the cover, the names with the buttons below them, and the total plays above the last play.
- Match, the star and the info icon are together after the links to other sites, in the same shape but without a color.
- The IDs are behind an info icon, in a tooltip of the app's own. It opens with the mouse, and a click keeps it open. On phones, a tap opens it, where the IDs were hidden before.
- The Spotify, YouTube and Deezer buttons have the colors of their brands, as they are the main buttons for visitors.
- **First played** is gone. The rest of the page stays as it is.

**Decided**

- Changed in story 30: the saved Spotify covers have only 64 pixels. The song page loads the same cover with 300 pixels from Spotify, and uses the small one if that fails. The lists keep the small one.

## 28. Favourites in the user menu

As the owner, I want all my own pages in one menu, so that the header is calmer.

- **Favourites** is the first entry of the menu under the username. The star in the header is gone.
- Every entry of the menu has an icon: Favourites, Match songs, Admin and Log out.

## 29. Clearer home page

As the owner or a visitor, I want the songs to stand out on the home page, so that I can read at once what the stations play.

- The last 16 songs are a list, each with its cover and names in a box, about as high as the top 10 next to it, with larger titles and artists. On wide screens they are a timeline: left and right of a line in turn, with the time of each song on the line. Both sides are symmetrical. The star is with the other buttons, which only show while the mouse is on the song. The icons are closer to the song, as the list is narrower.
- The three top 10s are now one panel, **Most played**, with a switch for the month, year and lifetime. On wide screens it is at the right of the last songs.
- The stations are buttons with their logos instead of large text.
- Titles and artists are always shown in full, on more lines if they are long.

**Decided**

- A grid of large covers was tried and rejected: the title and artist matter most, not the cover.

- Changed later: the stations are centred above the last songs, and **Most played** starts next to them. Both columns are about as high. They have room to breathe, which matters more than fitting without scrolling in a browser on a 1920 × 1080 screen.

## 30. Larger saved covers

As the owner or a visitor, I want every cover to be sharp, so that songs look the same whichever service found them.

- New matches from Spotify save the link to the cover with 300 pixels instead of 64. Deezer's have 250, as before.
- An upgrade of the database changes the saved Spotify links once. They would not change by themselves, as these songs are not looked up again.
- A song from Deezer gets Spotify's cover when it is found there, also if two songs are merged.
- The song page and the lists use the same image.

**Decided**

- Spotify's cover is preferred: of 6 songs on both services, 3 had the cover of a compilation on Deezer.
- The lists load more: about 41 KB for a cover from Spotify instead of 3 KB. A second link with a small image is not worth it, as covers only load when they are near the screen.

## 31. Top songs as a timeline

As the owner or a visitor, I want the top songs on the stats page to look like the home page, so that both are read in the same way.

- The top songs are left and right of a line in turn, with the number of plays on the line. On narrow screens they are one column.
- Each song is a box with the cover, names and buttons inside of it. The boxes are in two shades of gray in turn, down each side.
- The song that the mouse is on has a thin blue outline, on the home page too. Its line and its time or number of plays are blue.
- The numbers of the period are in boxes like on the admin page, above the filters.
- All hover effects of the app fade in 150 ms.

**Decided**

- The rank and the bars are gone from the top songs: the order shows the rank, and the number of plays is on the line.
- Boxes as narrow as the names, like on the home page, were tried and rejected here.

## 32. Music time per station

As the owner or a visitor, I want to see how much of the time each radio plays music, so that I can compare how much they talk and advertise.

- The stats page has a second row of boxes, one for each station, for the chosen days. Each has the logo, name and percentage of music.
- A thin line at the bottom of the box is green for music and red for the rest. Changed in story 34: gray for the rest. The tooltip has the hours.
- The boxes are low, so that the filters and top songs stay near the top of the page.

**Decided**

- The percentage is the length of the songs divided by the time that the app has data for, and not by the whole period. Days before the first play, gaps, and the time since the last sync do not count.
- A song ends when the next one starts, as many overlap by a few seconds.
- The station filter does not change this row, so the stations can always be compared.

## 33. Clearer page names and logo

As the owner or a visitor, I want the names of the pages to say what they show, so that I find my way at once.

- **Stations** is now **Now playing**, and **Songs** is **History**. The addresses stay the same.
- The pages in the header have icons on all screens, not only on phones.
- The logo is larger and bolder.
- On wide screens, the pages are large buttons in the middle of the header, with the current one in blue.
- The last sync is in a rounded frame with a small light. The user menu has the first letter of the username, and Log out is apart from the pages.

## 34. Quicker filters

As the owner or a visitor, I want to change the station and the period with one click, so that I can compare them quickly.

- The boxes of the stations say "90% music", with a gray line for the rest instead of a red one.
- A click on a box shows only that station on the page. Another click on it shows all stations again.
- A chosen station has an X in the list of stations, on every page with that list, which goes back to all stations.
- Arrows next to the dates go to the previous and next period of the same length, such as the week or the 3 months before.
- Dates in the filters are dd-mm-yyyy.
- The boxes of the top songs all have the same height and distance, and the line stays in its place when the station changes. Very long names are cut off, with a tooltip.

**Decided**

- Whole calendar months move by months, so the arrow goes from December to all of November. The year to date goes to the whole year before.
- The next period ends today at the latest, and the arrow is disabled when the period already does.

## 35. Review before the release

As the owner, I want the whole app reviewed after many small changes, so that it is consistent, easy to change and ready to be released.

**Code**

- Large files are split by what they do, and code that existed more than once is shared. Fields of the API that no page used are gone.
- The names of files say what they have: the report on the admin page is no longer called "debug".
- The linter for the pages also finds unused code, and imports that do not exist.

**Pages**

- All pages are built from the same parts, with one set of colors, sizes and corners. See **Look** in [requirements.md](requirements.md#pages).
- The song page, Favourites and the admin page use the same rows, boxes and frames as the other pages. The login and "Page not found" have the header.
- The admin tables are easy to read on phones.
- An automatic check for accessibility finds no problems on any page. Before, it found missing names of links on phones, texts with too little contrast, and tables that the keyboard could not scroll.

**Speed**

Measured with 742,000 plays (a year), 9,000 songs and a month of syncs:

| | Before | After |
|---|---|---|
| Home page | 1.2 s | 0.2 s |
| Stats, a year: numbers and artists | 2.2 s | 0.2 s |
| Stats, a year: music time | Part of the numbers | 0.6 s, by itself |
| Stats, a year: top songs | 0.5 s | 0.1 s |
| Graph of a year | 0.9 s | 0.5 s |
| Favourites | 0.2 s | 0.02 s |

- The answers are the same as before.
- The database gets new indexes on the next start. After a year, they make it about a fifth larger.

**Left as it is**

- Music time reads every play of the period. Saving it per day would be faster, but it is not worth more tables yet.
- The table with the health of the syncs takes 0.4 seconds after a year. Only the owner opens it.

## 36. Artist links

As the owner or a visitor, I want to click the name of an artist, so that I see every play of their songs.

- The name of an artist opens History with a search for it, `/plays?q=<artist>`. The name is in the search field, and all stations and days are shown.
- This works wherever the title of a song is a link, and also for the artist on the song page and in the top artists on the stats page.
- Artists keep their color, and are underlined while the mouse is on them, like titles.
- Songs with several artists have one link, which searches for the name before the first comma: "Shakira, Burna Boy" searches for "Shakira".
- The suggestions of the search, the song that is being matched, and the results to choose from have no artist links.
- On phones, the title and the artist are easy to tap separately.

**Decided**

- Only the UI changes. The text search already finds the spellings of the radio and of Spotify or Deezer, in Cyrillic and Latin letters.
- The search may also find other songs with the same words in the artist or title. "Earth, Wind & Fire" searches for "Earth", which finds too much.
- A song that is not matched yet is missed if the radio calls the artist something completely different, or if a link includes guests written another way, such as "FT.".
- A table of artists with their own GUIDs, and separate links for guests, are not worth it for now. One function makes the address, so that this can change later.

## 37. Image on GitHub

As the owner, I want the image next to the code on GitHub, so that publishing needs no other account or password.

- A push to `main` publishes the image to `ghcr.io/nedevski/radio-diary`, as `latest` and as the next version. The first version there is `1.0`.
- The pipeline logs in with the token that GitHub gives to every run.
- `docker-compose.yml` uses the new image. The settings and the data stay the same.
- Nothing new is published to Docker Hub. The owner deletes the old images there.

## 38. Previews of shared links

As the owner, I want a link to the site to show an image and a description on Facebook, so that people see what it is.

- Every page has the title, description and image for the preview in its HTML, also the login page.
- The image is the same as the social preview of the GitHub repository. It is in `app/static/social.png`.
- The slogan is "What's Bulgaria listening to?", on that image and on the banner of the README. Both are in Bulgarian since story 40.
- The image needs `APP_DOMAIN`. Without it, the preview only has text.

**Decided**

- All pages share one image and description. A preview with the name and cover of a song is not planned for now.

## 39. Visitor statistics with Umami

As the owner, I want to count visitors with my own Umami, so that I see how many people use the site and which pages they open.

- `UMAMI_SCRIPT_URL` and `UMAMI_WEBSITE_ID` in `.env` turn it on. Both are empty by default, and then nothing changes.
- The app stops with a clear message if only one is set, or if one is not valid.
- The pages that visitors can open have the script, also the login page. The "not found" page does not.
- The browser may only load scripts from, and send data to, the app and that Umami.

**Decided**

- The owner is not counted while logged in.
- The part of an address after the `?` is not sent. Every change of a filter would count as a new page view, and it can have the text of a search.

## 40. Bulgarian and English

As a visitor or the owner, I want the app in Bulgarian or English, so that Bulgarian listeners can use it in their own language.

- Every page is translated, also the login and admin pages, with the messages, dates, numbers and plurals.
- Bulgarian is the default. A button in the header with a flag changes the language, and a cookie remembers it for a year.
- The app is called "Радио Дневник" in Bulgarian and "Radio Diary" in English.
- The README, its images and the previews of shared links are in Bulgarian.
- A test fails if a text has no translation.

**Decided**

- The language of the browser is ignored.
- The code stays in English, and the English texts are the keys of the dictionary.
- Previews of shared links are only in Bulgarian. The language is not in the address, so there is one link for everyone.
- The address of the repository, the name of the image and the documents in `docs` stay as they are.
- The footer only has the link to the repository, without "Check it out on".

## 41. Stats for today

As a visitor or the owner, I want a button for today in the filters, so that I see what is played today with one click.

- "Today" is the first shortcut on Stats and above the graph of all plays on the admin page. Phones show it as 1D.
- It fills in today for both dates. The arrows then move by a day.
- The filters stay on one row at 1280 pixels.

**Decided**

- Today is compared with the whole day before it, like every other period. Until the evening, it usually has fewer plays.

## 42. Player that plays

As the owner, I want a song to play when I press it, on every screen, so that I do not have to press twice or look for the player.

- Playing a song starts it, without a second click in Spotify's player.
- Pressing the song in the player again does not start it from the beginning. It goes on if it was paused.
- Another song changes what is in the player, which stays open. If the Spotify ID has to be looked up, the last song pressed plays.
- Songs in the player add no steps for the browser's Back button. Closing it returns the keyboard to where it was.
- The player is inside the window from 320 pixels, above the links to the pages on phones, and below open menus. The end of a page can be scrolled above it.
- No page scrolls sideways from 320 pixels. The header was too wide just above 640 and 900 pixels in Bulgarian, and so were the dates on Stats on phones.

**Decided**

- The app sends the messages of Spotify's own script itself, and does not load that script. If Spotify changes them, the button in its player still works.
- Without a login to Spotify in the browser, its player only has a preview of 30 seconds.

## 43. Timeline on smaller screens

As a visitor or the owner, I want the last songs to be left and right of a line at 1280 × 720 too, so that the home page looks the same as on a large screen.

- The home page has two sides from about 1000 pixels, at the same width as Stats.
- Next to the top 10, up to 1599 pixels, long names take more lines and the buttons are below each other.
- All 16 songs show at every width.

**Decided**

- The last songs may be higher than the top 10 next to them.
- The home page has no stars. Favourites are chosen on the page of a song, in History and on Stats.

## 44. Spotify block and one station on Match songs

As the owner, I want to see on Match songs how long Spotify is blocked, and to choose one station with a click, so that I know why suggestions are missing and can work through one station at a time.

**Spotify block**

- While Spotify is blocked, a notice between the stations and the open song says until when: "Spotify is blocked until 2 Jan 2027, 14:30. Suggestions are only from Deezer." It always has the date and the time, rounded up to the minute.
- The notice also appears if the block starts while the page is open. It goes away when the block ends, and the songs after the open one then get suggestions from Spotify too.
- It replaces "Spotify asked to wait 68967 seconds" above the suggestions. The picker on other pages shows the same notice.
- A Spotify link that is pasted during a block says that it cannot be looked up until then, instead of "Nothing found".
- No request is sent to Spotify during a block, also not for a token, after a restart, or for anything done by hand. The client already refuses them. New tests cover each way to reach it: suggestions, a pasted link, confirming a song from Spotify or Deezer, opening or playing a song, and the background lookups.

**Stations**

- The stations look and work like those on the home page: the same tabs, with "All" first, and the chosen one in blue. Each also has its number of songs.
- Clicking a station shows only its songs. "All" shows every station again. One station is chosen at a time.
- The chosen station is in the address, `/match?station=1`, like the filters of the other pages. Without it, all stations are shown.
- With a station chosen, a song is listed if that station plays it, also if another one plays it more. The number of plays is for that station.

**Technical notes**

- The tabs of the home page move to a shared `stationTabs()`, and their styles from `pages.css` to `components.css`. The home page does not change. The `toggle` styles are removed.
- `GET /api/admin/unmatched` gets `station` instead of `hide`, and the number of all songs for "All". The suggestions and the status of the app also return when the block ends. An open page checks it every minute.
- No new settings and no change to the database. The block is already in `spotify_blocks`.
- `requirements.md` and `design.md` change with the code, and the new texts get a Bulgarian translation.

**Decided**

- The notice always has the date and the time.
- The browser no longer remembers hidden stations, which was added in story 12 to keep BG Radio out of the way. "All" includes it again.

## 45. New login page

As the owner, I want a modern login page with the logo, name and slogan, so that the first page I see looks like the rest of the app.

**Splash image**

- A new, more vertical version of the banner: the blue icon on top, the name below it, and the slogan under the name, all centred.
- It has a transparent background, and light text for a dark page. It is an SVG, so it is sharp on every screen, with the letters of Onest as shapes.
- There is one in Bulgarian and one in English. The page shows the one for its language.

**Page**

- A photo of a mixing console in a dark studio fills the whole window, darkened so that it stays in the background.
- In the middle is one slightly transparent dark box with round corners. It has the splash image on the left, a vertical line, and the form on the right. Up to 640 pixels, the image is above the form, with the line between them.
- The form has the username, the password and one wide button. Errors are in the box, above the fields.
- The header is transparent, and only has the button for the language. The logo is not shown twice. The splash image opens the home page instead.
- The footer stays at the bottom, in light text on the photo.
- The page is always dark, also if the device uses light colors.
- Everything fits without scrolling at 1280 x 720 and 390 x 844, also with an error. Smaller windows and phones on their side can scroll, and the photo stays in place.

**Does not change**

- Logging in, the lock after wrong attempts, the page that opens afterwards, and password managers.

**Technical notes**

- The photo is ["Audio mixing console in dark studio"](https://unsplash.com/photos/gray-and-black-audio-mixer-macro-shot-9Thbhn-hbsk) from Unsplash. It is by freestocks and free to use under the Unsplash License, as noted in `studio.LICENSE.txt`.
- It is served by the app as WebP, in a large and a small size, at most about 200 and 80 KB. No request goes to Unsplash, and the security headers stay the same. Only the login page loads it.
- The login page has its own short list of dark colors in `base.css`. `light-dark()` would be shorter, but the graphs read the variables as text and cannot use it.
- No new settings, no change to the database, and no new library in the app.
- `requirements.md` and `design.md` change with the code. Tests check the image for each language.

**Decided**

- The image and the form are next to each other. The owner also tried the image above and below the form.
- The page is always dark, also on a device with light colors.
- The banner of the README and the preview of shared links stay as they are. The new image is only for the login page.

## 46. Wider songs on the home page

As the owner, I want the boxes of the last songs to be wider, so that long names have more room.

- The home page has no match buttons, also not in the top 10. Songs are matched from the other pages.
- The Spotify and YouTube buttons of a song are below each other, at every width that shows them.
- The timeline takes the same space as before. Each box is as wide as its names, and can fill its side except for the two buttons.
- Phones have no buttons next to the songs, so all boxes reach the edge.
- Stats and the other lists do not change.

## 47. Colored Spotify and YouTube icons

As the owner, I want to see from the icon if a song is matched, so that I do not have to open its page.

- The Spotify icon replaces the magnifying glass in all lists and on the song page.
- It is green if the song is matched, also if only its ISRC is known. It is gray if the link only searches for the name.
- Matched songs that Spotify does not have keep the link to Deezer.
- The YouTube icon is red.
- On the home page, with a mouse, the icons still only show for the song it is on.

## 48. Dark pages only

As the owner, I want the pages to be dark for everyone, so that there is one look to maintain.

- All pages are dark, also on a device with light colors. So is the bar of the browser on phones.
- The dark pages do not change. The light colors are removed.

## 49. Notes behind the pages

As the owner, I want faint musical notes behind the pages, so that it looks like a site about music.

- The notes are white at a very low opacity, so that they do not distract. All texts stay readable.
- They fill the window at every size, and stay in place while the page scrolls.
- All pages have them, except the login, which has its own photo.
- The image is ["Musical notes background"](https://openclipart.org/detail/301890/musical-notes-background) from Openclipart. It is in the public domain, as noted in `notes.LICENSE.txt`. The app serves it itself, as an SVG of about 180 KB.

## 50. Fancier page for a wrong address

As a visitor, I want the page for an address that does not exist to be a bit of fun, so that a wrong link is less annoying.

- It shows a drawn radio with a face. Its needle is stuck on 404, after the end of the dial, and it looks confused.
- With the mouse or the keyboard on the link to the home page, the radio finds a station and smiles.
- It still says "Page not found", in both languages, with status 404. The header has the same links as before.
- It stands still for people who turned off movement on their device.
- It needs no script and no image file. The drawing is in the page and uses the colors of the app.
