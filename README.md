# Batocera phone remote

A page for the phone that finds a game by name and starts it on a [Batocera](https://batocera.org) PC; movies and shows
too when Kodi with the add-on Fen Light is on it. Say it with the microphone of the phone's keyboard, tap the match,
done. It matches names, so it uses no AI.

It is not made by the Batocera project and has nothing to do with it.

- **Play** starts it now. **Ready** waits until a controller wakes or one of its buttons is pressed, up to two hours (a
  keyboard does not count): many emulators see only the controllers that are awake when the game starts.
- Something that is on is stopped only after the page has said what it is ("Stop it and play").
- "the bear season 2 episode 3", "tetris on the game boy" and "the movie dune" are understood. A show opens at the next
  episode.
- Before anything is typed the page goes on where somebody left off: films and episodes that were stopped half way, and
  the games played last, on whatever they were started. **Resume** goes on where it was stopped. Less than two minutes
  of a game or a film do not count, nor do the first and the last twentieth of a film, or what was seen or finished
  since. Without any of it, "Recent" is what the
  phones started.
- The button beside the field filters: games by players, console and never played; movies and shows by decade,
  unwatched, and movies under 100 minutes. With a word or without one. It stays while the page is open, and a tap on
  what stands below the field ends it.
- The second tab is a remote for the TV (Google's Android TV remote service) and for Kodi and the games menu. Play also
  turns the TV on and shows the box's input. Without an Android TV that half is not there, and the volume is the box's.
- The accent is the box's own: green, or what was chosen with batocera-forest or here, under "Settings" at the end of
  the first page. Eight colours to tap, seen at once; the games menu has a new one after its next start.
- A new phone asks for a code; the TV shows it for three minutes. After that the phone is let in for a year from its
  last use.
- English, German, Spanish and French, after the language of the phone.
- Most of this can be chosen otherwise: [Settings](#settings).

Other projects of the same maker are named here: [batocera-forest](https://github.com/carsoreo/batocera-forest), a look
and more for Batocera, the [Forest theme](https://github.com/carsoreo/kodi-forest-theme) for Kodi, and
[tv-home-forest](https://github.com/carsoreo/tv-home-forest), a home screen for Android TVs that can show what was on
last with the help of this remote. None is needed. Where the first two are, all three share colour, text size and some
more.

## From nothing to the first game

You need Batocera on a PC (x86_64) and a phone on the same home network. [What it was tried on](#tried-on) is further
down.

1. **On the box**, in a terminal (F1, then Applications > xterm; or from a PC `ssh root@batocera.local`, password
   `linux` unless you changed it):

       curl -fsSL https://github.com/carsoreo/batocera-phone-remote/archive/refs/tags/v1.0.3.tar.gz | tar -xz -C /tmp && python3 /tmp/batocera-phone-remote-1.0.3/install.py --here

   To open Kodi from the phone, and for movies, put `--kodi-entry` behind it and start the box again once. It says
   the address of the page.
2. **On the phone** open that address in the browser (menu > Add to Home screen; an iPhone asks for a code of its own
   there), or use the app: it finds the box by itself, and takes a typed address too (Android 8 or newer; how to build
   it: "As an app" below).
3. Tap **Show code on the TV**, type the digits you see there.
4. Say or type the name of a game, tap it, **Play**.
5. An Android TV: Remote > **Connect the TV**, type its code, then tap the HDMI input that the box is on. The page asks
   whether it was the right one: TVs take this in different ways, and the one that works is remembered. "TV input" at
   the end of the first page changes it.

From a PC with Python and ssh: `python install.py`, with `--host root@<address>` when `batocera.local` is not found, or
when `~/.ssh/config` has a `tv` that is something else: that name is taken first.

A newer version is installed over the old one in the same way, from its own download; phones stay let in. `--check` says
what differs, and `--remove` takes all of it off, except the shared settings and the copies of the menu's own settings file in
`/userdata/system/backups/phone-remote`. On the box both need the folder in `/tmp`, which is gone after a restart: then
the line of step 1 again, with `--check` or `--remove` at its end.

| When | |
|---|---|
| the TV cannot show the code | `/userdata/system/services/phone_remote code` in a terminal on the box |
| the app finds nothing | the address: `/userdata/system/services/phone_remote address`. Some routers keep Wi-Fi devices apart ("client isolation"): switch that off |
| the phone says "The TV asks: BIOS files are missing" | say Yes or No on the TV, with a controller or with the pad under Remote. Many games run without them. Batocera stops asking in its menu: Game Settings > Check BIOS files before running a game |
| the box has a new address | the app finds it again by itself and stays let in |
| port 8096 is taken (Jellyfin has it too), or there are two boxes | the settings `port` and `name`, see below |
| no movies are found | they need Kodi, `--kodi-entry`, the add-on Fen Light (`plugin.video.fenlight`) and a TMDb key in it. The add-on comes with a key of its makers; put one of your own into its settings, which TMDB gives out for free. `/var/run/phone_remote.log` says so once. With other film add-ons the page opens Kodi and has its arrows and typing, but cannot find films |
| a game or a system should not be found | hide it in the games menu: the page leaves out what is hidden there |

## Settings

On the box, in a terminal or over ssh. The first line shows all of them, what they are and what they can be:

    /userdata/system/services/phone_remote settings
    /userdata/system/services/phone_remote set name Living room
    /userdata/system/services/phone_remote set tv default

| Setting | At first | |
|---|---|---|
| `name` | `auto` | what the phones call this box. auto: its name in the network if you gave it one, else Batocera remote |
| `port` | 8096 | of the page, 1024 to 65535. After it `batocera-services restart phone_remote` |
| `tv` | `play` | `play`: Play turns the TV on and shows the box's input. `remote`: only the buttons for the TV do. `none`: nothing about a TV, for a box on a projector or an Android TV that is in another room |
| `volume` | `tv` | `tv`: the volume of the TV, and the box's when the TV is off or none is connected. `box`: always the box's |
| `volume_step` | 5 | one press, of 100, for the box and Kodi: 1 to 25. A TV has its own steps |
| `films` | `on` | `off`: a page for games, though Kodi and Fen Light are there |
| `continue` | `on` | `off`: the first page shows "Recent", what the phones started, instead of where somebody left off |
| `recent` | 8 | how many stand in a row there, up to 24. 0: nothing is shown and nothing is kept |
| `recent_own` | `off` | `on`: each phone sees there only what it started itself, and nobody what was started at the TV; "Never played" and "Unwatched" are off then. `off` again shows all of it to all |
| `ready` | 120 | minutes that Ready waits for a controller, 1 to 1440 |
| `phone_days` | 365 | days until a phone that was not used needs a new code, 1 to 400 |
| `text_size` | `auto` | the page's own letters, 100 to 140 percent, on all phones. auto: 100, or 120 where `text` is `large` |
| `vibrate` | `on` | the short buzz of a button, on phones that can |
| `text` | `normal` | `large`: letters a fifth larger here, in the games menu and in Kodi |
| `motion` | `full` | `less`: nothing slides, turns or tilts, in all of them. A phone that is set to less motion has it anyway |
| `accent` | `forest` | the colour, in all of them: teal, blue, violet, rose, red, amber, slate, or one of your own like `#2A5FB0` |
| `language` | `auto` | of the page and of the code on the TV: `en`, `de`, `es`, `fr`. auto: as each phone has it |

Most of them are on the phone too: **Settings**, at the end of the first page, with the names and the order that they
have in the games menu and in Kodi. There a change counts at once; "After the next start" stands beside one that the
games menu or Kodi shows only then. What a phone sees depends on the box: the volume buttons have a line while a TV is
connected, movies and shows where there are any; lines for the letters of Starting and Closing, sounds, clock, date and
temperature are there with batocera-forest or the Forest theme for Kodi, when that knows them. `port`, `tv` and
`recent_own` are for the box only: after another port the bookmarks on every phone lead nowhere, and a port that is
taken stops the service, which no phone could take back.

What is typed on the box a phone sees when it opens the page the next time. `set all default` takes back what is under
`"remote"`; the shared ones and the letters stay.

They are in `/userdata/system/forest.json`, one file for this and its sister projects: `accent`, `text`, `motion`,
`sounds`, `clock`, `date`, `temperature` and `language` stand at the top and are shared (this remote shows no time and
makes no sound), `letters` and `season_letters` under `"games"` belong to batocera-forest, the others under `"remote"`.
Only what differs from the default is there, and a value that makes no sense counts as the default. A file that cannot
be read at all (a comma too many) counts as empty, and is kept as `forest.json.damaged` when something is saved. Who
writes it holds `forest.json.lock` meanwhile:

    {"accent": "blue", "remote": {"name": "Living room", "tv": "remote"}}

## How it works

| File | |
|---|---|
| `remote/match.py` | from what was said to a title |
| `remote/library.py` | the menu's game list, whether there are films here, TMDb (with Fen Light's key, which stays on the box), the next episode |
| `remote/known.py` | what Fen Light has written down: stopped half way, seen, how long a film is. Only read, and Trakt is never asked |
| `remote/box.py` | the games menu, games and Kodi: what is on, and the way from one to the other |
| `remote/jobs.py` | one start at a time, "Ready", and what the page reads |
| `remote/phones.py`, `code_card.py`, `plain.py` | which phones are let in, and the code on the TV: a card, with batocera-forest or without, else a message of Kodi or the games menu |
| `remote/tv.py` | the TV: connecting once with a code, keys, power, volume, and the ways to its HDMI inputs (`LINKS`: a row for each way of a maker) |
| `remote/settings.py` | what can be chosen, and `forest.json`. The same rules as in batocera-forest; `tests/settings.json` is the same file in both |
| `remote/sheet.py` | the sheet "Settings": which lines this box has, and what comes after a change. It asks batocera-forest and the Forest theme which settings they know |
| `remote/home.py` | the box's name, port and number, and the two ways a phone finds it: a file for Batocera's Avahi (`_batocera-phone._tcp`), and an answer to a small UDP question on port 8096 |
| `remote/say.py`, `words/` | all that is read on the phone, a file for each language. Another language is another file |
| `remote/accent.py` | the one colour, from `/userdata/system/forest.json`: `/theme.css`, and saving another. The same rule as in batocera-forest, which need not be there; `tests/accents.json` is the same file in both |
| `remote/remote.py` | the web server (Python's own, no packages) and the commands `address`, `phones`, `forget`, `code`, `find`, `tv`, `forget-tv`, `settings`, `set` |
| `remote/page/` | the page: one file each for markup, look and script, as the phone gets them. No build step |
| `box/` | the service, and the hidden Kodi entry of the games menu |
| `install.py` | puts all of it on the box and takes it off |
| `android/` | the page as an app, see below |

Kodi is opened from the games menu through a system `kodi` that is hidden there, since the menu's web API can only start
files. A film is started with `RunPlugin` through Kodi's event server; `Player.Open` would play it again after every
stop.

## Security

- For a home network only. Addresses from outside get no answer. Do not open port 8096 to the internet; use a VPN from
  elsewhere
- A phone is let in with a code that only the TV shows (six digits, eight after many wrong tries), for three minutes and five tries. Its pass ends a
  year after its last use (`phone_days`)
- **Phones**, at the end of Settings, lists who was let in, since when and last used. There each phone can be given a
  name, and forgotten: its pass ends at once. Any phone in the list can do that with any other. When a new one is let
  in, each of the others says so the next time it is opened. On the box: `phone_remote phones`, `phone_remote forget
  <name>` (here and below that is `/userdata/system/services/phone_remote`)
- How safe the code is: each address at home has codes and tries of its own (three codes in ten minutes, ten wrong ones
  a day), so nobody can use up or end yours. After twenty wrong ones in a day, from all of them, new codes have eight
  digits; one with six is taken until the fortieth, any at all until the thousandth. So whoever guesses without a break
  and from any number of addresses has at most 40 / 1,000,000 + 960 / 100,000,000, which is one chance in 20,000 a day,
  while the TV shows a card for each code. A restart does not begin the counting anew
- Who does that, or asks for twenty codes in ten minutes, from several addresses, does keep new phones waiting. Then
  `phone_remote code` on the box gives one that goes by none of these limits. It has eight digits, three minutes, twenty
  tries from one address and a thousand in all: one chance in 100,000 for each code that you ask for there
- A phone that is let in can do what somebody with the remote in hand can do, in Kodi too. There are no lesser rights: a
  child's phone sees every game and film that yours does, but what is hidden in the games menu nobody's does
- What was played and watched last is seen by every phone that is let in, unless `continue`, `recent_own` or `recent`
  says otherwise. Every phone that is let in can change `continue`, `recent`, `films` and the days in Settings;
  `recent_own` only the box can. Posters come to the phone straight from TMDB
- There is no HTTPS: whoever can read the traffic on your Wi-Fi can copy a phone's pass. Keep guests and gadgets on a
  network of their own
- Other websites cannot use it through your browser: foreign host names, origins and content types are refused
- The TV is known by the certificate that it had when its code was typed. When the TV's port for the keys
  shows another certificate than the one for the code, it is not connected
- The box tells everybody at home that it is there: its name, its port and a number. The app gives a phone's pass to a
  box at a new address only when that one proves, for that address, that it knows the pass already
- The service runs as root, because Batocera does. Change Batocera's root password and close its file share first:
  whoever gets in there needs no code

## As an app

`android/` is the page as an Android app (a browser cannot install a page without HTTPS). It looks for the box,
remembers it, and shows that one page and nothing else; changes to the page need no new app. It speaks to addresses of a
home network only. A long press on its sign, "Another box", chooses anew. Before a phone's pass goes anywhere, the box
proves that it knows it: in each Wi-Fi, and again whenever somebody comes back to the app. Its own name under the icon
is Batocera remote (`android:label` in `AndroidManifest.xml`); on the page and in its list stands the `name` of the box.

**On the lock screen.** While something is on, the app can show it there and among the notifications, as other players
do: name and picture, the bar with where the film is, pause, ten seconds back and thirty on. The phone's volume keys move
the volume of the TV or the box while it plays. It is off at first: the app asks once, after something was started from
this phone; later it is "Lock screen" at the end of the first page.

- It is Android's own player for something that plays elsewhere. It begins when something is started here, or when the
  app is opened while something is on; not when somebody else starts something, or a "Ready" that waits for longer,
  while the app stays closed
- No button there ends a film: pause is what a thumb looks for, and Stop is in the app, one tap on the player away.
  Winding stops half a minute before the end, so a thumb that slips can go back. A game has no pause, only Quit at the edge, which needs a second tap within five seconds and a phone that is not locked. The
  other buttons work on a locked phone
- A tap on the box's name opens Android's own list of places to play to. "Stop casting" there ends nothing on the box; the
  name comes back when the app is opened
- The bar is there when Kodi says how long it is, not for a live stream. It runs on by itself: nobody asks every second
- A box from before app 1.5 does not say where the film is: then there is pause alone
- Who hides what notifications say on the lock screen sees neither name nor picture there
- Only on the Wi-Fi at home, and nothing stays connected: 200 small questions an hour while the screen is on, 2 seconds
  apart while something starts, about 4 an hour while it is dark, none once it has ended. It ends 3 minutes after the
  last thing did and 2 minutes after the box stops answering (later in the dark, where nobody sees it), after an hour of
  pause, and 12 hours after the last tap

Build: `cd android; ./gradlew assembleRelease` with Java 17 and the SDK's path in `local.properties`. The debug build
finds `tests/demo.py 8197` from a virtual phone, too.

**The key.** An app is updated only by one that is signed with the same key, so the key of a release is made once, kept
for good and never lies in the repository:

    keytool -genkeypair -keystore remote.jks -alias remote -keyalg RSA -keysize 4096 -validity 10000

`android/signing.properties`, which git ignores, says where it is; without that file the build is not signed and no
phone takes it:

    storeFile=C:/somewhere/safe/remote.jks
    storePassword=...
    keyAlias=remote
    keyPassword=...

## Tried on

| | What was seen there |
|---|---|
| Batocera 42 on a small office PC (Intel i5-6500T), in daily use | all of the page: games started, and quit on 19 systems; films and episodes with a changed build of Fen Light, not with the one that its authors publish; Ready, with a stand-in controller; Kodi opened and closed |
| Batocera 43 | nothing: only its source was read |
| Batocera 44 in a virtual machine | the install line on a new box, a phone let in, a game started and quit, Yes and No to its question about BIOS files, Kodi opened, `--remove`. No TV and no films |
| TV: a TCL with Google TV | on and off, volume, mute, arrows, Home, Back, typing, HDMI 1. It does nothing at the keys for HDMI, so its address is used |
| TVs of Sony, Philips, Xiaomi and Hisense | nothing: the addresses of their inputs are what others have found |
| Phone: Android | the page in Chrome, and the app 1.2 on a real phone. The app 1.5 only in the Android emulator, 14 and 17: the lock screen too |
| iPhone, iPad | nothing |

If you have tried it on something else, an [issue](../../issues) with what you saw is welcome.

## Tests, and changing something

[CONTRIBUTING.md](CONTRIBUTING.md) says how to run the page on a computer without a box, how to run the tests, and what
to look out for.

## Support

If this saved you some time, you can buy me a coffee. It stays free either way.

[![Buy me a coffee](https://img.shields.io/badge/Buy_me_a_coffee-187542?style=for-the-badge&logo=buymeacoffee&logoColor=white)](https://buymeacoffee.com/carsore)

## Licence

MIT, see `LICENSE`. What is in here from others: `THIRD-PARTY.md`.

This product uses the TMDB API but is not endorsed or certified by TMDB. Not made by or affiliated with Batocera, Kodi,
Google or any maker of TVs or games.
