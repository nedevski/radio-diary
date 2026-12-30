# Development

## Dev container

Needs Docker and the **Dev Containers** extension in VS Code.

1. Copy `.env.example` to `.env`, and fill in the login. Leave `APP_DOMAIN` empty, so that `localhost` works. Add the Spotify keys if you want to play songs in the app. Without them, songs are only matched with Deezer.
2. Run **Dev Containers: Reopen in Container** from the command palette. The first build takes a few minutes.
3. Press **F5** to run the app, then open `http://localhost:8000`.

It uses the same Python, packages and settings as the deployed container, plus linters and test tools. The differences:

| | Dev container | Deployed |
|---|---|---|
| Code | Your working folder | Copied into the image |
| Data | Its own Docker volume | `DATA_PATH` |
| User | `dev` | `99:100` |

Run **Dev Containers: Rebuild Container** after changing `.env`, `requirements*.txt` or `Dockerfile`. Your data is kept.

## Checks

```sh
scripts/check.sh       # linters and tests, the same as the pipeline
scripts/check.sh fix   # fix formatting first
```

Both are also VS Code tasks.

## Where things are

| Folder or file | What it has |
|---|---|
| `app/main.py` | The app: its pages, threads and headers |
| `app/access.py`, `auth.py`, `limits.py` | Who may see what, the login, and the limits for visitors |
| `app/api.py`, `admin.py` | The JSON for the pages, and for what only the owner can do |
| `app/queries.py`, `stats.py`, `search.py`, `report.py` | Reading the database, for lists, numbers, the search and the admin page |
| `app/sync.py`, `feed.py`, `names.py` | Collecting plays, in a thread |
| `app/matcher.py` | Looking up songs, in a thread. `matching.py` compares names, `links.py` saves matches |
| `app/spotify.py`, `deezer.py`, `tracks.py` | The other services, and what they have in common |
| `app/migrations` | Changes to the database |
| `app/pages.py`, `templates` | The HTML around every page |
| `app/static/js` | Parts that pages share. `js/pages` has a script for each page |
| `app/static/css` | `base.css` for sizes and colors, `layout.css` for the header and footer, `components.css` for shared parts, `pages.css` for what only one page has |

There is no build step for the pages: the browser loads the files as they are.

**When changing a page**

- Use the parts that exist: `dom.js` for titles, boxes, frames, tables and buttons, `songs.js` for songs and lists of them, `fields.js` and `period.js` for filters, `format.js` for dates and numbers.
- Use the colors, sizes and corners at the top of `base.css`. The rules for phones are next to the part they are for.
- Check it at 390, 768, 1280 and 1920 pixels, in light and dark.

**When changing a query on `plays`**

- It is the only large table. Check with `EXPLAIN QUERY PLAN` that counting uses a `COVERING INDEX`, and time it with a year of plays.
- Some queries name their index with `INDEXED BY`, because SQLite would choose a slower one. A test fails if that index is gone.

## Test the real container

Do this before pushing. Run it on your computer, not inside the dev container, which has no access to Docker.

In `.env`, set `DATA_PATH=./data` and a free `HOST_PORT`.

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```
