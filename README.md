<p align="center"><img src="docs/images/banner.png" width="390" alt="Radio Diary"></p>

<p align="center">
  <a href="https://github.com/nedevski/radio-diary/actions/workflows/publish.yml"><img src="https://img.shields.io/github/actions/workflow/status/nedevski/radio-diary/publish.yml?branch=main&amp;label=build&amp;style=flat-square" alt="Build"></a>
  <a href="https://sonarcloud.io/summary/overall?id=nedevski_radio-diary"><img src="https://img.shields.io/sonar/quality_gate/nedevski_radio-diary?server=https%3A%2F%2Fsonarcloud.io&amp;style=flat-square" alt="Quality gate"></a>
  <a href="https://sonarcloud.io/component_measures?id=nedevski_radio-diary&amp;metric=coverage&amp;view=list"><img src="https://img.shields.io/sonar/coverage/nedevski_radio-diary?server=https%3A%2F%2Fsonarcloud.io&amp;style=flat-square" alt="Coverage"></a>
  <a href="https://github.com/nedevski/radio-diary/pkgs/container/radio-diary"><img src="https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fgithub.com%2Fnedevski%2Fradio-diary%2Fpkgs%2Fcontainer%2Fradio-diary&amp;search=radio-diary%3A%28%5Cd%2B%5C.%5Cd%2B%29&amp;replace=%241&amp;label=ghcr.io&amp;color=blue&amp;style=flat-square" alt="Docker image on ghcr.io"></a>
  <a href="Dockerfile"><img src="https://img.shields.io/badge/python-3.14-blue?style=flat-square&amp;logo=python&amp;logoColor=white" alt="Python 3.14"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nedevski/radio-diary?style=flat-square" alt="License"></a>
</p>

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

## Made with AI

I built this project for fun, and to learn how to work with AI tools. The code is written by AI, while the ideas and decisions are mine. It does what I need, but it's still a hobby project, so keep that in mind if you run it. If you spot something that could be better, feel free to open an issue.

## Support

If you like my work, buy me a beer on Ko-fi:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/nedevski/tip)

## License

The code is under the [MIT license](LICENSE). [Chart.js](app/static/vendor/chart.LICENSE.md) and the [Onest font](app/static/vendor/onest.LICENSE.txt) have their own licenses.

Radio Diary is not affiliated with the radio stations, Spotify, Deezer or YouTube. Their names and logos, and the album covers, belong to their owners and are not covered by the license.
