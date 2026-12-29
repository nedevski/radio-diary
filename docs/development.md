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

## Test the real container

Do this before pushing. Run it on your computer, not inside the dev container, which has no access to Docker.

In `.env`, set `DATA_PATH=./data` and a free `HOST_PORT`.

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```
