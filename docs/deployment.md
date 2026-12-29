# Deployment

GitHub Actions builds the image and pushes it to Docker Hub. The server only needs `docker-compose.yml` and `.env`.

- **Pull request:** runs the tests and builds the image. Nothing is pushed.
- **Push to `main`:** the same, then pushes `latest` and a tag with the commit ID.
- Changes to documentation alone do not start the pipeline.

## Connect Docker Hub (once)

1. On [Docker Hub](https://hub.docker.com), create a public repository named `radio-song-listener`.
2. In Docker Hub's account settings, create a personal access token with **Read & Write** access. Copy it; it is shown only once.
3. In the GitHub repository, open **Settings → Secrets and variables → Actions** and add:

   | Tab | Name | Value |
   |---|---|---|
   | Variables | `DOCKERHUB_USERNAME` | Your Docker Hub username |
   | Secrets | `DOCKERHUB_TOKEN` | The token from step 2 |

The next push to `main` that changes the app publishes the image.

## Install on Unraid

Compose needs a plugin such as **Docker Compose Manager** from Community Applications.

1. Create the data folder with the right owner. If Docker creates it, the app cannot write to it.

   ```sh
   mkdir -p /mnt/cache/appdata/radio-song-listener
   chown 99:100 /mnt/cache/appdata/radio-song-listener
   ```

   Use your own pool name if it is not `cache`. Avoid network shares, because SQLite can be unreliable there.

2. Copy `docker-compose.yml` to the server, and `.env.example` as `.env` in the same folder.
3. Fill in the values marked `REQUIRED` in `.env`, and the Spotify keys if you want songs matched.
4. Start it:

   ```sh
   docker compose up -d
   ```

5. Open `http://<server-ip>:8080`, or point your reverse proxy to that address.

## Backups

The app copies its database to `backups/` in the data folder once a day and before every upgrade that changes it. To restore one:

```sh
docker compose down
cd /mnt/cache/appdata/radio-song-listener
rm -f radio.db-journal
cp backups/<file> radio.db
chown 99:100 radio.db
```

Then start the app again with `docker compose up -d` from the folder with `docker-compose.yml`.

## Update

```sh
docker compose pull && docker compose up -d
```

To go back to an older version, set `IMAGE_TAG` in `.env` to a commit ID from Docker Hub and run the same command. If the app then says the database is newer than the app, restore the `before-upgrade` copy from that day. Plays saved since the upgrade are lost.

After changing `.env`, run `docker compose up -d`. A plain `restart` does not read the new values.
