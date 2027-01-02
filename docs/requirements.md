# Requirements

Radio Diary, or "Радио Дневник" in Bulgarian, is an app that records what Bulgarian radio stations play, links the songs to Spotify (or Deezer, while Spotify cannot be used) and shows play statistics. It is a personal project: one user. It is private by default, and can be opened to the internet for anyone to look at.

The work is split into stories in [stories.md](stories.md). Local setup is in [development.md](development.md) and installation in [deployment.md](deployment.md).

## Stack and hosting

- Python + FastAPI, SQLite, plain HTML/CSS/JS and Chart.js. No React, no front-end build step. Chart.js is served by the app, not from a CDN.
- One Docker container on Unraid, with one HTTP port and one `/data` volume.
- The app stays out of the reverse proxy's way: plain HTTP, relative links and redirects, no knowledge of certificates. It only knows its domain name (`APP_DOMAIN`) to refuse others and for the image in previews of shared links, and works at any address without it.
- Anything that does not need to change while the app runs is an env var. `.env.example` is the full list.
- One login, set by env vars. There is no users table. Only sessions that were logged out are saved, so that their cookies stop working.
- Production is opened over HTTPS on its own subdomain, development over `http://localhost`. The login cookie works on both and is marked secure when the request came in over HTTPS.
- The app is one process. The sync and the song lookups are two background threads inside it, so they can never run twice.
- The image is public, so it must never contain keys, passwords or data.

## Collecting plays

Source: one request per station, no key needed.

```
https://np.tritondigital.com/public/nowplaying?mountName=<MOUNT>&numberToFetch=50&eventType=track
```

What we know about the feed (checked 2026-12-29):

- It returns at most 50 entries, which covered 83 to 133 minutes depending on the station. Paging and start-time parameters had no effect.
- Each entry has artist, title, duration and start time in milliseconds (`cue_time_start`). The radio's song ID (`program_id`) is often missing: 24 of 26 songs on Radio City had none.
- Most plays appear twice or more, with a newer timestamp each time.
- Text is UTF-8 and often Cyrillic.
- We found no public documentation for it, so it can change without notice.

Rules:

- Sync on startup, then every 30 minutes (configurable). Hourly is too risky: one missed run would lose songs.
- Process entries oldest first, in one database transaction per station:
  1. Skip entries at or before the station's `last_entry_at`.
  2. If the song is the same as the station's latest play, it is the same play. Keep the original start time. This applies however far apart the entries are.
  3. Otherwise save a new play.
  4. Move `last_entry_at` forward, also for repeats.
- Compare songs, not radio IDs. A new ID for a known song is saved next to the old one.
- If the oldest entry in the feed is newer than `last_entry_at`, songs may have been missed. Log a gap.
- One failing station must not stop the others.
- Ignore entries without an artist or title. Leave entries dated in the future for the next sync, because saving them would skip the songs before them.

## Identifying songs

The ISRC is the official ID. It identifies a recording, so it is optional and the app uses its own song ID internally.

1. Reuse a known artist + title, then a known radio ID for that station. A radio ID only counts if the artist or title is also similar, in case the station reuses IDs.
2. Otherwise search Spotify with the radio's spelling.
3. If that fails, search again with only the main artist, in Latin letters.
4. Accept the result with the most similar artist and title. From 90% it is accepted. From 85% it also has to be within 15 seconds of the length on the radio: "Be With U" is "Be With You" (88%, 2 seconds apart), but "Jealousy" is not "Jealous Guy" (89%, 31 seconds apart). On 128 real songs, the first wrong match appeared at 65%.
5. If nothing matches, leave the ISRC empty and retry monthly. The song and its plays still count.

