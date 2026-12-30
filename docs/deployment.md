# Deployment

GitHub Actions builds the image and pushes it to GitHub's container registry, as `ghcr.io/nedevski/radio-diary`. The server only needs `docker-compose.yml` and `.env`.

- **Pull request:** runs the tests and builds the image. Nothing is pushed.
- **Push to `main`:** the same, then pushes the image as `latest` and as the next version: `1.0`, `1.1`, `1.2` and so on. A build that fails skips a number, unless you run the same one again with **Re-run jobs**.
- Changes to documentation alone do not start the pipeline.

## Make the image public (once)

The pipeline logs in to the registry by itself, so there are no passwords to set up. A new image can start as private, and then the server cannot pull it. After the first push:

1. Open the [settings of the image](https://github.com/users/nedevski/packages/container/radio-diary/settings).
2. If it is private, choose **Change visibility → Public**. This cannot be undone.

## Connect SonarCloud (once)

`sonar.yml` sends the code and the test coverage to SonarCloud on every push and pull request that changes the code. Without the token, it only runs the tests.

1. On [SonarCloud](https://sonarcloud.io/projects/create), import the GitHub repository into the organization `nedevski`. The project key must be `nedevski_radio-diary`, as in `sonar-project.properties`.
2. In the project, open **Administration → Analysis Method** and turn off **Automatic Analysis**. The scan fails while it is on.
3. In [your SonarCloud account](https://sonarcloud.io/account/security), create a token. Add it to the GitHub repository as the secret `SONAR_TOKEN`, under **Settings → Secrets and variables → Actions**.
4. In GitHub, open **Actions → SonarCloud** and choose **Run workflow** for the first scan.

The quality gate needs a second scan before it shows a result.

## Install on Unraid

Compose needs a plugin such as **Docker Compose Manager** from Community Applications.

1. Copy `docker-compose.yml` to the server, and `.env.example` as `.env` in the same folder.
2. Fill in the values marked `REQUIRED` in `.env`, and the Spotify keys if you want to play songs in the app. Without them, songs are only matched with Deezer.
3. Check `DATA_PATH` in `.env`. Use your own pool name if it is not `cache`. Avoid network shares, because SQLite can be unreliable there.
4. Start it. The data folder is created if needed, and given to user 99 and group 100 on every start. On Unraid these are `nobody:users`. On other systems, such as Ubuntu, they do not need to exist, but you need `sudo` to change the files yourself:

   ```sh
   docker compose up -d
   ```

5. Open the app. With `APP_DOMAIN` set, that is only possible through your reverse proxy, at `https://<your domain>`. To use `http://<server-ip>:8080`, leave `APP_DOMAIN` empty.

## Open it to the internet

By default, everything needs the login. With public access, anyone can see the stations, songs and stats. Matching, favourites, playing and the admin page still need the login.

1. Use a long, random `APP_PASSWORD` that you use nowhere else.
2. In Nginx Proxy Manager, add a proxy host for your subdomain that points to the server and `HOST_PORT`. Request a certificate, and turn on **Force SSL** and **HSTS Enabled**. Leave **Cache Assets** off, because it can mix old and new files after an update.
3. Set these in `.env`, then run `docker compose up -d`:

   ```sh
   APP_DOMAIN=radio.example.com
   PUBLIC_ACCESS=true
   ```

   `APP_DOMAIN` is optional but recommended. Use your own domain name. The app then refuses every other address, also the server's IP address. If it refuses yours, `docker logs radio-diary` shows the name it received. Previews of shared links also need it for their image.

4. Check it from outside your network, such as on mobile data. Enter a wrong password once, not more, as five lock the login. The log should show your phone's address, not the proxy's. An IPv6 address is shown as a network ending in `/64`.
5. Only forward ports 80 and 443 to Nginx Proxy Manager. Never forward `HOST_PORT` in your router. `APP_DOMAIN` does not replace this: a program that reaches the port directly can claim to use any domain name.

To check how a shared link looks, open it in Facebook's [Sharing Debugger](https://developers.facebook.com/tools/debug/). Facebook keeps old previews, so press **Scrape Again** after a change.

Nginx Proxy Manager must be on the same server or home network. If the site is behind Cloudflare's proxy, the app sees Cloudflare's addresses instead of the visitors', so many visitors share the same limits.

After 5 wrong logins in a row, from any address, nobody can log in for 30 minutes. Browsers that are already logged in keep working. `docker restart radio-diary` ends it earlier. Changing the password logs out every browser.

## Count visitors with Umami

Optional. It needs your own [Umami](https://umami.is), at an address that visitors can open.

1. In Umami, add a website with the domain name of the app, and open its tracking code.
2. Copy `src` and `data-website-id` from it to `.env`, then run `docker compose up -d`:

   ```sh
   UMAMI_SCRIPT_URL=https://umami.example.com/script.js
   UMAMI_WEBSITE_ID=94db1cb1-74f4-4a40-ad6c-962362670409
   ```

   Use the `https://` address of Umami. Browsers block an `http://` script on an HTTPS page.

3. Open the app in a private window, where you are not logged in. The visit should appear in Umami.

You are not counted while you are logged in. Ad blockers can block Umami, so the real numbers may be higher.

## Backups

The app copies its database to `backups/` in the data folder once a day and before every upgrade that changes it. To restore one:

```sh
docker compose down
cd /mnt/cache/appdata/radio-diary
rm -f radio.db-journal
cp backups/<file> radio.db
```

Then start the app again with `docker compose up -d` from the folder with `docker-compose.yml`.

## Update

```sh
docker compose pull && docker compose up -d
```

The version that is running, and the day it was built, are at the bottom of every page. The commit it was made from is in the image's `org.opencontainers.image.revision` label.

To go back to an older version, replace `latest` in `docker-compose.yml` with a version from [the list](https://github.com/nedevski/radio-diary/pkgs/container/radio-diary/versions), such as `1.2`, and run the same command. If the app then says the database is newer than the app, restore the `before-upgrade` copy from that day. Plays saved since the upgrade are lost.

After changing `.env`, run `docker compose up -d`. A plain `restart` does not read the new values.
