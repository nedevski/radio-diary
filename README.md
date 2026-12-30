<p align="center"><a href="https://radio.nedevski.com"><img src="docs/images/banner.png" width="390" alt="Радио Дневник"></a></p>

<p align="center">
  <a href="https://github.com/nedevski/radio-diary/actions/workflows/publish.yml"><img src="https://img.shields.io/github/actions/workflow/status/nedevski/radio-diary/publish.yml?branch=main&amp;label=build&amp;style=flat-square" alt="Build"></a>
  <a href="https://sonarcloud.io/summary/overall?id=nedevski_radio-diary"><img src="https://img.shields.io/sonar/quality_gate/nedevski_radio-diary?server=https%3A%2F%2Fsonarcloud.io&amp;style=flat-square" alt="Quality gate"></a>
  <a href="https://sonarcloud.io/component_measures?id=nedevski_radio-diary&amp;metric=coverage&amp;view=list"><img src="https://img.shields.io/sonar/coverage/nedevski_radio-diary?server=https%3A%2F%2Fsonarcloud.io&amp;style=flat-square" alt="Coverage"></a>
  <a href="https://github.com/nedevski/radio-diary/pkgs/container/radio-diary"><img src="https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fgithub.com%2Fnedevski%2Fradio-diary%2Fpkgs%2Fcontainer%2Fradio-diary&amp;search=radio-diary%3A%28%5Cd%2B%5C.%5Cd%2B%29&amp;replace=%241&amp;label=ghcr.io&amp;color=blue&amp;style=flat-square" alt="Docker image on ghcr.io"></a>
  <a href="Dockerfile"><img src="https://img.shields.io/badge/python-3.14-blue?style=flat-square&amp;logo=python&amp;logoColor=white" alt="Python 3.14"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/nedevski/radio-diary?style=flat-square" alt="License"></a>
</p>

Радио Дневник следи какво пускат българските радиа. Записва всяка песен, намира я в Spotify или Deezer и показва какво се върти, кога и колко често.

Това е личен проект, който работи на домашния ми сървър. Идва настроен за Radio 1, Radio 1 Rock, BG Radio, Radio Energy и Radio City. Интерфейсът е на български и английски.

[![Началната страница с последно пуснатите песни и топ 10 за месеца](docs/images/home.png)](https://radio.nedevski.com)

## Какво прави приложението

- Показва последните песни от всички станции и топ 10 за месеца, за годината или за цялото време
- Пази пълната история, с търсене на кирилица и латиница
- Има статистика за всеки период: топ песни, топ изпълнители и каква част от времето всяка станция наистина пуска музика
- Има страница за всяка песен, с графика на излъчванията и часовете, в които обикновено се пуска
- Дава линкове към Spotify и YouTube и пази списък с любими песни
- Неразпознатите песни могат да се поправят ръчно

По подразбиране всичко е зад парола. Може да се отвори и за посетители, които разглеждат, но не могат да променят нищо.

## Как се пуска локално

Необходим е Docker. Файлът [docker-compose.yml](docker-compose.yml) се поставя в папка заедно с [.env.example](.env.example), запазен като `.env`. В `.env` се попълват потребителско име, парола и папка за данните, след което се изпълнява:

```sh
docker compose up -d
```

Приложението се отваря на `http://localhost:8080`, а събирането на песни започва веднага. Ключовете за Spotify не са задължителни. Без тях песните се търсят само в Deezer и не могат да се пускат в приложението.

[Ръководството за инсталация](docs/deployment.md) обяснява настройката на Unraid, достъпа през интернет, резервните копия и обновяването. Документацията в `docs` е на английски.

## Как е направен

Python с FastAPI, SQLite и обикновени HTML, CSS и JavaScript, всичко в един контейнер. За работа по кода най-доброто начало е [ръководството за разработка](docs/development.md). [Изискванията](docs/requirements.md) описват подробно как работи всичко.

## Направено с AI

Направих проекта за забавление и за да се науча да работя с AI инструменти. Кодът е написан от AI, а идеите и решенията са мои. Върши ми работа, но си остава хоби проект и е добре това да се има предвид при използване. Предложения за подобрения са добре дошли като issue.

## Подкрепа

Ако ти харесва това, което правя, почерпи ме една бира в Ko-fi:

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/nedevski/tip)

## Лиценз

Кодът е под [лиценз MIT](LICENSE). [Chart.js](app/static/vendor/chart.LICENSE.md) и [шрифтът Onest](app/static/vendor/onest.LICENSE.txt) имат собствени лицензи.

Радио Дневник не е свързан с радиостанциите, Spotify, Deezer или YouTube. Техните имена и лога, както и обложките на албумите, принадлежат на собствениците си и не са обхванати от лиценза.