- A different version or length still counts as the same song. The usual version is preferred: each sign of another one costs a track 5 points of similarity. The signs are a title like "(Live)" or "(Dub Mix)" that the radio does not mention, a live album, and a length more than 15 seconds below or 60 seconds above that on the radio.
- Before comparing: lowercase, remove punctuation and accents, convert Cyrillic to Latin, ignore "The" at the start and text in brackets, and split joint artists (`/`, `,`, `&`, `x`, `FT.`, `И`).
- Unidentified songs can be matched by hand: the app suggests tracks from Spotify and Deezer, and the owner selects one and confirms it. A Spotify link also works. The match applies to all radio spellings of the song.
- A Deezer track is saved as the Spotify track with the same ISRC. If Spotify does not have it or cannot answer, the song keeps its Deezer ID and counts as identified. A missing Spotify ID is added later.
- A song can be marked as having no match, for jingles and shows. It is not looked up again.
- A wrong match can be corrected the same way, or removed, for one radio spelling at a time, except for weak matches. The app never replaces a match that was set by hand.
- Artist aliases cover names that similarity cannot match, such as `ЕЛ ЗЕТ` and `LZ`.
- Two radio spellings are the same song if they resolve to the same ISRC, the same Spotify or Deezer track, or the same artist and title there. The ISRC alone is not enough, because Spotify often lists several for one song.
- No AI. Automatic matches need no approval.
- Be gentle with Spotify: one search per second at most, and each song looked up once. Spotify also has a quota for the whole developer account, without published numbers: about 600 to 780 searches in one day led to a wait of 19 hours. Wait as long as `Retry-After` says, also after a restart. Until then nothing is sent to Spotify, also not for what the owner does by hand.
- There is no limit of the app's own on Spotify's quota. It is used until Spotify asks to wait.
- The queue is the songs with the status `pending`. They leave it once they are identified, or Spotify does not find them.
- If the key is rejected, show a warning and keep the songs queued. Do not mark them as unmatched.
- If looking up a song fails for another reason, the next song gets its turn. Try again after an hour and then a day. After the third failure it counts as failed, and gets the same three attempts a month later. The song list shows both.

Measured on 128 songs: the first search matched 109 exactly. About 119 are expected with steps 3 and 4.

### While Spotify cannot be used

Deezer is used if Spotify asks to wait for more than five minutes, does not answer three times in a row, or if its keys are missing or rejected.

- Each new song is looked up on Deezer once, one song per second. It gets its ISRC, Deezer ID and cover, and counts as identified.
- Besides the usual searches, there is one with the artist in Latin and the title in Cyrillic letters, as in "Grafa - Утре отново". Deezer has many Bulgarian songs that way.
- A match is weak if its similarity is below 90% or it has a sign of another version.
- It stays weak until Spotify's search by name finds a match, or the owner confirms it. Finding the same ISRC on Spotify adds the link, but does not confirm it. Neither does an answer that Spotify does not have the song.
- Matching a weak song by hand, or marking it as having no match, applies to all its radio spellings, because the whole match is uncertain.
- Songs that Deezer does not find keep waiting for Spotify.

When Spotify can be used again, this is the order:

1. Songs the owner opens or plays, at once
2. New songs and those that Deezer did not find, then the monthly retries
3. Weak matches, with a full search that may replace the match from Deezer
4. Songs that only lack the Spotify ID, the most played first, with one search for the ISRC

If Spotify does not have the ISRC, the song keeps its match and is tried again in a month.

Measured on 330 radio spellings that Spotify had matched: Deezer found 321, of which 248 with the same ISRC. 2 were another version, and both were marked as weak. Without the version checks and the extra search, it was 17 of 308. Of the 31 songs that Spotify did not find, Deezer found none.

**Covers.** Only the link is saved, and browsers load the image from Spotify or Deezer. It has 300 pixels on Spotify and 250 on Deezer, for the lists and the song page. Spotify's cover replaces Deezer's when the song is found there, because Deezer's is often the one of a compilation. The link comes with the song, so covers need no requests of their own.

## Database

`plays → radio_names → songs` separates what the radio called a song from the song itself. Fixing a wrong match means repointing one name. Play history is never edited.

