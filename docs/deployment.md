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

## Open it to the internet

By default, everything needs the login. With public access, anyone can see the stations, songs and stats. Matching, favourites, playing and the admin page still need the login.

1. Use a long, random `APP_PASSWORD` that you use nowhere else.
2. In Nginx Proxy Manager, add a proxy host for your subdomain that points to the server and `HOST_PORT`. Request a certificate, and turn on **Force SSL** and **HSTS Enabled**. Leave **Cache Assets** off, because it can mix old and new files after an update.
3. Set both of these in `.env`, then run `docker compose up -d`:

   ```sh
   PUBLIC_ACCESS=true
   TRUSTED_PROXIES=<address of Nginx Proxy Manager>
   ```

   `TRUSTED_PROXIES` is the address as this app sees it. To find it, open the site through the proxy and run `docker logs radio-song-listener`. If the setting is missing or wrong, the log says which address forwards the requests. `PUBLIC_ACCESS` does not start without a value, so begin with `TRUSTED_PROXIES=127.0.0.1` if you do not know it yet. If the address changes when containers restart, use its network, such as `172.18.0.0/16`.

4. Check it from outside your network, such as on mobile data. Enter a wrong password once. The log should show your phone's address, not the proxy's. An IPv6 address is shown as a network ending in `/64`.
5. Only forward ports 80 and 443 to Nginx Proxy Manager. Never forward `HOST_PORT` in your router.

If the site is behind Cloudflare's proxy, also add [Cloudflare's addresses](https://www.cloudflare.com/ips/) to `TRUSTED_PROXIES`. Otherwise many visitors share the same limits.

After 10 login attempts from one address, that address has to wait 15 minutes. Restarting the app clears this. Changing the password logs out every browser.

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
