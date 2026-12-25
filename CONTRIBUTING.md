# Changing something

No box is needed to work on the page, the program or the app: a make-believe one stands in for it.

## Run it here

    python tests/demo.py 8196           # then open http://127.0.0.1:8196

Python 3.11 or newer is enough. The page looks as on a box, everybody is let in, and what is started "runs" after a few
seconds. More of it with `--tv` (a TV is connected), `--closed` (this phone is new: the code is in the terminal),
`--again`, `--recent`, `--forest`, `--phones`, `--games`, `--no-tv` and `--no-card`; the first lines of the file say what
each one is. A change in `remote/page/` is there after a reload, one in Python after a new start.

## Tests

| Part | How | Takes |
|---|---|---|
| the program | `pip install pytest cryptography androidtvremote2`, then `python -m pytest tests` | 2 to 3 minutes |
| the page, without a browser | `node --test --test-force-exit tests/page.test.js` | 10 seconds |
| the page, under real fingers | `npm install -g playwright && playwright install chromium`, then `node tests/touch.mjs` | 4 minutes |
| the app | `cd android; ./gradlew testDebugUnitTest assembleDebug` | 2 minutes, the first time longer: it fetches Gradle and the libraries |

- Python 3.11 or newer, Node 22 or newer. The app needs Java 17 and the Android SDK (platform 34), whose place stands in
  `android/local.properties`: `sdk.dir=/path/to/sdk`.
- Without `androidtvremote2` two tests of the TV are skipped, on Windows four more that need a lock which only Linux
  has, and without Playwright or a browser `touch.mjs` says so and ends.
- `ONLY=17 node tests/touch.mjs` runs the tests whose names begin with that; `PICTURES=<folder>` keeps pictures of some.
- `tests/real/games.json`, which git ignores, may be the list of a real box
  (`curl http://127.0.0.1:1234/systems/all/games` there, cut down as `library.GameList.take` does it). Then
  `test_match.py` looks for some well-known games in it, and the demo shows it.
- With batocera-forest and kodi-forest-theme in folders of those names beside this one, one more test asks these two for
  the settings they know.
- `tests/accents.json` and `tests/settings.json` are the same files as in batocera-forest: a change there belongs into
  both.

A pull request runs all of it on GitHub (`.github/workflows/tests.yml`).

## What to look out for

- Nothing to install on the box: Python's own library, and what Batocera has already (`cryptography`, `evdev`, PyQt5).
  No build step for the page, no library in the app.
- All that is read on the phone is in `remote/words/`, a file for each language with the same names in it. A test finds
  a sentence in the code and a word that is missing or not used. The app has its own few in `android/.../res/values*`.
- Short lines, up to 120 signs, but for a drawing or a name that would only be torn apart. A remark says what the code cannot: why it is so, or what a program out there does.
- A new way to an HDMI input is a row of `LINKS` in `remote/tv.py`; a new system or another name for one is a row of
  `SYSTEMS` in `remote/match.py`.
- A phone that was let in stays so after an update. That hangs on the name of the cookie, on the app's package and on
  `KIND` in `remote/home.py`: these stay as they are.