```sql
stations
  id, mount UNIQUE, name, sort_order, active,
  deleted_at NULL,
  last_entry_at NULL       -- last processed feed timestamp

songs
  id,                      -- a GUID (version 7), which sorts by creation time
  artist, title,           -- the spelling of Spotify or Deezer once matched
  main_artist,             -- plays with guests count under this artist
  artist_key, title_key,   -- cleaned, for comparing
  isrc UNIQUE NULL, spotify_id NULL, cover_url NULL,
  deezer_id NULL,          -- for matches from Deezer
  weak,                    -- a match from Deezer that may be another version, until confirmed
  deezer_checked_at NULL,  -- when Deezer did not find it
  match_status,            -- pending | matched | unmatched | manual
  match_score NULL, next_lookup_at NULL,
  failed_lookups,          -- failed attempts in a row
  favorited_at NULL, created_at

radio_names                -- each spelling a station uses
  id, song_id -> songs, artist_raw, title_raw,
  match_key UNIQUE         -- cleaned artist + title, in Latin letters

station_song_ids           -- the radio's own IDs, e.g. D336
  station_id -> stations, radio_id, radio_name_id -> radio_names
  PRIMARY KEY (station_id, radio_id)

plays
  id, station_id -> stations, radio_name_id -> radio_names,
  radio_id NULL,           -- the ID this play came with
  started_at,              -- UTC, milliseconds
  local_date, local_hour,  -- in the configured timezone
  duration_s
  UNIQUE (station_id, started_at)
  INDEX (started_at)
  -- These have all that is needed to count plays, so the table itself is not read:
  INDEX (station_id, local_date, radio_name_id, started_at)
  INDEX (local_date, radio_name_id, station_id, started_at)
  INDEX (radio_name_id, started_at, station_id, local_date)

artist_aliases
  artist_key PRIMARY KEY, radio_artist, search_artist

sync_runs
  id, station_id -> stations, ran_at, ok, new_plays,
  gap_from NULL, gap_to NULL, error NULL

spotify_blocks             -- each time Spotify asked to wait; the latest is kept to after a restart
  id, client_id, started_at, ends_at, reason NULL, requests NULL   -- in the 24 hours before

external_requests          -- requests to Spotify, Deezer and the radio feeds, for 30 days
  started_at, service, requests   -- per half hour
  PRIMARY KEY (started_at, service)

ended_sessions             -- logged out, so a copied cookie stops working
  id PRIMARY KEY, expires_at   -- UTC, seconds; removed on startup once expired
```

