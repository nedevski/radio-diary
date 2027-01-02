# Design

How the pages look, so that new parts fit the existing ones. What each page has is in [requirements.md](requirements.md#pages).

**Before adding a style:** use a part from the table below. If none fits, extend one. A new kind of box, button or list needs a good reason.

## Colors and sizes

They are all variables at the top of `app/static/css/base.css`. There is only a dark theme. Do not write a color, corner or height of a control anywhere else. The colors of Spotify, YouTube and Deezer are the exception, and so are the grid of hours, shadows, and the parts on top of a cover.

| Variable | For |
|---|---|
| `--fill` | Boxes, buttons, fields, and a list row under the mouse |
| `--fill-medium` | The songs on the home page, and every second box in the top songs on Stats |
| `--fill-strong` | Something on top of a gray box, a button under the mouse, and lines of a timeline |
| `--accent`, `--accent-soft` | What is selected: the text or outline, and the background behind it |
| `--muted` | Less important text |
| `--spotify`, `--youtube` | Their icons next to songs. Spotify is gray if the song is not matched |
| `--good`, `--warning-line`, `--danger` | Works, needs attention, error |
| `--radius-s` to `--radius-xl` | Corners: logos, controls and rows, boxes and frames, what is on top of the page |
| `--control`, `--control-small`, `--control-icon` | Heights of buttons and fields. They grow by themselves for fingers |
| `--gap`, `--side` | The space between the parts of a page, and next to it |

The login page has its own values for some of these variables, because of its photo. They are below the others in `base.css`, with `--glass` for the box on the photo and `--shade` to make the photo darker.

- **Blue means selected**, or under the mouse in a timeline. It is not decoration.
- **White** is the main button. A form has one at most.
- In a group of a few buttons, the chosen one is raised instead of blue.

## Space

The pages have room to breathe. The owner prefers that over fitting more on the screen, so do not make these smaller to win a few pixels.

| Between | Space |
|---|---|
| Parts of a page | `--gap`: 48 pixels, 36 on phones |
| Header and page | 32 pixels, 12 on phones |
| Title of a page and its filters | 28 pixels, 20 on phones |
| Stations and songs on the home page | 32 pixels |
| Songs below each other in a timeline | `--between`: 14 pixels on the home page, 10 on phones, 8 on Stats |
| A song and its time on the home page | At least 16 pixels, 8 on phones |
| A song and its buttons in the timeline of the home page | 4 pixels |
| Top and bottom of a row in History | 10 pixels, 8 on phones |

## Parts

| Part | Make it with | Use it for |
|---|---|---|
| Title of a page | `pageHeader()` | Every page, with filters or tabs below. Not on the home and song page |
| Part of a page | `section()`, `titleRow()` | A title, with something small at its right |
| Box | `tile()` in `.tiles` | One number, with a label above and an explanation below |
| Frame | `panel()` | Graphs, tables and grids |
| Table | `table()` | Numbers and settings. With `stacked`, phones show each row as a block |
| Songs in columns | `songRow()` in `songRows()` | History and favourites |
| Ranked list | `rankedList()` | A top 10 |
| Timeline | `timelineItem()` in `.timeline` | Large songs, on the home page and Stats |
| Buttons | `actionButton()`, `iconButton()`, `choices()` | Work that can fail, an icon, and one of a few |
| Filters | `stationChoice()`, `dateField()`, `periodFilters()` | The same everywhere, never the browser's own lists or dates |
| Stations as tabs | `stationTabs()` | The home page and Match songs. In the middle, or at the left below a title |
| Notice | `.notice` | Something that needs attention, such as a block by Spotify. Not for errors |
| Text for an empty list | `note()` | Says why it is empty |

A song has the same order everywhere: time or rank, star, song, match, Spotify, YouTube. The timeline on Stats has the star last, and the home page has no stars and no match buttons. Its buttons are below each other, so that the boxes of songs with long names can be wider. The cover plays the song, and the title opens its page.

## Styles

- `base.css` has variables and plain elements, `layout.css` the header, footer and page, `components.css` what several pages use, and `pages.css` what one page has.
- Rules for small screens are next to the part they change. The widths are 640, 900, 1200, 1400 and 1600 pixels. Do not add others. Only the timeline looks at its own width: it has two sides when Stats, or the home page with its top 10, is at least 960 pixels wide.
- All pages have `notes.svg` behind them, white at an opacity of 5%. Keep it that faint, as texts are directly on top of it. Only the login has its own background, the photo.
- Put a new icon as a single-color SVG in `app/static/icons`, and use it with `icon("name")`.
- Hover effects fade in 150 ms. The outline for the keyboard shows at once.

## Check a change

- At 320, 390, 768, 1280 and 1920 pixels, and just above 640 and 900, and as a visitor
- With the player open, also on a phone on its side
- No sideways scrolling of the page, and nothing jumps when data loads or a filter changes
- In Bulgarian and English. Bulgarian texts are often longer
- With the keyboard only, and with long names in Cyrillic and Latin letters
- Buttons with only an icon have a name, and text has a contrast of at least 4.5 to 1
