# Radio Diary

- Read [docs/requirements.md](docs/requirements.md) and the current story in [docs/stories.md](docs/stories.md) before changing code. Do one story at a time and update its status.
- `docker-compose.yml` and `.env.example` must always match the app, so they can be copied to the server as they are. Update them and [docs/deployment.md](docs/deployment.md) in the same change as any new setting.
- Run `scripts/check.sh` before every commit. See [docs/development.md](docs/development.md).
- When a task is completed, rebuild and recreate the local container, so the owner can see the result: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build`. Check that it becomes healthy.
- Never commit `.env`, keys or passwords. The image is public.
- Start every commit message with the number of its story, then the page or feature, then what changed, such as `RD-45: Login page rework - logo, slogan, photo background`. See "Commits" in [docs/development.md](docs/development.md).
- Commit locally. Do not push until the owner has checked the work.

## Keep it consistent

- **Before changing code**, read "Rules for the code" in [docs/development.md](docs/development.md). **Before changing how a page looks**, read [docs/design.md](docs/design.md).
- Reuse the shared parts: `dom.js`, `songs.js`, `fields.js` and `format.js` for pages, `queries.py` and `stats.py` for data. Do not make a second version of something that exists.
- Colors, corners and control heights come only from the variables in `app/static/css/base.css`. Blue means selected.
- When a change applies to something that several pages show, change the shared part, so that all of them stay the same. Ask if only one page should differ.
- New addresses are private unless they are listed in `app/access.py`. The SQL stays out of `api.py`.
- Queries that count `plays` must use a covering index. It grows by about 700,000 rows a year.
- If the owner decides something that differs from the docs, update the docs in the same change: `requirements.md` for what the app does, `design.md` for how it looks, `development.md` for how it is built.
