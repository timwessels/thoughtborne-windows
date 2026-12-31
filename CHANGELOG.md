# Changelog

All notable changes to Thoughtborne are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Pause a recording and carry on with it: `Ctrl+Alt+P`.** In the middle of a dictation,
  `Ctrl+Alt+P` pauses the recording and a second press resumes it. `Ctrl+Alt+W` resumes a
  paused recording too, unless it is set up as a toggle. What is said during the pause is
  not recorded, and the result stays one recording with one transcript. The stop keys and
  cancel work from a pause as always, and the microphone stays open while paused. The
  recording strip in the console shows `PAUSED` and names the pause key, the key overview
  and the Hotkeys tab of the settings app list the new action, and the F-keys preset keeps
  the same combo for it. With Soniox Live the first pause ends the live session, and that
  recording's text comes from the saved audio through the Soniox file engine, a few
  seconds later instead of at once. **If your `personal_settings.json` binds `ctrl+alt+p`
  to another action** (the example file suggested it for `exit_program` in 1.2.0 and
  1.3.0), the pause now takes that combo: your entry is ignored with a warning in
  `thoughtborne.log` and that action is back on its default. To keep your combo, add a
  `pause_recording` line with a different one to the file, or use the settings app: move
  the pause to a different combo there first, then give your action its combo again. See
  D-034 (#350).
- **Every engine has its own hotkey, so you can switch without looking at the console.**
  `Ctrl+Alt+Shift+1` selects ElevenLabs Scribe v3, `Ctrl+Alt+Shift+2` Soniox Live v6,
  `Ctrl+Alt+Shift+3` Soniox v6, `Ctrl+Alt+Shift+4` Groq Whisper Large v3 and
  `Ctrl+Alt+Shift+5` Groq Whisper Turbo v3, whichever engine is active. `Ctrl+Alt+L` still
  steps to the next one, and an engine selected either way is remembered for the next
  start. If the selection is not possible, for example because the API key is missing, one
  longer, low tone plays, the previous engine stays and the console says why. The console
  and the settings app show the combination next to each engine, and all five can be
  changed like every other hotkey. Hold Shift until the digit is pressed: `Ctrl+Alt+4`
  exits the tool. **If your `personal_settings.json` binds one of the five combinations to
  another action,** the engine now takes it: your entry is ignored with a warning in
  `thoughtborne.log` and that action is back on its default. To keep your combination, add
  a line for that engine with a different one (the example file lists the action names), or
  use the settings app: move the engine first, then give your action its combination
  again. See D-038 (#355).
- **Three short, soft tones when the microphone delivers nothing.** Whoever dictates into
  another window does not see the console, and used to find out only after stopping that
  nothing had been recorded. Now the tones play, once per recording, when about ten
  seconds of recording have brought no sound at all, or when the recording ends because
  the microphone is lost. The console says the same and what to do. Once a recording has
  brought any sound, silence no longer counts, so muting the microphone in the middle of
  a dictation stays quiet. The tones can be switched off in the settings app, on the
  *Startup & windows* tab. The old check for exact digital silence, which never fired, is
  gone. See D-035 (#119).
- **The test ladder now follows a dictation all the way, from the microphone to the
  inserted text (#28).** Until now every station was tested on its own, so a mistake
  between two of them went unnoticed. The new driver, `test_dictation_path.py`, also
  checks that a recording survives an exit, a crash, a failed save and a lost microphone.
- **How to start Thoughtborne with Windows, and why a Bluetooth headset cuts off the start
  of a dictation.** Neither was explained anywhere. To have the tool start at sign-in, copy
  its Start-menu entry into the Startup folder of Windows. The READMEs and the *Startup &
  windows* tab of the settings app describe the steps, for a git clone too, and
  uninstalling removes that copy along with the Start-menu entry. Under Troubleshooting,
  the READMEs explain why the headset comes in late and name two ways around it (#185).
- **A notice at startup when a newer release is out.** Until now nobody learned of a new
  version without going to look for it. At each start the tool now asks GitHub for the
  number of the latest release. If yours is older, the console shows both numbers and the
  address that says what is new and how to update. The tool downloads and installs
  nothing, takes only a version number from the answer, and never waits for it. The
  request carries no key and nothing about your use; as with any web request, GitHub sees
  your IP address. The check can be switched off in the settings app, on the *Startup &
  windows* tab. Versions up to 1.3.0 do not have the notice. See D-037 (#136).

### Changed

- **`Ctrl+Alt+R` now always has something to retry: the last recording, on the current
  engine.** So far the key only took a recording whose transcription had failed. Now, with
  no failed one waiting, it transcribes the last recording again, so a dictation that came
  out badly can be repeated on another engine: switch with `Ctrl+Alt+L`, then press
  `Ctrl+Alt+R`. A failed recording still comes first. The new text is inserted at the
  cursor in addition to the old one, and both transcripts stay in `history/` when the
  engines differ. The key does nothing while a transcription is still running, unless a
  failed recording is waiting, and it does not reach back past a restart of the tool. The
  labels in the key overview and the settings app no longer say "failed". See the
  2026-12-26 addendum to D-001 (#351).
- **The engine selected when you stop transcribes the recording.** Whoever switched from
  Soniox Live to another engine in the middle of a recording was told that the new one was
  now transcribing, but still got the text from Soniox Live. Now it comes from the new
  engine, for the whole recording and with that engine's waiting time. This holds for
  `Ctrl+Alt+L` too. After a switch to Soniox Live during a recording, the Soniox file engine
  transcribes it, as before, but the console no longer reports an empty live result first.
  See D-038 (#355).
- **A dead connection is reported sooner, with one limit for every engine.** Connecting to
  a service now takes at most 5 seconds per server address. Until now ElevenLabs had 10
  seconds, and the Soniox file engine had no limit of its own and could take over 40
  seconds to say "no connection". Now ElevenLabs says so after 5 seconds and Soniox,
  which has two addresses, after 10. When only the first of the two does not answer, the
  text now comes about 16 seconds sooner. Soniox Live, which connects at the start of a
  recording, goes from 10 seconds to the same limit. Groq still tries up to three times
  before it gives up, because that also bridges a short overload of the service. The
  limits for uploading and for waiting on a transcript are unchanged (#352, #253).
- **The settings window and the setup wizard open in German on a German Windows.**
  When no language is stored in the settings yet, they follow the Windows display
  language: German there, English everywhere else. A language picked with the header
  toggle still wins and stays. Anyone on a German Windows without a stored language
  sees German after the update; one click on "English" brings English back for good. Reset
  to defaults also returns to this language, the one a fresh install on that machine
  shows. The tool's console stays English. Supersedes D-015, see D-033 (#349).
- **"No subscription" stands unqualified again, and the Scribe verdict reads as the
  maintainer gave it.** On both start pages and in both READMEs the cost lines say "no
  subscription" without the added remarks on ElevenLabs' monthly plans; the list prices
  stay. Where the READMEs, `VISION.md` and the 1.3.0 notes called Scribe and Soniox equally accurate,
  they now say what the maintainer found in his testing: Scribe gave even better results
  than Soniox. The release note on the start pages also names the speed improvements,
  adds that English comes out in very good quality too, says the free route is Whisper
  through Groq, and sets its two key phrases in bold.
- **The log no longer contains dictated text or window titles.** `thoughtborne.log` used to
  hold the beginning of every transcript, so a short dictation was in it completely, and
  the titles of the windows involved in an insert. Now it says what the tool did: times,
  lengths, results, file names, window classes and program names. The full text of a
  dictation is in `history/`. When the last text is inserted again, the log now also names
  the recording it came from. Log files written before the update stay as they are. To get
  rid of the excerpts in them, exit the tool, close its settings window and delete
  `thoughtborne.log` and its numbered copies (`thoughtborne.log.1` and so on). See D-036
  (#170, #42).
- **The pre-release sandbox check tests the current commit and reports a failed start
  sooner.** Without switches it used to install a hand-copied installer together with the
  code of the last release. Now it installs the dev build of the current commit through
  the real setup, refuses a missing or outdated build, and names the version it
  installed. When Windows Sandbox does not start, the check says so after five to seven
  minutes instead of twenty and names a way out. Maintainer tooling, nothing changes in
  the tool itself (#307).

### Removed

- **The `pyautogui` library is gone, and an install no longer has to build packages from
  source.** The library was there for a single keystroke, the Enter that sends the text
  after `Ctrl+Alt+D`. The `keyboard` library, which already presses the `Ctrl+V` before
  it, now presses that Enter too, and the key works as before. A new install brings seven
  packages fewer, or eight on Python 3.11, where the image library Pillow came along
  unused. Six of them are published only as source code and had to be built on the user's
  machine. What is left comes ready-made on a PC with an Intel or AMD processor; on
  Windows on ARM, PyAudio still has no ready-made package (#257).

### Fixed

- **Soniox Live delivers the whole text, or it comes from the saved recording.** Soniox
  Live transcribes while you speak, and until now it could lose words without saying so.
  What you said before the connection stood, usually in the first half second, was
  missing from the text, and with push-to-talk from the recording too. On a congested
  line a piece could be missing in the middle, and a connection that broke right at the
  stop could leave half a text. Now the audio waits until it can be sent, and a live text
  counts only when Soniox has confirmed the end of the whole recording. Otherwise the
  Soniox file engine transcribes the saved recording, as it already did when a live
  session broke off. On a bad connection that decision takes up to 10 seconds after the
  stop; a normal dictation is as fast as before (#251).
- **With Soniox Live, two quick dictations no longer mix, and start, cancel and pause no
  longer wait for the network.** When a new recording started while the last one was
  still being saved, the first text could get the words of the second. And on a slow or
  dead line those three keys could block every hotkey, for seconds or for good. Now each
  recording has a connection of its own, and none of them waits for it. The self-test
  (`Ctrl+Alt+T`) no longer ends the live session of a running recording either (#251).
- **A stop key no longer inserts the text of an older recording.** Pressed while nothing
  is being recorded, `Ctrl+Alt+A`, `D` and `H` insert the last transcript again. If the
  last recording was still being transcribed or had failed, that was the text of the one
  before it, and `Ctrl+Alt+D` sent it off with Enter. Now these keys insert the text of
  the last recording or nothing, and when it is nothing, the console says why. A recording
  without speech counts as the last one too, even one started by accident: the text before
  it is then only in the history folder (`Ctrl+Alt+6`). A recording cancelled with
  `Ctrl+Alt+X` still does not count (#353).
- **The keys work while a lost microphone reconnects.** When the microphone drops out during
  a recording, Thoughtborne opens it again, which takes a second or two. A key pressed in
  that time was treated as if nothing were being recorded: `Ctrl+Alt+A`, `D` and `H`
  inserted the previous dictation, `D` with Enter, and the recording went on. Now they end
  the recording and deliver what was said up to the dropout, and cancel and pause work too
  (#353).
- **A text that did not arrive is no longer reported as inserted, and Enter is not
  pressed.** In some text fields, such as the one in Notepad++, Thoughtborne can measure
  whether the text arrived. If it had not, even after a second try, the console still
  showed `OK`, and `Ctrl+Alt+D` pressed Enter in whatever window was in front. Now the
  console says that the insert failed and names the keys that insert the text again. They
  do so until the next recording. Browsers, terminals and most chat apps give no usable
  answer, so nothing changes there (#255).
- **When another program overwrites the clipboard just before the insert, the dictation is
  copied again.** Thoughtborne inserts through the clipboard, and another program can
  write to it between the copy and the paste. Until now, that other text was inserted
  instead of the dictation, and `Ctrl+Alt+D` sent it off. Now Thoughtborne copies the
  dictation once more before it pastes. If the clipboard still holds something else after
  that, it is inserted as before, with a warning in the console (#255).
- **A recording started at exactly the wrong moment can no longer stop the recording
  loop,** which would have left the tool unable to record until a restart; found by
  reading the code, not seen in use (#119).
- **English dictation works on every engine, with nothing to switch.** Until now every
  request told the service to expect German. ElevenLabs and Soniox returned English
  speech correctly all the same, but the two free Groq engines turned it into broken
  German. Now ElevenLabs and Soniox are told to expect German and English. Groq accepts
  only one language, so it gets none and detects it. German stays as it was: of 28 real
  dictations the Soniox file engine returned every one unchanged, ElevenLabs differed no
  more than between two runs with the same setting, and on Groq the only one of 14 that
  changed was a near-silent recording. In `config.py`, `DICTATION_LANGUAGES` replaces
  `LANGUAGE` and `SONIOX_LANGUAGE_HINTS` (#8).
- **The READMEs and the website name Groq's current free limits.** Groq has lowered them: per model, 100
  requests and two hours of audio a day instead of 2,000 requests and eight hours.
- **The logo at the top of the website no longer falls apart on phones.** The masthead
  there was live text: block characters in a monospace font. Phones take those
  characters from a different font than the spaces between them, so the letters of
  "THOUGHTBORNE" slid out of line and the word was cut off at the edge (seen on a
  Samsung Galaxy S21 Ultra, in Firefox and in Chrome). The logo is now a drawing that no
  font can reshape, and it scales with the screen instead of being clipped. One script,
  `assets/logo/make_pixel_svg.py`, now writes every SVG form of the pixel logo (the
  README header, the site hero, the favicon), and a new ladder driver,
  `test_pixel_svg.py`, holds each of them to the console's masthead.
- **A log that cannot be written no longer disturbs a dictation.** On a full disk, or when
  another program held the log open just as it had reached its size limit, writing a line
  could fail in the middle of a hotkey, a recording or an insert. Now such a line is
  dropped, and logging resumes by itself once the cause is gone. While another program
  holds the full log open, no line is lost: the log grows past its limit until it can start
  a new file. Found by tests, not seen in use (#170).
- **An API key with a space inside its quotes works.** With `KEY="abc "` in `.env`, every
  request to ElevenLabs, Groq and the file-based Soniox engine failed, and the error message
  wrote the key into the log. Now the space is removed (#170).
- **Help texts point to places that exist.** When a service rejected your API key, the
  console sent you to a Start-menu entry that is long gone. Now it names the key that
  opens the settings, `Ctrl+Alt+G` unless you changed it, and says that saving restarts
  the tool while the recording waits. A failed self-test names that key too, and so does a
  model switch that finds no other engine available, which used to send you to `.env`.
  When no service can be started at all, the console no longer suggests copying
  `.env.example` to `.env`, which could have overwritten your keys. The Groq card in the
  settings window states the current free limits: up to 100 dictations and two hours of
  audio a day for each of the two Groq engines. Where the window mentions `Ctrl+Alt+L` or
  `Ctrl+Alt+G` in its explanations, it now says that these are the defaults. An error from
  Groq takes one line on the console, and the log keeps the full error (#127).
- **An update finds your installation outside the default folder, too.** Whoever had
  installed into a folder of their own and did not set `THOUGHTBORNE_INSTALL_DIR` again
  for the update got a second, empty installation in the default folder, and keys,
  settings and recordings seemed to be gone. Now setup updates the folder it last
  installed into; the variable still takes precedence. If that folder is on a drive or
  network share that cannot be reached, setup stops and says so. **If you have a folder of
  your own and are updating from 1.3.0 or older, set the variable to it once more and run
  the one-liner.** Do not use `setup.bat` in your folder this time, because that is still
  the old setup. The same step helps if you already have a second installation: updates
  and the Start menu then go to your folder again. The READMEs show the line to enter
  (#176).
- **`Thoughtborne.bat` no longer takes an installation in a folder of your own for a
  download folder.** It showed that warning at every start and waited for a key (#176).
- **Setup and uninstaller go ahead as soon as the tool is closed.** After you closed the
  console window with the X, both could claim for up to three minutes that Thoughtborne
  was still running. Now they check whether it really is (#176).
- **Setup says so when the Start-menu entry is missing.** If Windows did not create it, a
  warning scrolled by, but the last lines still read "Setup done." (#176).
- **`Thoughtborne.bat` starts when the name of the Windows user folder contains a closing
  parenthesis.** Until now it stopped with a syntax error. Found by a test, not seen in
  use (#176).

## [1.3.0] - 2026-11-25

The recommended release — it supersedes 1.2.0.

**Why this release.** Thoughtborne's aim is to offer, at any time, the best available
model for dictating in German. In the maintainer's testing, ElevenLabs' new Scribe v3
gave even better results than Soniox; it is also clearly quicker, and its text comes
back tidied. So it joins the lineup as a fifth engine and is the new built-in default.
Nothing was taken away for it: both Soniox engines stay, and dictating free of charge
on Groq works as before.

**The highlights**, each with its full entry below:

- **ElevenLabs Scribe v3 is the fifth engine and the new default (#343).** It needs a
  key of its own, and you should switch off model training in your ElevenLabs account
  before you use it. Without an ElevenLabs key, the tool starts where it did before.
- **If you dictate with Soniox Live, update before 15 January 2027 (#341).** From that
  day Soniox refuses the way 1.2.0 and earlier sign in to a live session, so
  `soniox-live` stops working in those versions. 1.3.0 signs in the new way.
- **Both Soniox engines run on Soniox v6 (#342),** and the `soniox` file engine answers
  about two seconds sooner on short dictations.
- **The text arrives sooner on every engine (#345):** a clipboard insert finishes 0.4 s
  sooner, Soniox Live hands over the text about a second sooner, and a recording is no
  longer encoded to MP3 twice.
- **A dictation stays retryable when the tool ends while it is still being transcribed
  (#259).**
- **Python 3.11 is the minimum (#344).** On the standard uv install there is nothing to
  do.

### Added

- **ElevenLabs Scribe v3 joins the lineup as a fifth engine (#343).** The new engine,
  `elevenlabs`, sends the finished recording to ElevenLabs in one request and gets the
  text straight back. In the maintainer's testing it gave even better results than the
  `soniox` engine, and in his measurement on 25 real German dictations it was clearly
  quicker, most of all on long dictations. It is the one engine that tidies the text: fillers, false starts
  and repetitions are dropped and the tone turns a little more formal (German "mal"
  becomes "einmal", short forms are written out). That is a fixed part of the engine,
  not a setting. The `terms` list of your vocabulary is sent along, and ElevenLabs adds
  a surcharge for it. The engine needs a key of its own, `ELEVENLABS_API_KEY` in `.env`,
  with its own card and live check in the settings app. **Before you use it, switch off
  model training in your ElevenLabs account:** by default, ElevenLabs may use what you
  send it to train its models. The README's "API keys" section says where the switch is,
  what the tool asks to delete and what ElevenLabs leaves open. New archive files carry
  the token `Scribe-v3`.
- **A "Common questions" section on the website, and search wording in its head.**
  Both start pages now answer four questions in plain sentences: what Thoughtborne
  is, whether it works offline (it does not, by design), whether it dictates into
  ChatGPT and Claude Code, and how it differs from Windows voice typing. The page
  titles and meta descriptions use the words people search with ("Diktiersoftware",
  "dictation app") where they said "hotkey dictation", and the structured data now
  names the site, the maintainer and the repository.
- **Search-engine groundwork for the website.** The site now serves a
  `robots.txt` (everything crawlable, pointing at the sitemap) and a
  `sitemap.xml` listing the two indexable pages with their language alternates;
  both start pages carry Schema.org `SoftwareApplication` structured data
  (free, Windows, open source, download link). The `www.` alias, which used to
  answer with a full duplicate of the site, now 301-redirects to
  `thoughtborne.app`. The German start page also carries the Google Search
  Console ownership tag — removing it would un-verify the property. Both
  start pages now open their meta description with the search terms people
  actually use — "Kostenlose Open-Source-Diktiersoftware" / "Free,
  open-source dictation tool" — instead of the generic "Diktier-Tool" /
  "dictation tool" phrasing.

### Changed

- **Enter follows the paste sooner, and every clipboard insert finishes sooner (#345).**
  After each clipboard insert the tool went on watching the clipboard for another
  0.4 s — a diagnostic window from June 2026 (#29) whose question has long been
  answered — and the library that presses Enter added a pause of 0.1 s after it. Both
  are gone. With `Ctrl+Alt+D` the Enter now follows the paste after about 0.3 s instead
  of 0.7 s, and the OK line and the next insert come 0.4 s sooner (0.5 s with
  `Ctrl+Alt+D`). The one check that needs a wait — whether a retried paste landed —
  keeps a short wait of its own. Accepted on purpose: 0.3 s between paste and Enter is
  the gap the tool had before June 2026, and it is not tested against today's chat
  inputs; should an Enter ever arrive ahead of its text, that gap is one number to raise.
- **ElevenLabs Scribe v3 leads the lineup and is the built-in default (#343).** It is
  the first row of the lineup and the first stop of `Ctrl+Alt+L`, and a start with
  nothing else to go by lands on it. Without an ElevenLabs key, every start lands where
  it did before. With one, the new default takes effect wherever nothing is remembered
  or pinned, as on a fresh install. The engine you last switched to is still
  remembered, and a `defaults.api` you set still outranks everything (D-008); both
  still hold as long as their engine has a key. Where it has none, the start falls
  through in lineup order as before, and where that walk wraps around from the end of
  the lineup, it now reaches ElevenLabs Scribe first. With nothing remembered and
  nothing pinned, the settings window's **Engine at startup** field now names
  ElevenLabs Scribe even while no ElevenLabs key is entered. The field shows the
  built-in default and does not look at keys (D-028).
- **The live engine now sends its Soniox key with the connection (#341).** From
  15 January 2027 Soniox refuses the way a real-time session used to authenticate — the
  key inside the first message after the connection opens — which would have stopped
  `soniox-live`, the previous default engine, outright. The key now travels as an
  `Authorization: Bearer` header when the connection is made, the way the async engine
  has always sent it. Nothing changes in use: transcripts are the same, and a wrong key
  still surfaces as the same `[AUTH]` message, because Soniox reports it the same way on
  both paths (verified against the live service). Nothing new to install.
- **Soniox Live hands over the text about a second sooner (#345).** When a live
  dictation ended, the tool waited for Soniox to drop the connection before inserting
  the text — about 1.1 s every time, although the session was over and the transcript
  complete. It now waits at most 0.2 s, and the connection still closes normally
  (checked against the live service). Cancelling a live recording, and quitting during
  one, are about a second quicker too.
- **Both Soniox engines now request the v6 generation (#342).** Soniox released v6 on
  3 November 2026 and will route requests for the v5 models to v6 after 15 December
  2026; the tool switches deliberately instead — `stt-rt-v6` for `soniox-live`,
  `stt-async-v6` for `soniox` — and says so: the two engines are now labelled
  `Soniox Live v6` and `Soniox v6`, and new archive files carry the tokens
  `SonLive-v6` / `Son-v6`. Existing files keep the `-v5` they were written with, which is
  harmless, since recordings and transcripts pair by timestamp. What you may notice: v6
  writes closer to how you spoke and keeps spoken short forms such as "hab" or "gibt's"
  more often than v5 did; the bare fillers ("ähm"/"äh") are still removed by the tool's
  own filter. The vocabulary block and the optional `soniox_endpointing` settings carry
  over unchanged (checked against Soniox's documentation and the live service). Engine
  ids, the remembered engine and `defaults.api` are unaffected; nothing to install, no
  setting to change.
- **The engine descriptions now say how good and how fast each engine is (#342, #343).**
  With v6 the two Soniox engines no longer differ in how tidy the text reads, but in
  accuracy and waiting time, so "verbatim" and "polished" stopped being true. The
  console lineup, the settings app and the README now read `elevenlabs` "excellent
  quality, fast", `soniox-live` "very good quality, instant", `soniox` "excellent
  quality, slower", `groq-large` "good quality, fast, free" and `groq` "decent quality,
  fastest, free". The README, the website,
  `llms-install.md` and `VISION.md` no longer describe `soniox` as the engine that
  smooths the text.
- **The `soniox` engine answers sooner (#342).** It used to open a fresh encrypted
  connection to Soniox for every step of a transcription — the upload, the start, each
  status check, fetching the text and the two deletions — so a good part of the wait
  after a dictation was spent connecting. All steps of one transcription now share one
  connection. What stays the same: the audio and the transcript are still deleted from
  Soniox's servers, the pause between two status checks is
  still half a second (checking faster measured no gain), and errors surface exactly as
  before. Measured with the real transcription class against the real Soniox service
  (not the running tool), the median wait drops by about two seconds on short
  dictations — 5.6 → 3.1 s for 12 s of audio, 10.0 → 6.4 s for 3 minutes. That
  comparison includes the switch to v6: on short dictations nearly all of the gain comes
  from the shared connection, on recordings of several minutes much of it from v6.
  Nothing to install, no setting to change.
- **The `soniox` engine hands over the text first and tidies up at Soniox afterwards
  (#345).** It still deletes the uploaded audio and the transcript from Soniox's servers
  after every dictation, failed ones included, but now right after handing over the
  text instead of before. That takes about a quarter of a second off every dictation
  with this engine: measured with the real transcription class against the real
  service, the text came back 0.25–0.28 s after Soniox delivered it, and now within a
  few milliseconds. A normal exit waits for the clean-up, which is usually done
  within half a second of the text; on a dead network it can hold up the end
  of the tool for some seconds after "Program ended". A crash, or closing the console
  window, in that moment can leave the upload on Soniox's servers, which delete it after
  30 days. The `elevenlabs` engine already works this way (#343).
- **Locked `certifi` bumped from 2026.5.20 to 2026.10.23 and `pillow` from 12.3.0 to
  13.0.0.** `certifi` is the list of certificate authorities the tool checks its
  providers' TLS certificates against; the new version clears a security advisory about
  root certificates (emSign) whose intermediate keys were compromised. Soniox, Groq and
  ElevenLabs still verify against the new list (checked on all four hosts the tool
  talks to).
  `pillow` 13.0.0 clears a batch of advisories about reading and writing crafted image
  files. Thoughtborne never opens an image while it runs — `pillow` only comes along as
  a transitive dependency of `pyautogui`, and only on Python 3.11 — so that half is
  hygiene for what the installer puts on a user's machine, not a fix for a reachable
  vulnerability.
- **Python 3.11 is now the minimum; Python 3.10 is no longer supported (#344).** Python 3.10
  stopped receiving security fixes in October 2026, and its libraries have begun to
  follow: `pillow` 13.0.0, the release that fixes the advisories above, no longer
  installs on 3.10. On the standard uv path there is nothing to do — uv replaces a
  Python 3.10 environment with a newer Python on the next start, downloading one if
  needed. The pip path no longer supports Python 3.10 either: move to 3.11–3.12 or
  3.13.1+ before updating.
- **The text arrives sooner after long dictations (#345).** Every recording was encoded
  to MP3 twice: once as the working file the engines get, once for `history/audio/`. The
  archive file is now a copy of the working file, so the archive holds the very file the
  tool worked with, and the second encode drops out of the wait for every engine. In the
  maintainer's logs it took about 0.2 s on a dictation of one to three minutes and about
  1.3 s beyond six minutes.
- **The website describes 1.3.** Both start pages now name ElevenLabs Scribe as the
  fifth engine: in the feature list, among the sign-up tiles, in the cost section (list
  price $0.20 per hour of audio) and in the questions section. They say that ElevenLabs
  may use what it receives for training until you switch that off in your account, and a
  short note under the install box announces the release. The terminal screenshot still
  shows the four-engine lineup of 1.2.0.

### Fixed

- **A dictation stays retryable when the tool ends while it is still being transcribed
  (#259).** Every recording is archived before it is transcribed, but the tool only
  remembered it for `Ctrl+Alt+R` once its transcription had failed. If the tool ended
  while the engine was still working — the exit hotkey, Ctrl+C, a restart from the
  settings app, a crash — the recording stayed in `history/audio/` but was never
  offered again. On 2026-10-29 four dictations went untranscribed that way while a
  provider hung and the maintainer ended the tool three times within three minutes.
  The retry offer is now written as soon as a recording is archived and removed once
  its transcript comes back, so the next start shows the RECOVERED panel and
  `Ctrl+Alt+R` transcribes it. As before, only the newest such recording is offered. A
  transcript that was saved but never inserted is not offered again; its text is in
  `history/transcripts/`.
- **The FAILED panel no longer names a rate limit it cannot know about.** When a
  service answered with HTTP 429, the panel said "catching its breath (rate limit)"
  and "Too many requests". A service sends that status for its own overload as well:
  ElevenLabs did so on 2026-11-18 during an incident on its side, while the tool had
  a single request open. The panel now says "Overloaded or rate limited -- give it a
  minute, then retry", for every engine. What the service answered is in
  `thoughtborne.log`, as before.
- **A key pressed just before a paste no longer turns it into another shortcut (#345).**
  Before pasting, the tool waits until Ctrl, Alt, Shift and Win are released, but it
  sent Ctrl+V about 0.2 s after that check. A modifier pressed in between — the next
  hotkey, or AltGr — went out with it, so the target received something like
  Ctrl+Alt+V and the text did not appear (seen once for certain and once very likely
  in the maintainer's logs). The check now runs again right before Ctrl+V. If the key
  stays down for two seconds, nothing is sent and the insert is reported as failed,
  with the transcript left on the clipboard. The same gap before the Enter of
  `Ctrl+Alt+D` is not part of this change.
- **The website declares its character set in the HTTP header.** The host sent
  `text/html` with no charset. Browsers read the `<meta>` tag and never noticed, but a
  client that trusts the header alone decoded the pages as ISO-8859-1 and read "fÃ¼r"
  for "für" — the fetchers behind scrapers and AI assistants among them. `.htaccess`
  now sets UTF-8 and adds baseline security headers (`nosniff`, a referrer policy, a
  first-party content security policy); the screenshot carries its dimensions, so the
  page no longer shifts while it loads.
- **No more stray ". ." after a removed filler on the live engine (#342).** Soniox Live
  sometimes writes a filler as "Ähm,." — comma and period glued together. The filter took
  only the comma with the filler and left the period standing, so "… behoben ist. Ähm,.
  Dieses …" came out as "… behoben ist. . Dieses …" (likewise ", ." and ": ."); it now
  takes both.

## [1.2.0] - 2026-09-23

The recommended release — it supersedes 1.1.0. This block folds in the three release
candidates (1.2.0rc1 of 2026-09-16 through 1.2.0rc3 of 2026-09-22) and what landed after.

### Added

- **One key can now start AND stop a recording (#336, D-029).** Binding the
  `start_recording` combo to exactly one of the four stop actions in the `hotkeys`
  block turns that key into a toggle: press to start, press again to stop and deliver
  exactly as that stop action's own key would, press again for the next recording — the
  request behind #287, on a bare `pause` key for instance. Either half of the pair on
  its own is enough; every other duplicate stays a collision, with the warning it
  always had and the defaults still working. It can be set in the settings app's
  capture field too, which confirms the pair with a line under the table. Two
  consequences come with the design: the partner's own default combo becomes unbound,
  and its press outside a recording now starts one instead of re-inserting the last
  transcript — re-inserting stays on the remaining stop keys.

- **The settings app can now capture Thoughtborne's own combos (#335).** Pressing
  `Ctrl+Alt+W` in the capture field used to start a recording instead of landing in the
  field: Windows delivers a registered hotkey to its owner, so every combo already in use
  fired its action, and reorganizing or swapping hotkeys was effectively impossible — the
  old advice to quit Thoughtborne first was not even actionable, since the settings window
  opens from the running tool. While a capture arms, the tool now releases its global
  hotkeys and the field arms only once the tool has confirmed it, so the "press the combo"
  prompt never promises what does not hold yet. Every way a capture ends — combo captured,
  Esc, focus lost, window closed — brings them back within a fraction of a second, and no
  timer in the tool ends the release; if the settings app dies while the field is armed,
  restarting Thoughtborne is what brings the hotkeys back (D-031, see *Fixed* below).
  While the field is armed no hotkey works, the stop keys included; a recording in progress
  keeps running and push-to-talk keeps working. If another application grabs one of the
  combos in that window, one warning in the log names it — nothing is lost silently. The
  capture hint now only mentions combos held by other applications.

- **Backup before loss: the settings save protects what it cannot carry (#263, D-026).**
  A save or reset that meets a `personal_settings.json` it cannot fully carry into its
  result — corrupt JSON, a file saved in the wrong encoding, or single invalid entries in
  the app-managed settings — first renames the found file to a timestamped
  `personal_settings.backup-YYYY-MM-DD_HHMMSS.json` in the same folder and only then
  writes. No backup, no overwrite: if that rename fails, the save aborts with the file
  untouched. The file is probed fresh at write time, so one that broke *while the settings
  window was open* is caught too — the case where nothing warned at all. A normal save
  over a healthy file creates no backup, backups are never auto-deleted and never read by
  any loader, and the log records every backup with the reasons; the window itself stays
  silent about file health.

- **27 more bindable keys (#325).** The navigation cluster (Insert, Delete, Home, End,
  PageUp, PageDown), the arrow keys, the numpad (digits, operators and decimal), Pause and
  Scroll Lock can now be hotkeys — in the `hotkeys` block of `personal_settings.json` and in
  the settings app's capture field alike. Any supported key binds bare, without modifiers,
  in both lanes (D-027): the capture field's F-keys-only restriction is gone, and a
  globally bound bare letter is the user's call to make and undo. The one technical
  exception: Ctrl combined with Pause or Scroll Lock is rejected with the usual warning —
  with Ctrl held, Windows delivers a different key code (VK_CANCEL), so such a combo would
  register but never fire. The console and the settings app show the new keys in short form (Ins, PgUp,
  NumDec, ScrLk, …); the README twins carry the practical notes (Scroll Lock still toggles
  its lock state, numpad hotkeys need Num Lock on, RDP client shortcuts).

- **The RECOVERED panel's two flags are now held to branching (#311).** Whether a recording
  was saved cleanly or rescued after a hard kill, and whether the hotkeys came up, decide
  what that panel says: the cause it names and the retry instruction it gives. Nothing
  checked that they still decide anything. Had one of them stopped reaching the copy, every
  framed line would have measured its usual 70 cells and read like ordinary prose, while the
  panel claimed a hard kill for every clean rescue and pointed at hotkeys that were working —
  a flag does not make a surface go quiet, it makes it state the wrong thing. The console
  test driver now renders both states of each flag with everything else held equal and
  requires the two screens to differ; no wording is pinned, only that the flag still picks.
  The OK strip's *sent* flag stays uncovered on purpose: that strip is on screen dozens of
  times a day, so a missing `+ sent` is something a person notices.

- **The settings reader now speaks at the block level too (#327, D-026).** Until now a
  whole block of `personal_settings.json` could disappear without a word: a block written
  as something other than an object (`"push_to_talk": "on"`) was dropped in silence, and a
  mistyped block name (`hotkyes`, `vocabluary`) was completely invisible — no log line, no
  console line, the tool simply running on defaults while the file looked right. Both now
  leave a warning in `thoughtborne.log` and on the console at startup, a mistyped name with
  the nearest known one offered (*did you mean 'hotkeys'?*) and an unrecognizable one with
  the list of blocks that exist. Keys starting with `_` stay reserved for comments and are
  never flagged, whatever they hold, and the file itself is never touched — the warning is
  the remedy. The test ladder also covers the read paths that had none: every `push_to_talk`
  and `soniox_endpointing` validation rule read back as the values a running tool would use,
  the vocabulary's arrival in both real Soniox requests, and three complete settings files
  driven through the whole load path on every run — the 2026-04 and 2026-07 shapes, plus one
  carrying a retired value beside a block this version does not know — so an old file quietly
  losing its meaning becomes a failing test rather than a surprise.

- **A startup size guard for the Soniox context (#286).** The `vocabulary` block travels to
  Soniox as context, under a service limit of 8,000 tokens (roughly 10,000 characters), and a
  context over that limit is rejected outright — on the default live engine every dictation
  would then fail, reported as a service problem that never points at the file the user
  edited. The tool now measures the context it is about to send at startup and warns in
  `thoughtborne.log` and on the console above 7,500 characters — deliberately below the
  documented equivalence, because a character count only estimates tokens and German
  vocabulary can run out of them earlier. The warning names the measured size and the block to
  trim; nothing is shortened, nothing is held back and no start is blocked — the context goes
  out unchanged, the tool just says out loud what it is about to send.

- **The dev build prints its own install command (#322).** Handing `THOUGHTBORNE_ZIP` to
  `setup.ps1` inside a nested `powershell -Command` one-liner silently loses the variable on
  Windows PowerShell 5.1, whose native-argument re-quoting drops the embedded quotes — and an
  unset variable is, by design, a normal release install, so the wrong build lands without a
  word. `setup.ps1` now also takes the ZIP path as a plain parameter (`-Zip`), which arrives
  intact through `-File` from every shell, and `build-release-zip.sh --dev` prints the
  ready-to-paste install command with real Windows paths — the same literal line for
  PowerShell, CMD and a WSL shell. The env lane stays.
- **A tip on the hotkey tab: use a mouse button (#316).** A mouse button can drive
  Thoughtborne — through the mouse's own software, which sends the key combination the tool
  already listens for (D-022). Nothing said so anywhere, so the route was invisible to anyone
  who did not already know it. A tip box now sits in the hotkey tab's Individual actions
  section, between the capture advisory and the table of actions, where someone is about to
  bind keys of their own: assign the Thoughtborne combo to a mouse button in your mouse software
  — and mouse gestures, where the software offers them, put the whole dictation loop on one
  button (drag up to record, left to insert, right to insert and send, down to transcribe
  only). A link line opens the new README section, the German one from a German window and the
  English one from an English window. The READMEs carry the full recipe at the end of
  Customization, including the free X-Mouse Button Control for anyone with no mouse software,
  whatever the make of mouse. Text only — no detection, no dialog, no new key lane.
- **Install the current checkout the way a user installs a release (#306).** Everything that
  exists only on the install path — the Start-menu shortcut, the Installed-apps entry with its
  icon and version, an in-place update over an existing install — could be looked at only by
  publishing a release first, because `setup.ps1` fetched `thoughtborne.zip` from a release URL
  and from nowhere else. It now also stages a local file: `THOUGHTBORNE_ZIP` names an absolute
  path to a ZIP, and everything after it — strip-if-present, the denylist copy, `uv sync`, the
  shortcut, the registry entry, the hand-off start — is the run a released install gets. There is
  no silent fallback: a path that still carries the quotes `set VAR="..."` leaves in it, or is
  relative, names no file, is not named `.zip` (`Expand-Archive` accepts no other extension, and
  would say so only deep in the extract) or cannot be read ends the run with a message of its own
  before the run has written anything, the uv bootstrap included, because a quiet fall-through to
  the release download would turn a test build into a release install without saying so. The run
  names its source in the parameter block and where it used to say `Downloading Thoughtborne ...`,
  under `-DryRun` too, and a `THOUGHTBORNE_VERSION` left over from an earlier test is reported as
  ignored rather than silently outranked. The other half is `build-release-zip.sh --dev`, which
  builds the same `git archive` ZIP and stamps `<version>+dev.<short sha>` into the
  `pyproject.toml` and the `uv.lock` inside it — both, because a lockfile still naming the old
  version is the trap `RELEASING.md` already warns about — so such an install reads
  `v1.1.0+dev.50854a6` in the masthead, in `thoughtborne.log`, in the settings window and in the
  Apps list, and is never mistaken for the v1.1.0 it replaced. Without the flag the script builds
  the asset it always did, byte for byte the raw `git archive`; dev assets go to `dist/dev/`,
  where the publish command cannot reach them, and are never published. The builder also says the
  two things a `git archive` cannot: that uncommitted changes are not in the build, and that a
  version has grown too long for the console masthead to show at all.
- **The console masthead says which version is running (#297).** The startup screen carried the
  wordmark and the tagline and never the one thing a bug report starts with. The tagline now sits
  flush with the start of the wordmark and the version flush with its right edge, the two of them
  bracketing the block above — dim, never in the brand accent, and dropped whole rather than
  shortened when it does not fit, because a cut-off version number is a false statement. An
  installed copy reads `v1.1.0` and nothing else: it is an immutable release snapshot, so the
  number is exact there. A *checkout* — the maintainer's live copy, any clone — keeps showing the
  last released number while the code moves under it, so it additionally names the commit it points
  at (`v1.1.0+aa8f43a`), read from the `.git` beside the script with the standard library alone and
  no `git` call at startup. That `.git` is the gate, and it separates the two delivery paths exactly
  rather than by guesswork: the release ZIP is a `git archive` and never carries one.
  `thoughtborne.log` gains the precision the columns after the tagline cannot hold —
  `Thoughtborne version: 1.1.0 (checkout aa8f43a, last moved 2026-09-08 20:48)`, the timestamp being
  when this working copy last moved, which for a copy following a release pointer is exactly "when
  did my launcher last pull". Anything unreadable, over-long or foreign to `[A-Za-z0-9.+_-]` shows
  nothing and costs no start.

- **The test ladder now measures the seam between the app and what it renders (#299).** The
  ladder tests the pure modules from fixtures and reads the app as source where it cannot import
  it — a principle that holds up: the four mutations the September code review found surviving
  are all caught today. But what a fixture hands a renderer is a *claim* about the app, and a
  claim goes stale without going red. #281 (a new settings label built empty, filled by
  `render_all`, looked at by no test) and #295 (five fixtures pinning a footer the app never
  passes) were that one fault in its two directions — and measured on the same tree, the ladder
  caught a display element being *introduced* yet not one going *silent*: with the value
  classified and the renderer dropping it, all twenty drivers stayed green. Four guards close
  that, each a generalization of something the ladder already did. `test_console_ui.py` compares
  every parameter of every `console_ui.render_*` call in `thoughtborne.py` — the app half read as
  an AST, the fixture half recorded during the driver's own run — in both directions, plus the
  literal stop-action sets per strip; and the stress tables gain a *visible* classification, so a
  value a surface must show has to appear in the rendering rather than merely leave every line at
  70 cells. `test_settings_visibility.py` sweeps the built settings window and the wizard in both
  languages and fails on any placed widget that carries no text, save four that are blank until
  an event fills them and say so in a table. `test_settings_io.py` reads every string key the
  settings app hands a text sink off its syntax tree and looks each up the way the verdict table
  already was — `t()` falls back to the key itself on purpose, so a typo puts
  `machine.install.headnig` on the page, non-empty and invisible to everything else. Each guard
  was proven by its mutation and each is green on the unchanged code; none of them catches a
  value that is shown but wrong, which stays with the review.

- **A sixth tab in the settings app: the *Machine room* (#281).** The window kept sending you to
  `.env` and to `personal_settings.json` *in the Thoughtborne folder* without ever showing where
  that folder is — the maintainer went looking for his own `personal_settings.json` — and it
  answered none of the questions a tool raises about itself: which version is this, how do I update,
  is anything updating behind my back, which files are mine to edit, under what license does this
  run. One page now answers all of them. It opens with *You are running Thoughtborne vX.Y.Z*, read
  from `pyproject.toml` — the repo's only version string — with the same line-anchored expression
  `setup.ps1` already uses for the *Installed apps* entry, so the two numbers cannot drift apart; a
  `pyproject.toml` that cannot be read shows nothing at all rather than a guess, and never costs a
  start. Under it stands the install folder's own path with a button that opens it in Explorer, and
  then the two files in there that are yours: `.env` for the API keys — where the tab can now say
  the sentence that only became true with #269, that the key Thoughtborne uses comes from that file,
  in that folder, and from no other source — and `personal_settings.json` for everything else you
  can change without touching code, with the notes that the two `.example` files beside them carry
  the per-setting comments (and are the template when a block is still missing), that a change takes
  effect the next time Thoughtborne starts, and that this window writes those very same files. The
  recognition-vocabulary pointer moves here from *Startup & windows*, where it only ever sat for
  want of a better place; it now stands directly under the paragraph that introduces the file it is
  about. Then the update route: there is no auto-update, Thoughtborne never looks for a new version
  and never installs one behind your back, running the install command again *is* the update, and
  thoughtborne.app always carries the current one — the tab deliberately carries no command of its
  own, because the site is the place that can change if the command ever does. It closes with the
  MIT license in one line. Nothing on the page reaches the network; a live update *check* stays
  parked. The tab shows in the first-run wizard too — hiding it there would fork the single tab list
  the code keeps deliberately single, and the page reads fine for a newcomer — so the wizard is one
  *Next* longer. Six labels no longer fit the old window: measured under Xvfb they need 824 px, and
  the theme silently clips a too-narrow tab strip instead of wrapping or scrolling it, so the
  window's base width goes from 800 to 900 px and its *minimum* from 700 to 860. `thoughtborne.log`
  also gains a `Thoughtborne version:` line at startup, so a bug report carries the version without
  anyone having to open the window. Around it, the documentation gained the target the tab points
  at: [thoughtborne.app](https://thoughtborne.app) and both READMEs now have an *Updating* section
  of their own — no auto-update, the install command is the update command, an update replaces and
  adds but never deletes (D-013), your two files survive everything and edits made inside the
  program code do not. The READMEs add the two details the shorter surfaces leave out: that the
  dictation language is the one setting with no home in `personal_settings.json`, so `LANGUAGE` has
  to be set in `config.py` again after an update, and that a custom install folder needs its
  `THOUGHTBORNE_INSTALL_DIR` set again for the update (#176). The comments in
  `personal_settings.example.json` were freshened in the same pass: they now warn that an unedited
  copy hands *Project Name* and *Acronym* to the speech model as real vocabulary (the README and
  `llms-install.md` copy invitations say so too), say what a missing file means for the user rather
  than naming an internal constant, name the open issues behind the 8,000-token context limit (#286)
  and the endpointing tuning (#122), and describe the push-to-talk insert paths and the remembered
  engine without naming key combinations that anyone may have rebound.

- **One control puts the settings back to how Thoughtborne shipped (#282).** A settings window
  is expected to have a way back, and this one had none — the closest things were the `Ctrl+Alt`
  preset button on the *Hotkeys* tab and deleting files by hand. The *Machine room* tab now
  carries **Reset & restart**: the hotkeys, push-to-talk, the engine to start on and the language
  of the window go back to their shipped values, and Thoughtborne restarts so they take effect
  right away. What it does *not* touch is the point: your API keys are never written — the reset
  does not go anywhere near the only code that writes `.env` — and neither is anything you
  hand-wrote in `personal_settings.json`: the recognition vocabulary, the Soniox endpointing
  block, the push-to-talk trigger and timings, your own comments, any block the app does not know.
  That is the same line the uninstaller draws between the app and your data. The engine you last
  switched to with `Ctrl+Alt+L` stays remembered too — it records what you did, it is not a
  setting. The four values are written unconditionally rather than derived from the form, which is
  what lets the reset clear a hand-typed value the settings never could: an unknown
  `defaults.api`, a quoted `"enabled": "yes"` — the kind the tool warns about at every start and
  that every ordinary save deliberately leaves alone. Because it cannot be undone it asks first,
  with **No** preselected, and the dialog names in one breath what goes and what stays; over a
  `personal_settings.json` that is no longer valid JSON it asks with a different text, the one
  that says the hand-written blocks will be lost and that repairing the file first is the way to
  keep them — the reset stays available, it just does not make a promise it cannot keep there. It
  appears in the everyday settings dialog only, not in the first-run wizard, where there is
  nothing to reset and an unsaved key would sit in the field. For a genuinely empty slate the tab
  points at the two files and the folder button right above it.

- **A sixth guiding principle in `VISION.md`: lean by default.** The five principles said
  how what gets built should look; none said whether a thing gets built at all. The new
  one does: convenience for an edge case is weighed against the code it costs to carry
  forever, and in doubt the tool stays small — removing something nobody needs counts as
  maintenance too. Decisions and issues can now cite it.

- **The test ladder gains an undefined-name check (#289).** `py_compile`, the ladder's bottom
  rung, parses a file without ever resolving a name in it — and `thoughtborne.py`, the largest
  module and the one holding the Win32 startup paths, is imported by no driver, because
  importing it would pull in the whole Windows stack. Between those two facts sat a blind spot
  the size of the program: a `NameError` waiting on a Windows-only branch was invisible to every
  automated check the project has. It was not hypothetical — while #269 was being built, a local
  `optout` assignment was replaced and two of its uses were left standing inside the
  single-instance guard, where on Windows they would have thrown into that function's fail-open
  `except` and quietly switched off the guard D-004 exists for; a human reader caught it.
  `test_undefined_names.py` now walks every Python file in the checkout through pyflakes and
  fails on a deliberately short, closed list of messages that mean the code is broken rather
  than untidy — an undefined name, a local read before assignment, an `__all__` entry that does
  not exist, a star-import, a duplicated argument, a `raise NotImplemented`. That is not every
  message that could be argued into the list, and it is not meant to grow into one: a short list
  someone widens on purpose beats a long one an upgrade widens by itself. Everything else
  pyflakes has an opinion about is counted and named but never gates: this is a guard against
  bugs, not a linter, and a check that goes red on untidiness goes red on an upgrade too. A file
  that does not parse counts as a failure, for the whole tree rather than for the files someone
  remembered to name. The lane proves its own detection power on every single run, pushing exactly
  the #269 mutation, a clean twin and a file that does not parse through the same code path as the
  sweep, so it can never quietly become a check that finds nothing. It runs in CI on both Python
  legs because CI runs the ladder; locally it skips with a visible note when pyflakes is not
  installed. Alongside it, the seventeen leftovers pyflakes had been reporting all along are gone
  — unused imports in `transcriber.py`, `output_handler.py`, `audio_handler.py` and one test
  driver, two f-strings with nothing to interpolate, one dead constant in `restart_signal.py`
  whose meaning the comment beside it already carried — and `hotkey_manager.py`'s deliberate
  re-exports from `hotkey_parse` now say so in an `__all__` instead of reading as oversights. The
  consumption side of the D-004 developer opt-out gained a static guard of its own in
  `test_config_loading.py`: the production side was already checked, but nothing said
  `thoughtborne.py` still consults the value — and a bypass removed wholesale would have stayed
  silent off Windows.

### Changed

- **Locked `anyio` bumped from 4.13.0 to 4.15.1** (`typing-extensions` following to
  4.16.0), clearing two GitHub security advisories against the shipped lockfile. Both
  advisories concern anyio's async machinery (TLS streams, process pools), which
  Thoughtborne never exercises — it talks to its providers synchronously — so this is
  hygiene for what the installer puts on a user's machine, not a fix for a reachable
  vulnerability. `anyio` itself is a required transitive dependency of the Groq SDK
  and `httpx`.

- **A partial hotkey loss now names the lost keys and opens Settings (#340).** When
  another application already holds one of the combos at startup — KeePass registers
  `Ctrl+Alt+A` for its auto-type by default, which is the case that surfaced this — the
  tool used to show a bare count ("11 of 12 hotkeys registered"), no masthead, and no
  word on *which* key was gone; Windows offers no way to ask who owns a combo, so that
  combo is the one piece of actionable information there is. The masthead now stays,
  with everything it orients by: a yellow `SOME KEYS INACTIVE` verdict takes the place
  of the READY line, each lost key shows a yellow `□` placeholder in the KEYS grid, and
  a new panel below names every lost combo with its action label. The settings app then
  opens by itself, so the remedy is one rebind away — and if the stolen combo happens to
  be the settings hotkey, that window is the only way in at all. Wherever a dead combo
  would otherwise be offered as pressable while the tool runs, the placeholder appears
  in its place. A fully successful start keeps today's output unchanged, and a total
  loss (0/N) keeps its red FAILED panel without the settings window.

- **Hotkey combos that text input itself depends on are now rejected (#337, D-030).**
  Binding plain `Ctrl+V` swallowed the tool's own paste: the clipboard insert quietly
  stopped landing while the status block still reported success, and the bound action
  fired in the middle of the output (a hands-on incident of 2026-09-20). Both lanes — the
  `hotkeys` block of `personal_settings.json` and the settings app's capture field — now
  refuse the combinations whose keystroke collision nobody can see from the outside:
  plain `ctrl+v`, the paste the tool sends to insert a transcript, and the nine `Ctrl+Alt`
  combos that German AltGr characters (`@ € µ ² ³ { [ ] }`) send, since AltGr *is*
  Ctrl+Alt on Windows. Each rejection names the concrete mechanism — in `thoughtborne.log`
  and in the capture field — and the action keeps its default, so the tool always starts;
  the example file's own `ctrl+alt+q` suggestion moved with it. Everything else stays
  bindable on purpose, a bare letter and combos that shadow another program's shortcut
  included: those are visible, undoable choices of your own (D-027).

- **A wrongly encoded `personal_settings.json` no longer blocks saving (#263, D-026).**
  An ANSI/cp1252 file used to dead-end the save and the reset in an abort dialog; now it
  is treated like corrupt JSON — backed up byte-exact and rewritten cleanly — so the
  intact vocabulary lives on in the backup while the user gets a working file. Opening
  the settings window over such a file no longer stops at a load-failure dialog — it
  opens on the effective state like any other. Invalid values in the app-managed entries
  (`defaults.api`, `push_to_talk.enabled`, `ui.language`) are normalized on save to the
  defaults the window showed for them, safe now because the backup keeps the trace;
  everything hand-written and every valid entry stays leave-as-found. The reset's
  corrupt-file confirmation promises the backup instead of claiming the hand-written
  blocks are lost, and the uninstaller keeps the backup files like every other piece of
  user data (D-011). A locked or unreadable `.env` still aborts the save exactly as
  before — that file stays outside the model.

- **The hotkey capture reads key codes, not key names (#325).** The settings app's capture
  field decodes the virtual-key code Windows reports (`event.keycode`) instead of
  translating Tk keysym names, so capture accepts exactly what registration accepts — the
  numpad becomes capturable at all — and AltGr+key is now captured as the Ctrl+Alt combo it
  is (and fires as) instead of being turned away.

- **The settings window's texts, revised — and the Windows Terminal tray recipe corrected
  (#324).** A pass over the window's prose in both languages. The free lane is now named for
  what it is: dictating with Groq costs nothing, permanently, rather than a trial you
  eventually pay for. The console is introduced as *the Thoughtborne console* — a status
  monitor you never type into, which is why it may stay hidden. The admin-window section
  carries the whole recipe (right-click the Start-menu entry, *Run as administrator*) instead
  of sending the reader to the README for one line. The machine-room file section says what
  the two files are for and leaves the save-and-restart mechanics to the sections that own
  them. The German texts also use en dashes throughout now — the correct dash in German
  typography; the English ones keep their em dashes. The tray recipe was factually wrong on
  top of that: Windows Terminal carries *Always display an icon in the notification area* and
  *Hide Terminal in the notification area when it is minimized* on its **Appearance** page,
  not under Interaction, where Microsoft's own documentation files them. Corrected in the
  settings window and in both READMEs, which now also list the two toggles in the order the
  UI shows them.

- **Clearing a key field now removes the stored key on save (#328, D-026).** The two key
  fields display the stored keys, so a cleared field is an instruction like every other
  state the window shows: the save takes that key's line out of `.env` and leaves
  everything around it — comments, unmanaged lines, the file's own line endings —
  untouched. Clearing the last key meets the confirmation a save without any key has
  always met. Two kinds of empty are deliberately not an instruction: a wizard field
  never filled in, and fields that come up empty only because `.env` could not be read
  (a locked or wrongly encoded file still aborts the save rather than being rewritten).
  A field nobody touched leaves its line exactly as found now, quoting and comment tails
  included, so a hotkey-only save no longer rewrites the key lines at all — and the note
  under the fields says what saving does instead of pointing at the file.

- **A Soniox 400 reject no longer reads as possible silence (#334).** A hand-edited
  `vocabulary` block with a wrong shape makes Soniox reject every request with HTTP 400 —
  measured against the real endpoints — so every dictation fails until the file is fixed.
  The FAILED panel then said *Might be silence, might be a hiccup -- worth a retry*: it
  pointed away from the cause and promised a retry that could only fail again. Its *came
  back empty* verdict now carries the service-error next step instead (*Retry, wait,
  ...investigate -- or just switch the model*), which stays true whether the failure is
  transient or permanent. And *investigate* now has something to find: on HTTP 400 the
  async lane's error log gains a static cause hint naming the plausible causes — something
  in the personal settings, an API change, or a temporary problem on Soniox's side. One
  status check, no parsing of the provider's error body, every other failure unchanged.

- **The clipboard stop's log line now reads like the other stops' (#330).** Its mode note
  moved out of the parenthesis and behind it — `Recording stopped (Ctrl+Alt+A) - clipboard
  mode` — where the send and process-only stops have put theirs all along.

- **The settings window shows the version the console shows (#302).** The *Machine room* tab
  opened with the bare release number while the masthead, since #297, additionally names the
  commit a checkout points at — so on a clone the tool answered *which version is this* two ways
  depending on where you looked. The window now prints the identical string the masthead is
  handed: `v1.1.0` on an installed copy, `v1.1.0+709de1f` in a checkout, and nothing at all where
  `pyproject.toml` cannot be read — one fact, one procedure, no second implementation of it. It
  costs neither a file operation nor a millisecond of startup, because `config` reads the `.git`
  beside the script at every settings-window start already and threw the answer away. Installed
  users see the change too, as `1.1.0` becoming `v1.1.0` — the mark the console, the git tag and
  the release page all carry, with D-021's `.git` gate keeping the commit suffix off an installed
  copy. The long form stays where it belongs: `thoughtborne.log` alone carries the timestamp, in
  English prose that has no business inside a German window. The German sentence follows its
  English twin in the same pass — it said what is *installed* where the English said what is
  *running*, and a number whose whole job is to name the running state settles which of the two is
  right: *Hier läuft Thoughtborne v1.1.0.* One limit stands knowingly: the window reads `.git` at
  its own start and the tool at its own, so a checkout that moves while the tool runs can have the
  two name different commits — each true about a different thing, the folder and the running
  process. In the test ladder the one check that looked at this line was repaired rather than
  joined by a new one: it asked for `config.VERSION`, which is a substring of the display form, so
  it was green before this change, after it, and on its reversal alike.

- **Sharing the German page now shows a German card.** Both pages pointed at the same social
  preview image, whose subline is English — so a link to thoughtborne.app shared into a chat
  carried *voice-to-text for Windows* under the wordmark even for German readers. The German
  page now has its own card, *Diktieren per Hotkey für Windows*, rendered from the identical
  logo pixels and type parameters (recovered pixel-exactly from the shipped image); `/en/`
  keeps the English one. Along the way the German cost list writes its two dollar figures
  the German way (`0,12 $` instead of `$0,12`), matching every other figure on the page —
  the English page already followed the English convention throughout.

- **Nothing on screen changed; the console renderer carries three copies less (#290).** Three
  leftovers the #272 review measured and left lying. The REC strip held its own copy of the rule
  that decides between the one-line key list and the aligned cells — the same rule the footers, the
  WAITING strip and the INSERT FAILED panel already share, differing only in the strip's 3/2 line
  break, which is now an argument rather than a second implementation. The four-key footer order
  (record · history/retry · model · quit) moved from the app into `console_ui`, next to the words it
  is rendered with, which let the test ladder drop both its literal copy of that order and the
  source reader that held the copy honest. And the two panels that name the retry key in a sentence
  *and* list it in their footer stop being handed it twice: they read it out of the footer, the way
  the switch key already was. The whole change was proven against the renderer as it stood before
  it — 4,386 renderings of every view, across all sixteen modifier subsets, three key widths, mixed
  schemes and both colour states, byte for byte identical. D-019 records the one sentence that moved
  with it: `console_ui` owns the footer's order, the app supplies the combinations.

- **Both published screenshots retaken on the current build (#288).** The terminal shot (READMEs
  and the website) still showed the pre-#272 console — `switch: L`, bare keys without the
  `Ctrl+Alt +` lead, the old key order and *keep for later* — and the settings shot (READMEs) the
  five-tab window with *Soniox — the quality lane (default engine)*. Both now show the shipped
  state: the terminal image is a real dictation round from the maintainer's daily setup (ending in
  *inserted at the cursor + sent*, so the send-after-insert stop is visible too), the settings image
  the six-tab window with the *Machine room* and the D-016 icon, taken in Windows Sandbox by the new
  reusable screenshot lane `sandbox/shots-in-sandbox.ps1`. The site's cache-buster moves to `?v=3`,
  and the German settings alt text drops the last *Spur* for the *Weg* wording (#270).

- **The website stops calling Soniox the default (#270).** The cost section still labelled the
  $0.12-per-hour figure *The Soniox default* and measured the quality bar *against the paid Soniox
  default* — the last public trace of a wording #270 withdrew everywhere else, and on a page that
  never dissolved it into *the real-time default (Soniox Live)*, so it read as a statement about
  which engine Thoughtborne starts on. Which engine a start lands on is the settings app's
  *Startup & windows* business (D-008 stands, untouched). The figure's label now says what the box
  is actually about — *Soniox is the paid path* / *Soniox ist der bezahlte Pfad*, in the shape its
  two neighbors already use — and the honest note below measures the bar against *the paid Soniox
  engine*. Wording only, DE and EN twins in lockstep.

- **One hotkey order everywhere, and the console says which keys to hold (#274, #276,
  D-019).** Four different action orders lived in the code — the console's `KEYS` grid, the
  settings app's Hotkeys tab, the README tables, the registration log — and the grid put the
  fallback typing key `H` in second place, right after `W`, reading as if it were the thing
  you do. `config.DEFAULT_HOTKEYS`, reordered, is now the single source: the grid reads
  `W A D / Y H X / R L 6 / G T 4` — the dictation loop first, then the special cases, then
  the daily housekeeping, with *quit* last. The REC strip reads
  `A paste   D paste+Enter   Y keep only` / `H type   X cancel`, the WAITING strip
  `A paste   H type`, and the settings app's Hotkeys tab, the log's `Registered:` lines and
  the README tables (now drift-guarded) follow the same order. The console also says what to
  hold: the zone header carries the shared lead, `KEYS  Ctrl+Alt + `, directly over the keys
  it completes, and the `MODEL` header names the switch combination in full,
  `switch: Ctrl+Alt+L`, the line the SWITCHED panel has always shown. Before, the grid
  listed bare letters under a plain `KEYS` header and `MODEL` read `switch: L`: the only
  place the box spelled *Ctrl+Alt* out was the READY line two zones above, so a newcomer had
  to infer that every letter in the grid meant Ctrl+Alt plus that letter. The masthead
  thereby names Ctrl+Alt up to three times (four with the keyless guidance line), which is
  the point — it is the orientation surface; the strips and event panels keep showing it
  once, next to the keys it anchors. One grammar carries all of it: the app hands every
  key-bearing surface `(action, combo)` pairs and the renderer decides what to show — bare
  keys under a shared modifier lead, full combos where the keys share none, aligned cells on
  one derived column budget, and sentences that always name the whole combination. The
  per-key `FAILED:` lines a blocked registration prints follow the rule by leaving the
  console: which combination another app took is now read in `thoughtborne.log` rather than
  off the screen, where the summary line
  `hotkeys: 11/12 registered -- full log: thoughtborne.log` and the `SOME KEYS INACTIVE`
  panel below it report the shortfall and point at that file. They were the last console
  output outside the grammar — raw lowercase combinations on unframed lines wider than the
  frame, printed above the panel that already pointed at the log — and the file log keeps
  every one of them, the split the summary line has claimed all along.
- **The Windows app icon is the pixel mark (D-016).** The Start-menu shortcut (and the
  console window it opens under the classic console host) and *Settings > Installed apps*
  showed the round navy brand mark, all but invisible on a dark desktop, and the settings
  window showed tkinter's default feather in its title bar, taskbar button and Alt+Tab entry.
  All of them now carry one file, `assets/logo/thoughtborne.ico`: the console masthead's 7×6
  pixel mark in the console accent on a hard-cornered tile of neutral dark grey (`#242424`) —
  the mark plus exactly one ring of ground pixels, no rounding, no anti-aliasing, ten
  integer-scaled frames from 16 to 256 px (bitmaps up to 64 px, PNG above, because Tk's own
  ICO reader cannot size PNG frames and would blur the settings window's icon). On Windows'
  dark surfaces the tile melts into the ground and only the mark stands, as in the terminal;
  on light or coloured grounds it reads as a tile. `favicon.ico` is gone from `assets/logo/`
  (the website keeps its own); `setup.ps1` points the shortcut and `DisplayIcon` at the new
  file, an in-place update re-registers `DisplayIcon` and moves a shortcut still carrying the
  retired `favicon.ico` onto the new one, `make_app_icon.py` rebuilds the icon from
  `console_ui.LOGO_MARK_A5` whenever the mark changes, and the new `test_app_icon.py` holds
  the shipped file to that mark. The round flow mark stays the umbrella brand (GitHub avatar,
  lockup).
- **External links on the website open in a new tab.** Everything that leaves the site —
  GitHub, the Groq and Soniox consoles — now opens in its own tab with `rel="noopener"`, while
  the language switch, the imprint and the in-page jumps stay put. The release ZIP is the
  exception: GitHub sends it as a download, so a new tab would only stay empty.
- **The website's "Get started" section is a call to action, and macOS is off the site.** The
  install one-liner stood on the page twice — in the hero's three-step box and again at the
  bottom, under a first/second/third list that repeated what the box already says. The bottom
  section is now three plain sentences (what you need, what the installer does, how you
  dictate) and a primary button that jumps back up to the box and opens its install tab, with
  the ZIP and README routes beside it; the command exists exactly once on the page. Under that
  command the install panel now ends on a single link — *Read the install script*, pointing at
  GitHub's readable view rather than the download asset — set flush right, where the provider
  panel's *More info* link sits too, so both panels close on the same line. The install tab
  holds no more height than its command needs — it opens the page, and empty ground under one
  line of terminal text is a poor first impression — while the two explaining tabs share one
  height on desktop widths, measured once, so switching between them moves nothing under the
  reader's cursor; stepping on from the install tab does resize the box, but that is a click
  the reader just made, and narrower than 1024 px every panel simply fits its content, where
  nothing sits under a cursor anyway. In-page jumps scroll smoothly now (every anchor on the
  site, off under `prefers-reduced-motion: reduce`), so a jump from the page's foot to the hero
  box is followable instead of a teleport. The command wraps to two lines instead of three,
  from `<wbr>` break hints at the URL's path segments (Chrome breaks no URL at `/` by itself)
  and a strip that reaches a little past the hero's prose measure. The archived macOS variant
  is gone from the site — a feature bullet and a footer link on all four pages, neither of
  which told a visitor anything about the Windows tool; the READMEs and `VISION.md` still name
  it. DE and EN twins in lockstep.
- **The website's share card and touch icon.** The 1280×640 social-preview image is new: the
  console pixel mark, the terminal wordmark and the line *voice-to-text for Windows*, so a shared
  link says what the tool is instead of showing only the logo (the `og:image` URL carries a
  cache-buster so scrapers refetch it). The `apple-touch-icon` — the large icon Firefox prefers
  for bookmarks and iOS for the home screen — is now that same 7×6 pixel mark, rendered at
  180×180 on the light page ground, instead of the round logomark, which stays the brand and
  repo avatar; the site now shows one icon everywhere. Both landing pages also declare
  `og:site_name` and the image's dimensions, so a scraper renders the card at the right aspect
  ratio without fetching the file first.
- **Website copy and typography.** Prices read in dollars throughout on both pages — the card
  heading said "~3 €/Monat" / "~€3/month" while the evidence line right under it counted in dollars,
  and the free-tier figure in the cost list still said "0 €" / "€0". The German pages now close
  their quotation marks with „…“ instead of the straight ASCII `"`, and the English pages use
  typographic apostrophes and quotes (the install one-liners are untouched — those quotes are
  PowerShell syntax). The project's age is dated instead of counted in years — "seit 2023" / "since 2023" in
  the hallucination-filter point, the reliability intro and the footer note — so no sentence can age.
  The imprint's address block sets itself off from the paragraphs around it again, and the
  link-underline colour clears the 3:1 non-text contrast floor (WCAG 1.4.11) on the light page. DE
  and EN twins in lockstep.
- **The macOS variant is described as archived.** The READMEs, `AGENTS.md` and `VISION.md` now
  describe the macOS sibling as an archived, much earlier variant instead of an analogous sister
  port — matching that repository's new status. The link stays as a starting point for porting
  today's Windows version onto macOS.
- **Pillow 12.3.0 in `uv.lock`.** Upgraded from 12.2.0, closing the 13 open Dependabot alerts.
  Pillow arrives transitively (pyautogui → pyscreeze) and only on Windows below Python 3.12; the
  tool never feeds it untrusted images, so this is dependency hygiene with no reachable exposure.
  Lock-only — no other file changed.
- **The website's "Who it's built for" section only says who it is for.** The heading has lost
  its "and who it isn't", and with it the "probably not" column: the setup excludes nobody the
  maintainer could name, and that column's point about a terminal window staying open was
  simply wrong — the window can be hidden into the notification area. Six points now stand
  where four did, side by side in two columns: a tool you control (open source, no
  subscription), free even with regular use, reliable and in daily use since 2023, transcripts
  you can send unread in German too, a lot of time spent with chatbots and coding agents, and
  long texts one would rather just say. DE and EN twins in lockstep.
- **The settings app stops calling Soniox the carrier of the "default engine" (#270).** Its
  Provider tab headed the Soniox card *"Soniox — the quality lane (default engine)"*, and the lanes
  intro above it and the wizard's first step said the same. The *Startup & windows* tab, meanwhile,
  is where you pin which engine Thoughtborne starts with — so read side by side, the heading looked
  like a statement about that choice, while it only named the built-in fallback `soniox-live`, a
  tie-breaker of last resort that after the wizard practically never decides a start. What orients
  a newcomer is the pair *free lane* / *quality lane*, and the heading now says just that; which
  engine a start lands on stays the Startup tab's business, where the one line that does name the
  built-in default is untouched, because it renders only when that is literally true. The price
  wording drops *the real-time default* as well: the app's Soniox card and the READMEs' *The free
  path* line both name *the real-time engine (Soniox Live)*. And in the READMEs' *First run*
  section, the paragraph on the `history/` folder and the retry hotkey now credits the
  empty-transcript verdict to a transcription rather than to the default engine — which is what it
  always meant: a clean but empty result means no speech, on every engine. Wording only — no key
  names, no precedence, no behaviour (D-008 stands). DE and EN twins in lockstep.

- **One action, one combo — the list-shaped hotkey values are gone (#318, D-024).** Two of the
  twelve actions, *Cancel recording* and *Exit*, carried their combo in a list rather than as a
  plain string — the door to binding several combos to one action. Nothing ever walked through it:
  both shipped values held a single entry, the F-key preset assigns one combo per action, the
  settings window's capture field could only ever *replace* such a list with one combo, and every
  surface displayed the first element and nothing else. What the shape did cost was a
  `str | list[str]` duality that every edit to the hotkey system had to think through, in the
  loader, the registrar, the diff writer and each display surface. Both values are now plain
  strings, and with the duality go the shape-preservation rule, the multi-combo rejection lane, the
  same-combo-listed-twice branch of the collision check, `hotkey_parse.first_combo` and the
  settings window's never-seen `(+n more)` suffix. Nothing a user presses changes: the keys, their
  order, the console, the README tables and the 12 registrations are identical. One compatibility
  rule stays at the loader's edge — a **one-element list** in `personal_settings.json`, which is
  exactly what the F-key preset used to write (`"cancel_recording": ["ctrl+f9"]`) and what the
  settings window itself wrote whenever someone rebound one of those two keys, is accepted and
  collapsed to its combo with no warning, so an update can never quietly reset a key someone is
  still using; a longer list is refused the way bad entries always were, with one line in
  `thoughtborne.log` and the default kept. Nothing rewrites anyone's file — the next save from the
  settings window writes the string shape by itself.

### Removed

- **The settings window no longer makes statements about file health (#326, D-026).** Three
  surfaces are gone: the hotkey tab's status line (permanently green — every feed of the hotkey
  state passes the validator first, so its warning branch could never be reached), the "save
  anyway?" hotkey-problems dialog in the save path (the same dead twin), and the yellow banner
  shown over an already-broken `personal_settings.json` when the window opened. A check that by
  construction cannot find anything is decoration, and falsely reassuring decoration is worse
  than none. The window shows the effective state; file problems stay visible where they always
  were — the tool's console and `thoughtborne.log` — and the safety net for a broken file is
  #263's backup-before-loss lane, not a dialog.

- **The settings window no longer reacts to the key fields — the engine picker is
  key-agnostic (#332, D-028).** An edit in a key field now changes nothing but that field's
  own verdict until it is saved. Three lanes are gone with it: the greying of engines without
  a key in the *Always start with* list and the amber line under it pointing at the *Provider
  & API key* tab (#201), the automatic jump onto a keyed engine when switching to *Always
  start with* (#207), and the first-run wizard's preselect, which moved the startup engine to
  Groq for a user who had entered only a Groq key (#178). Every engine in that list is
  selectable now, whatever the key fields hold; switching between the two modes never moves
  the selection by itself; and the settings app writes no engine memory at all —
  `runtime_state.json` belongs to the `Ctrl+Alt+L` switch alone. A pin on an engine without a
  key is saved exactly as the list shows it: the next start skips that engine and opens on
  the first one that has a key, its greyed row in the console lineup telling the story
  (#40/#200). That visible resolution at the next start is why the window needs no guard of
  its own — and it makes the state behind the original report unrepresentable rather than
  fixed: since #328 a cleared key field means "delete this key on save", while the picker
  went on judging by the stored copy and could pin a keyless engine without a word.
  Unchanged: the *Test key* button and its verdict reset on edit, the confirmation before a
  save without any key, the key-awareness of the console lineup, and the hotkey capture's
  refusal of a combo another action already holds. The startup fall-through this leans on is
  now held by a test driver of its own.

- **The `ü` hotkey lane is gone — every bindable key is a letter, digit, or F-key now (#317,
  D-023).** The hotkey system carried a second, layout-resolved key lane, a leftover of the old
  `Ctrl+Alt+Ü` self-test default that moved to `Ctrl+Alt+T` in #211 (D-012). Since then no
  shipped default used it; it survived as a user-override option for `ü` — and, less visibly, it
  let *any* single character through config-time validation to a startup `VkKeyScanW` resolution.
  With it lived the one failure class only this lane had: registration depending on the active
  keyboard layout. Removed whole: the `VkKeyScanW` resolution with its `VK_OEM_4` fallback, the
  `KEY_SPECIAL` classification and the `ue` alias, the `udiaeresis` capture decode in the settings
  window, the `Ü` allowance in the console charset checks, and the "`ü` is still accepted" clauses
  in the README twins, the example settings and the install guide. A `ctrl+alt+ü` (or `ue`, or any
  other non-static key) override in `personal_settings.json` is now rejected like any unknown key
  — one warning in `thoughtborne.log`, the action keeps its default, the tool always starts; the
  settings window's capture field answers the keypress with "can't be bound", like ä/ö before it.
  No migration, and no shipped default is affected.

- **The site's *Updating* section is gone — updating is one line in the install box now (#292).**
  The section (added with #281's Machine-room work) was the only part of either page that led
  nowhere, and it pushed the closing call-to-action away from the end of the page. What it said
  fits in four words, and those now sit right where the update actually happens: *Update: same
  command* / *Update: gleicher Befehl*, unlinked and dimmed, beside the read-the-install-script
  link under the install command. The full story — what an update replaces, which files survive —
  lives on in the settings app's Machine-room tab and the READMEs' *Updating* sections, both
  unchanged; the Machine-room's site link now points at the install box itself, relabeled to
  *the current command*, instead of at a section that no longer exists.

- **The console's second, frameless form is gone — one console form now (#273, D-018).** In a
  terminal window narrower than 72 columns every panel and strip used to drop its frame for a
  compact variant. It arrived with the Cockpit redesign as a design element and no real setup
  ever reached it: Windows Terminal and the classic console both open at 120 columns, and the
  console reports — it is not operated, and the README already points at Terminal's own
  settings for getting the window out of the way. It was also the worse-tested half: the width
  verification ahead of the hotkey-presentation work found six overflows in its key grid alone,
  and more elsewhere in the form — the recording strip, the capped-insert notice — that already
  broke under the shipped `Ctrl+Alt` scheme; not one of them caught by a test. A window too
  narrow for the frames now simply wraps them — cosmetic, and irrelevant while dictating. **At 72 columns
  and more nothing looks different than before**, verified render by render: every panel and
  strip, in the coloured form and in its plain-ASCII twin, is byte-for-byte identical before
  and after. Gone with the form: the terminal-width measurement each block did
  (`shutil.get_terminal_size`), four renderer helpers, a second table of failure reasons, the
  compact wordmark, and the whole second test lane — 28 branches through the renderer that
  every layout rule had to be thought through twice for.

### Fixed

- **An armed hotkey-capture field no longer goes stale after 30 seconds (#339, D-031).**
  The hotkey release behind the settings app's capture field (#335, under *Added*) first
  came with a 30-second failsafe in the tool, and that timer broke the very flow the
  feature exists for: click *Change…*, think for a moment, then press a combo Thoughtborne
  holds itself — by then the tool had quietly taken its hotkeys back, so the press started
  a recording behind the window while the field still asked for the combo. The timer is
  gone: the hotkeys stay released for as long as the field is armed, and every end of that
  state is something you do in the settings window — a captured combo, Esc, a click
  elsewhere, closing it. The one case the timer was there for, a settings app killed hard
  while armed, now leaves the tool without hotkeys until it is restarted; the log shows the
  release with no registration after it, and a starting tool clears leftover suspend
  signals before it registers anything, so that restart is the complete recovery. A
  leftover it cannot delete is named in a warning instead of costing the start.

- **Stopping with one hotkey no longer mutes another one's "insert last text" (#152).**
  After a stop, the tool ignores that hotkey's insert-last-text function for two seconds,
  so a finger lingering on the chord cannot re-insert the previous transcript. That guard
  was wired across actions: stopping with Ctrl+Alt+D silently swallowed a deliberate
  Ctrl+Alt+A for those two seconds and the other way round — a dead spot with no log line,
  on the two hotkeys most likely to be pressed in sequence. Each stop action now guards
  only itself, and the window expires on time alone, so a stalled recording loop can no
  longer leave an action's insert switched off until the next restart.

- **Rebound stop keys now reach the insert guard and the mis-trigger net (#152).** Before
  typing or pasting, the tool waits for the stop hotkey's keys to be released — and that
  list was the shipped letters, spelled out at seven places; the mis-trigger safety net,
  which corrects a start press that was meant as a stop, polled A/D/H/Y/X just as
  literally. Under a rebind — including the settings window's one-click F-key preset —
  the guard waited for keys nobody was holding and the net watched keys bound to nothing.
  Both now derive from the effective hotkeys at the moment they run; where two actions
  share a key, or one sits on the start key, the net skips those entries rather than guess,
  which under that F-key preset leaves it deliberately inactive. The stop-and-send flow
  waits for its own key as well now, not just for Ctrl and Alt. Also following the
  configured keys: push-to-talk's wait key, and the two log lines that still said
  "A or H" and "Ctrl+Alt+R".

- **A hand-broken example file can no longer crash the save (#294, via #263).** Both
  writers may seed a fresh file from a shipped example (`.env.example`,
  `personal_settings.example.json`) and caught only locked-file errors while reading it,
  so an example hand-saved in ANSI escaped as a raw exception into the *Saving failed*
  dialog. The examples are optional documentation, not user data: a broken one now
  simply means no seeded header comments, and the save goes through.

- **A broken string table now reads as failure messages, not a traceback (#313).** When an
  EN key lost its DE partner, `test_settings_io.py`'s `check_i18n` recorded the clean parity
  message naming the key — and then died on a `KeyError` before anything printed, taking the
  fourteen check blocks after it and the failure print down with it. Same class, worse
  report: the seven hard-wired placeholder pins and the `btn.back` probes crash the same way
  on a key retired from both tables — with the parity checks green, so the i18n checks record
  nothing at all. The placeholder loop now walks only the keys both tables share, the pins and
  the probes report a missing key as a failure of their own, and a per-run proof plants both
  gap shapes in memory to hold `check_i18n` to reporting-and-returning.

- **A key value that needs quoting survives a save (#328).** The settings app wrote every
  value into `.env` bare, while both halves of Thoughtborne read that file with quotes and
  comment tails in mind — so a value carrying a `#` came back cut on the next read, one
  save after it was entered and without a word anywhere. Such a value is now written in
  quotes, which that reader takes literally, so read → save → read loses nothing; the few
  values no spelling of the format can carry are refused with a message instead of being
  written in a spelling the reader would cut short or warn about at every start, and a
  value pasted with a line break in it is folded into one line first — in every shape a
  line break comes in, not just the two common ones. An
  unterminated quote in a hand-edited file (a `"` or `'` with no partner on
  the line) keeps its meaning — the character stays part of the value, as it always did —
  but now leaves a start-up warning instead of passing in silence.

- **Two places that said the wrong thing about the engine and the settings file (#327).**
  The startup log's `Configuration: Default API=…` line named the *configured* default while
  the `Startup engine:` line above it named the engine the start actually uses — so a start
  on a remembered engine read like two contradicting entries. It now says `default engine=…`
  and whether that is the built-in one or a pin from `personal_settings.json`. The settings
  window's load-failure dialog no longer blames an unexpected encoding either: since the
  backup lane (D-026) a wrongly encoded file does not land there at all, so the dialog names
  the case that does — a file another program holds locked.

- **Comments in the vocabulary block no longer reach Soniox (#329, respects D-026).** A key
  starting with `_` is the JSON-comment convention of `personal_settings.json`, and it holds
  everywhere in that file — except that a `_comment` inside the `vocabulary` block was handed
  to the speech model verbatim, as if the note about the block were part of the vocabulary.
  The context is now built without such keys at the one place it comes into being, so both
  Soniox engines and the `Context enabled: N terms` log line describe the same thing, and a
  block left holding only comments sends no context at all. The file on disk keeps every
  comment untouched — only what goes out is filtered — and the example file's `vocabulary`
  block now opens with a `_comment` lead like every other block, carrying the block's own
  documentation that used to sit in the file-wide comment at the top.

- **Push-to-talk lets go when its recording ends another way (#250).** A stop hotkey, a
  cancel or a lost microphone ending a push-to-talk recording used to leave the tool
  believing that push-to-talk still owned it. With the trigger key still held — the normal
  state right after Ctrl+Alt+H — the next release of that key then stopped whatever
  recording was running by then, a Ctrl+Alt+W one included, and delivered its text through
  push-to-talk's insert path rather than through the one that hotkey stands for. In the same
  situation an immediately repeated gesture was swallowed whole: no recording started, and
  nothing in the log said why. The next detector tick now hands the recording back and puts
  the gesture machine into its resting state, which ends both cases.

- **The installer never points an icon at a file the install does not have (#321).** `setup.ps1`
  pointed the Start-menu shortcut and the Installed-apps `DisplayIcon` at
  `assets\logo\thoughtborne.ico` unconditionally, and its D-016 repair retargeted old
  `favicon.ico` shortcuts the same way. With a payload from before the pixel icon — a newer
  standalone `setup.ps1` installing an older release — the shortcut ended up naming a file that
  does not exist, and Windows showed the blank-paper default in its place. Both consumers now
  check that the file is on disk and fall back to the legacy `favicon.ico` when it is not; the
  repair fires only when the new icon is actually there. After writing the shortcuts the
  installer now also sends the shell the standard changed-icons notification (`SHChangeNotify`),
  so Explorer re-reads them without a re-login — Windows 11's pinned-Start tiles keep a cache of
  their own and may still need a re-pin.
- **The settings window's taskbar button carries the app icon right away (#296).** Since the icon
  arrived (D-016), the title bar and the Alt+Tab entry showed the pixel mark while the taskbar
  button kept Tk's blue feather — until you switched the language, which changes the window's
  caption and makes the shell look again. Walking through the tabs never did. The cause is a seam
  in Tk: it registers its toplevel window class on the first map, carrying its own feather, and by
  the time the app sets its icon that map has happened — so `iconbitmap(default=…)` rewrites the
  *class* icon and tells the window itself nothing. Title bar and Alt+Tab read the class icon when
  they paint and so looked right; the shell had already captured the feather for its button and
  was never told otherwise. The window now also gets the icon in Tk's window-specific form, which
  reaches Windows as `WM_SETICON` carrying the exact 16 and 32 px frames, and gets it once more
  from the running loop, so the button does not depend on the shell reaching the process while the
  window is still being built. The `default=` call stays: it writes somewhere else — the window
  *class*, the process-wide icon any window carrying none of its own falls back to — and it is
  what the title bar and Alt+Tab have been reading correctly since D-016, so the second call is
  not a duplicate of it. Checked on real Windows, where the bug lives: a Sandbox run's full-screen
  shot shows the mark on the taskbar button, in the same lane whose earlier shot documented the
  feather. The off-Windows ladder cannot see a taskbar button; it pins that both forms are there,
  each in its own guard, so the second cannot be tidied away.

- **A `.env` the app cannot read no longer makes it deny that your key exists (#294).** Saving with
  both key fields empty asks first, and that question said *no API key is entered, and none was
  found on this PC*. It said so just as confidently when there **is** a `.env` sitting right next to
  Thoughtborne that the app merely could not read — held open by another program, or written in an
  encoding other than UTF-8, the way `"SONIOX_API_KEY=..." > .env` writes UTF-16 under Windows
  PowerShell, a file every editor still shows correctly. Such a file reads as no keys at all, byte
  for byte like a missing one, so the dialog stated as a fact something that was false, about a file
  that may hold the only copy of a key. A wrong sentence weighs more than a missing one in a tool
  whose first principle is reliability, so that case now has a text of its own: it names `.env` in
  the Thoughtborne folder, says that a key stored in there cannot be used, that saving will not
  touch the file (an unreadable file is never overwritten, D-002), and — where the old text warned
  that the setup window keeps coming back as long as no key is entered — that it keeps coming back
  as long as the file cannot be read, so the returning window reads as the consequence it is rather
  than as a failed save. It offers the same two causes and remedies #291 introduced: close the other
  program, or re-save the file as UTF-8. Nothing about the save itself changes, and a machine with
  no `.env` at all keeps the original text, which is the true one there. Whether the window should
  still open as first-time setup over an unreadable `.env` is a decision of its own (#285); what
  changes here is that it no longer tells you something untrue while it does.

- **The test ladder no longer pins a microphone-failure screen the app never shows (#295).** When
  the audio stream will not open, that FAILED panel's footer offers `history`, not `retry`: nothing
  was recorded, so a retry has nothing to act on — and in the worst case it would reach for an
  unrelated earlier take. The app has rendered it that way since the panel arrived (#179), but the
  ladder's fixtures pinned the retry footer, checking a screen no user has ever seen; they now
  render what the app renders. Nothing changes on screen. The source guard from #290 — which pins
  that the two panels whose prose reads the retry key out of the footer really are handed it — now
  reads the other direction too, so no other surface can quietly acquire that offer.

- **A settings file that cannot be *read* now says so, instead of "Saving failed" (#291).** A
  `personal_settings.json` or `.env` that another program holds locked, or that was saved in an
  encoding other than UTF-8 — ANSI, say, after an edit in an older editor — is deliberately never
  overwritten: the app aborts rather than clobber a file whose hand-written vocabulary is still in
  there (D-002). That abort reached you as *Saving failed*, followed by the raw technical detail and
  nothing else — no word about what actually went wrong, no way out, and after a click on *Reset &
  restart* not even the right verb, since nothing was being saved. Both entry points, the everyday
  save and the *Machine room* reset, now name the real failure, say which of the two files it is
  about, say that nothing was changed and that everything in the file is still there, and name the
  two things that cause this along with what to do about each. The save also asks before it writes
  anything at all: an unreadable `personal_settings.json` no longer leaves a freshly typed API key
  already written into `.env` behind a dialog saying the save failed, and the question is no longer
  put to you at all before a save that cannot happen. A `.env` this save would not touch anyway —
  both key fields blank, as in a save that only changes hotkeys — is not probed and cannot block it.

- **Rebound hotkeys are now shown correctly on every console surface (#274, #276, #277,
  D-019).** Under a scheme that is not the shipped `Ctrl+Alt` one — the settings app's own
  one-click F-keys preset included — the console showed plainly wrong keys, because it
  derived every key as the letter behind the last `+` before anyone knew what anchored it:
  `Shift+F8` and `Ctrl+F8` both arrived as `F8`, one key standing for two actions; the REC
  strip read `F10 type   F10 paste   F10 paste+Enter`, one key standing for three; the
  guidance lines read `press F8 to retry` for a key that does nothing; the `MODEL` header
  read `switch: F8` for a hotkey that is `Ctrl+F8`; and the `KEYS` grid degraded into a
  ragged twelve-line list. Grid, strips, footers and panels now all render from the same
  `(action, combo)` pairs, and each box's lead is derived from exactly the combos that box
  was handed, so a key can no longer be shown before it is known whether a lead anchors it:
  bare keys under a shared lead while the line fits the frame, otherwise aligned two-column
  cells of full combos under a plain header, and a combo wider than the derived 13-cell key
  column as `[...]+<key>`. Sentences name the whole combination — `press Ctrl+Alt+R to retry
  this recording`, never `press R`, because in a console a bare `R` reads as "type R" — and
  three hints were tightened so they still fit once they spell it out, while the console
  lines for a deferred retry and for the settings window name the configured hotkey instead
  of a hardcoded one. On the shipped scheme the footer line is unchanged. The recovery panel
  could also break the 70-column frame outright, from a combination of 16 characters — well
  inside what a rebinding can hold. Every line carrying a combination is width-guarded now,
  the SAVED strip's guard sized so the widest combination a configuration can hold still
  reads in full, and a stress check in the test ladder feeds every key-bearing view
  combinations up to that width.

- **A rebound hotkey is now shown the way the tool actually reads it, however you wrote it
  (#275).** The `hotkeys` block of `personal_settings.json` deliberately accepts several
  spellings of the same combination — `control` for `ctrl`, `windows` for `win`, the
  modifiers in any order, spaces around the `+` — but the tool kept whatever you typed, and
  that showed. A single `"control+alt+p"` among the twelve actions was enough for the console
  to conclude that the keys no longer share `Ctrl+Alt` and to spell every one of them out;
  the same entry read `Control+Alt+P` on screen while the settings app showed a lowercase
  `control`; and `"alt+ctrl+w"` on *record* — the shipped combination, written back to front —
  was stored as a personal override of a setting it is identical to. Every combination is now
  brought into one spelling on the way in (`ctrl`, `alt`, `shift`, `win`, in that order, then
  the key), so the console keeps its `Ctrl+Alt` lead, both surfaces print the same
  `Ctrl+Alt+P`, and a reordered default drops out of your settings file on its next save. The
  umlaut key gains from it twice: written `ue` it is read and shown as `ü` rather than
  `Ue`, and binding it under both spellings at once is now caught as the collision it is —
  before, the second registration simply failed at Windows with a line in the log. Behind it,
  the three display formatters that had grown up in the tool, the settings app and the test
  ladder are one function in `hotkey_parse.py`; nothing about the shipped keys changes.

- **A key entered in the settings app now takes effect on the app's own restart, and a
  Windows environment variable can no longer steer the tool (#269, D-017).** Two faults
  with one cause. First: after entering a key and letting the settings app restart the
  tool, the new engine stayed greyed out until the next cold start — the relaunched tool
  inherited the previous instance's exported values, and the loader never overrode a name
  it already found. On an install set up through the wizard that hit the *second* key
  added and every key rotation: the `.env` and the settings window showed the new key
  while the tool kept using the old one, with nothing on screen saying so. Second: a
  leftover `GROQ_API_KEY` or `SONIOX_API_KEY` among the Windows user variables (Groq's own
  SDK uses that name as its convention, so a techie plausibly has one) made the tool start
  keyed while the settings app — which only ever read the file — opened its first-run
  wizard with empty fields; each half was right about its own source. Thoughtborne now
  takes its keys from the `.env` in its install directory and from nowhere else, and puts
  nothing from that file into the process environment, so a restart carries no key state
  at all. **If you keep your key as a Windows environment variable and have no `.env`, the
  tool now starts keyless** — its start screen says where to enter the key — and
  side-by-side installs can finally hold different keys. Both halves also read the file
  through the same parser now, so a hand-edited `.env` can no longer mean two things at
  once: a quoted value, an `export ` line, a `# comment` after the value and a duplicated
  key are read identically by the tool and shown identically in the settings window, and
  `${OTHER}` in a value is used literally instead of being resolved out of the
  environment. The rules are written out in `.env.example`. `python-dotenv` is no longer a
  dependency — the tool's configuration module needs no third-party package at all. The
  developer opt-out `THOUGHTBORNE_ALLOW_SECOND_INSTANCE` keeps its documented `.env` route
  through the same reader (D-004); the installer's own variables are unaffected.

- **A save without an API key restarts Thoughtborne too, so a hotkey changed in the setup
  wizard takes effect right away (#271, D-014).** On a fresh keyless install the tool comes
  up as its shop window and opens the setup wizard; changing a hotkey there and pressing
  Save wrote the files and simply closed the window. The new hotkey was stored but stayed
  inert until the next manual start of the tool, and nothing on screen said so — the button
  read *Save & close* and the confirmation ended on "Save and close now?", both of which
  read as "done". The branch behind it existed to avoid the setup window re-opening after
  the restart, on the premise that this would be a window loop; it is not one, it is the
  keyless-start rule (#200/#144) doing its job exactly once, with the just-saved settings on
  screen. **Every save now restarts** — wizard or everyday, with a key or without: the
  button reads **Save & restart** / „Speichern & neu starten" in both modes, and the no-key
  confirmation says what will happen instead of promising a close (the tool restarts and
  comes back to setup until a key is entered). The decision helper
  `settings_io.resolve_save_action` and the `btn.save` / `btn.save_close` strings retire
  with the branch rather than lingering as a resolver with one answer; `test_settings_io.py`
  guards them gone and pins the save path to the restart, so the invariant is machine-checked
  where the removed helper used to be. Respects **D-002** (pickup stays start-based — the
  restart performs the start), **D-001** (the #202 salvage path is unchanged), **D-004** /
  **D-009** (the mutex wait and the single-window guard untouched) and **D-008**.

## [1.1.0] - 2026-09-06

The recommended release — it supersedes 1.0.0 in every respect. This block folds in the 1.1.0-rc2 candidate
(2026-08-23) and everything that landed since.

Highlights:

- A guided one-line installer: a per-user install, an entry under **Installed apps**, and a GUI
  uninstaller that keeps recordings, transcripts and your key by default (#76, #209).
- A settings & onboarding window in the console's terminal-dark look, opened with `Ctrl+Alt+G`,
  with a first-run wizard for the provider and the API key (#144, #228).
- Push-to-talk is a plain Off/On choice in the settings app instead of a hand-written
  `personal_settings.json` block (#233).
- The engine you last switched to with `Ctrl+Alt+L` is remembered and reopened on the next start (#193).
- A key-aware console lineup — engines without a key render dim — and a keyless start that stays
  open as a shop window instead of exiting (#200).
- The self-test moves to `Ctrl+Alt+T` and ships a license-free, AI-generated voice clip (#211, D-012).
- Audio stall and deadlock guards, a verified paste retry, and failure panels that name the cause
  (#128, #225, #159).
- The `soniox` upload slot is async-v5 only; the legacy V2 gRPC path is gone (#212).
- A hand-edited `.env` or `personal_settings.json` can no longer stop the tool from starting,
  hide a key you entered, or be overwritten by a language click (#206, #238, #239).
- The settings window can no longer fail without a trace: every unhandled error lands in
  `thoughtborne.log` with its traceback (#240).
- An honest key test: a server that answers without judging the key gets its own verdict instead
  of a false "no connection", and the verdict line wraps instead of clipping (#205, #231).
- The off-Windows test ladder runs in one command and on every push and pull request, with its
  last four blind spots closed (#242).

### Added

- **The test ladder runs in one command — and on every push.** The off-Windows test
  drivers in the repo root have always been runnable, but only one at a time and only by
  hand. `python3 run_tests.py` now runs the whole ladder, printing one verdict line per
  driver (name, PASS/FAIL, how long it took, the driver's own closing line) and exiting
  non-zero if any failed, with the failing driver's full output printed beneath it. GitHub
  Actions (`.github/workflows/tests.yml`) runs that same command on every push to `main`
  and every pull request, on Python 3.10 and 3.12 and under Xvfb, so the display-gated
  settings checks run for real instead of skipping. Where a check does skip, the verdict
  line says how many — a green run cannot quietly read as more than it checked.
- **A security policy and a contributing note.** `SECURITY.md` says what the threat
  model of a local tool with your own keys actually is, and where to report a
  vulnerability privately (GitHub private vulnerability reporting is switched on for the
  repository, plus an email address). `CONTRIBUTING.md` points newcomers at `VISION.md`,
  `DECISIONS.md` and `AGENTS.md` and at the one-command test ladder.
- **The pre-release sandbox check also takes a look at the settings window** (#191):
  after the self-test it now opens the settings window inside the throwaway VM and
  photographs the desktop, so a release check can catch a stray console window or a
  clipped line of text in the real app before a release does. The picture is graded
  against a fixed checklist that ships with the harness (`sandbox/settings-shot-checklist.md`),
  and the answer is written beside the screenshot; the launcher prints both paths when
  a run produced one. The item is reported, not gating — a run still passes or fails on
  install, hotkeys and the transcribed self-test alone. Each run now also leaves two
  small records beside its verdict: what the sandbox image offered, and whether the
  host screen was locked while the run worked.
- **Push-to-talk can be switched on in the settings app** (#233): holding a key while you
  speak — tap Ctrl, let go, then press and hold — has been in Thoughtborne since #66, but
  it could only ever be switched on by hand-writing `personal_settings.json`, so nobody
  meeting the tool for the first time knew it existed. The **Hotkeys** tab now opens with
  it, ahead of the presets: a short explanation of the gesture, why the first tap is what
  keeps `Ctrl+C` and AltGr safe, and a plain **Off / On** choice. It stays **off** unless
  you choose otherwise — the section is there to make the decision a conscious one, not to
  talk anyone into it — and the trigger key, insert path and the three timings stay
  hand-editable in the `push_to_talk` block, which the fine print names. Switching the
  feature off and on again leaves a hand-tuned block exactly as you wrote it, and a save
  that never touched the toggle leaves it byte-identical (**D-002**, a dated addendum
  records the fourth app-managed key and its three-valued write contract); with a key
  stored, the save restarts the tool so the change takes effect at once. The merge, the
  boolean-only read the toggle displays from, and the pure save-signal table are covered
  in `test_settings_io.py`.
- **The settings window can no longer fail without a trace** (#240): it runs with every
  console stream discarded — that is what keeps it windowless — so until now an error
  inside the window left a half-updated dialog and no record, and an error before the
  window appeared meant `Ctrl+Alt+G` visibly did nothing while `thoughtborne.log` said the
  app had opened. Every unhandled error now lands in that log as a `[SETTINGS] error:`
  line with its full traceback: inside a running window the error is recorded and the
  window stays usable, and before the window appears it is recorded instead of vanishing
  as a silent no-op. Import-time configuration warnings — a damaged `.env` or
  `personal_settings.json` — are written there too when the window opens, so the log of
  the surface that repairs them names what needs repairing. The three log lines the
  window already wrote now go through one shared, guarded helper, unchanged in wording
  (`settings_visibility.py`, covered by `test_settings_visibility.py` down to a deliberate
  crash in the real window). Respects **D-009**.
- **The test ladder now covers its last four blind spots** (#242): the push-to-talk gesture
  rules (#66), the transcript cleanup that rewrites your words before they are inserted
  (#31/#97/#101), the one-time migration of years of recordings into the `history/` layout
  (#50), and — cited by **D-003** — proof that the typed-insert length cap is really wired
  into both typed routes, not merely correct in isolation. All four had shipped for months
  with no automated check at all, and the gaps were the kind that stay quiet: replacing both
  cap call sites with the raw text, or deleting a cleanup call outright, used to pass the
  entire ladder. Every driver also gained a `test_all()` entry point, so a plain
  `python -m pytest` run collects the ladder as one test per driver instead of a set of files
  that could look green while checking nothing; `run_tests.py` and CI are unchanged as the
  gate.

- **The installer is now documented where users look for it** (#76): both READMEs open their Installation section with the guided setup — the PowerShell one-liner, the cmd form for anyone unsure which console is open, and the download-and-double-click `thoughtborne.zip` route — with the manual uv, agent, and pip routes kept below as the alternatives for a git clone. The notes that a first-time installer actually needs ride along: the ZIP security dialog whose highlighted default button is **Cancel**, the ZIP lane needing internet because it fetches the release itself, the warning not to double-click `Thoughtborne.bat` out of the download folder, the managed-device group-policy case, Smart App Control blocking unsigned scripts (with the honest catch that switching it back on requires an up-to-date Windows 11 and optional diagnostic data), updating by re-running the one-liner, and moving over from an existing git clone. Uninstalling is documented for the first time — **Settings > Installed apps > Thoughtborne > Uninstall**, keeping recordings, transcripts and the key unless the opt-in box is ticked (#209, D-011). `llms-install.md` gains a "where this fits" frame naming itself the clone-path guide, so an agent on a fresh machine sends the user down the one-liner instead. These texts ship in this release commit deliberately: the `releases/latest/download/…` URLs they name resolve only once a non-prerelease with both assets exists (D-006).
- The startup console now shows a dim `(default)` tag on the engine a **fixed `defaults.api` pin** forces (#219) — a breadcrumb back to the settings app for a user who pinned an engine, forgot, and wonders why every start lands on it regardless of what they switch to (the pin outranks the `Ctrl+Alt+L` memory, so a switch never changes the next start). It appears only in the **startup masthead** and only on an **active valid pin** (`config.DEFAULT_API_IS_EXPLICIT`); remember-mode and the built-in default show no tag, and a greyed (keyless) row shows none either — the #200 keyless dim wins. Unlike the `(default)` marker #200 removed — which keyed on the built-in `DEFAULT_API` and showed always — this one keys on the explicit pin and carries the fact that old marker lacked. Display-only: precedence (config > memory > default) and the memory-write rules are untouched. Respects **D-008** (a dated addendum documents the reintroduced tag's distinct semantics and narrows the "do not reintroduce" bullet); `test_console_ui.py` gains a pinned-tag check and keeps the no-pin `(default)` ban.
- **Uninstall story**: Thoughtborne now appears under **Settings > Installed apps** (Add/Remove Programs) and can be removed from there (#209). `setup.ps1` registers a **per-user Apps-list entry** on every install and in-place update — no admin, HKCU only, written with registry cmdlets (`New-Item`/`New-ItemProperty`), so it still collects no secrets and writes no config file (**D-002**); `DisplayVersion` is read from the installed `pyproject.toml` (omitted, never faked, if unparseable), `DisplayIcon` is the shipped `favicon.ico`, and the entry hides "Modify"/"Repair" so only "Uninstall" remains. A new GUI uninstaller, **`uninstall.ps1`** (PowerShell + WinForms, no Python/venv, no admin), does the removal: it hides its own console, refuses to uninstall a **running** tool (the log-heartbeat guard, asking the user to close it with `Ctrl+Alt+4` — it never kills the process), copies itself to `%TEMP%` and relaunches from there so the whole install tree (`.venv`, the managed Python) has no open handle from it, then removes the two Start-menu shortcuts, the install files, and its own registry key last — the key kept if any app file survived (a locked file), so a half-removed install still shows under Installed apps instead of orphaning into an entry-less folder and the user can clear the leftover by hand (a clean re-run is not promised — if the fingerprint files were already gone the fingerprint guard turns a fresh Uninstall away). It only ever removes from a folder carrying the Thoughtborne fingerprint (mirroring `setup.ps1`) and names that folder in the confirm dialog; the final empty-dir removal is non-recursive, so a misread of a populated dir can never take kept data with it. Reinstalling into the same folder after a keep-data uninstall works: `setup.ps1` accepts a dir left holding only user-data residue (fingerprint files gone) instead of refusing it. **User data is kept by default** — recordings, transcripts, the `.env` key, `personal_settings.json`, `runtime_state.json`, and the logs all survive, driven by a sentinel-fenced keep-list (the install denylist's user-data subset **minus `.venv`**, which is rebuildable tooling removed with the app); the install dir is left standing only to hold them and the closing notice names it. Deleting that data is an **opt-in checkbox that starts unchecked**, with the "Remove" button holding initial focus, so no Enter/OK click-through ever deletes it; the **silent lane can never delete** — `QuietUninstallString` is exactly `uninstall.ps1 -Silent` with no delete flag (none exists), the silent path never builds the checkbox, and the delete branch is gated on both `-not $Silent` and the checkbox state. **uv and its managed Python are left untouched** (shared per-user tooling outside the install dir). Off-Windows static guards in `test_setup.py` pin the registry step (cmdlet-based, DryRun-gated, `DisplayVersion`-from-`pyproject`, real `DisplayIcon`), the keep-list (covers user data, excludes `.venv` and `.env.example`), the self-copy + captured-`-InstallDir` threading, the console-hide, the never-kill running guard, the registry-key self-delete, and the checkbox/silent data-safety contract — now also the delete-flag assignment exclusivity, the confirm-dialog default-keep form (AcceptButton/focus/tab order), the install-dir fingerprint guard, the remnant-gated registry removal, the non-recursive final dir removal, and the reinstall-residue acceptance; the real registry write and the end-to-end removal are hands-on. Respects **D-002** (install metadata, not config), **D-006** (rides the existing whole-tree `git archive` release ZIP, no asset change), and **D-007** (a separate step with no copy, so the `setup.bat` self-overwrite guard is untouched); the keep-by-default stance is recorded as **D-011**.
- **Save & Restart**: while Thoughtborne is running, the settings app's save button reads **"Save & restart Thoughtborne"** and restarts the tool so changes take effect immediately instead of only on its next manual start (#202, building on #164/#167/#200). It probes the tool's single-instance mutex to know it is running; on save it writes a small **restart-signal file** (`restart_request`, a sibling of `runtime_state.json`) that the recording loop checks about once a second, then waits for the tool to close and relaunches it via the normal `Thoughtborne.bat` lane. The clean shutdown is the same as the exit hotkey, so an **in-flight recording is salvaged first** — after the restart, the retry hotkey re-transcribes it (D-001). This also unblocks the #200 keyless shop window: entering a key in the wizard while the keyless instance is still open now says "Save & restart" and swaps that instance for a keyed one, instead of the second start being refused. If the tool does not close within a few seconds the app says so plainly, **does not launch a second copy, and never kills the process** (the save already succeeded); a leftover signal from a dead run is cleared at the next start. An **elevated tool comes back non-elevated** after a settings-driven restart (accepted). New strings in both languages. The signal round-trip and the pure save-action decision are off-Windows tested (`test_restart_signal.py`, `resolve_save_action`); the end-to-end restart is hands-on. Respects **D-002** (pickup stays start-based — this performs the start, it is not a live reload), **D-001** (reuses the salvage path), **D-004** (waits for the mutex, never bypasses or holds it), and **D-005** (the settings-app import chain stays stdlib-only).
- A **keyless start now stays open as a shop window** instead of launching the wizard and exiting (#200, building on #163). When no engine can be constructed and *every* failure is a missing key — a true first-run before signing up anywhere — Thoughtborne no longer closes: it shows the normal masthead and cockpit with **all four lineup rows greyed** and one extra **yellow line under the lineup** — `To enable dictation, enter an API key in Settings (Ctrl+Alt+G)` — while still auto-launching the settings app in wizard mode exactly as before; the tool simply stays open behind it. Pressing a dictation, self-test, model-switch, or retry hotkey while keyless now raises a calm yellow **SETUP NEEDED** panel repeating that guidance instead of attempting anything — there is no crash path through the absent transcriber (the push-to-talk gesture is guarded the same way). The SETUP-NEEDED panel + *Press Enter to exit* stays only for a genuine **non-key** construction error, unchanged. The **console lineup is now key-aware**: every engine whose key env var is absent renders **dim** — on the masthead and the switched panel in both the framed and compact forms, and on the switch-failed panel's framed form (its compact form omits the lineup) — so the greyed rows show at a glance which engines are usable (a Groq-only setup greys the two Soniox rows). With that visual signal in place, two console artifacts are **removed**: the dim **`(default)` marker** in the lineup, and the startup **fallback NOTE** — a start that falls through to a later engine because the resolved one is keyless (a deliberate Groq-only setup included) now starts silently on the first available engine in lineup order, its story told by the greyed row alone (a file-only log line stays for debugging). Startup precedence (config > memory > default), the engine memory, the recording behaviour, and the retry-marker lifecycle are all untouched — a keyless resolved engine still falls through the carousel exactly as before, and salvaged audio stays retryable across the restart the notice asks for; an *invalid* (not missing) key still constructs, stays active, and surfaces its error at transcription time. The key-aware decision is a pure `config.engine_has_key` (off-Windows tested); `test_console_ui.py` gains the greyed-row rule, the yellow guidance line, the keyless panel, and a `(default)`-gone guard. Respects **D-008** (a dated addendum retires the two display artifacts it described) and **D-001**.
- A **Welcome/Overview tab** now opens the settings app in both modes — the first-run wizard and the everyday dialog — so a fresh user is oriented before being asked to configure anything (#197). It becomes the new first tab (order: Overview → Provider → Hotkeys → Startup & windows → How-you-dictate) and holds short blocks: a one-breath intro (dictate into any Windows app, the transcript lands at the cursor, built above all for talking to AI), the point that the console is a **status display driven by hotkeys** — in normal use you never type into it, with the one honest exception named (a failed start asks you to press Enter to close it) — a **two-sentence BYOK teaser** pointing to the Provider tab for the full explanation, and the dictation loop rendered from the **live** hotkey state (`{start}`/`{stop}`) so it tracks rebinds exactly like the closing tab does. In-app links navigate straight to the described tabs (`notebook.select`, addressed by tab key so a future reorder can't misdirect them), with an external link to the README. The loop and the BYOK explanation each keep exactly one canonical full-length home (the How-you-dictate tab and the Provider tab); the Welcome tab carries only teasers and pointers. Built via the same per-tab scroll container as every other tab (#180). While there, the first-run subtitle no longer promises a fixed number of "short pages" (stale since #178, wrong again now). Pure stdlib (D-005); it reads only, writes nothing (D-002).
- The settings app now enforces **a single window** (#195, #196). A second launch — by `Ctrl+Alt+G`, a double-click of `Thoughtborne-Settings.bat`, or the installer hand-off — brings the existing window to the front instead of stacking another one, via a dedicated named mutex (distinct from the tool's, so a running tool and the settings app never block each other) and a focus-existing remedy. Two open settings windows were two independent editors of `.env` / `personal_settings.json` (D-002); this prevents the second editor from existing rather than touching the write contract. It reuses the D-004 mutex mechanics (permissive descriptor, so an elevated and a normal instance recognise each other) but *focuses* rather than *refuses* — a GUI's feedback is coming to the front, not a notice — matching an exact title against the four localized window titles (settings/first-run × DE/EN, computed from the string table so they can't drift). Stdlib-only via `ctypes` (D-005 — no third-party single-instance package). New `settings_instance.py` and its off-Windows test `test_settings_instance.py`; recorded as **D-009**.
- Thoughtborne now **remembers the engine you last selected** and opens on it the next time it starts (#193). Zero-config: switching with `Ctrl+Alt+L` records the pick, and the next start begins the carousel there instead of always at the built-in `soniox-live` — so a user with only a free Groq key, or anyone whose preferred engine is not the default, stops re-switching after every launch. Only a *deliberate* switch is recorded; the startup carousel's own fall-through (the "Soniox key missing → started on Groq" case) never is, because that is an outage, not a choice — remembering it would freeze a temporary outage into a durable preference and make the memory self-reinforcing. An explicit `defaults.api` in `personal_settings.json` (#55) still wins: deliberate configuration through a visible control outranks a memory the user never sees, and the memory fills the gap where nothing is configured, which is exactly where this issue's users live. "Configured" means *present and valid*, so a hand-written pin on the built-in default is honored too; a switch is still recorded while a pin is active, so the file stays truthful if the pin is later removed. The engine lives in a new, gitignored `runtime_state.json` beside `.env` and the log — machine-written, not a settings file, self-describing through a `_comment`, and safe to delete (it comes back on the next switch); `settings_io.py` therefore remains the only writer of `.env` and `personal_settings.json` (D-002). The **settings app agrees with the memory** instead of talking past it: its *Engine at startup* field now shows the engine the tool will really open on — the `defaults.api` pin if there is one, otherwise the remembered engine — and it tells displaying apart from choosing. A field no engine was selected in leaves the file's engine setting exactly as it was — untouched, not rewritten — so merely *seeing* a remembered engine never promotes it into a pin, and a `defaults.api` you hand-wrote survives a save about something else even when it names the built-in default. An engine actually selected in this session — by you, or by the first-run wizard's key-driven preselect (#178), which is a selection the app makes visibly on your behalf — is written as before **and** recorded as the last selected one, which is also what finally makes picking Soniox Live itself take effect (a pin equal to the built-in default is deliberately not written to the file, so without the second write that choice would silently do nothing). Everything degrades to today's behavior: a missing, corrupt, or stale value (an engine id a later release renamed) reads as "nothing remembered" and the normal default chain applies, a failed write costs the memory but never the switch, and a remembered engine whose key is missing falls through the carousel exactly like before — the keyless first-run wizard hand-off is unchanged. The startup fallback note now says "last used" instead of "default" when the start began at a remembered engine, so it never claims the default was tried when it never was. New pure/stdlib `engine_memory.py` and its off-Windows test `test_engine_memory.py`; the precedence rule is recorded as **D-008**.
- A quiet guard when Thoughtborne is launched from an unpacked release ZIP (#188). The release ZIP is a flat `git archive` of the tag (D-006), so it unpacks `Thoughtborne.bat` right next to `setup.bat`, and `Thoughtborne.bat` runs from its own folder (`pushd %~dp0` + `uv run`). A user who double-clicks the obviously named launcher in their Downloads folder instead of running `setup.bat` would get a working but *misplaced* Thoughtborne — its own `.venv`, `history/` and `.env` scattered in the download folder while the Start-menu shortcuts point at `%LOCALAPPDATA%\Programs\Thoughtborne`, i.e. user data split across two places without the user noticing. A few lines at the top of `Thoughtborne.bat` now print a calm note (this looks like a download folder; to *install*, close this window and run `setup.bat` instead; press a key to run from here anyway) when, and only when, all three conditions hold: the folder is not the install dir, no `.git` sits beside it (a `git archive` looks like a clone minus `.git`), and `setup.bat` sits beside it. It is strictly **fail-open** — one keypress continues, never an abort — so the two legitimate contexts stay silent: an installed copy is exempted by the install-dir match (it too has no `.git` and has `setup.bat` beside it, so only the folder equality saves it), and a git clone by its `.git`. The one accepted false positive is deliberately running the source ZIP (no `.git`) directly; a single keypress covers it, and no fragile Downloads-path sniffing is attempted. ASCII-only like the rest of the launcher; a new `test_setup.py` case pins the three conditions, the pause, and the fail-open structure, and `Thoughtborne.bat` is folded into that file's ASCII/no-BOM invariant.
- The **Windows-Sandbox install-verification harness is finished** (#181): the committed `.wsb` is now a portable template (a placeholder host path, no `__EDIT_ME__`), a new host launcher `sandbox/run-sandbox.ps1` starts the throwaway sandbox by CLI and polls the mapped result folder for a verdict (never running the installer on the host), and `verify-in-sandbox.ps1` gained dependency-free screenshot capture, a real Start-menu-shortcut launch, an inside-the-sandbox self-test that synthesizes the exact modifier+VK the tool logged for `test_transcription` (layout-independent), and release-version threading so a pre-release can be verified end to end without moving the `latest/` alias (respects D-006). The verdict vocabulary is PASS / PARTIAL / FAIL / SKIP, so a self-test that cannot be confirmed (PARTIAL) is told apart from a real install/boot/hotkey break (FAIL). `test_setup.py` gains seven drift guards for the harness (template portability, networking mode, mount-wait LogonCommand, XML well-formedness, ASCII, launcher presence/safety, version threading).
- First-run failure paths now explain themselves (#179). A **microphone-failure panel** replaces the two red one-liners that used to be the only feedback when the audio stream can't open on the first `Ctrl+Alt+W` (no input device, or Windows 11 denied mic access): a red FAILED panel with a WHAT-NOW block — check that a mic is connected and selected, and Windows Settings → Privacy → Microphone — following the existing panel conventions (width, CP437, the plain-ASCII twin, red-exclusivity). It is deliberately non-retry (nothing was captured; fix the mic and press `W` again), and the two technical log lines are kept but moved to the file log only. A Soniox account **without credit** now gets its own failure reason: HTTP 402 maps to a new `no-credit` category instead of being folded into the generic `service-error`, so a first dictation on an unfunded but valid key says `The Soniox account is out of credit` / `Add a little credit in the {provider} console` and the WHAT-NOW step is `top up your balance, then press R` — the provider token (`Soniox`/`Groq`) interpolated like the other #159 reason lines. Because a 402 is a *conclusive* verdict (a blind retry can't help until the balance is topped up), `no-credit` is excluded from the `error_inconclusive` flag alongside `auth`, so the credits message actually reaches the panel on the default engine (via the empty-live V4 fallback) instead of being masked by the "came back empty" line. In the **settings app**, a green Soniox key test now shows a grey reminder that the test checks the key, not the balance (DE and EN). Recorded as a minimal additive addendum to **D-001** — a fifth reason category, respects D-001, not a supersede.

- A documented maintainer **release ritual**, `RELEASING.md` (#145): the checklist for cutting a tagged GitHub release that carries the two assets the #76 installer consumes. The steps — bump `pyproject.toml` and move the `[Unreleased]` CHANGELOG block under a `## [X.Y.Z]` heading, commit, tag `vX.Y.Z`, build the assets, then `gh release create … --latest` with notes from that CHANGELOG block. The install ZIP is built with **`git archive`** — the whole tracked tree at the tag, flat, as the fixed-name `thoughtborne.zip`; `git archive` specifically so `.gitattributes` applies and the `.bat` launchers keep their CRLF (a filesystem zip would ship LF and cmd.exe would mis-parse the labels) — and `setup.ps1` ships as a second standalone asset taken from the *same* tag, so the one-liner lane's script can never drift from the copy inside the ZIP (#157). A new `build-release-zip.sh` helper builds both assets into the gitignored `dist/` and dry-run verifies the ZIP (extract, `py_compile` every `.py`, must-have-file / no-user-data / CRLF assertions, PASS/FAIL verdict); it never tags or publishes — releasing stays a deliberate manual step. The release↔installer asset contract (two fixed names, the whole-tree `git archive` layout, published as Latest not a pre-release) is recorded as **D-006**; GitHub's own auto-generated tag archives are hash-unstable, so a deliberately built asset is required (#51 finding). First execution is v1.1.0 (#104). Two now-stale forward-reference comments in `setup.ps1` are pointed at RELEASING.md / D-006.
- A global hotkey opens the settings app from the running tool (#164): `Ctrl+Alt+G` (mnemonic *G as in gear*) launches `thoughtborne_settings.py` in normal (non-wizard) mode, detached via `pythonw` so the console keeps running, reusing the #163 spawn path. It is registered like the other hotkeys via `RegisterHotKey` (no keyboard hook — the verifiable-privacy line holds), so it is rebindable through the #55 `personal_settings.json` override surface for free. A press in the moment between the stop key and the paste is deferred with a calm console line, so it never steals focus from the insertion target. The startup KEYS grid gains a 12th cell, `G  settings (gear)`, completing the 3+3+3+3 layout; the settings app's hotkey editor (DE/EN) and both README hotkey tables list it. v1 spawns a fresh window per press — focusing an already-open window is a deliberate non-goal. `test_console_ui.py` covers the new grid shape.
- `test_deps_sync.py`: an off-Windows guard that the pip-lane requirement files stay in sync with `pyproject.toml` (#173). It compares `[project] dependencies` to `requirements.txt` and the `soniox` dependency-group to `requirements-optional.txt` as normalized requirement sets (case-insensitive name, whitespace-insensitive specifier); any drift fails naming the offending package and which file holds which version. A text-level check only — no network, no uv, no resolution. Pure stdlib, Python 3.10+ — `tomllib` where available, a small targeted line-parser fallback on 3.10, cross-checked against each other when both are present.
- The FAILED panel now says *why* a transcription failed, and the NO SPEECH panel gained two orienting lines (#159, building on the #138 error signal). When a transcription fails, a two-line CYAN block under the headline names the cause in plain, friendly words and gives the one realistic next step — `Couldn't reach the Soniox server` / `Is the Wi-Fi down again?` for a lost connection, `The Groq server just says "error"` for a server-side failure, `... is catching its breath (rate limit)` for a rate limit, and `... turned down the API key` for a rejected key — with the short provider token (`Soniox`/`Groq`) of the engine that *actually* produced the failure, which can differ from the currently-selected model the footer still shows (intentional: the footer means "your selection and options", the reason lines name the failing engine). The WHAT-NOW step adapts: a network/server/rate failure points at retry-or-switch-the-model, while an **auth** failure now points at the graphical **Settings** app (the canonical key entry since #144) — replacing the old unconditional `[AUTH]`/`.env` hint and its `.env` path line entirely. An uncategorized failure (e.g. a save error) shows no reason block and keeps the retry step, now paired with a lean *or switch the model* line — the old unconditional `[AUTH]`/`.env` two-liner is gone in every case (replaced by the reason-driven block, or the auth **Settings** pointer, above). One special case reads honestly rather than guessing: when Soniox Live's internal V2→V4 file lane ends empty with at least one errored stage, the panel says `The recording came back empty` / `Might be silence, might be a hiccup -- worth a retry` instead of a hard category. The **NO SPEECH** panel — shown when a recording genuinely held no speech — now adds a mic hint (`You were talking? Then the mic sent silence -- check input`, the real 2026-07-21 case of a Bluetooth mic delivering silence while the user spoke) and a pointer at the evidence itself (`to be sure, give the file a listen: Ctrl+Alt+6 opens history`, the open-history hotkey respecting any #55 override). Presentation only — the retry semantics and the marker lifecycle are untouched (respects D-001); the color stays within the 16-color doctrine (CYAN, never the masthead-exclusive brand accent; red stays error-exclusive), the plain-ASCII twin and the 70-column width invariant hold, and `test_console_ui.py` / `test_retry_marker_lifecycle.py` gain coverage for every reason × provider variant and the sink→task→panel-callback path.
- Install mechanics for the one-liner-first guided setup (#76 — the mechanics only; the issue stays open, and the README go-live and the release ritual #145 are separate follow-ups). New `setup.ps1`: an idempotent, admin-free, ASCII/BOM-free installer that bootstraps uv (Astral), fetches the release code snapshot into `%LOCALAPPDATA%\Programs\Thoughtborne` (temp-staged so a corrupt download never touches a live install, fingerprint-guarded so it refuses a non-Thoughtborne folder, and applies a user-data denylist so `.env`/`personal_settings.json`/`history/`/logs are never overwritten), runs `uv sync`, creates the two Start-menu shortcuts (`cmd /c` target form so "Run as administrator" stays available on the context menu), and hands off to the #144 settings/onboarding app — never collecting secrets (respects D-002). A running-instance guard reads the log heartbeat and refuses to update a running tool, and a `-DryRun` / `THOUGHTBORNE_DRYRUN` no-op mode reports the full plan without writing. The whole body is a function that returns rather than calling a bare `exit`, so a piped `irm ... | iex` can never close the user's PowerShell session. New `setup.bat` wraps it (the ZIP-lane first start and the paste-free in-place update). `Thoughtborne.bat` and `Thoughtborne-Settings.bat` now also find a setup-installed uv at the Astral per-user path. New `test_setup.py` (off-Windows structural guard: ASCII/no-BOM, no bare exit, the denylist, the fingerprint/running guards, DryRun gating, the shortcuts, and no-secret-collection) and a `sandbox/` Windows-Sandbox verification harness (a working skeleton with TODO markers for the hands-on Win11 Pro pass).
- A graphical settings & onboarding app (#144): one tkinter window that doubles as the first-run wizard and the everyday settings dialog, in German or English (switchable in the header, the choice remembered in a GUI-only `ui` block the tool ignores). On a first start where no API key is configured — every transcriber failing for a *missing key*, not a genuine construction error — `thoughtborne.py` now launches the app in wizard mode (detached via `pythonw`, no stray console) and exits cleanly instead of waiting at the SETUP-NEEDED panel; that panel stays the fallback when the launch can't take or a failure is non-key. Three tabs, identical in both modes: **Provider & API key** (a permanent explainer of what an API key is, the free Groq lane and the pay-as-you-go Soniox quality lane with July-2026 numbers, masked key fields pre-filled from `.env`, and a live "Test key" check that runs off the UI thread and reports valid / rejected / unreachable — and, since #205, inconclusive — by glyph+color+text); **Hotkeys** (two one-click presets — the shipped Ctrl+Alt letters and the researched F-key scheme — plus a per-action capture widget that decodes real key presses through the CP1 helpers, guards against binding a bare letter/digit system-wide, and hard-rejects collisions against the exact runtime acceptance logic); and **Behavior** (the startup engine picker, #143 tray guidance with an "Open Windows Terminal" button, and a #139 pointer to the README's admin-window recipe). The app owns no IO or validation of its own — it wires widgets to the CP1 core (`settings_io`, `key_check`, `config`, `settings_strings`), so it writes the same two files you can still edit by hand and merges them surgically (D-002): hand-maintained blocks and every `_comment` are preserved, hotkeys are stored only where they differ from the defaults, an empty key field never clobbers a stored key, and an unreadable or non-UTF-8 settings file aborts the save rather than overwriting recoverable data. New files: `thoughtborne_settings.py` (the app), `settings_strings.py` (the DE/EN string table, `t()`, and `detect_ui_language()`), and `Thoughtborne-Settings.bat` (the manual launcher); `settings_io.write_personal_settings` gains the on-demand `ui.language` merge. Changes are picked up on the tool's next start (no live reload). Off-Windows tests in `test_settings_io.py` now also cover the string-table completeness and the `ui.language` merge; the render, the Tk state-bit capture, and the live key check are hands-on (a separate test issue).
- Hotkeys and the startup engine can now be overridden in `personal_settings.json` without editing code (#55). An optional `hotkeys` block partially overrides the defaults, keyed by action name — values are a combo string or, for the already-list actions (`cancel_recording`, `exit_program`), a list of them — and the parser now understands F-keys `f1`–`f24`, including modifier-less combos like `f9` (the prerequisite for the settings app's F-key presets, #144). An optional `defaults` block picks the engine active at startup (`"api"`, one of the four). `config.py` keeps the built-in defaults; every rejected entry — an unknown action, an unparseable combo, a combo that would collide with another action, or an unknown engine — warns in `thoughtborne.log` and keeps that default, so a bad override never blocks startup (stability, VISION principle #1). The overridden combos reach every Cockpit surface: each strip and panel derives its once-per-box `Ctrl+Alt` lead from the effective keys *that box* shows, so rebinding one action no longer strips the shared lead off boxes whose keys still share it; a box whose keys mix prefixes shows them without a shared lead. The ctypes-free lexical layer moves into a new `hotkey_parse.py` shared by `config` and `hotkey_manager`, so a config-time override is validated by the exact logic that registers it at runtime; behavior for every existing key is unchanged. Off-Windows regression test `test_hotkey_overrides.py`. The did-the-key-actually-fire check is hands-on and tracked separately.
- README (both twins) now explains how to get the Thoughtborne console out of the taskbar and into the system tray, for users whose console runs in Windows Terminal — the default console host on current Windows 11 (#143). The tip rides Windows Terminal's own built-in feature rather than adding any tray machinery of ours: its two Interaction settings, `minimizeToNotificationArea` ("Hide Terminal in the notification area when it is minimized") and `alwaysShowNotificationIcon` ("Always display an icon in the notification area"), plus the one-time drag of the tray icon out of the overflow flyout, and the honest caveats — both settings are global to *every* Terminal window, and the classic `conhost` host lacks them (with a note that Windows 10 can install and default to Terminal). Documentation only, no code or behavior change; the optional onboarding/settings-app assist that guides a user through those toggles stays open as #144.
- An "Imprint & Privacy" page (German-first at `/legal.html`, with an English twin at `/en/legal.html`) fulfilling the #96 imprint-and-privacy decision: a full imprint (§ 18 MStV / § 5 DDG) and a complete, honest GDPR privacy statement, with no cookie banner (verified unnecessary — the site sets no cookies and embeds nothing external). The imprint's postal address is a deploy-time placeholder that is never committed to the repo; it is filled from a secret when the site is deployed (#146). A footer link on every page points to it.
- The landing page now offers a direct **Download ZIP** button in the Get-started section, so a visitor can get the tool straight from thoughtborne.app instead of hunting for "Source code (zip)" in the GitHub repo view (#103). It points at the `main`-branch source zip — the maintained, current state of the tool — which stays current with zero per-release page edits and unpacks as `thoughtborne-windows-main`, exactly the folder the README setup step names. The two existing pointers (README setup guide, agent-guided setup) stay beside it as secondary links, and a short line frames the download honestly: it is the source tree to unzip and set up via the README, not a click-to-run installer. Points at `main` rather than the stale-since-June `v1.0.0` tag deliberately — an HTML comment at the button records the reasoning and the revisit condition (a future per-release tagging/asset process).
- README (both twins) now documents launching from a Windows shortcut / shortcut key and how to dictate into elevated (admin) windows by starting Thoughtborne elevated (#132).
- The `soniox` slot now says which file engine it is about to run and why, live at decision time (#125). A dim Cockpit ticker line (#109) — `audio 35 s -> under 58 s -> Soniox V2 (sync)` for short recordings, `audio 87 s -> 58 s or longer -> Soniox async` for long ones, `audio 35 s -> SDK unavailable -> Soniox async` when the legacy sync SDK is missing — makes the previously-silent V2-sync-vs-async pick visible before the network call, right beside the `Transcribing with Soniox...` line, on both the normal dictation path and `Ctrl+Alt+R` retries of an archived recording. The threshold is printed from `SHORT_AUDIO_THRESHOLD`, not hardcoded, and the shown engine wording stays generation-neutral (`Soniox V2 (sync)` / `Soniox async`, no v2/v5 model pin — #121/#124 line). The line names the *choice*, not the producer: a later V2→async fallback is still covered by the existing `[FALLBACK]` line, and the engine that actually produced the text by the archive token (#62). Read-only — the decision logic in `transcriber.transcribe()` is untouched.
- Optional Soniox v5 endpointing configuration hook (#121). An off-by-default `soniox_endpointing` block in `personal_settings.json` can fine-tune Soniox's v5 real-time endpoint detector on the Soniox Live path — `endpoint_sensitivity` (−1.0…1.0), `endpoint_latency_adjustment_level` (0…3), and `max_endpoint_delay_ms` (500…3000) — so a later dictation-tuning pass can plug in without re-plumbing. **Default behavior is unchanged: with nothing configured, no endpointing parameters are sent and the Live WebSocket config JSON is byte-identical to before** (Soniox keeps applying its own defaults). Values are validated client-side in `config.py` (range-checked, bool/type-guarded, an explicit `0.0`/`0` honored rather than dropped) and any invalid field warns and is silently ignored, so an out-of-range value never reaches — and is never rejected by — Soniox mid-session. The async upload path has no endpointing concept and is untouched. Concrete tuning values are a separate follow-up.
- A dedicated console renderer, `console_ui.py`, plus a programmatic screen check, `test_console_ui.py` (#109). The renderer is the presentation layer of the Cockpit redesign below: a pure-stdlib module that imports nothing from the project — every dynamic value (labels, hotkey letters, paths, seq/chars) arrives as a parameter — so it renders and is width-verified without a running Windows tool. One function per event returns ready-to-print lines from plain data plus the two runtime switches `ansi` and `compact`; the central invariant is that width math runs on the visible characters and SGR styling is applied afterward, so escape sequences never skew a frame edge, and Unicode→plain-ASCII translation and color both hang on the same `ansi` flag (a plain line carries no escape bytes, so its 1:1 translate is length-preserving and the frames stay column-aligned). `test_console_ui.py` runs on plain Python (Windows or WSL), imports the real `config` labels/hotkeys/carousel order, and asserts over every renderer × all four APIs × the seq/chars/note/path/missing edge fixtures: framed lines are exactly 70 cells with correct corners, compact lines fit their budget, the plain twin is line-for-line length-equal to the SGR-stripped color render (ASCII + the single `Ü` self-test key, no ESC), every ANSI glyph is in the CP437 safe set, red (SGR 31) appears only in error renderings, and the KEYS grid / seq block sit on their column anchors; `--show` prints every screen for eyeballing. The renderer also carries the logo-gallery candidates (`LOGO_MARK_A5`, `LOGO_MARK_B1`, the strip-header glyph) behind two single activation constants (`ACTIVE_LOGO_MARK` / `ACTIVE_STRIP_HEADER`): the pick is folded in -- `ACTIVE_LOGO_MARK = LOGO_MARK_A5`, `ACTIVE_STRIP_HEADER = "THOUGHTBORNE"` -- so the round a5 mark and the `• THOUGHTBORNE` strip header ship, `test_console_ui.py` asserts that active state, and the two constants remain the single point a future logo re-pick would flip.
- A project website (#75): a lean single-page landing site in the new `docs/` folder, built to be served by GitHub Pages from `main` (branch-based, `main:/docs`) at `timwessels.github.io/thoughtborne-windows` — what the tool is, the three-hotkey loop (`Ctrl+Alt+W`/`A`/`H`), why it exists, the unread quality bar, the four-API lineup with the free path marked (as of June 2026, matching the README), the privacy stance, and pointers to the README and `llms-install.md` for setup. Every statement on the page traces to README / VISION.md / CHANGELOG per the issue's ground rule — no invented numbers, no testimonials; the claim-to-source mapping lived in the implementation plan and survives as the rule that page copy follows doc changes, never leads them. Self-contained static HTML/CSS: no build stack, no JavaScript, no external requests (no CDN fonts — the system font stack carries the text, and the wordmark's Inter lives on as SVG paths), light/dark via `prefers-color-scheme` with the #48 palette, and the mark and wordmark inlined as SVG so the mark's negative-space channel genuinely shows the page ground through — navy in the constant-navy hero band, paper in the footer. Accessible by construction: `lang`, an `aria-label`'d wordmark as the `h1`, visible focus rings, and a `<th scope>` lineup table that reflows to labelled cards on narrow screens; every text color was measured against WCAG AA, so the sub-threshold silent-e gray is confined to the wordmark and link underlines (decoration and logotype) and never carries standalone text. Favicons: the pixel-hinted `favicon.ico` from #48 plus a new `favicon.svg` whose internal media query switches to the white mark on dark browser chrome (Safari keeps the ICO). `.nojekyll` skips the pointless Jekyll pass; a slot comment marks where the guided setup flow (#51 successor) would drop in, mirroring the README's slot convention. English-only for now: a German twin would double maintenance on a pointer page while `README.de.md` already serves German readers — the footer links it instead. Deliberately out of this scope: linking the site from the READMEs and `AGENTS.md` (would trip the bilingual-twin duty before the site has been reviewed) and any "idle/flowing" mark animation (no assets exist for it yet).
- Archived transcripts and recordings now name the engine that actually produced the text (#62). The archive filenames carried only a timestamp, so which engine made a given transcript lived only in `thoughtborne.log` — and only as long as it survived. Each saved transcript now gets a short, self-explanatory engine token appended to its name — `text_<ts>_<code>.txt`, with `code` one of `s-live` (Soniox Live), `s-v2` / `s-v4` (the `soniox` upload slot's V2 sync or V4 async engine), `groq`, or `groq-large` — and the paired recording is renamed to match (`voice_<ts>_<code>.mp3`) after transcription succeeds, the only moment the winning engine (fallback chains included) is actually known: the archived MP3 is written *before* transcription, so any audio-side token must be a post-transcription rename. The token names the engine that *really* produced the saved text: the hybrid `soniox` slot reports its per-recording V2-vs-V4 choice through a per-call sink (thread-safe across the parallel workers, unlike a mutable attribute on the shared transcriber singleton), so even the rare V2-raises-then-V4-rescues path is labelled `s-v4` instead of mislabelled `s-v2`, and the empty-live fallback cascade returns the engine that broke the silence. Everything degrades defensively (stability is principle #1): an empty or unknown code, a missing source, or a locked archive file (e.g. an AV scanner still holding the just-written MP3) leaves the bare `voice_<ts>.mp3` / `text_<ts>.txt` in place with a single warning — the audio↔transcript pairing keys off the shared timestamp, which both files still carry, so a failed rename never breaks the pairing or the `Ctrl+Alt+R` retry. Recordings that were never transcribed (exit/device-loss salvage, kill-recovery) keep their bare stem, since no engine produced anything to name. Deliberately out of scope for v1: no backfill of the existing `history/` archive (tokens start from here, not retroactively from the log), and a retry (`Ctrl+Alt+R`) tokens only the new transcript, not the old audio — the retry already writes a fresh timestamp stem and never re-pairs with the original recording, so its engine still shows in the transcript name. Offline name-logic tests live in the local `_tools/issue62/`.
- The audio capture thread now runs at elevated scheduling priority so recordings stop silently losing words under CPU load (#72). The single capture loop drains the mic through a blocking `stream.read(..., exception_on_overflow=False)`; when the thread — or the Windows audio service — is preempted long enough for PortAudio's input buffer to overflow, the excess samples are discarded silently (the "Audio gap detected" case: words vanish as a skip, not as silence), exactly what the unread quality bar exists to prevent. A 7-Zip experiment isolated *scheduling priority* as the lever — extraction in the foreground caused heavy dropouts, and 7-Zip's "Background" button, which lowers its process priority without reducing its workload, stopped them — with the per-session loop-iteration stats showing the capture-thread-starvation signature (loop gaps >50 ms under load, none when clean). The capture thread now registers with the Windows multimedia scheduler (MMCSS "Pro Audio"), the standard mechanism for glitch-free audio, falling back to a direct thread-priority bump if that service is unavailable; and where the process was started externally below Normal priority — a field-observed handicap (base priority 6 on the maintainer's machine) that deprioritises every thread including the live-transcript receiver — it lifts the whole process one notch above Normal, a no-op on any process already scheduled at or above Normal, so unaffected machines stay untouched. Fully defensive: every failure — a missing DLL, a disabled service, an exotic Windows — degrades to the previous default-priority behaviour and never affects recording, mirroring the push-to-talk and device-loss guards; all via `ctypes`, no new dependency, no admin rights, Windows-guarded. One INFO line at recording-loop start records which mechanism took (and, when a lever is skipped, why), so a hands-on load test reads directly against the per-session loop-iteration stats `stop_recording()` already logs. No new config surface — the design is self-degrading and needs no disable switch, and the tunable values (task name, target class, gate) live as named locals in the helper. Priority mitigates load-induced overflow but cannot conjure samples that never arrive, so the Bluetooth read-latency component of dropouts stays a separate track (#70).
- The Soniox V2 sync path now applies the personal recognition vocabulary too (#73). Short recordings on the `soniox` upload slot (under `SHORT_AUDIO_THRESHOLD`, 58 s) run the legacy V2 gRPC engine, which was the only Soniox path still ignoring `personal_settings.json` — the two v4 engines (Soniox Live and the slot's async fallback) already sent it. V2 now derives a `SpeechContext` from the very same `SONIOX_CONTEXT["terms"]` the v4 engines consume (one `SpeechContextEntry`, `boost` from the new `SONIOX_V2_CONTEXT_BOOST` config constant, default `15.0` to match Soniox's own legacy examples), so proper nouns and domain terms ("Claude Code", "Anthropic", "WSL2", …) are recognized as well there as on every other Soniox path — and both the slot's short-recording branch and the empty-live fallback cascade get it through the shared `_transcribe_v2_sync` primitive, a single wiring point. No second vocabulary source: `personal_settings.json` stays the single origin; the `general` domain/topic block (v4-only, no gRPC `SpeechContext` equivalent) is untouched — only its `terms` cross over. The context is built once per session, lazily after the optional SDK import (nothing soniox-typed on the module-import path, #31) and only from non-empty string terms, so a missing SDK or an absent/empty/malformed vocabulary leaves V2 sync byte-identical to before: non-string entries are dropped and any build failure degrades to no context — a broken `personal_settings.json` must never break transcription. One `Soniox V2 sync context enabled: N terms` log line mirrors the v4 engines. Both README twins, `llms-install.md`, and the `personal_settings.example.json` comment are corrected — they claimed the v2 sync path ignored the vocabulary. Groq still ignores it (its `prompt` is only a weak decoder bias, evaluated and declined).
- The Thoughtborne logo (#48): a night-blue disc crossed by an organic channel of negative space — a stream bed seen from above, "the bed, not the stream" — plus the silent-e wordmark ("thoughtborne" in Inter Medium set as paths; the final e, inaudible when spoken, sits apart in gray). New `assets/logo/` with the SVG masters (mark, wordmark, lockup — each with dark/mono variants where they matter, plus a strictly one-color wordmark), PNG exports (mark 16–512, wordmark/lockup 1024), a `favicon.ico` whose 16/32 px frames use a slightly widened channel so the mark stays crisp where the true geometry would antialias away (48 px is the untouched mark), the GitHub avatar flattened on white so the channel reads in every theme, the 1280×640 social-preview image, and a README documenting every file and the palette (brand navy `#0E202E`) as the handoff to the website work (#75). Both README twins now open with the lockup, switching light/dark via `<picture>`. The mark was vectorized faithfully from the maintainer-picked generated candidate: the outer rim snapped to a mathematically exact circle (the generated disc was already round to within 0.7 px), the organic channel banks traced as-is — the result is 99.7% pixel-identical to the original. Deeper silent-e treatments are deliberately deferred to #77.
- Optional push-to-talk mode (#66): tap Left-Ctrl, release, then press-and-hold Left-Ctrl — recording runs while held, releasing inserts the transcript at the cursor. It is built on the same hook-free physical-key-state polling the hotkeys already use (`is_key_pressed`), not a low-level keyboard hook — the hook was removed in early 2026 because Modern Standby silently invalidated it, freezing every hotkey until a force-kill; the ~100 Hz recording-loop thread that now also hosts the gesture detector survives standby, so polling is the only safe path (full reasoning in the local `_research/2026-06_push-to-talk-doppeltap-ctrl/`, spike #63). A mandatory AltGr filter makes the German QWERTZ `@ \ { } [ ] | € ~` keys never false-trigger: AltGr is Ctrl+Alt, so the gesture counts Ctrl as a trigger only when it is *bare* (no Right-Alt, no other key down), and any foreign key disarms the gesture mid-arming — so `Ctrl+C` → `Ctrl+V` and every other Ctrl combo are untouched. The feature is **opt-in and off by default**: while disabled the running app never calls into any of the new code, so the existing Ctrl+Alt+W flow is unchanged for anyone who has not enabled it (the new `push_to_talk` block of `personal_settings.json` carries the master switch plus the trigger key, the insert path — type/clipboard/send/no_insert, defaulting to clipboard like Ctrl+Alt+D with type as the fallback for apps that block paste (#68) — and the three timing thresholds; bad values warn and fall back to the default). When enabled, push-to-talk is inert while a Ctrl+Alt+W recording is active and a push-to-talk-owned recording is stopped only by releasing the trigger, not by A/D/H/Y; the gesture detector is confined to the recording-loop thread and interlocked with the existing recording state through one new loop-thread-only flag — no new lock, and the five hotkey callbacks plus `start_recording`/`stop_recording`/`start_processing_thread` are unchanged, the new path only *calls* them. The gesture logic is a Win32-decoupled state machine in the new `ptt_detector.py`, so it can be unit-tested with synthetic key sequences off-Windows. The elevated-window limit (physical-key reads return nothing under Windows' UI-privilege isolation) is identical to the existing hotkeys, not a regression. New `config.py` push-to-talk defaults; new `ptt_detector.py`; `hotkey_manager.py` gains a raw-VK `is_vk_pressed()` helper and the Left-Ctrl/Right-Alt VK constants alongside the untouched name-keyed `is_key_pressed`.
- Never lose a recording: a four-layer safety net for in-flight audio (#49). Frames used to live only in RAM until a recording was stopped — exiting mid-recording (the real incident behind the issue), a crash/kill/BSOD, or a microphone that died for good meant the dictation was unrecoverable. Four cooperating layers close that surface: **(1) Exit salvage** — the exit hotkey, Ctrl+C, and the newly mapped Ctrl+Break (SIGBREAK → KeyboardInterrupt, previously instant process death) now stop an in-flight recording first and persist it through the normal archive path without transcribing; the console states duration and file path. Idempotent across exit paths via a salvage flag, and bounded: no rescue call can block the exit indefinitely. **(2) Crash-safety sidecar** — during recording, a per-session observer thread mirrors the captured frames into `voice_archive/voice_<start-ts>_r16000c1s16le.partial` (raw PCM; rate/channels ride in the name so a later config change cannot silently mis-decode an old sidecar) every `SIDECAR_FLUSH_SECONDS` (5 s guide value, flush + fsync per batch), capping the loss window of an uncatchable death at roughly one batch. The capture hot path is untouched by construction — `record_chunk()` gains no call, no flag, no queue; the writer observes the frames list by index from its own thread (GIL-consistent `len`/slice on an append-only list), so disk stalls block only the writer while frames keep growing in RAM exactly as before. Any sidecar I/O error degrades to today's RAM-only behavior with exactly one warning — a rescue path must never endanger the recording it rescues. The sidecar is pure crash insurance: every in-process path (stop, cancel, exit salvage, device-loss endgame) saves from RAM via `save_recording()` byte-identically to before and only deletes the sidecar — on the normal stop path not before the archive MP3 exists, so even a crash in the stop-to-save window stays covered. A one-byte `msvcrt` lock on the open sidecar keeps a second instance's startup recovery (BAT double-click; the hotkey-less second process still runs its recovery) from stealing a file that is still being written; the OS releases the lock on process death, so crash + immediate restart recovers without waiting. **(3) Startup recovery** — leftover `.partial` files are converted to `voice_<start-ts>_recovered.mp3` during startup, before hotkeys exist; the startup block lists each recovered file and the newest one arms the `Ctrl+Alt+R` retry slot (#24 machinery), so one keypress transcribes the recovered audio. Recovered files carry the recording START time (a crash has no stop time) and are silence-padded but not tail-trimmed (the trim exists to remove the stop-hotkey click — a crash had none; trimming would discard real dictation). Sidecars that fail conversion are renamed to `.partial-unrecoverable` (bytes kept for manual rescue) instead of error-spamming every future start; torn final samples from a mid-write kill are trimmed to sample alignment. **(4) Device-loss endgame** — when the stream-error path gives up after `max_stream_errors` and a failed reinitialize, the recording now ends cleanly instead of zombieing (see Fixed): the captured frames are saved through the normal archive path, the retry slot is armed, and the console says plainly what happened and that reconnecting the microphone plus `Ctrl+Alt+R` transcribes what was saved. New `SIDECAR_FLUSH_SECONDS` config constant; new `_tools/issue49/` test scripts (local) covering byte-equivalence, writer mechanics including the cross-process lock probe, and the recovery degradation paths.
- Agent entry points for the public repo (#46): `AGENTS.md` — the tool-agnostic agent guide (what the tool is, how to run and verify it, conventions, and guardrails such as never committing `.env`, treating the hallucination-filter patterns as data, and leaving gitignored `_*` folders alone) — and `llms-install.md`, a guided agent-led setup (environment checks first, the WSL2 trap, uv-first install with pip fallback, per-provider API-key onboarding with Groq as the free path and Soniox marked prepaid, personalization as ask-the-user steps, known failure modes, and a strict never-list). The README gains a "Setup mit einem KI-Coding-Agenten" section with a paste-prompt.
- `Ctrl+Alt+6` opens the unified history folder (recordings + transcripts) in Explorer (#50). The key survived a collision check across the Office suite, Chrome/Edge/Firefox, Thunderbird, Notepad++ (source-level), Notepad, and Windows itself, and carries no AltGr character on the German layout, so the global hotkey cannot swallow typed input; should another tool already hold the combination on some machine, registration fails loudly for just this hotkey and everything else keeps working. Collision research lives in the local `_research/2026-06_open-folder-hotkey/`.
- The settings/onboarding app gains a **closing page that teaches the dictation loop** (#178). A fourth notebook tab — *How you dictate* / *So diktierst du* — states the one thing a fresh user needs: click into a text field, press *start*, speak, press *stop*, the transcript appears at the cursor, in every application. It shows the **actually configured** combinations, not the shipped defaults: the loop keys, plus *exit* and *open-settings* (the gear, noted as reopening the window while the tool runs), all re-rendered live whenever a preset or a single-action rebind changes the hotkeys — so a user on the F-key preset reads *F9 … F10*, not the letter defaults. It doubles as the German operating instruction the English console does not give. The page is built in both modes (a reference tab in settings mode too, so the tab count never forks); its heading adapts, and the first-run wizard additionally shows a one-line note that a leftover black setup window may be closed. It also explains **starting the tool by a keyboard shortcut** (Start-menu entry → right-click → Properties → *Shortcut key*, e.g. `Ctrl+Alt+1`), matching the README launch tip. On the Hotkeys tab, a **capture-limit hint** now makes the known limit visible: while Thoughtborne is running, a combination it already holds can't be captured here (Windows fires the action instead), so quit it first (the hint names the live exit combo) or pick a free one. On the behavior tab, a compact **pointer to the Soniox recognition vocabulary** names the `vocabulary` section of `personal_settings.json` and that the Groq engines ignore it. In the first-run wizard, entering a key **preselects the matching startup engine** — a Groq key alone selects Groq Whisper Large v3 (the tool's own keyless fallback), everything else keeps the built-in Soniox Live default — as a preselection only: it is gated to first-run and an explicit engine pick always wins. The engine decision is a new pure `settings_io.preselect_startup_api` (off-Windows tested); all new strings exist in both languages, with a new placeholder-parity test guarding the DE/EN `{…}` tokens. Respects D-002 (no change to the config-write contract) and D-005 (the settings-app import chain stays stdlib-only).

### Changed

- **The site deploy can no longer fail quietly.** A preflight refuses to mirror an
  incomplete `docs/` — the mirror deletes whatever the checkout lacks, so a broken
  checkout could have erased the live site — and a missing `{{POSTAL_ADDRESS}}`
  placeholder is now an error instead of a silent skip, so the legal pages cannot go
  live without the address they are required to carry. After the upload the workflow
  compares the live `/`, `/en/` and `/style.css` byte for byte against the checkout it
  just deployed and checks both legal pages for a filled placeholder, instead of merely
  asking whether the host answers at all; the FTP password now reaches lftp through the
  environment rather than its command line, and job- and lftp-level timeouts keep a
  half-dead host from sitting on a half-mirrored site for hours.
- **The three documents a reader meets first are now shaped to be read** (#243). `AGENTS.md`'s
  verification ladder was a single 24,000-character line — over half the file, and tens of kilobytes of diff
  for a one-word edit; it is now a short paragraph plus a table with one row per test driver (file,
  what it covers, its flags), leaving the detail where it is already maintained, in the drivers' own
  docstrings. Both released blocks of this changelog now open with a short **Highlights** list, so
  "what changed for me" is answerable without reading 114 detailed entries — purely additive, no
  existing entry touched. And `DECISIONS.md` gains an index table of all fifteen decisions with a
  status column, which is where a later amendment — a retired entry, one partly reversed by an
  addendum — becomes visible at a glance instead of only inside the entry; its how-to-use note now
  says what the file is for: only genuinely contestable calls belong in it.
- **The README now shows the tool and says how it is built.** The empty screenshot slot under
  the intro holds the terminal picture from the website — the same file, referenced across, so
  repo and site cannot drift apart — and the settings section shows the Provider & API key tab.
  Three badges under the title (the `Tests` workflow, the latest release, the MIT license) say at
  a glance that the ladder runs in CI and which version the install one-liner fetches. A new
  **For developers** section above the links is the entry point the README lacked: the shape of
  the code, why everything that does not have to be Windows is lifted into pure-stdlib modules
  with a test driver each, the 18-driver ladder and the two things it cannot reach, and pointers
  to `DECISIONS.md`, `RELEASING.md`, `AGENTS.md`, `CONTRIBUTING.md` and `SECURITY.md`. It closes
  on what the tool is measured against: its maintainer's daily dictation tool since 2023 and
  the priorities a daily user has, with the AI-agent authorship named in the same breath — the
  intro and the closing line say the same. The header logo is now the console masthead's
  half-block lockup, rendered as crisp pixel SVGs in a light and a dark variant, so repo, site
  and terminal wear the same mark.
  Three long blocks — Smart App Control, the launch-from-the-keyboard tip, and the tray route
  for the console — fold into collapsible sections, so the paths a first-time reader needs stay
  in view. And the data paragraph in *First run* names three things it left unsaid:
  `thoughtborne.log` carries excerpts of transcripts and the title of the window dictated into,
  the clipboard insert paths (`Ctrl+Alt+A` / `Ctrl+Alt+D`) put the text through the Windows
  clipboard and therefore through Clipboard history and cloud clipboard sync, and the previous
  clipboard content is restored only when it was text. DE and EN twins in lockstep.
- **Website favicon and hero line.** The browser-tab icon is now the console masthead's
  7×6 pixel mark — navy on light browser chrome, the console accent on dark — replacing the
  flow mark, which stays in the footer and the brand assets. The hero line under the title is
  down to three chips — *built for German and English · free · straight into the AI chat,
  unread* — with the doubled subline gone and "free" in place of "no subscription". DE and EN
  twins in lockstep.
- **Website typography and links.** The German pages use the German en dash
  (Halbgeviertstrich) instead of the em dash throughout — prose, titles and meta; the
  English pages keep the em dash. The four provider links in the hero strip (the two
  names and the two sign-up buttons) open in a new tab, so a visitor mid-setup keeps
  the page.
- **The website's install box is now a three-step strip: 1 Install · 2 Connect a
  provider · 3 Dictate.** The hero's dark box keeps the one-liner as step 1 and gains
  two tabs beside it, so a first-time visitor sees the whole path at the top of the
  page: how a provider is connected (one line on what a provider does, then a row per
  provider — Groq tagged free, Soniox tagged prepaid — each with its sign-up button, and
  a "more info" jump to the cost section) and what dictating then looks like (a
  one-line lead on reliability, the Ctrl+Alt+W → speak → Ctrl+Alt+A key flow with the text landing at the cursor in any
  app, plus the optional push-to-talk and Enter-to-send lines); each panel opens with a
  bold one-line headline. Plain buttons in the ARIA tab pattern (arrow keys, Home/End)
  driven by the page's inline script; without JavaScript the three panels simply stack.
  DE and EN twins in lockstep; the get-started section's copy of the one-liner is
  unchanged.
- **The install one-liner no longer trips uBlock Origin's ClickFix guard.** uBlock's
  default filter list silently swallows any copied text matching `irm … | iex` — the
  website's copy button reported "Copied" while the clipboard kept its old content, and
  a "potential ClickFix attack" banner appeared over the page. The one-liner on the
  website and in the READMEs' cmd lane is now the flag-free wrapped form
  `powershell -c "irm … | iex"`, which the filter deliberately tolerates (it targets the
  hidden-window/bypass flags and the bare Run-dialog form that ClickFix attacks need) —
  and which runs unchanged in PowerShell, cmd, and Win+R. The copy button also selects
  the visible command on click, so if a future filter update swallows the write again,
  one native Ctrl+C still copies it. The README's separate PowerShell lane keeps the
  bare form — GitHub is exempt from the filter, and inside PowerShell it stays the
  shortest path.
- **The website's terminal screenshot shows the current console.** The landing page
  (DE and EN) still showed the pre-Cockpit log view with a `python.exe` title bar; it
  now shows the real thing — the pixel masthead, the READY line, the model carousel and
  key panel, and a full recording pass from `REC` to the inserted-text confirmation. The
  shot is displayed at a bit over half its pixel size so the terminal text reads as part
  of the page rather than shouting over it, and its caption is centred under the now
  narrower image instead of hugging the left edge of the old wide layout; alt texts
  updated to match. The site also
  gains an explicit cache policy (`docs/.htaccess`, `Cache-Control: no-cache`): the host
  sent no cache headers at all, so browsers fell back to heuristic freshness and kept
  serving a stale screenshot or stylesheet for hours after a deploy — now every file
  revalidates (cheap 304s via the existing ETags) and changes show up on a plain reload.

- **The website's install path goes live** (#148 stage 2, closing the loop from #103): the landing page gains a dark console masthead band (the design-contest winner `a4-dark-hero-band` from the #213 spike, applied onto the unchanged v3 content — the pixel logo finally sits on its native near-black console ground while the page below keeps the proven light layout), and the get-started section now leads with the installer one-liner (copy button, dependency-free inline JS) plus a three-step "what happens after the click" block (installer → settings wizard: pick a provider, paste a key, Groq's free tier suffices → dictate anywhere). The Download-ZIP button switches from the moving `main`-branch auto-archive to the release asset `releases/latest/download/thoughtborne.zip`, and the agent-guided-setup lane is removed from the setup section (a maintainer call; the AGENTS.md positioning bullets stay). DE/EN twins in lockstep, zero external requests, dark-mode support kept.
- The settings masthead **drops the blinking block cursor** and moves the "Settings" suffix a small step further right (#230, a follow-up to #228 from first everyday use). The decorative caret at the end of the masthead drew the eye every time the window was open, so it is gone entirely — no static replacement — its blink timer and window-destroy teardown with it, and the close path stays clean (no stray Tcl background error). The suffix's gap to the wordmark roughly doubles (`sp(8)` → `sp(15)`, still DPI-scaled), so "Settings" reads as its own beat instead of crowding the mark. Everything else about the #228 masthead — the six-tooth gear grain, the pixel wordmark, the dark palette — is unchanged; respects **D-010** (the #228 dark-terminal addendum: a visual tweak, its `clam`/single-source/WCAG mechanics untouched).
- The **settings/onboarding app adopts the tool console's terminal dark theme** (#228). The window flips from the light website look to the console's own face: a blue-black page, the monospace family chain (Cascadia Mono → Consolas → DejaVu Sans Mono → Courier New), the console's light-blue brand accent (`#59C2FF`, `console_ui.ACCENT`) and the bright terminal status colours — a dark twin of the light `docs/style.css`, so the settings window now reads as one product with the console rather than the website. A **pixel masthead** replaces the plain title: a generated six-tooth gear (mnemonic *G as in gear*, #164) beside the console wordmark drawn as Canvas pixel art (font-independent, so Block-Elements glyph coverage cannot break it) and a static "Settings" suffix. The **OS title bar is darkened** via `DwmSetWindowAttribute` (fully guarded — a silent no-op off-Windows and on Windows builds without the attribute), the combobox popdown is dark-styled through the tk option database, and only the rarely-seen messagebox stays light — an accepted seam. The header **language toggle now leads with English** (D-015). The tagline and the everyday-mode duplicate title line are gone (the first-run wizard keeps its greeting), and the twelve DE+EN link/notice **lead arrows** become the triangle pointer `▸` (U+2192 → U+25B8; inline "then" arrows in prose are unchanged). This reverses the light-over-dark call of **D-010** via a dated addendum — its mechanics are untouched: `clam` stays pinned, `settings_theme.py` stays the single source of both the page and card surfaces (the #180 scroll canvas still reads `TFrame`'s background), and every WCAG gate in `test_settings_theme.py` (AA on both surfaces, the `CONTROL_LINE` 3:1 floor) is still enforced, only re-tuned for the dark palette. The full off-Windows ladder stays green, the display-gated `test_settings_visibility` checks included; the dark title bar, Cascadia Mono rendering, and the look at 100/125/150 % scaling are hands-on Windows checks.
- The settings app now **starts in English** (recorded as **D-015**): the tool itself — console, hotkeys, panels — speaks English, so the settings window matches it by default instead of auto-switching to German on a German Windows. The header's DE/EN toggle stays, a chosen language still self-persists (`ui.language`, D-014) and keeps winning over the default, so anyone who ever toggled keeps their language. The system-language probe `detect_ui_language()` is removed (`settings_strings` is now pure string tables; a `test_settings_io.py` guard keeps it gone).
- The bundled self-test clip `test_audio.mp3` (`Ctrl+Alt+T`) is now an **AI-generated voice** instead of the maintainer's own recording. Generated locally with Piper TTS (voice `en_US-norman-medium`, trained solely on public-domain LibriVox recordings), so the clip carries no personal voice data and no third-party license obligations — freely usable anywhere, no attribution, no cost. The spoken script announces itself as an AI-generated test document and says what a successful test looks like; format matches the old clip (English, ~12 s, mono, 44.1 kHz — the Soniox Live self-test's native-sample-rate streaming is unaffected). Verified end to end against the default engine: Soniox transcribes it word-for-word.
- The settings **save button and its in-progress label drop the tool's name** (#223, **D-014**, step 3 of the one-unit doctrine): they read **"Save & restart"** / „Speichern & neu starten" (was "Save & restart Thoughtborne") and **"Restarting…"** / „Wird neu gestartet…" — the settings window is part of the app, so it no longer names the tool as a third party. The installer's post-install hand-off now **starts the tool** (`Thoughtborne.bat`) instead of the settings app: on a keyless install the tool opens as the #200 shop window and auto-launches the wizard, which is the intended first-run experience; an in-place update also removes a stale settings shortcut from older installs. The pure `resolve_save_action` decision surface loses its `tool_running` axis (the window opens only from a running tool now, so a keyed save is always a restart), and the crash-while-open case degrades cleanly to save-and-relaunch via the unchanged #202 restart handshake. Respects **D-009** (the single-window guard + focus-existing remedy stay) and **D-002**.
- **Quitting the tool now closes the settings window too** (#222, **D-014**, step 2 of the one-unit doctrine). `Ctrl+Alt+4` ends *everything* — an open settings or first-run window included — with no prompt, since #221 already made closing a plain `root.destroy`. The tool finds the window by its exact D-009 title and posts `WM_CLOSE`, best-effort and non-blocking, so a wedged settings process can never hang the quit — and a window the tool never spawned (opened from the Start menu) is closed just the same, because the close is by title, not by a stored process handle. The #202 Save-&-Restart path is untouched: it shuts the tool down on its own from the recording loop and never runs the exit-hotkey close, so the settings window it is driving is never pulled out from under it. New `settings_instance.close_existing_settings_windows()` (stdlib, ctypes lazy, fail-open — verified off-Windows in `test_settings_instance.py`, together with a static guard that the exit wiring stays in place); the real close is a hands-on check. Respects **D-009** (the single-window mutex + focus remedy are unchanged) and **D-002**/#202.
- The settings/onboarding window **no longer tracks unsaved changes** (#221, **D-014**, absorbing #215). Settings is part of the app, not an app of its own, so it drops the whole "are you sure?" layer: **Save saves, and Cancel or the window [X] close immediately** — no discard dialog, no unsaved-changes bookkeeping. The one thing that used to lean on that guard, the **display-language switch, is now written the instant you toggle it** (a `ui.language`-only surgical write that leaves your hotkeys, engine pin and every other setting exactly as found), so it is never lost on close (one later exception: over a damaged `personal_settings.json` the toggle leaves the file as found — #239); a session that never touches the language still leaves `personal_settings.json` byte-identical. The maintainer accepts the trade-off explicitly — the worst case of closing without saving is retyping an API key. The immediate-persist write is covered off-Windows in `test_settings_io.py` (a language toggle leaves even a non-canonical hotkeys value verbatim); the close/toggle GUI wiring is a hands-on check. As a deliberate, D-002-consistent side effect, an invalid hand-typed `ui.language` is now left as found on Save (like the `defaults.api` invalid-value rule) instead of being normalized — it only affects the settings app's own display language and self-heals on the next toggle.
- `Ctrl+Alt+G` now opens the settings window **during an active recording** too (#217). The press was previously ignored while recording; that half of the #196 ignore is dropped — the settings app is a separate process that never touches the recording loop, and the one case that could lose the in-flight recording, a mid-recording *Save & restart*, salvages the audio for the retry hotkey (D-001), so nothing is lost. Only the **pending-insert** moment (the seconds between the stop key and the paste) still defers the press, with its calm console line, to protect the insertion's focus target. Recorded as a dated amendment to **D-009** (the ignore narrows from "recording or a pending insertion" back to "pending insertion only"; not a supersede).
- Internal Soniox identifiers now name the **lane, not the model generation** (#212, the naming half of the V2 removal below). The maintainer principle: internal identifiers name the lane ("Live" / "Async"), so a future model re-pin (v5 → v6) touches only the config pins and the archive-token *values*, never a class, function, variable, or key name. Concretely `SonioxV4Transcriber` → `SonioxAsyncTranscriber` (stale since the #121 v5 re-pin), the `ENGINE_TOKENS` key `soniox_v4` → `soniox_async`, and the "Soniox v4 transcription successful" log line and its siblings become version-neutral "Soniox async …". The async class gains a `display_name` parameter exactly like `GroqTranscriber`, so the selected `soniox` slot still shows "Soniox" byte-for-byte while the internal fallback keeps "Soniox async" in its own file logs. Deliberately kept: the archive-token **values** (`Son-v5`, `SonLive-v5`) still carry the version — they record which model generation produced a transcript and appear in archive filenames — so there is no migration and existing files keep their token.
- **The self-test hotkey default moves from `Ctrl+Alt+Ü` to `Ctrl+Alt+T`** (#211, **D-012**). `ü` has no fixed key code: registration resolved it at startup against the *active* keyboard layout, and on a non-German layout that resolution failed and the hard-coded `VK_OEM_4` fallback landed the self-test on `[` — so the one hotkey whose job is to prove an install works was the least reliable one internationally. `T` is a static key on every layout, free in the scheme, and mnemonic. Only the default changed: the special-key machinery is intact, so `ctrl+alt+ü` (or any single character) can still be bound through the `hotkeys` block of `personal_settings.json` or in the settings app. The F-key preset's self-test key follows too, keeping its documented parity with the shipped Ctrl+Alt scheme. Nothing migrates — an existing `test_transcription` override keeps working untouched, and a user who had bound `Ctrl+Alt+T` elsewhere keeps their binding (the collision drops the default with a warning in `thoughtborne.log`, never a failed start). Two new off-Windows guards keep it from regressing: every shipped default must classify as a statically mapped key, and the F-key preset's housekeeping keys must match `DEFAULT_HOTKEYS`. README/README.de, `llms-install.md`, the website, `personal_settings.example.json`, `AGENTS.md` and the sandbox harness docs updated; the trade-off is that a global hotkey swallows `Ctrl+Alt+T` while the tool runs (MS Office's ™, Photoshop's Free-Transform-copy), which is remappable.
- The settings app's **Overview tab becomes a guided onboarding path** (#204, building on #197). The praised intro and the live dictation loop stay unchanged; directly below them a **numbered setup path** now leads a fresh user step by step — **1 — Get an API key, 2 — Choose your hotkeys, 3 — Optional: startup & windows** — each a card that links into the tab holding the full walkthrough, with the console-is-a-status-display note and the full-README pointer moved below it. Assistant-flavoured, never wizard-gated: the numbers give order while every tab stays reachable by its own link. The standalone BYOK block folds into step 1 (the Provider tab stays the one canonical key-entry home), and the Ctrl+Alt preset text on the Hotkeys tab gains its real rationale — Ctrl+Alt combos rarely clash with other Windows apps, sit on the keyboard's left half for one-handed start/stop, and point at the single-keypress F-key preset. A small **Soniox pricing wording fix** drops the bare "no minimum" / "ohne Minimum" phrasing for "you pay only for the audio you send" (same July-2026 figures, so no README or site change is needed). New strings in both languages; the Overview tab stays read-only (**D-002**).
- The settings app's fixed-mode engine picker is now **key-aware** (#201, building on #198/#200). The single dropdown becomes a **radio list of all four engines** (a combobox cannot disable individual rows): an engine with no key — none stored in `.env`, none typed on the Provider tab — renders **greyed and unselectable**, so a fixed-mode pin can only land on an engine that can actually start, while every engine stays visible so the user still learns it exists. It reacts **live**: typing a key on the Provider tab un-greys the matching engines at once (the two Soniox engines share `SONIOX_API_KEY`, the two Groq engines `GROQ_API_KEY`), and a cleared field re-greys them. When **no key exists anywhere**, one calm, borderless **amber guidance line** appears under the control — `Enter an API key on the “Provider & API key” tab to enable dictation.` (both languages, glyph + colour + text, never colour alone) — and vanishes the moment any key is present. An existing `defaults.api` pin on a now-keyless engine renders **greyed but still selected and is NOT rewritten**: displaying a greyed pin is not a selection, so an untouched save leaves `defaults.api` byte-identical (respects **D-002** and the #198 three-valued contract); only an active click on an enabled radio changes it. The #178 first-run preselect still lands on a keyed engine by construction. The "keyed per engine" test is a pure `settings_io.engine_keyed` that delegates to the #200 `config.engine_has_key`, so the settings control and the console lineup can never disagree; it and a named D-002 keyless-pin regression are covered off-Windows in `test_settings_io.py`, the disabled-radio and borderless-amber styles in `settings_theme.py` (AMBER-on-page WCAG already guarded). Respects **D-008** — startup precedence, the memory, and the save signals are untouched; only what the app shows and lets you pick changes. The greyed-radio look on real Segoe UI and the live un-greying are a hands-on `test` item.
- The settings app gets a **visual design pass** (#155): away from the grey-in-grey default ttk toward white reading surfaces, a real typographic hierarchy and card-grouped sections, so the good explanations are actually carried by the presentation. The window **leaves the native `vista` ttk theme for `clam` plus one explicit style module**, `settings_theme.py` — vista draws the notebook pane, buttons, fields and scrollbar through the Windows theme API, which ignores background styling, so "white surfaces" under it would be a half-restyled window (white frames around grey chrome); `clam` is Tk-drawn top to bottom, so the look is exactly what the code specifies and, as a bonus, renders identically off-Windows so the whole matrix (5 tabs × 2 modes × 2 languages × 3 scalings) is verifiable under Xvfb. The palette is the project's **own website palette** (`docs/style.css`), so the settings window, the site and the black console finally read as one product. Concretely: a four-step **type ladder** (body 10 pt, section 11 pt bold, page 13 pt bold, window title 15 pt bold) on Segoe UI replaces the near-flat one-size-one-weight look; a **DPI-aware spacing scale** (`sp()`) so padding grows with the fonts at 125/150 % instead of staying put; a **capped, centred content column** measured from the body font, so German prose stops running ~110 characters wide on a maximised window while the default size is unchanged; the interactive groups (provider key cards, hotkey presets, the engine control, the closing loop) sit on faint blue-grey **cards** with a hairline border; the hotkey combos render as bordered **key chips** (an armed chip switches to the regular weight and a shorter *press-the-combo* prompt so the longer German capture prompt no longer clips the chip's right edge); the two hotkey presets **stack vertically** (side by side inside the capped column clipped the F-key card); the window's base size grows from 780×800 to 800×860 so the new cards and spacing are not born scrolling; and the rail's primary action (Save / Next) carries the one filled navy **primary button** so it is no longer visually identical to Cancel / Back. Three long prose blocks are **re-blocked, not rewritten** — the identical sentences move verbatim into new string keys (`hotkeys.preset.fkeys.caveat`, `behavior.tray.body2`, `behavior.tray.body3`, DE+EN) so the text is preserved while the layout can breathe; three short new UI labels are added alongside them (`hotkeys.presets.heading` and the `hotkeys.col.action` / `hotkeys.col.combo` column headers). Light, not dark, on purpose: `messagebox`, the title bar and the combobox popdown are OS-drawn and stay light, so a dark theme would seam in exactly the surfaces the app doesn't control. Accessibility is enforced, not eyeballed — every text colour clears WCAG AA on both surfaces and the field borders clear the 3:1 non-text floor, guarded by the new off-Windows `test_settings_theme.py`. New `settings_theme.py` (stdlib-only, tkinter imported lazily so its constants and the WCAG test run without a display); the #180 scroll regions, the header/rail-outside-scroll structure, DPI sizing, the two-mode engine control (D-008/#198) and the `app.title.*` focus-match titles (D-009) are untouched — only containers and styles change. Respects D-002 (no write surface or save semantics touched) and D-005 (the import chain stays stdlib-only, so the system-Python rescue lane keeps working). Recorded as **D-010**. The visual verdict on real Segoe UI at 100/125/150 % is a hands-on `test` item.
- The settings app's **Engine at startup** field is now an explicit two-mode choice (#198): *(•) start with the engine you last switched to with `Ctrl+Alt+L`* — the remembered engine (#193), shown read-only — or *( ) always start with* one fixed engine, a `defaults.api` pin. This replaces the single dropdown whose active mode was invisible and whose help text was wrong for a pinned user (it promised the switched-to engine would become the new start point, which a pin overrides). Behavior the old field could not express now works: **"always start with X" survives a later `Ctrl+Alt+L` switch across a restart** — the fixed pin is written verbatim, the built-in default (Soniox Live) included, where before a pick equal to the default was silently dropped and did nothing; a **fixed pick no longer overwrites the remembered engine** (the pin takes effect, the memory stays warm for if the pin is removed); and **returning to remember-mode removes the pin**. A fresh setup stays in the zero-config remember world — the first-run key preselect (#178) now records the matching engine as *remembered* rather than pinning it (a memory-only write, where it used to write a pin **and** the memory). The on-save decision is extracted to a pure, off-Windows-tested `settings_io.resolve_engine_save_signal`, and `write_personal_settings` gains a three-valued `default_api` contract (leave / drop via a distinct `REMOVE_API_PIN` sentinel / write verbatim). Recorded as dated addenda to **D-002** (the `defaults.api` diff-against-the-default rule is dropped for the settings app) and **D-008** (the two-mode control and its memory-write rules) — not supersedes. No visual polish yet (that is #155); the README's settings-app paragraph (both twins) is corrected.
- The settings app records a one-line **startup-timing breakdown** to `thoughtborne.log` (#195), so the "settings take ~10 s to appear" latency can be measured on a real machine instead of guessed at. One quiet, file-only line at first paint splits the time into process-spawn→entry (the previously invisible pythonw/venv cold start, timed via a wall-clock stamp the tool passes on spawn), imports, `tk.Tk()`, window construction, and first map — so a slow cold start (Defender scanning the venv interpreter, cold caches) is told apart from the app's own growth. All best-effort in `try/except`; instrumentation never delays or breaks the launch. Written by the settings app; no `RotatingFileHandler` (a two-process rotation would race), just a plain append at a rare user event.
- `personal_settings.example.json` now documents the Soniox `context` **`text`** section — a free-form background passage the v5 engines (Soniox Live and the async upload path) already accept, useful for disambiguating a name that sounds like a common word where a bare `terms` entry does not reliably win (#177). No behaviour change: the whole `vocabulary` block was already forwarded verbatim to the v5 engines, so only the example file and its comment gained the section.
- `Thoughtborne-Settings.bat` now tries the project venv first, health-probed: if `.venv\Scripts\pythonw.exe` exists it confirms the venv works (`python.exe -c "import tkinter"`, silenced) before launching the app on it, so the settings app runs on the same interpreter as the tool instead of whatever Python is first on PATH (#171). A real system Python stays the rescue lane and `uv run` the bootstrap; a present-but-broken venv now falls through to the rescue lane instead of dying invisibly. See D-005.
- thoughtborne.app is now served from the maintainer's All-Inkl webspace instead of GitHub Pages (#146). A GitHub Action deploys `docs/` via FTPS on every push to `main` that touches it, completing the legal page's postal-address placeholder from a repo secret at deploy time so the address never enters the repository. Same domain, same URLs — nothing user-facing changes; the move gives the upcoming privacy statement an EU-hosted, DPA-backed footing (#96). `docs/CNAME` (a GitHub Pages artifact) is removed.
- Typed inserts (`Ctrl+Alt+H`, the self-test, and the clipboard path's paste-failure fallback to `keyboard.write()`) are now capped at **4,000 characters** with an honest appended notice, instead of silently losing ~80% of a long dictation (#7). `keyboard.write()` injects one `SendInput` per character with no pause; past an app-dependent break point the target's input queue overflows and drops the surplus in order while reporting full success — a general Windows behavior, not ours (spike #161, `_research/2026-07_typed-insert-drops/`). Rather than repair it (no pacing — the per-app drain rate is unknowable and any chunk delay would only guess it), the typing path is capped well below the lowest break seen in testing (a 5,897-char insert still landed whole; Notepad, the most overflow-prone common target, broke at 6,292); above the cap the typed text ends with a bracketed note and **nothing is lost** — the full transcript stays in `history/` and is re-insertable in one piece via the clipboard hotkey. The console shows the ceiling beside the char count on every typed insert (`… typed at the cursor … N chars (max 4,000)`) and a distinct, calm **yellow CAPPED strip** (never red — the insert succeeded) when a text is truncated. The clipboard paths (`A`/`D`) are untouched — they have no overflow bug. New pure module `typed_cap.py` holds the cap, the notice, and `cap_typed_text()` (stdlib-only, so it imports and is tested off-Windows where `output_handler` cannot); new off-Windows `test_typed_cap.py`, and `test_console_ui.py` gains the two new surfaces. Recorded as decision **D-003**.
- The honest "no speech" verdict now reaches every engine, not just Soniox Live (#138). Until now the file-based slots (the Soniox upload slot, both Groq slots) swallowed a transport/API error internally and returned an empty string either way, so their empty result could not be told apart from real silence and always stayed on the generic FAILED + retry path — four rounds of a bogus FAILED for a genuinely silent recording were seen in the field. Each engine now reports a per-call error signal through the shared `_ErrorTag` sink — an `errored` flag plus a coarse `reason` category (`auth` / `no-connection` / `rate-limited` / `service-error`, unknown → `service-error`) — set on every error path (Soniox V2 gRPC status codes, the async job/HTTP/poll-timeout channels, Groq's `AuthenticationError`/`APIStatusError`/connection errors, and Soniox Live's session errors). The in-session and retry verdicts follow that signal on a **single-engine** basis (no cross-provider checking): a selected engine that runs clean and returns zero chars earns the honest NO SPEECH verdict — no marker written in-session, marker deleted on retry, audio kept in `history/` — while an errored run stays the cautious FAILED + retryable path, so switch-and-retry (`Ctrl+Alt+L`, then `R`) remains the escape hatch out of an outage. The reason rides on the failed task as a dormant field for now; the FAILED panel that names it is the sibling change #159. The Soniox Live lane is unchanged (its internal duration-gated V2→V4 file chain still supplies the aggregate signal exactly as before), and no auto-failover on engine errors is added. Recorded as a dated addendum to decision D-001 (single-engine, chain-less — the earlier cross-provider confirmation chain was dropped); the error signal and the generalized verdict gain off-Windows coverage in `test_retry_marker_lifecycle.py`.
- The three default stop-and-insert letters are rearranged so the everyday actions sit under the left hand (#156): clipboard **paste — the standard insert — moves to `Ctrl+Alt+A`**, one-press **send (insert + Enter) to `Ctrl+Alt+D`**, and **simulated-typing insert (the paste-blocked special case) to `Ctrl+Alt+H`**. Start (`W`), transcribe-only (`Y`), cancel (`X`), and every other hotkey are unchanged. **This is a muscle-memory change for existing users on the default scheme:** after updating, the key that used to paste (`D`) now sends, and `A` now pastes — intended, maintainer included. Anyone who set their own `hotkeys` block in `personal_settings.json` keeps their bindings. The hidden couplings move with the actions — the insert key-release guard and the mis-trigger safety net follow the new letters — so a still-held key can't corrupt a paste/typing insert and a mis-fire still auto-corrects. The console derives every letter live (#55/#109), so its strips and the settings app's Ctrl+Alt preset show the new scheme with no extra change. Respects D-001/D-002 (untouched); the remaining rebind-propagation gap (a custom Shift-combo not reaching the guard) stays tracked as #152.
- The README Soniox pricing note (both twins) is refreshed against July 2026 pricing (#147): the stale "billed from the first minute" qualifier is dropped — Soniox now bills token-/duration-based on actual audio length, with no per-minute minimum documented anymore — and the async rate is added beside the real-time one ($0.12 per hour of audio for the real-time default, Soniox Live; $0.10 for async file uploads, Soniox). The ~$3/month figure (≈ 25 h × $0.12) is unchanged and re-verified; the Soniox date stamp moves June → July 2026 to match the re-verification, while the un-rechecked Groq free-tier limits keep their June 2026 stamp.
- The landing page ([thoughtborne.app](https://thoughtborne.app)) is rebuilt German-first with a content-equivalent English twin and a prominent language switcher on every page, replacing the English-only v2 and superseding the earlier EN-only decision (#148, supersedes #75). The core arguments — built for German (not merely "supports German"), no subscription, verifiable data control, provider independence, built for talking to AI, and adapts to you — each appear once with their evidence attached, ending the v2 claim-repetition; the honest "who it's not for" block stays. Self-contained remains a hard rule (no external fonts, scripts, or resources; no cookies; first-party static files only); the #103 Download-ZIP button, the v1 favicon/wordmark, and the honest privacy section are carried over.
- Ahead of its go-live, the German-first landing page (both twins) is fact-checked against the shipped tool (#148): the statements that had drifted false are dropped rather than papered over — the "a single Python script, not an installed product" framing (the tool is a set of modules, and #163/#164 shipped a first-run wizard and a settings window) and the "no onboarding assistant" disqualifier — with no installer- or wizard-marketing put in their place. The tool's real shape stays the headline: the terminal is a status display, everything is driven by system-wide hotkeys, and a small settings window is now named as the one exception to "nothing is clicked". The Get-started section gains a plain-language sentence on what an API key even is and links the Groq console (`console.groq.com/keys`) directly, so a newcomer no longer has to dig three README clicks deep for the free key; the link is a bare navigation link, so the page stays self-contained (no external resource, no cookies). The page's stale Soniox qualifier ("billed from the first minute") is dropped too, matching the #147 README correction that no per-minute minimum is documented anymore.
- The README shortcut recipe (both twins) now recommends `cmd.exe /c "…\Thoughtborne.bat"` as the shortcut target (#139). Start-menu entries whose shortcut points straight at a `.bat` never get *Run as administrator* in their context menu — Windows curates that menu and drops the verb for script targets — so admin-window dictation needed a detour through Explorer. With the `cmd.exe /c` target the same single shortcut starts normally on left-click and offers ad-hoc elevation on right-click; click-verified on Windows 11 25H2. The troubleshooting entry now also names what the UAC prompt shows (*Windows Command Processor* — batch files run through `cmd.exe`).
- The startup RECOVERED panel now appears only once per failure — on the next start after a recording was saved but not transcribed — instead of on every start (#134). #114 made the untranscribed-recording marker persistent so `Ctrl+Alt+R` survives any number of restarts, and #106's earlier announce-once UX was the price paid: the panel re-appeared on every start until the recording was retried or superseded (field evidence: a 0.3 s accidental recording drew the panel on all 20 starts over 2.5 days). The marker lifecycle stays exactly as persistent — the recording remains retryable across restarts until a successful retry or a newer failure supersedes it — but the *announcement* is one-shot again: the first start after a failure shows the panel and arms the slot, every later start arms the `Ctrl+Alt+R` slot silently from the still-present marker, and a deliberate `Ctrl+Alt+R` still reaches the recording (declining to recover is a valid choice, not something the tool nags about). A new failure — including a failed retry that hits a transport/API error — resets the announcement to exactly one more panel on the next start. The single "already announced" bit rides in the marker name (`…_seen.needsretry`), so no new file and no second bookkeeping mechanism appear; every pre-existing marker (current or the legacy #106 bare-name form) counts as not-yet-announced and gets exactly one more panel after the update, then goes quiet. The single-slot semantics, the singular panel wording (#126), and the never-delete-audio rule (#114) are all unchanged. Recorded as decision D-001 in the new `DECISIONS.md`, and the marker lifecycle gains an off-Windows regression test, `test_retry_marker_lifecycle.py`.
- `Thoughtborne.bat` now closes its window immediately after a clean exit instead of waiting for a key press (#129). A normal shutdown (`Ctrl+Alt+4`, exit code 0) jumps straight to a new `:done_clean` path and closes; the error and setup branches still pause on "Press any key …" so their message stays readable before the window disappears. `popd`/`endlocal` run on both paths.
- The console-visible Soniox error and fallback wording is de-v4'd to match #121 (#124). The strings #121 left behind — `retrying with Soniox V4 (async REST, slower)`, `Error during Soniox v4 transcription`, `Soniox v4 transcription failed` / `polling timeout`, and the async self-test lines — now derive their name from `get_name()` (`"Soniox async"`), so the console speaks one generation-neutral name. The empty-live fallback cascade's own console error line (`Fallback (...) raised`, `thoughtborne.py`) drops its hardcoded `Soniox V4 (async)` for the same neutral name — a plain literal there, since a failed lazy init can leave no transcriber instance to call `get_name()` on. Internal nicknames, class names, and file-log-only / DEBUG strings are deliberately kept, exactly as in #121.
- Pinned both Soniox models explicitly to v5 and retired the v4-era config names (#121). Soniox removed `stt-rt-v4`/`stt-async-v4` on 2026-06-30 and now silently aliases them to `stt-rt-v5`/`stt-async-v5`, so the tool had been relying on that alias; it now requests the v5 strings directly (`SONIOX_RT_MODEL = "stt-rt-v5"`, and the async pin renamed `SONIOX_V4_MODEL` → `SONIOX_ASYNC_MODEL = "stt-async-v5"`). The whole async-REST config block moves from `SONIOX_V4_*` to generation-neutral `SONIOX_ASYNC_*` names (`_API_BASE`/`_POLL_INTERVAL`/`_MAX_POLL_ATTEMPTS`) with its section headers and comments de-v4'd, so a name can never again contradict the value it pins; the mechanical use-site updates in `transcriber.py` carry no behavior change. The archive engine tokens follow the re-pin, per the #84 contract that the token records the model generation the tool *requested*: future Soniox Live and async recordings are stamped `SonLive-v5` / `Son-v5` instead of `-v4`, while existing archive files keep the token they were written with — no migration, since the audio↔transcript pairing keys off the shared timestamp, not the token, so mixed old/new tokens coexist safely. The async engine's user-visible name is de-v4'd to match (`get_name()` `"Soniox v4 (async)"` → `"Soniox async"`, plus the init-log line and the class/method docstrings), while the internal engine nickname is deliberately kept as a stable code identity distinct from the model pin — the `SonioxV4Transcriber` class, `self._v4`/`kind="v4"`, the `ENGINE_TOKENS` keys, and the deep file-log strings. Both README twins and `llms-install.md` now name the v5 engines (and the v5 archive tokens); `.env.example` and `personal_settings.example.json` drop the stale generation from their Soniox comments.
- The startup RECOVERED panel no longer counts the pending recordings; it always announces a single one (#118). `Ctrl+Alt+R` only ever retries the newest recording (single-slot semantics, #24/#114), so a count like `2 recordings ... -- 1 more in the audio folder` on one restart versus `1 recording` on the next read as an inconsistency in live testing and named something the console user cannot act on in-app. The panel now reads `a recording was saved but not transcribed` (clean-exit salvage) or `a recording was rescued after a hard kill` (kill recovery; both heads gained a `was` in a wording refinement, #126) — the origin distinction stays, derived from the newest pending recording's stem as before — with the origin-neutral `from <when> (<dur>)` detail and the singular `press Ctrl+Alt+R to transcribe & insert it`. Display only: the marker lifecycle, single-slot arming, startup supersede-prune and the never-delete-audio rule (#114) are untouched, and dropping the plural head/detail/what-now branches makes the renderer smaller. `thoughtborne.log` still records the pending count as a debug detail.
- `Ctrl+Alt+R` (retry last failed) now survives any number of restarts (#114). The one-restart limit was an artifact of how each of the three untranscribed-audio sources persisted: an in-session transcription failure (#24) armed the retry slot in memory only, so exiting after it silently lost the offer, while the hard-kill `.partial` recovery and the clean-exit `.needsretry` marker (#106) were each consumed on first read. The `.needsretry` marker is promoted from a one-shot offer to the persistent truth "saved but never successfully transcribed": it is now written at all three sources — keyed on the mp3 *stem* so the kill-recovered `voice_<ts>_recovered(_<n>)?.mp3` shape round-trips alongside the bare `voice_<ts>.mp3`, with the duration still riding in the name (`_d<ms>`) so startup needs no file read — kept across restarts instead of deleted on read, and removed only when the recording is retried successfully or a newer failure supersedes it. Superseded older markers are pruned at both reconciliation points (retry-success and startup), keeping the single-slot "newest wins" semantics of #24, so an already-superseded recording can never resurrect on a later start. Every marker write and delete is best-effort and never-raises (stability #1): the in-memory slot stays the in-session critical path and the marker is a persistence add on top, so a marker fault can never break the recording, exit, or retry path. Legacy bare `voice_<ts>_d<ms>.needsretry` markers from #106 keep working unchanged — no migration, no new mechanism, no second bookkeeping; the three existing paths are unified behind one marker lifecycle.
- Cockpit console polish, per an approved live mockup (#115), refining the #109 redesign. The startup masthead's block-glyph wordmark and round `a5` mark now render in a brand accent (`#59C2FF`), a deliberate, documented exception to the 16-color doctrine that is purely decorative — meaning never rides on it, red stays error-exclusive, the plain twin is never accented, and the accent is one constant with a one-line CYAN fallback. The masthead gains a framed blank line before the MODEL and KEYS zones and the History edge, centers the tagline under the wordmark, and reads `History: <path>` (capitalized, no `open:` hint) with a plain `KEYS` header; **Ctrl+Alt now appears exactly once per box** — the masthead keeps it on the READY line (`press Ctrl+Alt+W`), so MODEL becomes `switch: L` and the KEYS `all are Ctrl+Alt + key` hint is dropped. The routine and failure strips follow the same rule: a single `Ctrl+Alt + ` lead on a dedicated key line with no lead-in labels (`stop:`/`or:`/`insert:` gone), the OK strip splitting model and keys onto separate lines, and the framed failure panels moving their retry hint onto that anchored key line. The OK/inserted footer key order matches the mockup (record · history · model · quit). Presentation only — no behavioral change; `test_console_ui.py` is extended to pin the accent's exclusivity, the masthead layout, the once-per-box rule, and the label-free strip key lines.
- The console is redesigned as a "Cockpit" (#109), building on the glanceable status blocks of #37. Orientation moments — startup, errors, the API switch, recovery — render as double-frame main panels with labelled zone separators (`╠══ MODEL ══╣`, `╠══ KEYS ══╣`, `╠══ WHAT NOW ══╣`) that make the panel self-explanatory; routine events — recording, an insert, the `Ctrl+Alt+Y` waiting state, a cancel — render as slim single-frame strips (each carrying a monochrome `• THOUGHTBORNE` header in its top border, plain-ASCII twin `o THOUGHTBORNE`, above one line of headroom) that stand out from the log without flooding the scrollback. The startup masthead carries the round `a5` logo mark beside a block-glyph wordmark, the READY line, the full MODEL lineup, and a three-column KEYS grid that finally shows every key at once (including `R retry`, and A vs. D spelled out as *type* vs. *paste*); the technical startup wall — component inits, the per-key hotkey registration, thread lifecycle — goes file-only, leaving three dim console lines (starting, audio device, `hotkeys: N/M registered`) ahead of the masthead. The event forms the old blocks did not have are now designed: a WAITING strip for the Y flow, a CANCELLED strip, a yellow SAVED strip when you exit mid-recording (#106), and the RECOVERED panel in all four wordings (hard-kill / clean-exit × single / plural — the plural pair was dropped before release, #118) with a hotkeys-down variant. All box-drawing comes from the CP437 safe set and is gated behind the ANSI enablement, with a strictly length-preserving plain-ASCII twin (`═║╔╗` → `=|+`, the lamp `██` → `##`, the wordmark → `== THOUGHTBORNE ==`) so redirected output and old Windows degrade to structure-identical ASCII frames instead of mojibake; panels are 70 columns (≤ 76), and windows under 72 columns switch to a frameless compact form measured per block via `shutil.get_terminal_size`. Color stays the 16 ANSI colors + bold, red reserved for errors, with a new dim (SGR 90) layer that carries the receding technical console: the `[Seq:]`/`[STATUS]`/fallback progress `print()`s become a `_ticker` routed through the same #11 console queue (so a designed block can never be torn apart mid-string), and every routine/technical log line becomes a dim `HH:MM:SS  message`. To keep the file log complete and at its original level, lines leave the console via a new `file_only` record flag filtered off the console queue (not a level downgrade) — `config.FILE_ONLY`, honored across all `Thoughtborne.*` loggers — so `thoughtborne.log` keeps its full diagnostic depth (the `[AUTH]` line, the exact fallback engine stages, the slot-id switch line) while the console speaks panels, strips, and the dim ticker. The No-API start is reworked from a bare error into a yellow `SETUP NEEDED` panel with numbered steps (the first-run missing-key case is a setup step, not a failure, so it is deliberately not red). The exit is de-duplicated (`Cleaning up...` / `Program ended` once each, dim; `Program ended` remains the last real file-log line for the AGENTS heartbeat). This is strictly the output layer: recording, transcription, insertion, and the file-log *content* are untouched — the only behavioral change is routing the former `[Seq:]` prints through the console logger, which the issue explicitly allows. The renderer and its test are new (`console_ui.py` / `test_console_ui.py`, above); `show_status_block` and its `_compose_*` helpers and the startup banner are removed.
- `Ctrl+Alt+R` retry now honors the currently selected engine (#107). It re-transcribes through whatever file-capable engine is active — the `soniox` upload slot or either Groq slot, tagging the archive with the engine that actually produced the text — and falls back to the fixed duration-gated Soniox V2/V4 file chain only when the selection is Soniox Live, which cannot re-stream an archived file. This restores engine switching (`Ctrl+Alt+L`) as the escape hatch when one API is temporarily broken: a failing selected engine leaves the slot retryable (no silent Soniox fallback), so switching engine and pressing `Ctrl+Alt+R` again routes around the outage. It also fixes retry for a Groq-only user (no Soniox key), who previously hit "All fallbacks exhausted" because the fixed chain needs a Soniox key. The hybrid `soniox` slot still reports its per-recording V2/V4 choice through the #62 engine sink, so the archive tag stays truthful.
- The landing page now makes the case for the tool at a glance (#93): a v2 of the `docs/` page that keeps the v1 design language — calm, single-column, navy-and-paper, no JS, no external requests — and reworks the *presentation* so a first-time visitor grasps the "why" fast. The hero carries a four-claim glance line (*free or a few dollars a month · no subscription · good enough to send unread · one press to your AI*); a six-point "why it exists" hairline grid answers it directly below the hero; and the cost section is set as a key-figures ledger — **$0** (the Groq free path), **$0.12** per hour of audio (the Soniox default), **~$3** a month (measured heavy use) — closed by the honest note that the German-quality bar is anchored by the paid Soniox default while the free Groq engines are capable. Every figure on the page traces to the README cost paragraph, which is sharpened in the same change in both README twins: the old "150 h ≈ $10–15 per half-year" scale line becomes Soniox's **$0.12 per hour of audio** billed from the first minute, the maintainer's measured **~25 hours of dictation a month** (six-month average) ≈ **roughly $3** with lighter regular use nearer a dollar, and the category contrast that there is no subscription — a fraction of the ~$12–15 a month subscription dictation tools charge (no competitor named). The page's canonical and Open Graph URLs move from the github.io address to the custom domain <https://thoughtborne.app/> (#94).
- A successful `Ctrl+Alt+R` retry now restores the #62 archive pairing it used to break (#91): the transcript is saved under the recording's **origin** timestamp (not a fresh one), so the audio<->transcript pair re-forms by timestamp instead of drifting apart. Retry was the last success path that still broke the #62 archive invariant (every successfully transcribed recording is a stem-paired, engine-tagged audio+transcript duo): it wrote the transcript under a fresh timestamp while the archived audio kept the origin one, so a browser of `history/` saw two files with no shared timestamp to reconnect them. The success branch of `retry_recording_thread` now calls `save_transcript(transcript, rec.origin_timestamp, engine=engine)`, then tags the archived audio via `tag_archive_with_engine(rec.origin_timestamp, engine)` **when** that audio is the bare `voice_<origin_ts>.mp3` form the timestamp-based rename can find — a normal failed-then-retried recording thus lands as the full stem-paired, engine-tagged `voice_<origin_ts>_<engine>.mp3` + `text_<origin_ts>_<engine>.txt` duo, exactly like the normal path. A retry of a *kill-recovered* recording, whose archive carries a `voice_<origin_ts>_recovered.mp3` name the timestamp-based rename can't reconstruct, re-pairs by timestamp through the origin-stamped transcript but keeps its `_recovered` audio name. As a bonus the transcript now sorts at dictation time in `history/`, where it belongs. Failure branches are untouched — a failed retry still changes nothing on disk and stays retryable — and the archive tagging is best-effort and never-raises, so a locked-file rename degrades only the audio's name, never the timestamp pairing (the same #62 contract the normal path already relies on).
- A successful `Ctrl+Alt+R` retry of a **kill-recovered** recording now tags its archived audio with the producing engine too (#98), completing the #91 tagging story: #91 renamed only the bare `voice_<ts>.mp3` form, leaving a crash-recovered `voice_<ts>_recovered.mp3` with the recovery marker but no engine token. A new **path-based** tagger renames the actual recovered file — a name the timestamp-based `tag_archive_with_engine` can't reconstruct — to `voice_<ts>_<engine>_recovered.mp3`: the engine token sits in the same position as in a normally tagged recording, the `_recovered` marker is kept as the trailing suffix, and any double-recovery `_<n>` disambiguator is preserved (`voice_<ts>_recovered_2.mp3` → `voice_<ts>_<engine>_recovered_2.mp3`), so a crash-recovered dictation ends up as consistently engine-tagged as any other. Best-effort and never-raises exactly like the timestamp-based tagger: an empty code, an unexpected name, a missing source, or a locked file leaves the `_recovered` name in place with one warning — the audio↔transcript pair still reconnects by the shared timestamp, which is untouched by the rename. Clean-exit salvages (#106, bare `voice_<ts>.mp3`) keep taking the timestamp-based path and never get a `_recovered` marker; a clean exit is not a crash.
- Spoken hesitation fillers ("ähm"/"äh") are now filtered on every engine, Soniox Live — the default — included (#97). The filter has existed since #31 but ran only on the Soniox V4 async path; Live assembled its transcript raw and passed the fillers straight through, where in daily LLM use they add noise without signal (today's LLMs read compact, fact-dense input better than the early models the old "fillers carry signal" stance was written for). `_clean_v4_fillers` moves up into the shared `AbstractTranscriber` base class as `_remove_spoken_fillers` and is wired **deliberately per engine** — Soniox Live, both Groq slots, the Soniox V2 sync path, and the existing V4 call — rather than through a blind global hook; the hybrid V2/V4 upload slot and the empty-live fallback cascade, the two paths that could double-filter, each still run it exactly once. The form list is unchanged — `ähm`/`äh` only, word-boundary-anchored so `ähnlich`/`Lähmung` are safe, with the meaning-bearing `naja`/`hm`/`mhm`/`eh` deliberately kept — confirmed against a real Soniox Live sample, where those are the only two hesitation forms the model emits. The sentence-initial capitalization move is hardened to fire only at a genuine sentence start (scanning left past whitespace and closing quotes to a sentence-ending mark, a colon, or the start of the text), so an engine that capitalized a filler mid-clause can no longer push a wrong capital onto the next word. The move and rename are byte-identical across the whole transcript archive; the hardening is a proven no-op on every archived Live and V4 transcript and, by construction, can only ever *remove* a wrongly-forced mid-clause capital, never add one. VISION.md's mode framing is softened accordingly (fast-vs-tidy rather than verbatim-vs-polished, and the "fillers carry signal" claim dropped for these sounds), and both README twins are mirrored.
- The Soniox V2 sync vocabulary boost is now a measured ceiling, not a copied guess — and it stays `15.0` (#85, no behavior change). #73 set `SONIOX_V2_CONTEXT_BOOST` to `15.0` to match Soniox's legacy examples, but that path still garbled the hardest terms (`WezTerm` → "west term", `tmux-Session` → "temog session", `Sigrid Kannengießer` → "secret kann, Gießer", `van Wynsberghe` → "van winsberge"), so the question was whether raising it would help. Soniox's legacy customization docs define boost as a decode-stage bias over the range −50..50 (values outside are clipped server-side, no error), with 15 the documented "start here" value and "increase if needed" the documented next step — so a local sweep re-transcribed the one clean ground-truth recording through the V2 sync path at boosts 0/15/20/25/30/40/50 (de_v2 proved byte-deterministic: ten runs identical, and the boost-15 run reproduced the archived transcript exactly), scoring each vocabulary term correct-vs-garbled and counting boost-induced false-term insertions across twelve guard recordings free of the probe terms via a paired boost-0-vs-boost-N diff on identical audio. The result: **no boost value rescues a single hard term** — the legacy de_v2 base model simply lacks the hypotheses (confirming #81) — everything the context *can* rescue (`Cygnus`, `QISPOS`, which fall out entirely at boost 0) already lands at 15, boosts 20..30 match 15 on every score that matters — same terms rescued, zero false positives, byte-identical guard output, the probe transcript differing only in immaterial ways (casing, a dropped leading "Ja", one garbled term's spelling) — and the documented over-boost accuracy caveat sets in between 30 and 40: boost 40 doubles an already-spoken filler ("Okay") on those guards, boost 50 inserts vocabulary words ("Okay", "schau dir") that were never spoken. So 15 is confirmed as the safe optimum: nothing higher gains anything, and higher-still only adds the false-positive "meaning-bearing wrong word" the quality bar guards against. Only the constant's comment changes (it now carries the real scale — range, server-side clipping, the over-boost caveat, per-phrase application — and this measured ceiling); the value and the #73 offline assertion stay put. Sweep script and full evidence table live in the local `_tools/issue85/` and `_research/2026-07_soniox-v2-boost-sweep/`. The v4 engines are unaffected (no boost knob; server-weighted context dict).
- The two Groq entries now name the model, not just the provider (#86). `Ctrl+Alt+L`'s carousel and every status block showed the Groq slots as `Groq Large` / `Groq` — provider-only labels that left a first-time reader asking which model runs behind them (it is Whisper, on both). The two `API_DISPLAY` labels become **`Groq Whisper Large v3`** (the `whisper-large-v3` slot) and **`Groq Whisper Turbo v3`** (the `whisper-large-v3-turbo` slot), so provider, model family, and Whisper version are all visible at a glance and the two free slots stay clearly distinguishable. `API_DISPLAY` has been the single label source since #37, so this is one dict edit that flows to every display point — the startup lineup, the switch block, the READY/inserted/failed status blocks, and every `get_name()` log line; the four-entry lineup renders the longer labels cleanly because its column width is computed from the labels themselves. The descriptors (`accurate, free` / `fast, free`) are unchanged, and the Soniox labels deliberately keep no version number for now — how the pinned v4 names route since the announced v4 retirement is #82's open question, and a displayed version could claim something the server no longer honors. The README model-lineup tables (both twins) and the `Ctrl+Alt+L` hotkey rows are updated to match, per the label↔README contract (#47).
- The archive engine tokens from #62 get more self-explanatory names (#84). The filename tokens that stamp the producing engine onto each `history/` pair — `s-live`, `s-v2`, `s-v4`, `groq`, `groq-large` — named the provider or an internal shorthand and read too cryptic to derive the engine from a filename at a glance. They become **`SonLive-v4`** (Soniox Live), **`Son-v2`** / **`Son-v4`** (the `soniox` upload slot's V2 sync / V4 async engine), **`GWhisperLar-v3`** (Groq `whisper-large-v3`), and **`GWhisperTur-v3`** (Groq `whisper-large-v3-turbo`) — long enough to spell out engine and model generation, still short enough to keep paths well clear of Windows' length limit, and recognizably consistent with the in-tool display names from #86 (`Son…` ↔ `Soniox …`, `GWhisper…` ↔ `Groq Whisper …`). The `-v2`/`-v4` suffix records the model generation the tool *requested*, so the token stays truthful even if Soniox silently serves a newer generation under the old name (#82). Only the token strings change: the #62 machinery — the per-call engine sink, the post-transcription rename, the timestamp-keyed pairing, and the defensive degradation to a bare `voice_<ts>.mp3` / `text_<ts>.txt` on an empty or unknown token — is untouched, and the tokens are now single-sourced in `config.ENGINE_TOKENS` instead of scattered as string literals. Existing archive files keep their old tokens: there is no migration and none is needed, since the audio↔transcript pairing keys off the timestamp, not the token, so mixed old/new tokens coexist safely. The #62 entry above still names the old tokens; it is left as history.
- The startup recovery notice is now an unmissable colored status block (#78). After a hard kill mid-recording the next start salvages the audio (#49) and arms the `Ctrl+Alt+R` retry slot, but the announcement was a plain console line stacked above the READY block and was overlooked in the #59 kill-recovery test. It is now a dedicated #37-style block with a warning-yellow `RECOVERED` headline, emitted last so it sits at the bottom of the scrollback below READY where the eye lands, naming the rescued recording's timestamp and duration and pointing at `Ctrl+Alt+R` to transcribe & insert it. Multiple recovered files collapse into one block rather than one loud block each: only the newest is a keypress away (single-slot retry, #24), so the block says so and locates the rest in `history/audio/`. The retry slot is still armed before hotkeys register; only the display moved, and it now renders on both paths, so even a failed hotkey registration still announces the rescue (previously only the plain lines did). A new `_YELLOW` SGR code joins the deliberately minimal #37 palette; red stays reserved for failures, since a rescued recording is a warning, not an error. No change on a normal start with nothing to recover.
- `Ctrl+Alt+R` retry now inserts via the clipboard paste path — the same one `Ctrl+Alt+D`/`H` use — instead of simulated typing (#79). Clipboard is the project's de-facto default (typing is the fallback for apps that block paste; #68 flipped push-to-talk to clipboard for the same reason), and retry was the last insert path still defaulting to typing — found live during the #59 kill-recovery test. It covers both retry origins, which share one code path: an in-session transcription failure and a recording recovered after a hard kill. The paste path brings clipboard save/restore and the Notepad++ paste-gate handling (#29/#71) along for free; the existing key-release wait already guards the still-held `Ctrl+Alt+R`, exactly as the `D` path guards a held `Ctrl+Alt+D`.
- The terminal is now glanceable (#37): after every real event — startup, transcript inserted, transcription/insertion failed (including device loss and self-test failures), API switched (`Ctrl+Alt+L`), and the `Ctrl+Alt+Y` READY state — the console re-prints a compact, visually set-off status block, so the essentials always sit at the bottom of the scrollback: what just happened and what to press now (including the previously invisible `Ctrl+Alt+R` retry hint on failures and the full `Ctrl+Alt+A`/`Ctrl+Alt+D` insert combos in the READY state), the active API with a plain-language descriptor plus the switch hotkey (the full four-entry lineup on startup and switch), a core-hotkeys one-liner derived from `config.HOTKEYS`, and the history path (#50's banner line moved into the block). The scrolling event lines stay untouched; error blocks are unmistakably errors (bold red `FAILED` headline plus a "What now" line — previously "All fallbacks exhausted" read like a routine status line, and a successful insert was visible only at DEBUG). One label set everywhere — resolving #30: new `config.API_DISPLAY` (matching the README model-lineup wording from #47) feeds the block, the lineup, and `get_name()`; the mismatched `API Models:` banner line, the `[SONIOX]`/`[LIVE]`-style tags (`_get_api_emoji`), and the leftover German display names ("Soniox (genau)", "Groq (schnell)") are gone. ANSI color/bold via `SetConsoleMode` VT enablement with plain-text fallback when unsupported or redirected — no new dependency, no TUI framework. Blocks are composed as a single string and emitted through the existing #11 console queue (non-blocking from every thread, one `write()` per block, serialized with all log lines), and they are console-only: the file log keeps its full diagnostic depth and gains one DEBUG breadcrumb per block. The startup banner's twelve-line hotkey wall shrinks to the block's one-liner (a self-test pointer stays in the banner); the `OutputManager` completion callback carries explicit events now (`inserted`/`ready`/`failed`) and also fires on insertion failures, which previously produced no callback at all.
- The README is now written for strangers, English-first (#47): `README.md` was rewritten in English — what the tool is and the unread quality bar up top, a model-lineup table with the free path marked (Groq free tier vs. Soniox prepaid, as of June 2026), requirements, a three-path install chapter (standard uv setup, AI-coding-agent setup via `llms-install.md`, pip + venv fallback) structured so a future guided quick-start can drop in, per-provider API-key onboarding, first run & self-test, the full ten-hotkey table (with a QWERTZ note on the `Ü` self-test key for non-German layouts), fact-checked customization (`personal_settings.json` carries only the recognition vocabulary; default API, language, and hotkeys live in `config.py` — or tell your coding agent), current troubleshooting, and a links section with the macOS port in one line. A content-equivalent German twin `README.de.md` is new, with language links at the top of both files; `AGENTS.md`'s bilingual-sync rule is now unconditional and its public-docs list includes the twin. Gone: the interim English-only note, the project-structure tree, the dependency listings, the internal WER research table, and the architecture diagram — their user-relevant substance moved into the new sections, the rest is covered by `pyproject.toml`, `AGENTS.md`, and `VISION.md`. Every claim is verified against the code: default API and carousel order from `config.py`, all ten hotkeys from `HOTKEYS`, install commands in sync with `llms-install.md`, no references to gitignored or local-only files.
- The checked-in `CLAUDE.md` is now a thin bridge importing `AGENTS.md` (Claude Code does not read `AGENTS.md` natively, anthropics/claude-code#6235); the maintainer-workflow content that previously lived there moved to the maintainer's local, gitignored layer. Contributor-relevant rules stay public via `AGENTS.md` (#46).
- Recordings and transcripts now live in one place: `history/audio/` + `history/transcripts/` replace the sibling `voice_archive/` and `text_archive/` folders, and the console states the location (now as the `History:` line of the #37 status block, originally a startup-banner line; a recovery start additionally names the folder the recovered audio landed in) — the archives existed for years but the console never mentioned them (#50). The first start after updating migrates existing archives automatically: each old folder is renamed onto its new location (`os.rename`, same volume — one atomic metadata operation, no copying; the #49 `.partial` sidecars travel along and startup recovery finds them at the new location), stated once on the console with the file count. The migration never deletes user data and never blocks startup: the two folder pairs migrate independently (a crash between the two renames heals on the next start), a failed rename (a file held open by a second instance or a scanner) degrades to a console warning and is retried on the next start, and if an old folder and a *populated* new counterpart both exist, the migration touches neither and prints a resolution hint every start until resolved — only a truly *empty* new-side folder is removed (`rmdir`) so an interrupted first attempt self-heals. All path references already ran through the `config.py` constants, so recovery, exit salvage, device-loss salvage, and the `Ctrl+Alt+R` retry reference the new layout automatically; file names (`voice_<ts>.mp3` / `text_<ts>.txt`) are unchanged, keeping existing timestamp pairs and the #49 sidecar machinery intact. New `HISTORY_FOLDER` config constant; the two archive `mkdir` calls gain `parents=True`; `.gitignore` gains `history/` and keeps the legacy entries so stale checkouts stay ignored.
- Saving the first-run wizard without an API key is no longer a silent dead end (#178). The last-tab button is now honest — **Save & close** when no key is present instead of *Save & start Thoughtborne* — and the pre-save "no key" confirmation now says what will be saved (hotkeys and preferences), that nothing can be transcribed without a key, and the way back (Start menu → *Thoughtborne Settings*), all in one abortable dialog. The deliberate no-start behavior is unchanged: with no key the tool would immediately re-detect it, relaunch the wizard and exit — a visible bounce — so the app saves and closes instead. The behavior tab is renamed from *Behavior* / *Verhalten* to **Startup & windows** / **Start & Fenster**, which names its content (startup engine, console-to-tray, admin windows); only the tab's label changes.

### Removed

- The **standalone settings lane is retired** (#223, **D-014**, step 3 of the one-unit doctrine). The separate `Thoughtborne-Settings.bat` launcher and its "Thoughtborne Settings" Start-menu shortcut are gone — an install now has one shortcut, and the settings window opens only from the running tool (`Ctrl+Alt+G` or the tool-spawned first-run wizard), like every normal app. This retires the D-005 launcher design (venv-first + rescue lanes); the rescue for a broken environment is re-running the installer, not a settings side door. Gone with it: the unreachable **Save & start** button state and its string (a keyed save from within the always-running app is a restart, not a first launch), and the settings dialog's **footer line** (`footer.restart` / `footer.next_start`) — with one truth about when changes apply there is nothing left to explain, which also removes the clipped-footer symptom (**#218**).
- The settings window's **unsaved-changes guard** is gone (#221, **D-014**). Closing the settings or first-run window with pending edits used to raise a *"Discard changes? — There are unsaved changes. Close without saving?"* prompt; that dialog, the whole mark-on-edit bookkeeping behind it, and its DE/EN strings are removed. Cancel and the window [X] now simply close.
- The **legacy Soniox V2 sync path** (`de_v2`, the gRPC-era generation on the old 1.x SDK) is removed; the `soniox` slot now runs the async v5 engine (`stt-async-v5`) for **every** recording (#212, respects **D-001**). Soniox announced a hard end-of-life for its legacy speech-to-text models on 2026-08-15 — unlike the v4→v5 retirement there is no aliasing or routing, they live on a different API — so the sync lane was living on borrowed time. The 1.x SDK it needed shipped as a default-on uv dependency group (and via `requirements-optional.txt` on the pip path, #45), so every uv install — the recommended path — carried the sync lane; only a bare pip install without the optional file ran without it. Product effect: short recordings (< 58 s) on the `soniox` slot lose the ~2–5 s sync fast-path and now take the async upload + polling route like long ones, so start-to-text on that slot is somewhat slower — but accuracy improves (Soniox states the newer models are significantly more accurate, and the local June 2026 comparison agreed), and both **Soniox Live** (the default) and long recordings are entirely unaffected. Personal vocabulary is unaffected: the whole `context` block already reached the async and Live paths; only the V2-only `SpeechContext` translation (#73) and its `SONIOX_V2_CONTEXT_BOOST` knob go with it. The `soniox` dependency group and **`requirements-optional.txt`** are deleted (the 1.x SDK pin disappeared with them; `uv.lock` drops `soniox`/`grpcio`/`protobuf`), the empty-live fallback cascade collapses from a duration-gated V2→V4 file chain to a single async stage (the per-call error signal and the NO-SPEECH / FAILED verdict machinery are byte-for-byte the same — respects **D-001**, not a supersede), and the V2-only hallucination filter is removed *with* its engine (the Groq filters and the shared filler filter are untouched). README twins, `llms-install.md`, `.env.example`, and `personal_settings.example.json` are updated; `test_deps_sync.py` drops the optional lane and `test_retry_marker_lifecycle.py` collapses to the single async stage.

### Fixed

- **A hand-edited `personal_settings.json` can no longer take the tool down** (#206):
  that file is the only one you are invited to edit yourself — the vocabulary and the
  Soniox fine-tuning have no window of their own — and four ordinary editing mistakes
  had consequences far out of proportion. Saved as ANSI instead of UTF-8, the file
  aborted the start outright, and it took the settings window that would have repaired
  it down with it. Saved with a byte-order mark (what PowerShell and older Notepads do
  by default), it left the tool running on plain defaults while the settings app kept
  showing every one of your values as active. A stray bracket around the whole file, or
  a `vocabulary` block written as a flat list of words, killed the start or both Soniox
  engines. All four now do what the README always promised: the tool says what it could
  not read, keeps the rest of your settings, and starts. And every such warning finally
  arrives in `thoughtborne.log` instead of scrolling past in a console window — the tool
  collects them while it loads and writes them once the log is open.
- **A broken `.env` no longer stops the tool from starting — and a byte-order mark can
  no longer hide a key you entered** (#238): `.env` is where your API keys live, and it
  is the one file a first setup writes by hand or by script, on a Windows whose
  PowerShell saves text as ANSI or UTF-16 unless told otherwise and puts a byte-order
  mark in front of it when told to use UTF-8. All three of those saves used to go badly.
  The first two ended the start with a raw error message before the log was even open —
  and took the settings window that would have repaired the file down with it. The third
  silently renamed the first key in the file, so the console reported "no key" while the
  settings window showed that very key. A keyless install sitting inside some larger
  folder of code could also inherit an unrelated `.env` from a folder above it, which no
  repair surface would ever show you. Thoughtborne now reads `.env` from its own install
  folder and nowhere else, tolerates a byte-order mark (noting once in the log that the
  file has one), and turns an unreadable file into a logged warning and a normal start on
  whatever keys the system environment holds. `.env.example` is plain ASCII now, so
  re-saving a copy of it as ANSI — PowerShell's default — still leaves a readable file.
- **Switching the settings window between German and English no longer overwrites a
  damaged `personal_settings.json`** (#239): the two language buttons save your choice
  the moment you click them — there is no Save step for them — and when the file they
  wrote into could not be read as JSON, that write replaced it with a clean, empty one.
  Everything hand-written in it that has no window of its own — your Soniox
  `vocabulary`, the `soniox_endpointing` tuning — was gone, silently, from a click
  nobody reads as saving. The click now looks at the file first and leaves a damaged one
  exactly as it is; the warning strip that already appears for such a file now says so
  ("Until then, the language chosen here is not remembered"). Repair the file while the
  window is open and the very next switch is remembered again. Save itself is unchanged:
  it still warns first and then writes the clean file, which is what it is for.
- **"Always start with" can no longer quietly pin an engine you have no key for**
  (#207): the startup-engine choice in the settings window opens on the engine the tool
  would start on — which, on an install that has a key for only one of the two
  providers, can be an engine whose key is missing. Switching from "start with the
  engine I last switched to" over to "always start with" and saving without clicking an
  engine then stored exactly that engine as your startup pin. Dictation kept working
  (the tool quietly starts the first usable engine instead), but the stored pin named an
  engine that cannot start — and since an explicit pin outranks the remembered engine,
  `Ctrl+Alt+L` switching was no longer remembered across restarts from then on.
  Switching to "always start with" now lands the selection on the first engine that
  actually has a key, shown selected exactly as it will be saved. A pin that came from
  your file is never moved: switching away and back still shows your own choice, key or
  no key, and a save that did not touch it still leaves it byte-identical (**D-002**).
- **The pre-release sandbox check no longer stops before it presses a key** (#191): the
  throwaway-VM verification could install Thoughtborne, start it and watch all twelve
  hotkeys register, but the last step — pressing the self-test hotkey from inside the
  VM — died before it pressed anything, because it first opened Notepad and that call
  failed instantly in the throwaway image. Two release-gate runs ended "partial" with
  the end-to-end path unproven. The step no longer depends on any program being present
  in the image: it synthesizes the exact key combination the tool logged, through a
  binding built in memory that needs no compiler on disk, keeps the old route as a
  fallback, reports which of the two carried the run, and says so plainly when neither
  is available. Notepad is now what it always should have been — a nicety that makes the
  inserted text visible in the screenshot, and never a reason for the check to fail.
  With that gone the check runs through: the injected key combination trips the hotkey
  inside the running tool, the self-test transcribes, and a release-gate run ends in a
  real pass instead of an unproven "partial". A run where injection does not reach the
  tool still stays "partial" with the cause named, never a failed install. The launcher
  also notices within minutes when nothing came up at all, instead of waiting out the
  full fifteen, while a sandbox that is alive but slow is waited out rather than stopped
  mid-run; and it stops the sandbox it started when it is done, so an unattended run
  leaves no orphan VM behind. Clipboard sharing between host and sandbox is switched
  off, so a verification run can no longer interfere with dictation on the host (#225).
- **The key test tells the truth again — and its verdict is readable** (#205, #231):
  testing a Groq key reported "couldn't reach the server — check your internet
  connection" for a key that dictates perfectly well, and a new user met that false
  verdict at their very first key interaction in the setup wizard. The cause was neither
  the key nor the network: Groq's protection layer refuses urllib's default user agent
  outright, so the check's request was turned away before it ever reached the key —
  measurably identically for a good key, a bad key and no key at all. The check now
  identifies itself, and the endpoint answers honestly again. As a second line of
  defence, a server that answers but says nothing about the key — a refusal, a moved
  endpoint, a rate limit, a server error — now gets its own honest verdict instead of
  being dressed up as a network fault: it says that saving works anyway and that the key
  may well dictate fine. "Couldn't reach the server" is from now on reserved for a
  request that got no answer at all. The verdict line also wraps inside its card instead
  of clipping at the column edge, where it used to cut off exactly the reassuring half of
  the message.
- **The Soniox balance reminder is readable again** (#231): the note that a green key
  test proves the key and not the account balance rendered as a narrow ribbon of text a
  few characters wide. It had the same layout fault as the verdict line and is fixed with
  it.
- **Where your mouse pointer happens to rest can no longer fail a dictation that
  worked** (#241): a transcript that had already been pasted into the target window
  could still be announced as a red failed insertion — and, on the send hotkey, never be
  sent — if the pointer was sitting in a corner of the screen. The cause was a safety
  feature of the library Thoughtborne uses for exactly one keystroke, the Enter press
  after an insert: it treats the screen corners as an emergency stop for long
  mouse-driven automation, aborts the keystroke there, and the aborted keystroke was
  what the tool reported on. It happened twice in normal use on 2026-08-31. That
  emergency stop is now switched off — Thoughtborne runs no mouse automation for it to
  interrupt — so the corner is just a corner again.
- **Removing a spoken filler no longer eats the sentence's punctuation** (#242): dictating
  "Das ist gut, ähm. Und dann kam er." used to insert "Das ist gut, Und dann kam er." — two
  sentences welded into one, the period gone and a comma left standing in front of a capital.
  The mark now takes the place of that comma whenever the text really does start a new
  sentence there or ends, and a trailing "ähm!" or "ähm?" no longer leaves its mark orphaned
  behind a comma. Where the sentence did not end at the filler — a lowercase word follows, or
  the kept text already carries its own mark — nothing changes, so a filler in mid-clause
  still disappears as quietly as before. On the Groq path, an invented closing courtesy
  ("Vielen Dank") is now caught even when a dangling word fragment hides it: the phrase list
  is consulted once more after the fragment is stripped, which it never was before. Both
  functions are pinned by the new `test_text_cleanup.py`, its baseline cases recorded before
  the fixes; the filler and hallucination pattern lists are untouched data.
- **The installer no longer aborts over a shortcut, nor hides a missing Uninstall entry —
  and the uninstaller no longer reports a removal it did not finish** (#244): the last two
  steps of an install used to fail in opposite directions. A Start-menu shortcut that could
  not be written — a locked-down script host, a redirected or offline Start menu — ended a
  fully installed, working tool with an error message, while a failed **Installed apps**
  registration printed a clean "Setup done." with no entry to uninstall from. Both now warn
  and carry on, and the closing lines name what did not happen and the way around it: start
  the tool from `Thoughtborne.bat` in the install folder, uninstall it by running
  `uninstall.ps1` from there. The uninstaller had the mirror problem: when a locked file
  kept parts of the install folder alive, its closing dialog still announced a clean
  removal. It now says the removal was partial, names the folder, explains that the
  **Installed apps** entry was kept on purpose so the leftover stays visible, and advises
  closing whatever holds the files — a reboot usually does it — before deleting them by
  hand. Kept recordings, transcripts and keys are called out where they live in that same
  folder, so they are not swept away with the leftovers.

- The `ui` block's `_comment` in `personal_settings.example.json` no longer claims the settings app "follows the Windows display language" (#230). That behaviour was retired by **D-015** — the app always starts in English, a stored `ui.language` the only override — but `settings_io.write_personal_settings` copies this example comment verbatim when it seeds a fresh `ui` block, so the stale claim was propagating into new user files. The comment now states the D-015 truth. Docs-only; no code or write-path change.
- Opening the settings window (`Ctrl+Alt+G` or the first-run wizard) **no longer pops a stray second terminal window** (#227, a regression from #222's console detach). Under uv, the venv's `pythonw.exe` is not a real windowless interpreter but a console-subsystem *trampoline* that respawns the base install's **console** `python.exe`; #222's `DETACHED_PROCESS` stripped that trampoline of any console, so its respawn made Windows allocate a fresh, visible one that sat beside the settings window for its whole lifetime (before #222 the chain silently inherited the tool's console, which is why the window never appeared until now). Two-part fix, each sufficient alone and both verified window-free empirically: the spawn now prefers the **base install's real GUI `pythonw.exe`** (`sys._base_executable`'s sibling — the app is pure stdlib, so running it outside the venv loses nothing), and the detach flag becomes **`CREATE_NO_WINDOW`**, which detaches from the tool's console just as fully (the #222 quit-closes-the-console fix is preserved) but pre-creates a windowless console the whole chain inherits, so even a console-subsystem fallback interpreter can never pop a window. `test_settings_instance.py`'s static wiring guard moves with the flag and gains the mirror-image checks (no `DETACHED_PROCESS`, base-pythonw preference); the visible end-to-end (settings open with no extra window, tool console still closes at quit with settings open) stays a hands-on check.
- A dictation that **silently fails to paste no longer just vanishes** when another process holds the Windows clipboard at the wrong moment (#225). The #29 verified single retry — re-measure the focused control and, on a provably-unchanged length, paste once more — was gated to fire only after *non-text* clipboard content, on the assumption the ordinary text path never failed. A field incident disproved that: WSLg's clipboard bridge (`msrdc.exe`, which briefly opens the clipboard on every Windows clipboard change on any WSL2 machine) held the lock as Scintilla/Notepad++ tried to paste, so the Ctrl+V no-opped with a zero length delta while the prior clipboard held plain text — the retry's gate was False, and the verdict layer could only *record* the miss it was built to recover from (followed by an empty "sent" line from the follow-up Enter). The retry now fires on *any* provably-unlanded paste into a trusted control while the focus is unchanged, regardless of what the clipboard previously held; the double-paste safety (length provably unchanged, same control, re-measured once after 250 ms) never depended on the clipboard's prior content. The N++ stale-paste nudge (#71) and the trusted-class/INCONCLUSIVE handling (#33) are unchanged. Win32-bound path with no automated harness; the real recovery is a hands-on check — the next contention miss should log the retry followed by `PASTE LANDED`.
- The settings window no longer goes **permanently blank after maximize → restore** on a wide monitor (#216). The active tab's scroll canvas fed its scrollregion *only* from the body frame's `<Configure>` echo, so a maximize → restore cycle whose width drop was large enough (≳ 2360 px for an 800 px window — which is why only wide screens ever showed it) let Tk's canvas *confine* machinery park the view inside the stale, maximized-era region; the re-centred body then lay fully outside that view, the canvas **unmapped** it, and an unmapped item is never physically moved — so it fired no further `<Configure>`, the region stayed stale, and the tab stayed empty with no recovery short of restarting the app (a further resize, tab away/back, and a language toggle were all measured dead). The scrollregion is now **anchored at the canvas origin** (`x1 = 0`, so origin 0 is a legal view position at every size and the view can never be parked off the content) and **refreshed synchronously in the canvas-resize handler** as well as from the body echo, so a restore re-clamps the view onto a fresh region and remaps the body even when the body's own echo can no longer fire; the same anchoring also removes a smaller ~33 px off-centre residue that the self-healing narrow-screen cycles left behind. Off-Windows **both the Overview and Provider tabs froze identically**, so the fix is tab-agnostic; the report's Windows observation that the Provider tab seemed unaffected is consistent not with that tab being structurally immune but with its own interaction breaking the deadlock there — its key-test re-renders content and so changes the body height, firing the `<Configure>` that refreshes the region — which the hands-on Windows check on the Provider tab should confirm. The #203 wrap-deferral and #180 auto-hide invariants are untouched: no per-`<Configure>` wraplength write is added, both region writes go through one equal-value-guarded updater (so no configure storm), and the vertical scroll span is byte-identical (the body's y is always 0). A new display-gated regression in `test_settings_visibility.py` drives the 800 → 3400 → 800 cycle on both tabs and asserts the body stays mapped, centred (physical x == recorded x), and inside the viewport with an origin-anchored region (it fails on the unfixed code with the exact frozen-state signature); the real wide-monitor cycle on Windows Tk 8.6 stays a hands-on check.
- The tool's **console window now closes when you quit**, even if a settings window was open (#222, carried over from #220). The settings app was spawned attached to the tool's console (a plain `Popen`, no detachment), so a `pythonw` settings child kept conhost holding the window open after `Program ended` until the settings window itself was closed — it read as "the tool won't exit". The spawn now detaches with `DETACHED_PROCESS` and redirects stdio to `NUL`, so nothing keeps the console alive past the tool's own exit; it is belt-and-braces with the quit-closes-settings change above and still correct for the crash/orphan case where the window outlives the tool. The `THOUGHTBORNE_SPAWN_TS` startup-timing stamp (#195) is preserved. Windows-only console behaviour, so the spawn's shape is guarded off-Windows (`test_settings_instance.py`) and the real console close is a hands-on check.
- `Ctrl+Alt+G` opens the settings window in front within about a second again, instead of the many seconds of nothing that #180's scroll canvas introduced (#203, respects D-009 and the product rule that no check may gate the window becoming visible). Bisected to #180 and pinned down by Windows profiling (~81 % of the time in GDI text measurement): its per-tab scroll canvas bound each prose label's wraplength to that label's own `<Configure>`, and the initial layout steps a label through several real widths, so every step re-set wraplength — and each wraplength change forces a full text remeasurement. Across ~30 labels over five tabs that ran the mainloop to 12–29 s of invisible layout work before Tk's window was realized on screen; the sub-second `[SETTINGS] startup:` line was honest but stopped at Tk's internal `<Map>`, which is decoupled from the window becoming visible. Three parts. **(1)** wraplength is now set **top-down, once per settled width**, through a single coalesced pass (`_push_wraps`) fed by each label's own `<Configure>` — keeping wraplength fixed through the convergence lets Tk reuse its cached text layout instead of re-measuring at every width step. Equal-value idempotency guards on the canvas's scrollregion/width/auto-hide handlers additionally stop those `<Configure>` reactions from re-triggering each other (necessary, but not sufficient on their own — the wrap remeasurement was the real cost); the end state is pixel-identical to before. **(2)** A second `[SETTINGS] visible:` line, written at first paint (`<Expose>`), records the map-to-visible latency the `<Map>` line missed, with best-effort `viewable`/`foreground`/`rect`. **(3)** The D-009 focus-existing path (a second press while a window is open) now logs its outcome (`not-found`/`raised`/`focused`/`refused`) and raises the window with a cross-process topmost pulse that needs no foreground rights — the reliable visible raise where the #199-observed `SetForegroundWindow`/`AttachThreadInput` remedy was refused. Pure-stdlib (D-005); #180's no-clipping guarantee and #155's design (D-010) untouched. The pure wrap/scroll/log-line helpers move to the tkinter-free `settings_visibility.py`, covered off-Windows by the new `test_settings_visibility.py` — which, where a display exists, guards both the scroll-idempotency ceiling and the invariant that wrapping stays deferred to the coalesced push (a per-`<Configure>` wrap set would bring the stall back); `test_settings_instance.py` covers the categorized focus outcome.
- `Ctrl+Alt+G` no longer does anything *invisibly*, and no longer opens a window in the moment between the stop key and the paste (#196). A press that is ignored used to leave only a DEBUG log line no one sees (the console is pinned to INFO), so a user who saw nothing happen pressed again — and again. An ignored press now prints a calm, reason-aware console line (*finishing the last dictation*). The ignore window itself covers a **pending insertion**: `is_recording` is already False while the last dictation is still transcribing and being pasted, so a press in that gap could open a settings window and steal the insertion's focus target. (It shipped covering an active recording as well; #217 drops that half, so an active recording no longer defers the window.) The response is drop-with-feedback (press again once the dictation lands), not a deferred auto-open that could front-run the paste. Respects D-002 (write contract untouched), builds on D-004 (mutex precedent) and D-005 (stdlib-only); recorded as **D-009**.
- The settings/onboarding window can no longer cut off a tab's content (#180, a carve-out from #155). Each of the four tabs (Provider, Hotkeys, Behavior, Done) now scrolls vertically when its content is taller than the window — by mouse wheel and by PageUp/PageDown/Home/End — with the scrollbar appearing only when a tab actually overflows, so a tall Hotkeys list or the Provider tab at 125 %/150 % Windows scaling (and under the taller first-run wizard header) stays fully reachable instead of being clipped at the bottom. The header and the Back/Next/Save rail live on the root window, outside every tab's scroll region, so they can never be scrolled away or clipped. Home/End yield to the caret while a key field has focus (PageUp/PageDown still reach top and bottom there), and the mouse wheel over the readonly engine dropdown is inert by design. Minimal fix only — the full visual design pass stays in #155. Pure-stdlib tkinter, no new import (respects **D-005**), and no change to how settings are written (**D-002** untouched); the render is verified hands-on on Windows (#183).
- Three stale first-run signposts now point at the settings app instead of files the settings app replaced (#179). The partial-hotkeys advisory said "rebind it in `config.py`" (source code a normal user shouldn't touch — `config.py` is exactly what the #55/#144 settings app replaced) and now says "rebind it in Settings"; the self-test failure text said "check your API key in `.env`" and now says "in Settings"; and the emergency SETUP NEEDED panel now names **Thoughtborne Settings** (Start menu) as the primary way to enter a key, keeping the manual `.env` copy as the fallback. Corrections only, no re-voicing — the console-voice pass stays reserved to the maintainer (#160).
- The launcher no longer misdirects a first-time user to check uv and their internet connection when the real problem is simply a missing API key (#53, closed by #179). A pure no-keys exit on the emergency SETUP-NEEDED path now returns a dedicated exit code (`EXIT_NO_API_KEY = 3`), and `Thoughtborne.bat` closes the window silently on that code instead of printing its generic uv/internet hint (the tool already showed the SETUP NEEDED panel and paused). A genuine construction/dependency failure that is *not* just a missing key still exits 1, so the uv/dependency hint keeps firing where it can actually help.
- The guided installer's paste-free **in-place update** no longer risks overwriting the `setup.bat` that cmd.exe is still executing (#157, recorded as **D-007**). cmd streams a batch file by byte offset at runtime, so replacing it mid-run would misparse its tail the moment a future release changed the wrapper's bytes — a wrong exit code, a skipped failure-pause, or a syntax error. `setup.ps1` now skips copying `setup.bat` when the copy target is its own folder — the in-place lane, detected as `$PSScriptRoot == $installDir`; every other file, `setup.ps1` included, still updates. Consequence: a change to the thin wrapper reaches an existing install on a fresh (re-)install, not via an in-place update — an accepted trade for a launcher that is deliberately near-frozen. No behavior change on fresh ZIP installs or the `irm | iex` one-liner. Latent until now: no release yet carries the ZIP asset, so no in-place update has ever run. Off-Windows `test_setup.py` gains a drift-alarm guard; the real update-lane run belongs to the Windows-Sandbox / hands-on check.
- Python 3.13.0 is now excluded from the supported range, so uv never builds the tool's virtual environment on it (#172). That exact CPython patch ships an upstream bug that breaks tkinter inside a venv on Windows — `_tkinter` resolves the Tcl/Tk data directories against `sys.prefix` (the venv) instead of `sys.base_prefix` (the base install), so `Tk()` fails with `Can't find a usable init.tcl`. The blast radius is precisely the #144 settings/onboarding app — the first thing a new user needs — while the dictation tool itself never imports tkinter and would run fine; the realistic way in is a system-wide 3.13.0 (the October-2024 python.org build) that uv picks up as the venv base (fresh uv downloads only ever grab the latest patch of a line, so they were never affected). `requires-python` becomes `>=3.10,!=3.13.0,<3.14` — a single-patch exclusion that admits 3.13.1+ and every other supported version — with `uv.lock` regenerated to match; the PyAudio `<3.14` ceiling comment is extended to explain the new exclusion, and both README twins gain a troubleshooting line that also covers the pip lane (which `requires-python` does not enforce, since nothing installs the project itself). Fixed upstream in CPython 3.13.1 (https://github.com/python/cpython/issues/125235). Preventive — no user has hit it yet — but it closes a real upstream defect before the venv-first settings launcher (#171) makes it reachable.
- The installer now opens the guided first-run wizard on a fresh machine, not the plain settings dialog (#163, respects D-002). `setup.ps1` ends by opening the settings app, but it launched `Thoughtborne-Settings.bat` without arguments and that launcher never passed `--first-run` — so a first-time user following the guided install landed in the everyday Save/Cancel dialog (footer: "changes apply on next start") instead of the Back/Next wizard with **Save & start Thoughtborne**, and after pasting a key nothing started the tool or pointed at the Start-menu entry. The wizard used to appear only on the other path — starting the tool with no key, which spawns the app with `--first-run`. The settings app now promotes itself to the wizard whenever no readable API key is stored yet, in addition to honoring the explicit flag: a fresh, keyless install opens the wizard and its **Save & start** closes the loop setup → key → running tool, while a re-run over an already-keyed install still opens the plain settings dialog exactly as before (and a keyless open of the Start-menu "Thoughtborne Settings" now lands on the wizard too — a not-yet-onboarded user is nudged at the one thing still undone, deliberate). The mode decision reuses the same key-presence check the app already trusts, so the two can never drift, and is pure Python — covered off-Windows in `test_settings_io.py`. `setup.ps1` and `Thoughtborne-Settings.bat` are left untouched, so the installer's ASCII/BOM/iex-safety invariants are unaffected.
- Starting Thoughtborne while it is already running no longer leaves a second, silent window behind (#166, #165). The second start used to register no hotkeys, print a red wall of failures, then show READY as if everything were fine — and run on as a deaf process: its `Ctrl+Alt+4` was answered by the *first* instance, so pressing it to clean up killed the working one, and with push-to-talk enabled the deaf process could still grab the microphone. This is the common case when launching an elevated copy to dictate into an admin window while a normal one is up. Now the second start notices the running instance, shows a brief, calm note (never red — nothing is broken), and closes itself; the running instance keeps its hotkeys, its recording, and its retry marker. The note also says what to do if the first window is wedged and won't answer `Ctrl+Alt+4` — end it via Task Manager. A developer who genuinely needs two copies for non-hotkey work can set `THOUGHTBORNE_ALLOW_SECOND_INSTANCE`. Recorded as decision **D-004**. Separately, the startup screen now tells the truth when a *foreign* app owns a hotkey combo: it no longer claims all hotkeys registered and shows READY when some did not — a partial loss (e.g. 10 of 11 keys, the other app owning one combo) now draws a calm yellow "some keys inactive" advisory rather than the red total-failure panel, and the failure log finally names the real cause (`Error 1409`, "already registered by another application") instead of a stale `Error 0`. Off-Windows coverage for both new console panels lands in `test_console_ui.py`.
- A Soniox Live recording of 58 s or longer whose live transcript came back empty no longer earns the honest "no speech" verdict while the async file engine is unreachable (#141, respects D-001). The async stage of the fallback chain used to swallow all its transport/API errors and report clean-but-empty, and on long recordings it is the *only* file stage (the V2 sync stage is duration-gated off) — so a real outage deleted the retry marker and disarmed `Ctrl+Alt+R` exactly when switching engines would have helped. The async engine now reports its error channels — a job-level `status: "error"` (where the actual `error_message` field is finally read, instead of always logging "Unknown error"), an HTTP transport error, or the poll timeout — through a per-call error sink, so such a recording stays on the conservative FAILED + retryable side, in session and on a manual `Ctrl+Alt+R` retry alike. The same signal also hardens the short-recording path: an outage there (with the V2 sync stage cleanly empty) is likewise treated as FAILED + retryable rather than "no speech", since a chain with a broken stage is not the all-clean run D-001 reserves the honest verdict for. The direct engine slots (`Ctrl+Alt+L`) are unchanged; surfacing their signals is #138. Off-Windows coverage lands in `test_retry_marker_lifecycle.py` — the real fallback chain against a faked-outage V4 stage, plus per-channel tests of the async engine's four error returns.
- A recording that transcribes to empty on every engine no longer nags with a misleading retry offer (#133). The persistent retry marker (#114) is meant to survive restarts for real failures — no network, a broken key — where a later retry can still succeed. But an accidental silent recording (e.g. a 0.3 s push-to-talk tap) runs the whole fallback chain cleanly and comes back empty every time: semantic emptiness is a *final* verdict, yet the failure path treated it the same as a transport error and kept the marker forever. The two outcomes are now distinguished at the point where all fallbacks are exhausted: if at least one stage failed with a transport/API error the marker is kept (retry can still help — #114 semantics unchanged), but if every stage ran cleanly and returned empty the marker is deleted, the audio is kept in `history/`, and the console says so honestly — a new calm "no speech found in this recording — the audio is kept in history" panel (yellow, no retry hint) instead of the generic FAILED-plus-fix-your-key panel. This verdict is drawn only on the Soniox Live path, whose fallback chain reports whether any stage errored; a file-based engine (the Soniox upload slot or either Groq slot, reachable with `Ctrl+Alt+L`) swallows transport errors internally and returns empty either way, so its empty result can't be told apart from silence and stays the cautious FAILED + retryable — which is also what keeps a switch-and-retry a working way around an outage. One `Ctrl+Alt+R` on such a recording (retried on Soniox Live) now clears it for good, while a retry that fails for API/network reasons still persists across restarts and re-announces once (#134). The same honest verdict is applied to the original in-session attempt on that path, so a genuinely silent dictation on Soniox Live no longer writes a retry marker in the first place — removing #134's nag at its root. Off-Windows coverage of the marker lifecycle and of this live-vs-file verdict routing lands in the new `test_retry_marker_lifecycle.py`.
- The shipped install path can no longer silently resolve to untested major versions (#129). The `groq` / `websockets` / `httpx` declarations carried a lower bound but no upper bound, so `uv lock` had already jumped the shipped `uv.lock` to majors that were never actually run — groq 1.x (vs the lived-tested 0.29) and websockets 16.x (vs 15.x) — on an install path that, as far as we can tell, had never been executed end to end. Major-version ceilings are now pinned in both `pyproject.toml` and `requirements.txt` (kept in sync): `groq>=0.29,<2`, `websockets>=15.0.0,<17`, `httpx>=0.28.0,<1`, with the groq floor raised to the lived-verified 0.29. `uv.lock` is refreshed so websockets ships the current **16.1.1** (which reverts a short-lived non-ASCII header-decode regression from 16.1) and groq the current **1.5.0**. No code change is required: a full-surface source review confirmed the used API of all three libraries — the groq client/transcription/`AuthenticationError` path, the modern `websockets.sync.client` calls including `recv(timeout=…)`, and httpx's module-global `post`/`get`/`delete` — is unchanged across these versions. The first real end-to-end run of the uv-built venv is tracked separately as a hands-on check.
- A stalled microphone no longer freezes the whole app (#128). When an audio source stopped delivering mid-recording — the live incident was a Bluetooth headset whose capture stream wedged at driver level, but any stalled device qualifies — the blocking `stream.read()` never returned while holding the stream lock, so the very next stop/cancel/exit deadlocked behind that lock on the hotkey-listener thread; the recording loop died, every hotkey including `Ctrl+Alt+4` went dead, and the microphone stayed on until the process was force-killed. Three cooperating layers remove the freeze. **(1) The capture read can no longer block** — `record_chunk()` polls how much audio is buffered with the lock released between polls and only issues the read once a full chunk is ready (so it returns at once), keeping the same one-chunk-per-call contract and cadence with no perceptible added latency (the poll interval is ~5 ms, well under the ~64 ms chunk period); a **stall watchdog** treats no audio for `AUDIO_STALL_TIMEOUT_SECONDS` (5 s) as device loss and routes the session into the existing #49 device-loss endgame, so whatever was captured before the stall is saved and armed for `Ctrl+Alt+R` retry, exactly like a mid-recording device loss. **(2) No critical thread ever waits unbounded or runs a native audio close** — `_close_stream()` acquires the lock with a timeout and, on success, hands the actual `stop_stream()`/`close()` to a throwaway worker bounded by a join, because those calls block just as long as the read on a driver-wedged stream (the force-kill during the incident briefly reset the entire Bluetooth stack, proving the wedge sat at driver level); on either timeout the tool **abandons the wedged stream untouched** (leaks the handle; the OS reclaims it on exit) so hotkeys, the console, and the exit path stay alive. **(3) Reopening the device is bounded too** — the next recording's PyAudio init + stream open run on a worker with a timeout, since a start right after a driver wedge can hang the same way, and a fresh pipeline is built from scratch (the abandoned handles are dropped without `terminate()`, which would itself block on the wedged driver). Net effect: a stalled or dead microphone ends the current recording within a few seconds with the audio-so-far saved, the exit and all hotkeys keep responding throughout, and the next `Ctrl+Alt+W` reinitializes the device and records normally instead of the app hanging until a force-kill. New `AUDIO_READ_POLL_SECONDS` / `AUDIO_STALL_TIMEOUT_SECONDS` / `AUDIO_CLOSE_LOCK_TIMEOUT` / `AUDIO_OPEN_TIMEOUT_SECONDS` config constants (internal safety timers, no user surface); a new off-Windows regression test `test_audio_stall.py` fault-injects a wedging fake stream to prove the deadlock reproduction returns promptly, the watchdog fires, and every close/open path stays bounded.
- A failing V2 fallback no longer floods the console with a multi-line gRPC error repr (#124). #117 kept exception *tracebacks* off the console, but the empty-live fallback cascade's error line interpolated `str(e)` straight into the log **message** (`Fallback (Soniox V2 (sync)) raised for sequence N: {e}`), and a gRPC `_InactiveRpcError` renders `str()` as an ~8-line block (status / details / debug_error_string) — so with the network down the raw RPC internals landed red between the strips and buried the FAILED panel, the exact symptom #117 removed, arriving through a different mechanism (`prepare()` clears `exc_info`/`exc_text`/`stack_info` but never touches the already-interpolated message). A new `transcriber._one_line_error(e)` helper collapses any exception to one console-safe line — for a gRPC error the status code plus the first line of its `details()`, otherwise the class name plus the first non-empty line of `str()` — and the cascade error line (`thoughtborne.py`) plus the Soniox async REST error lines (`transcriber.py`) now pass `e` through it while keeping `exc_info=True`, so `thoughtborne.log` still records the full exception. Console-only fix; the httpx `HTTPStatusError` two-liner on the async path is covered by the same change.
- A failing transcription cascade no longer buries the console in raw tracebacks (#117). When a network outage made every engine fail in turn (Soniox Live/websockets → V2/gRPC → V4/httpx), each `logger.error(..., exc_info=True)` printed its full ~100-line Python traceback to the console, styled red, between the REC strip and the FAILED panel — the Cockpit's receding one-liner intent (#109) broke exactly when the user most needs orientation. Cause: console records travel through a `QueueHandler`, whose `prepare()` pre-formats every record with the handler's default formatter, which appends the exception text and bakes it into `record.msg` (the file handler runs first and caches the rendered traceback on `record.exc_text`), so `ConsoleFormatter` — which renders only a dim `HH:MM:SS  message` line and never appends exception text — merely styled the baked-in blob red. `DroppingQueueHandler.prepare()` now copies the record and clears its `exc_info`/`exc_text`/`stack_info` before queuing, so the console shows only the red one-liner plus the FAILED panel while `thoughtborne.log` keeps every full traceback via the independently-formatted file handler. Console-only fix: the file log's diagnostic depth is unchanged, and `raw_console` panels/strips (which carry no exception info) are untouched.
- Audio device names with non-ASCII characters no longer appear as mojibake in the log and console (#113). PortAudio (≥ v19.7) returns device names as UTF-8 bytes on Windows, but PyAudio decodes them with the ANSI code page (CP1252 on German Windows), so the UTF-8 bytes of "ö" reached Python already corrupted as the pair "Ã¶" — every German-named Bluetooth device ("Kopfhörer", "Freisprecheinrichtung", …) logged garbled. A new module-level helper `_repair_device_name()` re-encodes the name as CP1252 and decodes it as UTF-8 at the two places the default-input-device name is read (`_ensure_pyaudio_ready`, `_reinitialize_stream`); the round-trip is self-correcting, so a pure-ASCII or already-correct name — and a non-`str` value — passes through untouched and the repair can never double-apply. Display-layer fix only: device selection is by index, so recording is unaffected.
- The `Ctrl+Alt+Ü` self-test now names the actual Groq model instead of a generic "Groq" (#109, part of the #61 follow-ups). `GroqTranscriber.test_transcription` logged a hardcoded `Testing Groq with file: ...`, so the two free Groq slots (`whisper-large-v3` and `whisper-large-v3-turbo`) were indistinguishable in the self-test log. All four transcribers' self-test lines now derive the label from `get_name()` — the single display-label source — so the line reads `Testing Groq Whisper Large v3` / `Testing Groq Whisper Turbo v3` (the Soniox labels were already correct and are unchanged by the unification).
- A clean exit during an active recording now offers the retry on the next start (#106). Ending the program mid-recording — the exit hotkey `Ctrl+Alt+4`, or `Ctrl+C`/`Ctrl+Break` — already salvaged the in-flight audio to a bare `voice_<ts>.mp3` (#49 layer 1), but left nothing to re-arm `Ctrl+Alt+R`: the salvage discards the crash-safety `.partial` sidecar once the save succeeds and startup recovery only ever scanned for `.partial` files, so `Ctrl+Alt+R` reported "no failed transcription to retry" — the far likelier accidental clean exit (a mistyped hotkey, a long recording forgotten mid-thought) was handled worse than a hard kill. The salvage now leaves a small one-shot marker beside the archive, written *after* the archived audio exists but *before* the sidecar is discarded, so a marker that cannot be written keeps the sidecar and the existing kill-recovery still rescues the audio — the audio is never left un-recoverable. A second startup scan, in its own guard so a fault in one source cannot suppress the other, finds the markers, arms the single retry slot (#24) with the newest recording across both sources, and consumes each marker as it reads it — so the retry is offered exactly once across restarts, matching the existing kill-recovery.
- The filler filter no longer strips fillers the user deliberately quotes (#101, follow-up to #97). When a filler is spoken with quoting emphasis the STT models render it in straight double quotes (`"ähm"`); the #97 filter removed the word and left the quotes empty, collapsing `Er sagte "ähm".` to `Er sagte "".` — so a sentence *about* the word "ähm" was impossible to dictate. A filler whose match falls inside a balanced pair of straight double quotes is now left verbatim, quotes and all, and no filtering happens anywhere inside a quoted span, so even a longer quoted passage (`"... ähm ... äh ..."`) survives exactly as transcribed. Quote pairs are taken positionally (1st–2nd, 3rd–4th, …); a lone unpaired quote protects nothing, so a stray `"` can never switch the filter off for the rest of the transcript. Everything outside quotes filters exactly as before — proven bit-identical to the shipped behaviour on quote-free input — and because the exemption lives in the shared `_remove_spoken_fillers`, it applies on every engine at once.
- Raw library stderr output no longer appears twice on the console, and is no longer blanket-classified as WARNING (#39). The `StreamToLogger` stderr redirect both passed the text through to the real console and logged it at WARNING — which the console log handler then printed a second time, formatted. Redirected stdout/stderr now log to a file-only logger (`Thoughtborne.stdio`): the raw passthrough is the single console copy, and the file log still records every line — at INFO with an `[stderr] ` prefix for searchability instead of the blanket WARNING. Display-layer fix; no diagnostic line is dropped (known trade-off: a library crash traceback now files as INFO, while staying fully visible raw on the console).
- Device loss during a recording no longer leaves a zombie session (#49). When the microphone vanished for good (e.g. Bluetooth headset died) and stream reinitialization failed, `record_chunk()` silently set `recording = False` and nobody told the app layer: the recording loop idled, the next stop hotkey took the insert-last-text branch and typed the PREVIOUS transcript into the active window, and the dead session's frames — still intact in RAM — were wiped by the next `start_recording()`. The error path now pins the dying session's frames and sidecar writer and raises a `recording_aborted` flag that the recording loop consumes (guarded so a deliberate stop/cancel racing the error path costs at worst a duplicate archive file, never the audio); the loop hands the frames to a salvage worker that archives them and arms the retry slot. The practically unreachable "stream closed while recording" branch gets the same treatment instead of remaining a second silent zombie path.
- `get_audio_duration()` and `save_recording()` no longer depend on a live PyAudio instance (`self.p.get_sample_size` → module-static `pyaudio.get_sample_size`, value-identical). Latent crash: `self.p` is `None` before the first recording and potentially dead after a failed device reinitialize — exactly the states the new #49 salvage and recovery paths run in. Happy-path output stays byte-identical (verified against pre-change reference hashes).

## [1.0.0] - 2026-06-12

First public release.

Highlights:

- Four switchable transcription engines on `Ctrl+Alt+L` — Soniox Live, the hybrid Soniox upload
  slot, Groq and Groq Large — down from six (#3, #31, #36).
- A uv-first install: `Thoughtborne.bat` runs `uv run thoughtborne.py`, a committed lockfile pins the
  dependencies, and a compatible Python is fetched when none is installed (#45).
- `Ctrl+Alt+R` re-transcribes the last failed recording from the archive instead of losing it (#24).
- Clipboard insertion survives a non-text clipboard and Notepad++'s stale paste gate — the two ways
  a dictation used to vanish on its way to the cursor (#23, #29).
- A rejected API key now says so in one plain line, and the engine carousel skips past engines whose
  key is missing instead of sticking on them (#10, #32, #40).
- Selecting text in the console window no longer freezes the hotkey listener (#11).
- Spoken fillers ("ähm"/"äh") are filtered on the Soniox upload path, so a transcript reads as
  written rather than as spoken (#31).
- Live capture drops to 16 kHz mono — the same recognition quality at roughly a third of the upload
  bandwidth (#2).

### Removed

- `soniox-v4` carousel slot — folded into the now-hybrid `soniox` slot (#31, see Changed). `AVAILABLE_APIS` is now `["soniox-live", "soniox", "groq-large", "groq"]` and the `Ctrl+Alt+L` carousel cycles four entries; `SonioxV4Transcriber` stays in the codebase as the slot's async engine (and the empty-live cascade's V4 stage) but is no longer user-facing: its `create_transcriber()` branch, the `[SONv4]` banner segment, and the `_get_api_emoji` branch are gone. No migration needed — the API selection was never persisted; a manually set `DEFAULT_API = "soniox-v4"` now surfaces at startup as a skip line quoting the factory's ValueError (listing the four supported names), after which startup falls through to the first constructible carousel entry (#40).
- Dropped the `modal` (Parakeet) and `huggingface` (Primeline Whisper) transcription APIs, trimming the runtime set from six to four (#3). `AVAILABLE_APIS` is now `["soniox-live", "soniox", "groq", "soniox-v4"]` and the `Ctrl+Alt+L` carousel cycles in that order; `DEFAULT_API` stays `soniox-live`. Removed the `ModalParakeetTranscriber` and `HuggingFaceTranscriber` classes, their `create_transcriber()` branches, the now-dead top-level `import requests` (used only by those two classes), the `HUGGINGFACE_*`/`MODAL_*` config settings and getenvs, the `modal_parakeet/` deployment folder, and the matching `.env.example` keys and README entries. The live Modal app `parakeet-german` is left running/idle (scales to zero) and its deploy code remains in git history; this change only unwires the API from the app.

### Changed

- The `soniox` slot is now a V2/V4 hybrid (#31). Recordings under `SHORT_AUDIO_THRESHOLD` (58 s) run V2 sync exactly as before, but when V2 raises (unreachable, retired, transport error) the slot transparently falls back to V4 async REST — one `[FALLBACK]` WARNING naming the gRPC status on the console, full trace at DEBUG (file-only, #32 pattern). Recordings of 58 s or more go straight to V4 async REST; the V2 gRPC async polling path is deleted. Two deliberate exceptions to the fallback rule: auth errors don't hop (V4 uses the same `SONIOX_API_KEY`, so a hop would only produce a second 401 and a duplicate `[AUTH]` line — the single `[AUTH]` line + empty result stay as before), and an empty V2 result without an exception (usually silence) doesn't hop either — only the empty-live cascade keeps its empty → V4 fall-through, where a dead live path already raised suspicion. A missing Soniox SDK now degrades instead of killing the slot: `SonioxTranscriber` no longer raises `ImportError` at init but logs one WARNING and serves every recording via V4 — without this, folding the `soniox-v4` slot away would have left pip installs without the optional SDK with no Soniox upload path at all. The empty-live cascade now calls the raw V2 primitive (`_transcribe_v2_sync`) so its V2 stage cannot double-fallback internally, and a V2 auth failure inside the cascade logs at DEBUG, leaving the following V4 stage's `[AUTH]` line standing alone (one line instead of today's two). The long-path switch is backed by a 13-sample / 41.9-min side-by-side quality gate of V2-gRPC-async vs. V4-REST on real dictation audio (aggregates: no V2-style end artifacts on V4 in 0/13 samples, sentence-final punctuation 13/13 vs. 12/13, more stable casing, slightly better proper nouns via context support, consistently faster on long files; but 173 verbatim inline fillers vs. 0 on V2 — addressed by the new V4 filler filter, see Added — and, as a known trade-off that is deliberately left unfiltered, V4 sometimes writes spoken number/version phrases out as words where V2 formatted digits, observed in 2/13 samples: too thin a pattern to act on). Full gate results live in the local `_research/2026-06_soniox-v2async-vs-v4-quality/`.
- Brand spelling unified: "GROQ" → "Groq" in prose, display names, the startup banner, log messages, and code comments, matching how the company spells itself (#38). The carousel entries now report "Groq (schnell)" / "Groq Large (genauer)" and the banner/status tags read `[Groq]` / `[Groq-L]`. Env var names (`GROQ_API_KEY`), Python identifiers (`GROQ_MODEL`, `GROQ_LARGE_MODEL`, `_clean_groq_hallucinations`), the lowercase carousel keys (`groq`, `groq-large`), and the hallucination-filter data are unchanged — no `.env` or config edits required, no functional change.
- `CLAUDE.md` now points to `VISION.md` as the calibration point for judgment calls, and the former "maintenance mode" rule is reworded: it still caps code churn (no refactoring/rewrites without a stated reason) but no longer reads as a feature freeze — direction and ambition live in `VISION.md` (#35).
- Live audio sample rate dropped from 44.1 kHz to 16 kHz mono (`config.RATE = 16000`, #2). Soniox V4 operates internally at 16 kHz and downsamples everything above it server-side; all six transcription APIs (Soniox V2/V4-async/Live, Modal Parakeet, HuggingFace Whisper, Groq Whisper) work natively at 16 kHz, so this is pure bandwidth saving with no recognition-quality loss. Live upload drops from ~705 kbps to ~256 kbps (-64 %), the root-cause counterpart to the Block-2 sender-thread fix that treated TCP-backpressure symptoms only. New MP3s in `voice_archive/` are 16 kHz mono; existing recordings stay 44.1 kHz. Diagnostic threshold for slow PyAudio `stream.read()` raised from 50 ms to 100 ms to match the new nominal chunk time (~64 ms at CHUNK=1024 / RATE=16000); the loop-iteration-gap threshold stays at 50 ms because it measures wallclock outside the read and is sample-rate-independent.
- `SonioxLiveTranscriber` now uses a producer/consumer architecture for the WebSocket send path. `send_audio_chunk()` is non-blocking: it enqueues the chunk on an internal `queue.Queue` (size `SONIOX_LIVE_QUEUE_MAX_CHUNKS`, default 50 ≈ 1.16 s) and a dedicated sender thread drains the queue to the WebSocket. TCP backpressure now stalls only the sender thread, so the recording loop keeps reading PyAudio without gaps even when sends block. Under heavy backpressure beyond the queue capacity, newest chunks are dropped (WARNING on drop-mode entry, INFO on recovery, per-chunk drops at DEBUG); the MP3 archive is unaffected because frames are stored in `audio_handler` independently of the send queue. Finalize uses a sentinel-based queue drain with a timeout fallback so it can't hang on a dead sender. Three new config constants (`SONIOX_LIVE_QUEUE_MAX_CHUNKS`, `SONIOX_LIVE_SENDER_JOIN_TIMEOUT`, `SONIOX_LIVE_FINALIZE_DRAIN_TIMEOUT`).

### Fixed

- The `Ctrl+Alt+L` carousel no longer gets stuck on an entry whose API key is missing, and startup no longer dies when the default API lacks its key (#40). `switch_api` previously advanced exactly one slot and stayed put on construction failure — so every further press retried the same failing neighbor (post-#36, a Groq-only user could switch from `groq-large` to `groq` once and then never get back). It now skips past non-constructible entries with one visible console line per skip (`Skipped soniox-live (SONIOX_API_KEY missing)`, WARNING over the #11 queue path) until an entry works; if the loop comes full circle it stays on the current transcriber and names the missing keys and that they belong in `.env`. Startup gained the same fallthrough: when `DEFAULT_API` cannot be constructed, the remaining carousel entries are tried in order and the chosen API is stated plainly in the log and the startup banner (`SONIOX_API_KEY missing -> started on groq-large (default: soniox-live)`); a `DEFAULT_API` edited to an unknown name now falls through with a skip line naming it instead of failing hard. When *no* entry is constructible — the newcomer-without-keys case — startup prints an actionable error block (which keys are missing and for which entries, that they go into `.env`, pointer to `.env.example`/README) instead of the previous traceback-plus-generic-init-error, then exits with code 1 after Enter; it deliberately does not keep running keyless, because keys are read once at import and a restart after editing `.env` is required either way. Missing keys are detected via a new `MissingAPIKeyError(ValueError)` carrying the env-var name, raised by all four transcriber constructors (messages unchanged); the constructors' `... not found in environment variables!` ERROR lines drop to DEBUG so the skip WARNING stands alone. Any other construction failure is skipped too, with `ExceptionType: message` as the skip reason. With all keys present, behavior is unchanged — startup and every switch succeed on the first construction attempt as before; the only console difference is that `Switching API from X to Y` now prints after the successful construction instead of before it, so the construction INFO lines precede it.
- The empty-live fallback cascade no longer logs an ERROR with a full stack trace when its V2 stage hits the expected SDK-less state (#40; surfaced by the #31 review). `_try_fallback` skips the V2 attempt with a single INFO line (`V2 fallback stage skipped for sequence N (Soniox SDK not installed)`) instead of calling `_transcribe_v2_sync` and catching its `RuntimeError`; the result is unchanged (empty string, the cascade falls through to V4 as before) — only the presentation changes. The one-time SDK WARNING at `SonioxTranscriber` construction stays.
- `[CLIPDIAG verdict]` no longer logs a misleading `PASTE DID NOT LAND` for targets outside the trusted text-control allowlist (#33). Live data from the #29 fix showed dictations into WezTerm, browsers and other custom-rendered controls produced `DID NOT LAND` verdict lines even though the paste had landed — `WM_GETTEXTLENGTH` on those classes falls through to `DefWindowProc`, which answers with the (constant) window-title length, so the before/after delta carries no information about the paste. The retry guard already excluded these classes via the `_TEXT_CONTROL_CLASSES` allowlist, so behaviour was correct; only the verdict log line lied and would have misdirected future forensics. The verdict block in `_insert_text_via_clipboard` now branches on the same allowlist: for trusted classes (Scintilla / Edit / RichEdit*) the `PASTE LANDED` / `PASTE DID NOT LAND` verdict and WARNING-on-miss stay exactly as before; for untrusted classes the line records `INCONCLUSIVE (untrusted length source)` at DEBUG with the raw `len_before`/`len_after`/`delta` numbers still logged. Pure logging-honesty fix; no behavioural change.
- Clipboard insertion no longer needs several `Ctrl+Alt+D` presses in Notepad++ when an image or a copied file was previously on the clipboard (#29). Root cause — proven live by a grayed paste icon in the failing state, an alt-tab heal, and a `GetMenuState` probe showing the stale state in both directions: Notepad++ caches its paste-enabled state (`checkClipboard` → `SCI_CANPASTE` → `enableCommand(IDM_EDIT_PASTE)`), registers no clipboard listener, and Ctrl+V is an accelerator on that command — Win32 swallows accelerators whose menu command is disabled, so after non-text content Thoughtborne's text copy went unnoticed and the injected Ctrl+V was consumed before ever reaching the editor (upstream as notepad-plus-plus#16456; the v8.8 fix covers only N++-internal copy/cut). Two-layer fix in `_insert_text_via_clipboard`: (1) when the prior clipboard content was non-text and the focused child window is a Scintilla control, send `SCI_SETXOFFSET` with the unchanged current offset before pasting — N++'s own `WM_ACTIVATE` heal path (`SCN_UPDATEUI` → `checkClipboard`), which re-enables paste now that the transcript is on the clipboard; (2) a verified single retry that fires only when `WM_GETTEXTLENGTH` of the focused control proves the paste did not land (honest-responder class allowlist, 250 ms re-measure, focus-unchanged check, before the clipboard restore) — so it cannot blind-double-paste. Targets that are not Windows text controls (browsers, terminals) keep the previous behaviour exactly. Full diagnosis with sources in `_research/2026-06_npp-paste-gate-clipboard/`.
- A rejected API key now leaves the uniform `[AUTH]` line standing alone on the console (#32). #10 introduced the line, but each auth branch also logged the full exception at ERROR level right after it — and the console handler passes ERROR — so the stack trace printed directly underneath and buried the actionable message. The auth branches (Groq `AuthenticationError`, Soniox V2 gRPC `UNAUTHENTICATED`, Soniox V4 HTTP 401, Soniox Live in-band `error_code` 401) now log the trace/detail at DEBUG, which is file-only; `thoughtborne.log` keeps the full stack trace as before. Non-auth errors keep their ERROR-level console behaviour. On the Soniox Live path the demotion covers the receiver's 401 detail line, the finalization's `session had error` repeat, and the sender thread's send-error line for the case where the server closes the WebSocket right after a 401 — the latter two keyed to a new `_session_auth_error` flag that rides the same `_result_ready` synchronization as `_session_error`.
- Clipboard insertion (`Ctrl+Alt+D` / `Ctrl+Alt+H`) no longer fails when the clipboard holds non-text content — a copied image, a copied file, or any non-CF_UNICODETEXT format (#23). pyperclip's Windows backend is text-only, so `pyperclip.paste()` returns `""` for such content (indistinguishable from an empty clipboard, not an exception). The restore step then ran `pyperclip.copy("")` ~100 ms after `Ctrl+V` (`CLIPBOARD_RESTORE_DELAY`), wiping the clipboard before the target app had finished pasting — so the transcript often never landed. `_insert_text_via_clipboard` now restores the prior clipboard only when a non-empty text string was actually saved (`if original_clipboard:` instead of `is not None`); for non-text or empty prior content it skips the restore entirely and the transcript stays on the clipboard. Prior **text** is still restored unchanged. No new dependency and no clipboard-format introspection — preserving the original image/file is explicitly out of scope.
- Soniox Live self-test (`Ctrl+Alt+Ü`) now streams the test file at its own sample rate instead of `config.RATE` (#12). `SonioxLiveTranscriber.test_transcription` read `test_audio.mp3` at its real 44.1 kHz but announced `config.RATE` to the Soniox session and paced at it; after #2 dropped `RATE` to 16 kHz the two diverged, so Soniox decoded the bytes ~2.75× too slow and returned an empty transcript. `start_session()` gained an optional `sample_rate_override` (default `config.RATE`, so the production live-capture path is unchanged) that the test now sets to the file's actual rate, with pacing switched to `CHUNK / samplerate`. The self-test passes again regardless of `config.RATE`.
- Invalid or expired API keys now surface one uniform, actionable console line on every transcriber instead of a cryptic generic error or, in one case, a silent hang (#10). A shared `AbstractTranscriber._report_auth_failure(env_var, detail)` helper logs `[AUTH] <name>: API key rejected (<detail>). Check <ENV_VAR> in .env, then restart Thoughtborne.` at ERROR — the console-visible, non-blocking path established by #11 — while the full stack trace stays in `thoughtborne.log`. Each transcriber detects its own auth signature: Groq `AuthenticationError` (invalid vs `expired_api_key` distinguished via `str(e)`, because `body['code']` is `None` in groq 0.29), Soniox V4 `httpx.HTTPStatusError` 401, Soniox V2 gRPC `StatusCode.UNAUTHENTICATED`, Soniox Live `error_code == 401` in the receiver-thread frame, and HuggingFace HTTP 401. The Soniox V2 async polling loop now re-raises an unauthenticated gRPC error instead of swallowing it per attempt, so a bad key on the long-recording path fails fast rather than looping for the full ~300 s timeout. Modal Parakeet is excluded (no API key — the endpoint URL is the secret).
- `HotkeyManager.stop()` no longer self-joins the listener thread on the `Ctrl+Alt+4` exit path (#14). The exit hotkey's callback runs *on* the listener thread, so `stop_program → stop()`'s `self._thread.join()` raised `RuntimeError: cannot join current thread`. The error short-circuited `stop_program`'s own teardown, so `output_manager.stop()` and the active-processing-thread joins never ran on that path -- an in-flight transcription was not awaited on exit (cleanup still happened redundantly via `run()`'s `finally`, so the program exited, just uncleanly). `stop()` now detects `threading.current_thread() is self._thread`, posts `WM_QUIT` to unwind the message pump, and returns without joining; `run()`'s `finally` calls `stop()` again from the main thread to do the real join. Exit is clean (no `RuntimeError` in the log) and `stop_program`'s teardown runs.
- Listener-thread hang under a Windows-cmd Mark/Quick-Edit selection (#11). Every `logger.info/warning/error` call from the hotkey-listener thread previously blocked synchronously on the cmd console when the user had selected text with the mouse, because the console `StreamHandler` wrote directly to the real `sys.stderr` and `emit()` writes are synchronous. A four-second selection during start-recording reproduced the freeze; the original 28-second incident was the same mechanism held longer. Console logging now goes through a `QueueHandler` + `QueueListener` (Python `logging.handlers` standard pattern): the listener thread enqueues records non-blockingly and a dedicated daemon thread drains the queue to stderr. When cmd blocks the drain, only that daemon stalls -- the hotkey listener stays responsive and the file log is unaffected (it runs through a separate synchronous `RotatingFileHandler` that never touches stdout/stderr). All `print()` calls in the listener-thread callbacks (`on_start_recording`, the four `on_stop_recording_*`, `on_cancel_recording`, `on_exit_program`/`stop_program`, the `on_switch_api` and `on_test_transcription` paths, `_handle_mistrigger_during_recording`, `print_ready_status`, plus `start_processing_thread` -- which is not itself a callback but runs synchronously in the listener thread because all four `on_stop_recording_*` callbacks call it -- and the device-changed `print` in `audio_handler._ensure_pyaudio_ready`) were replaced with `logger.info/warning/error` so they ride the same non-blocking path -- otherwise `print` would still block via the `StreamToLogger` redirect on `sys.stdout`. Redundant `[HH:MM:SS]` status lines that duplicated an adjacent log line were dropped (LOG_FORMAT already carries the timestamp). New `LOG_CONSOLE_QUEUE_MAX` config (default 200) bounds the queue; when cmd holds the drain longer than the queue can absorb, the newest console records are dropped (the file log keeps the complete record either way). The drop goes through a `DroppingQueueHandler` subclass whose `enqueue` swallows `queue.Full`: the stock `QueueHandler` would instead route the overflow into `handleError`, which writes a traceback to the same blockable console stderr and would re-hang the listener on the 201st record -- so the overflow path is non-blocking too, not just the steady state. The shutdown path is likewise guarded: `cleanup()` wraps `QueueListener.stop()` in `try/except` because `stop()` enqueues its sentinel via `put_nowait` and would raise `queue.Full` (crashing cleanup) if cmd has filled the queue at exit; swallowing it is safe since the daemon listener dies with the process and the file log is already complete. The Pass-1 DEBUG markers from `cfc3645` stay in place as forensics for the residual hypotheses (PyAudio reinit stall, race in `start_recording`) that Pass 1 did not exclude but did not observe either.
- `SonioxLiveTranscriber.transcribe` now calls `_close_session_internal()` on the early-return path ("No active Soniox Live session to finalize") as well, so per-session send-latency and queue-drop stats are logged even when finalize hits a session that already died (e.g. from a 20-s Soniox idle timeout during prolonged TCP backpressure). Previously those exact sessions — the most diagnostically interesting ones — silently skipped the stats line.
- `SonioxLiveTranscriber._receiver_loop` now resets `_session_active` to `False` in its `finally` block. Without this, every audio chunk sent after a server-initiated WebSocket close produced a fresh ERROR log entry until the user pressed Stop (observed: 2000+ spam entries within seconds of a single disconnect).

### Added

- V4 filler filter (#31): `SonioxV4Transcriber._clean_v4_fillers` removes the spoken fillers that `stt-async-v4` transcribes verbatim — `de_v2` had removed them in-model, so the V4 switch would otherwise have made the polished upload path noticeably less polished. Strictly corpus-derived from the #31 quality gate (13 real dictation samples / 41.9 min): 172 occurrences, exclusively the forms "ähm"/"äh", 163 comma-delimited, 5 ellipsis, 3 period, 44 sentence-initial capitalized (the gate's broader detection regex counted 173; the one extra hit, a lone "hm", is deliberately not filtered — a single occurrence is no pattern, and short forms risk real words). The filter drops the filler plus its immediately following delimiter and spacing, re-capitalizes the next word where a sentence-initial filler carried the capitalization, and trims a comma left dangling at the transcript end. Word-boundary matching keeps words like "Lähmung"/"ähnlich" untouched (umlauts are `\w` in Python's unicode `re`). Additions only: the existing V2/Groq end-artifact filters stay byte-identical (CLAUDE.md do-not-touch). Verified against the gate corpus two-sidedly: all 172 occurrences removed, and every single diff between original and filtered text is attributable to a documented occurrence — the rest is byte-identical. The Soniox V4 API offers no server-side disfluency-removal option (OpenAPI schema re-checked 2026-06-11), so the app-level filter is the only place this can live. It applies wherever the V4 engine runs: the slot's long-recording and fallback paths, the empty-live cascade's V4 stage, and retries.
- uv-first install path: committed `pyproject.toml` + `uv.lock`, a rewritten `Thoughtborne.bat`, and uv-first install docs (#45). `uv run thoughtborne.py` is now the primary way to start the tool: uv creates the local `.venv` from the lockfile, downloads a compatible Python when no compatible one is installed, and re-syncs on every start — after a `git pull` with changed dependencies, no manual step is needed. `requires-python` is capped at `>=3.10,<3.14` because PyAudio 0.2.14 ships Windows wheels only up to cp313; installing "the latest Python" (3.14.x) and following the old README died in a cryptic source build without MSVC/PortAudio — the most likely first-contact failure for newcomers (the old troubleshooting tip for exactly that case, the long-dead `pipwin`, is gone too). The project deliberately stays a plain script folder: no build backend, `tool.uv.package = false`, and `config.py`'s `SCRIPT_DIR` resolution works unchanged under `uv run`. The Soniox SDK moved from a manual `requirements-optional.txt` step to a default-on PEP-735 dependency group: without the SDK the `Ctrl+Alt+L` carousel can never advance past the `soniox` (V2) entry — `switch_api` retries the same failing slot forever — and the live→V2→V4 empty-transcript fallback silently loses its V2 stage; uv users now get the complete feature set out of the box, while pip users keep the documented optional install. Resolution is restricted to Windows (`tool.uv.environments = ["sys_platform == 'win32'"]`), shrinking the lock from 202 universal to 38 Windows packages and turning an accidental sync on another OS into a clear error. The new `Thoughtborne.bat` runs `uv run thoughtborne.py`; when uv is missing it offers a one-key winget install (`astral-sh.uv`) and finds the freshly installed binary via the WinGet `Links` shim folders (the running cmd session never sees winget's PATH update) instead of the old bare `python.exe` call that opened the Microsoft Store stub on Python-less machines; every exit path keeps the window open, messages are ASCII-only English. `requirements.txt` / `requirements-optional.txt` stay as the documented pip + venv fallback (Python 3.10–3.13, not 3.14).
- Groq's full `whisper-large-v3` as a fifth runtime API `groq-large` — a better-quality free-tier option alongside the faster `whisper-large-v3-turbo` (#36). New `GROQ_LARGE_MODEL` config constant; `AVAILABLE_APIS` is now `["soniox-live", "soniox", "groq-large", "groq", "soniox-v4"]`, so the `Ctrl+Alt+L` carousel reaches the new entry between Soniox v2 and the turbo `groq` entry. Instead of a subclass, `GroqTranscriber` is parameterized by model and display name (defaults unchanged: Turbo / "Groq (schnell)") — same endpoint, same auth, same Whisper artifact class — so both variants share the untouched `_clean_groq_hallucinations` filter and the existing `Ctrl+Alt+Ü` self-test path. The new entry reports `get_name()` "Groq Large (genauer)" with a distinct `[Groq-L]` tag in the startup banner and ready-status line, and the Groq transcription log line now includes the model ID so archived transcripts trace back to the model that produced them. The `groq` entry and `GROQ_MODEL` stay functionally unchanged, and the empty-live-transcript fallback chain (live→V2→V4) is untouched — it instantiates its Soniox transcribers directly and never consults `AVAILABLE_APIS`. README (features, hotkey and config tables, API comparison plus a new free-tier note) and `.env.example` updated; per Groq docs (2026-06-10) the free tier covers both Whisper models at 20 requests/min, 2,000 requests/day and 7,200/28,800 audio-seconds per hour/day each.
- `VISION.md` — the project's vision & direction, distilled from a maintainer interview (#35): why the tool exists, the quality bar (*good enough to send to LLMs unread*), the two transcription modes (verbatim vs. polished) as deliberate design, target audience, five decision principles (stability first; the quality floor and no-training-on-user-data as hard gates), near-term direction (public release, newcomer experience), updated non-goals (GUI and spell-correction are no longer ruled out; real-time display, cloud storage, local models, cross-platform remain), and the relationship to the macOS port. Written for human and AI contributors as the calibration point for judgment calls.
- Clipboard/focus diagnostics around the clipboard-paste sequence (#29). `_insert_text_via_clipboard` now logs DEBUG-level `[CLIPDIAG]` snapshots (file-only) at four points — clipboard sequence number, available formats (UNICODETEXT/BITMAP/DIB/HDROP), owner window, any window currently holding the clipboard open (`GetOpenClipboardWindow`), and the foreground window as `class|title|process`. All queries are non-invasive (none of them open the clipboard, so the diagnostics can't contribute to the race they observe) and run through private `WinDLL` instances so their ctypes signatures can't interfere with the cached `ctypes.windll` function objects configured by pyperclip/keyboard/pyautogui. Round 1 showed clean snapshots at every fixed point even on failing pastes, so round 2 added: change-only sampling windows in ~5 ms steps (pre-paste wait, 100 ms post-paste, 400 ms post-restore) to catch transient holders/focus flips/clipboard rewrites between the snapshots; resolution of the actually-focused child window via `GetGUIThreadInfo` (the keystroke lands in the child, e.g. Notepad++'s Scintilla control, not the top-level window); and a `WM_GETTEXTLENGTH` before/after measurement of that child (via `SendMessageTimeout`, hang-safe) that records a per-press `PASTE LANDED` / `PASTE DID NOT LAND` verdict — ground truth instead of relying on the user counting presses. Observation only, no behaviour change.
- `Ctrl+Alt+R` retries the most recent **failed** transcription (#24). When a recording's transcription fails inside the software -- empty after the live→V2→V4 fallback chain, or a worker exception -- the app arms a single in-memory slot with the archived `voice_archive/voice_<ts>.mp3` path and its duration. Pressing `Ctrl+Alt+R` spawns a normal transcription job (new sequence number) that re-runs the archived MP3 through the existing file-fallback chain (`_run_empty_transcript_fallback`, duration-gated Soniox V2/V4) and inserts the result at the cursor like a fresh dictation -- never blocking or reordering the queue. A **user cancel** (`Ctrl+Alt+X`) never becomes a retry target: a cancelled recording never reaches a worker, so the slot is only ever written from inside the worker path. Later *successful* transcriptions don't clear the slot; only a *successful retry* resolves it (via an identity check, so a newer failure that lands mid-retry isn't clobbered), and a failed retry stays retryable indefinitely. Only the single most-recent failure is recoverable; the slot is in-memory only (lost on restart). The retry insert mirrors the keyboard stop hotkey's `wait_for_key_release` so the still-held `Ctrl+Alt+R` modifiers don't misfire the typed insertion. Binding lives in `config.HOTKEYS` for easy relocation.
- Diagnostic logging in `on_start_recording` and `_ensure_pyaudio_ready` for the listener-thread hang (#11). DEBUG-level markers (A-E) bracket the `print()` in `on_start_recording` and the `pyaudio.PyAudio()` init in `_ensure_pyaudio_ready`, so the next reproduction of the hang pinpoints which line blocks. DEBUG (not INFO) so the markers are file-only and unaffected by a Windows-console Mark/Quick-Edit block on stdout -- that blockage is the top-ranked hypothesis, and INFO markers would themselves be at risk of the same block via the console handler. No control-flow changes; observation only.
- Empty-transcript fallback for Soniox Live (#1, Block 3). When `SonioxLiveTranscriber.transcribe()` returns an empty string -- typically a Class-B failure where the server closed the WebSocket (`1011 keepalive ping timeout`) before the stop hotkey under sustained TCP backpressure -- `process_recording_thread` now retries the just-saved MP3 (same content as the archived copy in `voice_archive/`) against a file-based Soniox API instead of marking the recording as failed. Choice depends on duration: recordings shorter than `SHORT_AUDIO_THRESHOLD` (58 s) go to `SonioxTranscriber` (V2 sync, ~2-3 s for 30 s audio) first, with a fall-through to `SonioxV4Transcriber` if V2 raises or returns empty -- so a future V2 shutdown by Soniox leaves the fallback chain working. Recordings of 58 s or longer go straight to `SonioxV4Transcriber` (V4 async polling, ~10-60 s; the only option past V2's 60 s hard limit). Both fallback transcribers are lazily instantiated as singletons on first use, guarded by a small init lock so parallel Class-B disconnects don't race on construction. A clearly framed console block plus INFO log entry surface the trigger; an additional INFO line plus console line marks the V2-to-V4 fall-through when it happens. If every available fallback returns empty / fails, the exhausted-stages line is logged at ERROR and the existing is_error path takes over. Trigger is restricted to `SonioxLiveTranscriber` -- empty results from V2 / V4-async / Modal / HuggingFace / Groq already mean the file-based path was tried and failed, so a second pass would not help. The fallback is not interruptible (Ctrl+Alt+X is a no-op once recording has stopped).
- Diagnostic logging for audio drop detection (Soniox Live):
  - WebSocket send-latency measurement in `SonioxLiveTranscriber.send_audio_chunk`; warns on sends slower than 100 ms (direct TCP backpressure indicator).
  - Per-session send-latency summary (max latency, blocked-event count, total blocked time) logged on session close.
  - Exact-silence detection in `AudioRecorder.record_chunk`; warns on runs of all-zero samples >= 200 ms (catches microphone stalls that are not caused by send blocking).
  - Audio-gap check in `AudioRecorder.stop_recording`: compares wallclock duration (anchored to first received chunk to exclude PyAudio init and BT warm-up) against actual recorded audio duration; warns on gaps > 0.3 s, which now directly reflect mid-recording audio loss.
- Extended audio-drop diagnostics (`AudioRecorder.record_chunk` and `stop_recording`):
  - Per-chunk PyAudio `stream.read()` latency measurement; DEBUG entry when a read exceeds 50 ms (nominal ~23 ms at CHUNK=1024 / RATE=44100). Points at the audio source (BT profile switch, driver hiccup, internal overflow) — distinct from send-latency which points at the network.
  - Recording-loop iteration-gap measurement (wallclock time between consecutive `record_chunk()` returns); DEBUG entry when the gap exceeds 50 ms (nominal ~33 ms = sleep + send + overhead). Captures any block OUTSIDE the read — typically slow WebSocket sends or GIL contention from the receiver thread.
  - Per-session summary lines (read-latency stats and loop-iteration stats) logged at INFO level on `stop_recording`, complementing the existing send-latency summary. Together these three summaries triangulate where any audio loss originated (audio source / network send / loop-side blocking).

[Unreleased]: https://github.com/timwessels/thoughtborne-windows/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/timwessels/thoughtborne-windows/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/timwessels/thoughtborne-windows/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/timwessels/thoughtborne-windows/releases/tag/v1.0.0