Expect about 650,000 to 750,000 plays a year with five stations. With a year of plays, every page should show its numbers within two seconds. The slowest one takes about half a second (see [story 35](stories.md#35-review-before-the-release)).

- Schema changes are numbered SQL files in `app/migrations`, applied on startup. The database version is kept in `PRAGMA user_version`.
- The database is copied to `/data/backups` before a schema change, and once a day. The newest 14 daily copies are kept.
- Changing the timezone does not change the local date of plays already saved.

## Stations

- `STATIONS` fills the list on first start only, when the table is empty. After that the admin page is in charge.
- Deleting a station stops the sync and hides it but keeps its history. Adding the same mount again restores it.
- "All stations" includes paused stations but not deleted ones.
- The default stations have a logo in `app/static/logos`, named after the mount, such as `RADIO_1AAC_L.svg`. They are square SVG files from the stations' own websites. A new file there is used after a restart. Stations without a file only show their name.
- The logo is next to the station's name on all pages, except in warnings, the totals of a song and the tab System of the admin page.

## Access

- Every address needs the login unless it is on the list in `app/access.py`. The server decides this before a request reaches the app. The pages also leave out what a visitor cannot use.
- With `PUBLIC_ACCESS=true`, visitors can read Now playing, History, Stats and the song page, and follow links to other sites. Matching, favourites, playing in the app, and the admin page stay with the owner.
- Answers to visitors leave out the username, favourites, station mounts, and sync and Spotify problems. The address of a logo does contain the mount, but only for stations that come with the app, whose mounts are public anyway. Answers are cached for a minute.
- After 5 wrong logins in a row, from any address, nobody can log in for 30 minutes. Browsers that are already logged in and the public pages keep working. A successful login resets the count.
- Visitors can make 120 requests a minute per address. Each address gets one new answer at a time, and at most four visitors use the database at once. Cached answers never wait. The owner has no limits once logged in.
- With `APP_DOMAIN`, the app only answers requests for that domain name, except for Docker's own health check. It is optional.
- Addresses that do not exist give a "not found" page, with and without the login.
- `X-Forwarded-For` only counts if it comes from a private address, where the reverse proxy is.
- Changes sent by a page of another site are refused, and so are requests over 64 KB.
- Search engines are asked not to list the site.
- Links that are shared on Facebook and similar sites show a preview with the title of the page, a description and `app/static/social.png`. They are always in Bulgarian, as other sites do not know which language was chosen. All pages have the same image and description. Without `APP_DOMAIN`, there is no image, because its whole address is not known.
- With `UMAMI_SCRIPT_URL` and `UMAMI_WEBSITE_ID`, the pages load the script of the owner's own Umami, which counts visitors. The owner is not counted while logged in. Addresses are sent without the part after the `?`, so changing a filter is not a new visit and searches stay private. Without these settings, nothing is loaded from Umami or sent to it.

## Pages

| Page | Address |
|---|---|
| Now playing | `/` for all stations, `/station/1` for one |
| History | `/plays?station=1&day=2026-12-29`, also `&q=grafa`, `&artist=grafa` or `&song=<GUID>`, and `&status=review` when logged in |
| Stats | `/stats?station=1&from=2026-12-01&to=2026-12-30` |
| Song | `/song/<GUID>` |
| Favourites, login only | `/favourites` |
| Match songs, login only | `/match` |
| Admin, login only | `/admin`, `/admin?tab=graphs`, `/admin?tab=stations`, `/admin?tab=system` |
| Login | `/login` |
| Health check, no login | `/health` |

The header has the logo and the pages **Now playing**, **History** and **Stats**, each with an icon. They are buttons in the middle, with the current page in blue. Under 1200 pixels, they are smaller and next to the logo. On phones, they are in a bar at the bottom. The login page only has the button for the language in its header.

**Screen sizes.** The layout depends on the width of the browser window:

| Width in pixels | Layout |
|---|---|
| Up to 640 (phones) | One column, with the pages in a bar at the bottom. Tables show each row as a block, except the plays of a song and the numbers of a graph |
| 641 to 900 (tablets) | The desktop layout, with only the logo and the first letter of the user in the header, and fewer boxes next to each other |
| 901 to 1199 | The desktop layout, with the top 10 of the home page in two columns below the last songs. From about 1000, the last songs are a timeline |
| 1200 to 1399 (such as 1280 × 720) | The same, with the top 10 next to the last songs |
| 1400 to 1920 (such as 1920 × 1080) | The same, with the lists on Match songs in two columns |
| Above 1920 (such as 2560 × 1440 or 4K) | The same, 1920 wide and centred |

No page may scroll sideways as a whole. A wide table may scroll on its own.

**Look.** All pages use the same parts. They are always dark, whatever the setting of the device is. The details are in [design.md](design.md).

- Very faint musical notes fill the window behind every page, and stay in place while it scrolls. Only the login has a photo instead.
- Every page starts with its title, with something small at its right and its filters or tabs below. The home page and the song page have no such title.
- Numbers are in gray boxes. Graphs, tables and the grid of hours are in frames.
- Blue means selected: the current page, station and tab, and a chosen option. The main button of a form is white.
- Buttons, fields and covers have the same corners everywhere, and so do boxes and frames. Buttons are 38 pixels high, and 44 for fingers.
- All buttons, menus and lists work with the keyboard. Texts have enough contrast (WCAG AA), and colors never have a meaning on their own, except for the dots of the status, which have a tooltip.
- Devices that ask for less motion get none.

The right side of the header has the last sync, and a menu under the username with Favourites, Match songs, Admin and Log out, each with an icon. Visitors only see the last sync and **Log in**.

Page data comes from `/api/...` as JSON. Every page shows the owner a warning when syncing fails or Spotify rejects the keys. The container is unhealthy after two hours without a successful sync.

**Song rows.** The same everywhere: time or rank, star, song (with the station's logo before the time on the home page), then match, Spotify and YouTube. Without a Spotify ID, the Spotify link is a search for the ISRC on its site, also for visitors, or a link to Deezer if Spotify does not have the song, or a search for the name. The Spotify icon is green if the song is matched and Spotify may have it, and gray if the link only searches for the name. The YouTube icon is red. Each icon has its own column, which stays empty if the icon is missing. In the top songs on Stats, the star is after YouTube instead. The home page has no stars and no match buttons, and its top 10 has no buttons at all. Songs are matched from History, Stats, the song page or Match songs. Phones hide the links to other sites, and give the empty match column to the title. The title opens the song page. The artist opens History with a search for the name. With several artists, it searches for the first one, before the first comma.

**Now playing.** The dashboard. The home page is for all stations, in the tab **All**. After it is a tab for each station, in the admin order. The tabs are centred above the last songs, and the current one is blue. On phones, they are one line that can be swiped. Shows the last 16 songs, linking to the song list with that station and today filled in. The cover, title and artist of each are in a box, in the lighter of the two grays of the top songs on Stats, with the time and the buttons outside of it. The buttons, Spotify and YouTube, are below each other. The box is as wide as its names, up to all the space that the buttons leave. On phones, all boxes are equally wide. Their titles and artists are larger than in other lists. With a mouse, the buttons of a song only show while it is on that song. On touch screens they always show. From about 1000 pixels they are a timeline: the songs alternate between the left and right of a line, each half a song lower than the one before. The left side is a mirror image of the right one, with the buttons at the outer side of the boxes. From 1200 to 1599 pixels, next to the top 10, the names are a little smaller and take more lines. The songs may then be higher than the top 10. The time of each song is on the line and connected to the song. It is gray, and turns blue while the mouse is on the song, which also gets a thin blue outline. Only the tab All has the logo of the station, always left of the hour, with its name as a tooltip, or a radio icon if it has no logo. An open dashboard refreshes every five minutes and when a new day starts in the configured timezone. **Most played** is a panel at the right, over the full height from the tabs to the last song, or below the last songs on screens under 1200 pixels. It has the top 10 of this calendar month, this calendar year or lifetime, one at a time, linking to stats with the station and period filled in. The chosen period stays the same on the other stations until the browser tab is closed. Long titles and artists are never cut off, but take more lines. For all stations, the plays of a song on each station are added up. An address of a station that does not exist opens the home page, and the old addresses such as `/?station=1` open the station.

**History.** The song list. A [search field](#searching), optional station and day filters, and for the owner a status filter. Shows 100 plays, newest first, with a **Load more** button for the next 100. If a day is set, it only loads from that day. Each row shows the status of the match, time, song, station and play links. The station and the links are at the right edge. The list never scrolls sideways. **Refresh**, at the right of the filters, loads the list again from the newest play and keeps the filters. Songs without a match get Spotify and YouTube search links.

The status is a small shape left of the time, with its meaning as a tooltip. The filter shows the shapes too. Visitors see the shapes in the list, but cannot filter by them. A song has one status:

| Shape | Status | In the address |
|---|---|---|
| None | Complete: matched, with a Spotify ID | `complete` |
| Gray dot | Will be looked up soon | `waiting` |
| Gray circle, not filled | Not found on Deezer, waiting for Spotify | `waiting_spotify` |
| White dot | The lookup failed with an error, and will be tried again | `error` |
| Red triangle | The lookup failed three times, to be matched by hand | `failed` |
| Yellow dot | Not found, to be matched by hand | `review` |
| Purple dot | Weak match, to be checked by hand | `weak` |
| Light blue dot | Matched, but not looked up on Spotify yet | `no_link` |
| Dark blue dot | Matched, but Spotify does not have it | `not_on_spotify` |
| Red dot | Marked by hand as having no match | `no_match` |

If a matched song has no Spotify ID because of an error, only its tooltip says so. In all lists, only failed, yellow and purple songs have the match button. The shape changes right after matching. The row stays until the list is loaded again.

**Stats.** Station filter and from/to dates (no times). Everything on the page is about these days and that station:

- The number of plays, different songs and artists, compared with the previous period of the same length, or "No earlier data". They are in boxes above the filters.
- Below them, a low box for each station with its logo, name and how much of the time it played music, such as "90% music", and as a line in green (music) and gray (the rest). The tooltip has the hours. All stations are always shown, so that they can be compared: only the days change these boxes, not the station filter. A click on a box sets the station filter to it, and another click clears it. The chosen one is blue.
- Top songs: 20, with the most played first. Each is a box with everything inside of it, in two shades of gray in turn. On wide screens they are a timeline like on the home page, with the number of plays on the line instead of the time. The boxes are as wide as their side and all have the same height, so that the list does not jump when the station changes. A title has up to two lines and the artists one. The rest is cut off, with the full names as a tooltip. The buttons always show. On narrow screens they are one column, with the number of plays inside the box. The mouse has the same effect as on the home page. **Load more** adds the next 20 below them, in the same way.
- Top artists, each with a link to a search in History, and songs heard for the first time (hidden for the first 30 days of data, when everything is new).

Shortcuts only fill in the two dates: today, week, month, 3 months, 6 months and year count back from today, year to date starts on 1 January, and lifetime starts on the first day with plays of the chosen station. The address has the dates, so a bookmark always shows the same days. Old addresses with the name of a shortcut still work. The arrows next to the dates go to the previous or next period of the same length: today moves by a day, a week by 7 days, whole calendar months by months, and the year to date by a year. The next one is never after today. Lifetime has no previous one. Without dates, the page shows the last month.

**Music time.** The time that a station played songs, out of all the time in the period that the app knows about:

- A song counts for its length in the feed, but only until the next song starts. Songs overlap or are cut short. A song without a length does not count.
- The time starts at the first play of the station and ends at its last successful sync. Gaps do not count, except for the song before them. Otherwise a month with one day of data would have almost no music.
- A song across midnight counts for both days. A station without data in the period has a dash and a gray line.

**Song page.** At the top, in one row on wide screens: the cover (up to 250 pixels), title and artist, which opens a search in History, with the buttons below them, then the total plays with the count for each station above the last play. After the links to other sites, the buttons have Match if the song needs it, the star and the info icon, together and in the same shape. The Spotify, YouTube and Deezer buttons have the colors of their brands. Up to 900 pixels, the numbers are below. The info icon shows the ISRC and the Spotify or Deezer ID while the mouse is on it. A click keeps them open, until another click or **Escape**. Old addresses, `/song?id=<GUID>`, still work. Below, from top to bottom:

1. A graph of the plays
2. A grid with the number of plays by weekday and hour, for the song's lifetime and all stations. Hours without plays are empty squares
3. The radio spellings of the song, each with a way for the owner to correct its match
4. Every play, with date, time and station

Opening the page as the owner looks up a missing Spotify ID in the background. So does playing a song anywhere. Spotify's player opens at the bottom of the page and starts by itself, unless the browser does not allow that. Playing the same song again goes on where it was, and another song takes its place. If several are pressed while an ID is looked up, the last one plays. The player closes when another page is opened. If Spotify cannot be used, playing opens the search for the ISRC in a new tab.

**Favourites.** Saved songs, the latest played first, with the number of plays, and when and where each was last played.

**Width.** Pages use the full width of the screen, up to 1920 pixels. The song list is at most 1280 wide and centred, below a header of the usual width. In lists with two columns, the order goes down the left column, and then continues in the right one.

**Language.** The pages are in Bulgarian or English. Bulgarian is the default, and the language of the browser makes no difference. A button in the header, also on the login page, has the flag and short name of the other language. It opens the same page with the same filters. The choice is kept in a cookie for a year, and addresses are the same in both languages.

- Dates and numbers follow the language, except for the days in the filters. The short periods on phones, such as 1D, 1W and YTD, are the same in both.
- The names of artists, songs and stations are not translated, and neither are the log lines and the "mount" of a station.
- In Bulgarian, the app is called "Радио Дневник" and its slogan is "Какво слуша България?"

**Page not found.** For an address that does not exist. A drawn radio with a confused face, its needle stuck on 404, says that there is only static here, with a link to the home page. While the mouse or the keyboard is on the link, the radio finds a station and smiles.

**Login.** One box, with the logo, name and slogan on the left, a line, and the form on the right. On phones, the form is below. The logo, name and slogan are one image, in the language of the page, which opens the home page. Behind the box is a dark photo of a mixing console, which the app serves itself.

**Footer.** On every page, also the login: "Radio Diary · © 2026 · nedevski/radio-diary · version 1.0 (30 Dec 2026)", with the GitHub icon and a link to the repository. The year is always the current one. The version and the day it was built are set by the pipeline. Other builds show "local build".

**Admin.** It has four tabs, and the address remembers which one is open:

- **Stats**: the number of songs: all, matched (on Spotify or Deezer), and with a Spotify link. Then the number for each status of the song list, except complete. Those with songs link to the song list with that filter. They count songs, while the list shows every play, and leaves out deleted stations. Then the status of Spotify, what is pending there, and the requests to Spotify and Deezer in the last 24 hours. Pending are the songs that Spotify would be asked about now: those without a match, weak matches and missing links, but not those whose next attempt is later. Each takes at least one request, and the tile shows the most they can take: two for a search by name, one for a link, three for a weak match.
- **Graphs**: the plays of all songs, with the same filters as Stats, which are remembered in the address. Then the requests to Spotify and Deezer in the last 24 hours (per half hour) and the last 7 days (per 6 hours), with totals below them. The filters do not change these.
- **Stations**: add, edit, reorder, pause, delete and test stations. Sync health. Artist aliases.
- **System**: how long the app has been running and since when, database and backup sizes, and versions. Then Spotify's blocks, failed syncs and gaps, and the latest 200 log lines, at first only the warnings and errors. The log lines are kept in memory, so they start again with the app.

Stats, System and the graphs of requests update themselves every 10 seconds while the page is visible, without reloading: the tab, scroll position, open details and the log filter stay as they are. If an update fails, the old data stays, with the time of the last update. The graph of plays is updated by its filters and by **Refresh**.

**Graph of plays.** On the admin page for all songs, and on the song page for one. The bars depend on the number of days:

| Range | Default bars |
|---|---|
| Up to a month | Daily |
| Up to a year | Weekly |
| Longer | Monthly |

The bar size can be changed by hand. Weeks start on Monday. Hovering shows the dates, plays and change from the previous bar, and for all songs also the different songs and the top song. Incomplete weeks or months and data gaps are marked.

**Hovering.** Everything that changes under the mouse does so with the same fade of 150 ms, except for the bars of the graphs. The outline for the keyboard shows at once.

**Filters.** Station, status and day are menus of the app's own, on History, Stats and the tab Graphs of the admin page. The browser's fields cannot show icons, and use the browser's language for dates. Stations have their logos. A chosen station can be cleared with the X at its right. Days are shown as dd-mm-yyyy, and weeks start on Monday, in both languages.

**Match songs.** Unidentified songs by station and play count, one open at a time with its suggestions. The others are listed below it, and can be opened first. A song can be skipped. The stations are the same tabs as on the home page, each with its number of songs. A click shows only the songs and plays of that station, and it is kept in the address. After saving, the next song opens. While Spotify is blocked, a notice above the open song says until which date and time, and that suggestions are only from Deezer. The picker on other pages has the same notice.

## Searching

- The search looks at the artist and title, in the spelling of the radio and in that of Spotify or Deezer.
- Each word has to be the start of a word in the name, in any order: `mad vo` finds "Madonna - Vogue", but `donna` does not.
- Case, accents and punctuation do not matter, and neither do spaces between short words: `acdc` finds "AC / DC".
- Cyrillic and Latin letters are the same, in both directions: `графа` and `grafa` find the same songs.
- Common ways to write Bulgarian in Latin letters also work, such as `lubov`, `shturcite` and `6turcite`, and so do double letters: `мадона` finds "Madonna". In the suggestions, these come after the exact matches.
- Suggestions are up to 2 artists and 6 songs, the most played first. They do not depend on the filters.
- An artist includes the songs where they are the main artist, as in the top artists. Songs where they are a guest are only found by text.
- A search is up to 100 characters. Suggestions start at two.

## Not planned

Multiple users, a public API, audio recognition, and automatic iTunes or MusicBrainz lookups.
