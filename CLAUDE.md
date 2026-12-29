# Radio Diary

- Read [docs/requirements.md](docs/requirements.md) and the current story in [docs/stories.md](docs/stories.md) before changing code. Do one story at a time and update its status.
- `docker-compose.yml` and `.env.example` must always match the app, so they can be copied to the server as they are. Update them and [docs/deployment.md](docs/deployment.md) in the same change as any new setting.
- Run `scripts/check.sh` before every commit. See [docs/development.md](docs/development.md).
- When a task is completed, rebuild and recreate the local container, so the owner can see the result: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build`. Check that it becomes healthy.
- Never commit `.env`, keys or passwords. The image is public.
- Commit locally. Do not push until the owner has checked the work.
