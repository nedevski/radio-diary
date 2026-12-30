# <img src="app/static/icon.svg" width="36" alt="" align="top"> Radio Diary

[![Build](https://img.shields.io/github/actions/workflow/status/nedevski/radio-diary/docker.yml?branch=main&label=build&style=flat-square)](https://github.com/nedevski/radio-diary/actions/workflows/docker.yml)
[![Docker version](https://img.shields.io/docker/v/nedevski/radio-diary?sort=semver&label=docker&style=flat-square)](https://hub.docker.com/r/nedevski/radio-diary)
[![Image size](https://img.shields.io/docker/image-size/nedevski/radio-diary/latest?style=flat-square)](https://hub.docker.com/r/nedevski/radio-diary/tags)
[![Quality gate](https://img.shields.io/sonar/quality_gate/nedevski_radio-diary?server=https%3A%2F%2Fsonarcloud.io&style=flat-square)](https://sonarcloud.io/summary/overall?id=nedevski_radio-diary)
[![Coverage](https://img.shields.io/sonar/coverage/nedevski_radio-diary?server=https%3A%2F%2Fsonarcloud.io&style=flat-square)](https://sonarcloud.io/component_measures?id=nedevski_radio-diary&metric=coverage&view=list)

Radio Diary keeps track of what Bulgarian radio stations play. It saves every song, finds it on Spotify or Deezer, and shows you what gets played, when and how often.

It's a personal project that I run on my home server. It comes set up for Radio 1, Radio 1 Rock, BG Radio, Radio Energy and Radio City.

![The home page, with the last played songs and the top 10 of the month](docs/images/home.png)

## What it does

- Shows the latest songs of all stations, and the top 10 of the month, the year or all time
- Keeps the full history, with a search that works in both Cyrillic and Latin letters
- Has stats for any period: top songs, top artists, and how much of the time each station actually plays music
- Has a page for every song, with a graph of its plays and the hours it's usually on
- Links songs to Spotify and YouTube, and lets me save favourites
- Lets me fix the songs that it couldn't recognise

Everything is behind a login by default. You can also open it to visitors, who can look around but not change anything.

## Run it

You need Docker. Put [docker-compose.yml](docker-compose.yml) in a folder, along with [.env.example](.env.example) saved as `.env`. Set a username, a password and a data folder in `.env`, then run:

```sh
docker compose up -d
```

Open `http://localhost:8080` and it starts collecting songs right away. Spotify keys are optional. Without them, songs are only looked up on Deezer, and you can't play them in the app.

The [deployment guide](docs/deployment.md) covers Unraid, putting it on the internet, backups and updates.

## How it's made

Python with FastAPI, SQLite, and plain HTML, CSS and JavaScript, all in one container. To work on the code, start with the [development guide](docs/development.md). The [requirements](docs/requirements.md) explain how everything works in detail.

## Support

If you like my work, buy me a beer on Ko-fi:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/nedevski/tip)

## License

The code is under the [MIT license](LICENSE). [Chart.js](app/static/vendor/chart.LICENSE.md) and the [Onest font](app/static/vendor/onest.LICENSE.txt) have their own licenses.

Radio Diary is not affiliated with the radio stations, Spotify, Deezer or YouTube. Their names and logos, and the album covers, belong to their owners and are not covered by the license.
