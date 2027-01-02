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

To see how much of the Python code the tests cover:

```sh
python -m pytest --cov
```

[SonarCloud](https://sonarcloud.io/project/overview?id=nedevski_radio-diary) shows the same number, and checks the code for bugs and security problems. Its settings are in `sonar-project.properties`, and the setup is in [deployment.md](deployment.md#connect-sonarcloud-once).

## Commits

Every commit message starts with `RD-` and the number of the story in [stories.md](stories.md). Then comes the page or feature, and then what changed:

```
RD-45: Login page rework - logo, slogan, photo background
```

The most important words come first, so that the message is still clear when it is cut off. Details go in the text below the first line.

A later change to something that is done uses the number of the story that it changes. Changes to the development setup and these instructions use `RD-0`.

## Packages

`requirements.in` and `requirements-dev.in` have the packages that the app and the checks use. `requirements.txt` and `requirements-dev.txt` are made from them, with the exact version of every package. Do not edit those two by hand. After changing an `.in` file, run this on your computer:

```sh
docker run --rm -v "$PWD:/work" -w /work python:3.14-slim sh -c "pip install -q pip-tools && pip-compile -q --no-annotate --strip-extras requirements.in && pip-compile -q --no-annotate --strip-extras requirements-dev.in"
```

Dependabot opens a pull request with new versions of the packages and of the GitHub Actions every month.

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
| `app/language.py`, `static/lang/bg.json` | The language of a page, and the Bulgarian texts |
| `app/static/js` | Parts that pages share. `player.js` has Spotify's player. `js/pages` has a script for each page |
| `app/static/css` | `base.css` for sizes and colors, `layout.css` for the header and footer, `components.css` for shared parts, `pages.css` for what only one page has |

There is no build step for the pages: the browser loads the files as they are.

## Rules for the code

**In general**

- Look for existing code first, and extend it. If something is needed a second time, share it instead of copying it.
- A module does one thing. Split it when it starts to do another.
- Comments say why, not what. Names and texts are plain English. The texts are also the keys of the translation.
- No new framework, build step or service without asking the owner.

**Server**

- An address only reads its input and calls a function. The SQL is in the modules that read or save, not in `api.py`. Only the small changes of stations and artist names are in `admin.py` itself.
- A new address needs the login by default. To make it public, add it with its parameters to the list in `access.py`, and check that the answer has nothing private. `PRIVATE_FIELDS` are always left out.
- Changes that belong together are in one `db.transaction()`. Never call another service while it is open.
- Change the database with a new file in `app/migrations`. Never edit one that was released.
- Requests to other services go through `feed.py`, `spotify.py` or `deezer.py`, and are counted by `usage.py`. Tests never call the real ones.
- Times are UTC in milliseconds (`clock.py`). Days are in the configured timezone.

**Queries on `plays`**

- It is the only large table, with about 700,000 new rows a year. Check with `EXPLAIN QUERY PLAN` that counting uses a `COVERING INDEX`, and time it with a year of plays.
- Count per radio name first, with `song_plays()`, and then look up the songs.
- Some queries name their index with `INDEXED BY`, because SQLite would choose a slower one. A test fails if that index is gone.
- Something slow gets an address of its own, so that the rest of the page does not wait for it.

**Languages**

- A new text needs its translation in `app/static/lang/bg.json`. The tests fail if one is missing or no longer used.
- In scripts, put it in `t("Saved")`. Use a name for what changes: `t("Updated {time}", { time })`. Translate whole sentences, as the order of words differs.
- Words after a number use `plural(count, "song")`, and both Bulgarian forms are in the part "plurals".
- In templates, put it between `[[` and `]]`.
- The API always answers in English, so that visitors in both languages share the saved answers. Pages translate its messages with `fromServer()`, from the part "server". There, `{}` is what changes.

**Pages**

- A script in `js/pages` puts one page together. What two pages need goes into a shared module in `js`.
- Make elements with `el()` from `dom.js`, which adds text as text. Never use `innerHTML`.
- Get data with `api()`, inside `show()`, which shows errors on the page. If a filter can change meanwhile, ignore the older answer.
- Filters are kept in the address, so that a page can be bookmarked.
- What a visitor cannot use is not shown. The server refuses it too.
- How things should look is in [design.md](design.md).

## Test the real container

Do this before pushing. Run it on your computer, not inside the dev container, which has no access to Docker.

In `.env`, set `DATA_PATH=./data` and a free `HOST_PORT`.

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```
