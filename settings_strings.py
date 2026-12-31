"""
Externalized UI strings (DE/EN) for the settings/onboarding app (#144).

Pure stdlib: two flat string tables (`_EN`, `_DE`) keyed by dotted lookup keys,
plus `t(key, lang)` with a lang -> EN -> key-itself fallback chain. Kept apart
from `thoughtborne_settings.py` so the GUI holds no prose and both languages are
maintained side by side; `test_settings_io.py` imports this module off-Windows to
assert the two tables carry the exact same key set (a missing translation is a
test failure, not a silent English leak).

The app starts in the stored `ui.language`; without one it starts in
`default_ui_language()` (D-033): German on a German Windows display language,
English otherwise -- and English as a constant off Windows or whenever the probe
fails, with no look at the locale environment. The header toggle switches either
way and the choice self-persists (D-014). The probe imports ctypes inside the
function, so importing this module never touches ctypes; the i18n completeness
test depends on that.

Two wording contracts are load-bearing (mirror them if either source changes):
  - `engine.desc.*` EN equals `config.API_DISPLAY[api]["descriptor"]` (one engine
    descriptor, two surfaces -- the console lineup and the settings engine radios).
  - the hotkey-validator detail surfaced under `capture.invalid` stays English in
    both languages (it is the same text `thoughtborne.log` prints); the localized
    headline carries the meaning.
"""

# =============================================================================
# String tables. _EN and _DE MUST carry the identical key set (verified by
# test_settings_io.check_i18n). Keys are grouped as in the spec's string table;
# `action.*` keys cover config.DEFAULT_HOTKEYS' action names.
# =============================================================================
_EN = {
    # ---- shell & rail ----
    "app.title.settings": "Thoughtborne Settings",
    "app.title.firstrun": "Thoughtborne Setup",
    "welcome.heading": "Welcome to Thoughtborne",
    "welcome.sub": ("Let's get you set up — an API key, your hotkeys, a few "
                    "preferences. Everything here can be changed later in this "
                    "same window."),
    "lang.de": "Deutsch",
    "lang.en": "English",
    "btn.back": "Back",
    "btn.next": "Next",
    "btn.cancel": "Cancel",
    "btn.save_restart": "Save & restart",
    "btn.restarting": "Restarting…",

    # ---- welcome / overview tab ----
    "welcome.tab": "Overview",
    "welcome.intro.heading": "What Thoughtborne does",
    "welcome.intro.body": (
        "Thoughtborne turns speech into text in any Windows program. You dictate; "
        "the transcript appears right where your cursor is, as if you had typed it. "
        "It is built above all for talking to AI — the text should be good enough to "
        "send to a language model unread."),
    "welcome.loop.body": (
        "The whole loop: click into a text field, press {start}, speak, then press "
        "{stop} — and the text is there. It works in every application."),
    "welcome.loop.link": "▸ How you dictate, in detail",
    "welcome.console.heading": "The Thoughtborne console is a status display",
    "welcome.console.body": (
        "The black console window is a status monitor: it shows what Thoughtborne "
        "is doing while you dictate. Everything is controlled through hotkeys — "
        "you never type into it. In normal use the window can therefore stay "
        "hidden; you only look at it when you want to check on something."),
    "welcome.byok.link": "▸ Provider & API key",
    "welcome.next.heading": "Set things up",
    "welcome.step1.heading": "1 — Get an API key",
    "welcome.step1.body": (
        "This is the one thing dictation can't work without. Thoughtborne has no "
        "subscription and no middleman: you use your own account at a "
        "transcription provider — and that can be entirely free, for good. One key "
        "is enough to start, and three providers are built in: with Groq you "
        "dictate for free; Soniox is the quality lane, paid by actual use; "
        "ElevenLabs matches that quality, with conditions of its own. The Provider "
        "tab walks you through getting a key and pasting it in."),
    "welcome.step2.heading": "2 — Choose your hotkeys",
    "welcome.step2.body": (
        "The shipped Ctrl+Alt scheme is the author's own setup — built for "
        "one-handed dictation. Keep it, or change any combo on the Hotkeys tab."),
    "welcome.step3.heading": "3 — Optional: Startup & windows",
    "welcome.step3.body": (
        "Optional polish: which engine Thoughtborne starts on, how to have it start "
        "with Windows, and how to tuck the console into the tray."),
    "welcome.link.hotkeys": "▸ Hotkeys",
    "welcome.link.behavior": "▸ Startup & windows",
    "welcome.link.readme": "▸ Full README (opens in your browser)",
    "url.readme": "https://github.com/timwessels/thoughtborne-windows",

    # ---- provider tab ----
    "provider.tab": "Provider & API key",
    "provider.keys.heading": "What is an API key?",
    "provider.keys.body": (
        "An API key is a personal access code for a cloud service — a long string "
        "of characters, created once in the provider's web console and pasted in "
        "below. Thoughtborne uses it to send your recordings to the transcription "
        "service: usage runs on your own account, directly with the provider — no "
        "middleman, no subscription. The key is stored only on this PC, in the "
        ".env file in the Thoughtborne folder, and is sent nowhere except to the "
        "provider it belongs to."),
    "provider.lanes.body": (
        "One key is enough to start. Groq is the free lane: transcription on "
        "Groq's free tier costs nothing, and it runs the well-known Whisper model "
        "with solid quality. Soniox is the quality lane; there you pay the "
        "provider by actual use. ElevenLabs matches that quality and is fast even "
        "on long dictations, with conditions of its own (see its card). With all "
        "three keys, all five engines are available, switchable while dictating."),
    "provider.groq.heading": "Groq — the free lane",
    "provider.groq.body": (
        "Free for transcription, no credit card needed (as of December 2026). Sign up "
        "at console.groq.com, create a key on the API-keys page and paste it here "
        "— it is shown only once, so copy it right away. Powers the two Groq Whisper "
        "engines. On the free tier, each of them takes up to 100 dictations a day "
        "(10 a minute) and 2 hours of audio a day (30 minutes an hour), counted "
        "across your whole Groq account. That is enough for average use."),
    "provider.soniox.heading": "Soniox — the quality lane",
    "provider.soniox.body": (
        "Pay-as-you-go, no subscription (as of July 2026): $0.12 per hour of audio "
        "on the real-time engine (Soniox Live), $0.10 on file uploads — billed by "
        "actual use (you pay only for the audio you send). Around 25 hours of "
        "dictation a month comes to about $3. New accounts get no free starting "
        "credit: after signing up at console.soniox.com, first top up a small "
        "balance in the console — the key alone won't transcribe yet. Powers the "
        "two Soniox engines."),
    "provider.elevenlabs.heading": "ElevenLabs — excellent quality, fast",
    "provider.elevenlabs.body": (
        "Paid through a monthly plan or prepaid credit. ElevenLabs' list price is "
        "$0.20 per hour of audio, $0.25 with a recognition vocabulary (as of "
        "November 2026); what you pay depends on the plan. Sign up at "
        "elevenlabs.io, create a key on the API-keys page and paste it here. By "
        "default, ElevenLabs may use what you send it to train its models — turn "
        "that off before your first dictation: profile icon → Terms and privacy → "
        "Data use → \"Improve the models for everyone\" off, then \"Update your "
        "choice\". The opt-out does not cover anything sent before it. Powers the "
        "ElevenLabs Scribe engine."),
    "provider.field.groq": "Groq API key",
    "provider.field.soniox": "Soniox API key",
    "provider.field.elevenlabs": "ElevenLabs API key",
    "provider.reveal.show": "Show",
    "provider.reveal.hide": "Hide",
    "provider.keep_note": (
        "These fields show the stored keys, and a save stores exactly what they "
        "show. To remove a key, clear its field and save."),
    "btn.test_key": "Test key",
    "test.testing": "Testing…",
    "test.valid": "Key works",
    "test.valid.soniox_balance": (
        "This checks the key, not your balance — a new Soniox account must add "
        "credit first, or the first dictation fails with a payment error."),
    "test.invalid": "Key rejected — check for typos, or copy it fresh from the provider.",
    "test.inconclusive": (
        "The server refused the check — that's not a network problem, and not a "
        "verdict on the key: it may well work for dictation. Saving works anyway; "
        "the key just wasn't verified."),
    "test.unreachable": (
        "Couldn't reach the server — check your internet connection. Saving works "
        "anyway; the key just wasn't verified."),
    "url.groq_keys": "https://console.groq.com/keys",
    "url.soniox_console": "https://console.soniox.com",
    "url.elevenlabs_keys": "https://elevenlabs.io/app/developers/api-keys",

    # ---- hotkeys tab ----
    "hotkeys.tab": "Hotkeys",
    "hotkeys.intro": (
        "Thoughtborne is driven by global hotkeys. They work in every application, "
        "whichever window you are active in. Below you first decide whether "
        "push-to-talk joins them as a second way to dictate; then pick a preset as "
        "the base and change any single action if a combo clashes with something "
        "you use."),
    "hotkeys.ptt.heading": "Push-to-talk — hold a key while you speak",
    "hotkeys.ptt.body": (
        "A second way to dictate, made for short bursts: tap the left Ctrl key, let "
        "go, then press it again right away and hold it. Recording runs for as long "
        "as you keep it held, and letting go inserts the transcript at the cursor — "
        "the same delivery the stop hotkeys perform. The first tap is what makes it "
        "safe: a single Ctrl press never starts anything, so Ctrl+C, Ctrl+V and "
        "every other Ctrl combination are left alone. On a German keyboard AltGr is "
        "filtered out as well (Windows reports it as Ctrl+Alt), so typing "
        "@ \\ { } [ ] | € ~ never starts a recording."),
    "hotkeys.ptt.off": "Off — dictate with the hotkeys only",
    "hotkeys.ptt.on": "On — double-tap and hold Ctrl to dictate",
    "hotkeys.ptt.fine": (
        "Off by default: while it is on, Thoughtborne watches every Ctrl press. The "
        "trigger key (left Ctrl, right Ctrl or left Alt), how the text is inserted "
        "and the three timings stay hand-editable in the \"push_to_talk\" block of "
        "personal_settings.json. One collision worth knowing: in JetBrains IDEs a "
        "double Ctrl opens \"Run Anything\" — enable \"Disable double modifier key "
        "shortcuts\" in the IDE's Advanced Settings if that gets in the way."),
    "hotkeys.presets.heading": "Two presets to choose from",
    "hotkeys.preset.ctrl_alt.title": "Ctrl+Alt letters — the shipped default",
    "hotkeys.preset.ctrl_alt.body": (
        "Hold Ctrl+Alt and press a letter: W starts the recording, A/D/H/Y deliver "
        "the transcript, X cancels, P pauses and resumes. This is the author's own "
        "setup — Ctrl+Alt combinations are rarely claimed by other Windows "
        "programs, and the keys for starting and stopping sit on the left half of "
        "the keyboard, so they work one-handed while the right hand stays on the "
        "mouse. The pause on P takes the second hand, and W resumes a paused "
        "recording as well. Works on every keyboard, laptops "
        "included, and stays clear of the F-key row that IDEs use for debugging — "
        "the safe all-round choice. The F-keys preset below goes one step further: "
        "recording on a single keypress. Applying this preset is also the way back "
        "to the defaults."),
    "hotkeys.preset.fkeys.title": "F-keys — one keypress, no chord",
    "hotkeys.preset.fkeys.body": (
        "Three F-keys, three families: F8 engine, F9 record, F10 deliver. The bare "
        "key is the everyday move (F9 starts, F10 inserts), Ctrl the important "
        "sibling (cancel, send, next engine), Ctrl+Alt the rare technical one; "
        "the pause (Ctrl+Alt+P), the shortcut of each engine and the housekeeping "
        "keys (history, self-test, exit) stay the same as in the letter preset."),
    "hotkeys.preset.fkeys.caveat": (
        "One caveat: the F5–F11 band carries debug actions in most IDEs — if you "
        "debug a lot, stay on the letter preset or override single keys. On a "
        "laptop, you may need to enable Fn-Lock (usually Fn+Esc) so F9/F10 fire "
        "directly."),
    "btn.use_preset": "Use this preset",
    "hotkeys.custom.heading": "Individual actions",
    "hotkeys.custom.body": (
        "Click Change next to an action, then press the new combo — with or "
        "without modifiers. Letters, digits, F1–F24, the navigation and arrow "
        "keys, the numpad, Pause and Scroll Lock work."),
    "hotkeys.col.action": "Action",
    "hotkeys.col.combo": "Shortcut",
    "hotkeys.capture_limit": (
        "A combo another application holds system-wide can't be captured here — "
        "Windows delivers the key press to that application instead of passing it "
        "through. Pick a combo no other program uses."),
    "btn.change_key": "Change…",
    "capture.prompt": "Press the combo … (Esc)",
    "capture.unbindable": (
        "This key can't be bound — use letters, digits, F1–F24, the navigation "
        "and arrow keys, the numpad, Pause or Scroll Lock."),
    "capture.invalid": "Not a usable combo ({detail}).",
    "capture.collision": "Already used by \"{action}\"",
    "capture.toggle_pair": "This combo now starts and stops recording.",
    "hotkeys.mouse.title": "Tip: Use a mouse button as a hotkey",
    "hotkeys.mouse.body": (
        "Use mouse buttons such as back/forward as hotkeys by assigning the key "
        "combination to that button in your mouse software. Mouse gestures are "
        "another neat way to keep dictation right \"at hand\". If you don't have "
        "mouse software, the free X-Mouse Button Control (XMBC) lets you set up "
        "the shortcuts for your mouse."),
    "hotkeys.mouse.link": "▸ README: Using mouse buttons as hotkeys",
    # This value ends in an ANCHOR on a README heading -- rename that heading (here, or
    # the German one behind the _DE twin of this key) and the link lands at the top of
    # the file; held to the section in test_settings_io.
    "url.mouse_hotkeys": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                          "main/README.md#mouse-buttons-as-hotkeys"),
    # in the canonical DEFAULT_HOTKEYS order (D-019); the tab iterates that dict
    "action.start_recording": "Start recording",
    "action.stop_recording_clipboard": "Stop + insert (clipboard paste)",
    "action.stop_recording_send": "Stop + insert + Enter (send)",
    "action.stop_recording_no_insert": "Stop + transcribe only (insert later)",
    "action.stop_recording_keyboard": "Stop + insert (simulated typing)",
    "action.cancel_recording": "Cancel recording",
    "action.pause_recording": "Pause / resume recording",
    "action.retry_last_failed": "Retry last transcription",
    "action.switch_api": "Next engine",
    "action.select_engine_elevenlabs": "Engine: ElevenLabs Scribe v3",
    "action.select_engine_soniox_live": "Engine: Soniox Live v6",
    "action.select_engine_soniox": "Engine: Soniox v6",
    "action.select_engine_groq_large": "Engine: Groq Whisper Large v3",
    "action.select_engine_groq": "Engine: Groq Whisper Turbo v3",
    "action.open_history": "Open history folder",
    "action.open_settings": "Open settings (gear)",
    "action.test_transcription": "Self-test (bundled test audio)",
    "action.exit_program": "Exit Thoughtborne",

    # ---- behavior tab ----
    "behavior.tab": "Startup & windows",
    "behavior.engine.heading": "Engine at startup",
    "behavior.engine.body": (
        "How Thoughtborne chooses its engine at startup — pick one of two modes. "
        "Keep starting on the engine you last switched to (Thoughtborne remembers "
        "it for you), or always start on one fixed engine no matter what you switch "
        "to while dictating. Either way, you can switch at any time while the tool "
        "runs: with the shortcut shown below each engine, or step by step with the "
        "\"Next engine\" key (by default Ctrl+Alt+L). The engines differ in quality "
        "and speed; the model lineup in the README has the details."),
    "behavior.engine.mode.remember": "Start with the engine I last switched to",
    "behavior.engine.mode.fixed": "Always start with:",
    "behavior.engine.remember.current": "Currently remembered: {engine}",
    "behavior.engine.remember.none": (
        "No switch recorded yet — starts on the built-in default ({engine}), or on "
        "the next engine that has a key"),
    "engine.desc.elevenlabs": "excellent quality, fast",
    "engine.desc.soniox-live": "very good quality, instant",
    "engine.desc.soniox": "excellent quality, slower",
    "engine.desc.groq-large": "good quality, fast, free",
    "engine.desc.groq": "decent quality, fastest, free",
    "behavior.notices.heading": "Notices",
    "behavior.notices.mic": "Three short tones when the microphone delivers nothing",
    "behavior.notices.mic.note": (
        "When the first ten seconds or so bring no sound, or when the microphone is lost."),
    "behavior.notices.release": "Check at startup whether a newer version is out",
    "behavior.notices.release.note": (
        "Asks GitHub and tells you in the console. Downloads and installs nothing."),
    "behavior.autostart.heading": "Start with Windows",
    "behavior.autostart.body": (
        "To have Thoughtborne start each time you sign in to Windows: press Win+R, "
        "type shell:programs and press Enter. In the folder that opens, copy the "
        "Thoughtborne entry and paste it into the \"Startup\" subfolder (copy it, "
        "don't move it, so the Start menu keeps its entry). To turn this off, "
        "delete the copy in \"Startup\"."),
    "behavior.autostart.body2": (
        "Started this way, Thoughtborne runs without administrator rights. For "
        "admin windows, close it and start it again as administrator; see "
        "\"Dictating into admin windows\" further down. If the entry is set to "
        "always \"Run as administrator\", clear that checkbox in the copy "
        "(right-click, \"Properties\", \"Advanced\"); otherwise Windows may not "
        "start it at sign-in."),
    "behavior.autostart.body3": (
        "If you set Thoughtborne up from a git clone rather than with the "
        "installer, there is no Thoughtborne entry to copy yet. The README tip "
        "\"launch it from the keyboard\" shows how to make a shortcut."),
    "behavior.autostart.link": "README — First run",
    "url.autostart": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                      "main/README.md#first-run"),
    "behavior.tray.heading": "Console out of the taskbar (tray)",
    "behavior.tray.body": (
        "The console is a status monitor; dictation keeps working with the window "
        "hidden. If the console runs in Windows Terminal (the default on Windows "
        "11), two of Terminal's own settings move it to the tray: open Terminal's "
        "settings (Ctrl + comma), go to \"Appearance\" and enable both — \"Always "
        "display an icon in the notification area\" and \"Hide Terminal in the "
        "notification area when it is minimized\"."),
    "behavior.tray.body2": (
        "Minimizing then sends the window to the tray; "
        "one click on the tray icon brings it back (Windows first parks new tray "
        "icons behind the ^ chevron — drag the icon into the visible tray once)."),
    "behavior.tray.body3": (
        "Two honest limits: both toggles affect every Windows Terminal window, and "
        "the old Windows console window (conhost) doesn't have them. If "
        "Thoughtborne still runs there, make Windows Terminal your default "
        "terminal application (in Terminal's settings under \"Startup\") — it "
        "looks nicer anyway. Thoughtborne deliberately doesn't change Terminal's "
        "settings for you; the button below just takes you there."),
    "btn.open_terminal": "Open Windows Terminal",
    "behavior.tray.no_wt": (
        "Windows Terminal was not found on this system — the tray route needs it "
        "(free in the Microsoft Store)."),
    "behavior.admin.heading": "Dictating into admin windows",
    "behavior.admin.body": (
        "Hotkeys and text insertion can't reach a window that runs as "
        "administrator; Windows blocks input from non-elevated processes there. "
        "The fix: start Thoughtborne itself elevated. Right-click Thoughtborne in "
        "the Start menu and choose \"Run as administrator\". Details are in the "
        "README under Troubleshooting."),
    "behavior.admin.link": "README — Troubleshooting",
    "url.admin_recipe": "https://github.com/timwessels/thoughtborne-windows#troubleshooting",

    # ---- machine room tab ----
    "machine.tab": "Machine room",
    "machine.install.heading": "This installation",
    "machine.version.body": "You are running Thoughtborne {version}.",
    "machine.folder.body": (
        "Thoughtborne sits in one folder — the program itself, your two settings "
        "files, the log, and every recording under history/:"),
    "btn.open_folder": "Open this folder",
    "machine.files.heading": "Your two settings files",
    "machine.files.body": (
        "Your settings live in two files. .env holds your API keys; Thoughtborne "
        "reads them from this file and nowhere else. personal_settings.json holds "
        "everything else: hotkeys, push-to-talk, recognition vocabulary, Soniox "
        "endpointing, the engine to start on, the notices, and the language of this "
        "window. This window writes exactly these two files; every other file in the "
        "folder belongs to the program."),
    "machine.files.body2": (
        "Both can also be edited by hand; the comments in .env.example and "
        "personal_settings.example.json beside them explain every setting. A "
        "change takes effect the next time Thoughtborne starts."),
    "machine.vocab.heading": "Recognition vocabulary",
    "machine.vocab.body": (
        "Recurring proper names, technical terms or acronyms are recognized more "
        "reliably on the Soniox engines and ElevenLabs Scribe once you list them: "
        "edit the \"vocabulary\" section of personal_settings.json. Scribe reads "
        "only its \"terms\" list; the Groq engines ignore the section."),
    "machine.reset.heading": "Reset to defaults",
    "machine.reset.body": (
        "Puts the settings this window writes back to how Thoughtborne shipped: the "
        "hotkeys, push-to-talk, the engine to start on, the notices (switched on), "
        "and the language of this window. Your API keys stay, and so does everything "
        "you hand-wrote in personal_settings.json — the recognition vocabulary, the "
        "Soniox endpointing block, the push-to-talk trigger and timings, your own "
        "comments. Thoughtborne restarts afterwards so the defaults take effect."),
    "machine.reset.body2": (
        "Two things it does not do. The engine you last switched to stays remembered "
        "— that is a record of what you did, not a setting. And it is not a wipe: for "
        "a truly fresh start, close Thoughtborne and delete .env and "
        "personal_settings.json in the folder above."),
    "btn.reset_defaults": "Reset & restart",
    "machine.update.heading": "Updating",
    "machine.update.body": (
        "There is no auto-update: Thoughtborne never downloads or installs a new "
        "version by itself. At each start it asks GitHub for the number of the latest "
        "release and tells you in the console if yours is older. You can switch that "
        "off under \"Notices\" on the \"Startup & windows\" tab. Running the install "
        "command again is the update — thoughtborne.app always carries the current "
        "command."),
    "machine.update.body2": (
        "An update replaces the program files and adds new ones; it deletes "
        "nothing. Your .env, your personal_settings.json, the log and history/ are "
        "left untouched — but a value you changed inside the program code is gone "
        "afterwards; personal_settings.json is the file that survives."),
    "machine.update.link": "▸ thoughtborne.app — the current command",
    "url.update": "https://thoughtborne.app/en/#installation",
    "machine.license.heading": "License",
    "machine.license.body": (
        "Thoughtborne is open source under the MIT license: use it, change it, pass "
        "it on — without warranty."),
    "machine.license.link": "▸ MIT License",
    "url.license": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                    "main/LICENSE"),

    # ---- done / closing tab ----
    "done.tab": "How you dictate",
    "done.heading.firstrun": "Done — here's how you dictate",
    "done.heading.settings": "How you dictate",
    "done.loop.body": (
        "Click into any text field, press {start}, speak, then press {stop} — the "
        "transcript appears at the cursor. It works in every application; the "
        "console only shows what is happening."),
    "done.controls.body": (
        "{exit_key} quits Thoughtborne. {settings_key} reopens this settings window "
        "while the tool is running."),
    "done.startkey.body": (
        "To start Thoughtborne with one key press: in the Start menu, right-click "
        "the Thoughtborne entry → Properties → click the \"Shortcut key\" field and "
        "press a free combo (e.g. Ctrl+Alt+1). Windows honors it only for Start-menu "
        "and Desktop shortcuts."),
    "done.threewindow.body": (
        "Any leftover black setup window can be closed — Thoughtborne runs from its "
        "own console."),

    # ---- dialogs & warnings ----
    "dlg.nokey.title": "No API key",
    "dlg.nokey.body": (
        "No API key is entered, and after this save none will be stored — "
        "Thoughtborne can't transcribe without one. Your hotkeys and preferences will "
        "still be saved, and Thoughtborne restarts so they take effect — as long as "
        "no key is stored, "
        "this setup window opens again afterwards. You can add a key any time — reopen "
        "settings from the running tool (by default with Ctrl+Alt+G). Save and "
        "restart now?"),
    "dlg.nokey.title_unreadable": "Key file couldn't be read",
    "dlg.nokey.body_unreadable": (
        "No API key is entered, and the .env file in the Thoughtborne folder could "
        "not be read — a key stored in it cannot be used. Saving does not touch that "
        "file: an unreadable file is never overwritten. It may be open in another "
        "program that holds it locked, or saved in an encoding other than UTF-8 (ANSI "
        "or UTF-16, for instance) — close the other program, or re-save the file as "
        "UTF-8. Your hotkeys and preferences will still be saved, and Thoughtborne "
        "restarts so they take effect — as long as the file cannot be read, this "
        "setup window opens again afterwards. Save and restart now?"),
    "dlg.reset.title": "Reset to defaults",
    "dlg.reset.body": (
        "This puts your hotkeys, push-to-talk, the engine to start on, the notices "
        "(switched on) and the language of this window back to the shipped defaults. "
        "Your API keys are not touched, and neither is anything you hand-wrote in "
        "personal_settings.json — the recognition vocabulary, the Soniox endpointing "
        "block, the push-to-talk trigger and timings, your own comments. Anything "
        "entered in this window and not yet saved is discarded. Thoughtborne restarts "
        "right afterwards. Reset now?"),
    "dlg.reset.body_corrupt": (
        "personal_settings.json cannot be read as it stands — it is not valid JSON, "
        "or not saved as UTF-8. The reset first renames it to a "
        "personal_settings.backup-….json file in the same folder and then writes a "
        "clean file, so everything hand-written in it — vocabulary, endpointing, "
        "your own comments — stays available in that backup. Your API keys are not "
        "touched either way. Thoughtborne restarts right afterwards. Reset now?"),
    "dlg.savefail.title": "Saving failed",
    "dlg.savefail.body": (
        "The settings could not be saved. Each file is written atomically — swapped "
        "in only once complete — so none is left half-written or corrupted; a file "
        "may be locked or unreadable. The technical detail:"),
    "dlg.readfail.title": "File couldn't be read",
    "dlg.readfail.body": (
        "The file {file} could not be read, so nothing was changed — a file that "
        "cannot be read is never overwritten, and everything in it is still there. "
        "It may be open in another program that holds it locked, or saved in an "
        "encoding other than UTF-8 (ANSI, for instance, after an edit in an older "
        "editor). Close the other program, or re-save the file as UTF-8, then try "
        "again. The technical detail:"),
    "dlg.loadfail.title": "Settings couldn't be read",
    "dlg.loadfail.body": (
        "Your saved settings could not be read — Thoughtborne opened with the "
        "defaults, and nothing has been changed. The file may be open in another "
        "program that holds it locked; saving stays blocked until it can be read "
        "again. The technical detail:"),
    "dlg.startfail.title": "Start failed",
    "dlg.startfail.body": (
        "The settings were saved, but Thoughtborne could not be started from here "
        "— start it via Thoughtborne.bat."),
    "dlg.restarttimeout.title": "Not restarted",
    "dlg.restarttimeout.body": (
        "Your settings were saved. But Thoughtborne did not close within a few "
        "seconds, so it was not restarted — the changes take effect the next time it "
        "starts. Please close or restart it yourself (by default Ctrl+Alt+4 in its "
        "console, or close its window)."),
    "dlg.restartfail.title": "Not restarted",
    "dlg.restartfail.body": (
        "Your settings were saved, but the restart request could not be written, so "
        "Thoughtborne keeps running as it is. The changes take effect the next time "
        "it starts — please restart it yourself."),
}

_DE = {
    # ---- shell & rail ----
    "app.title.settings": "Thoughtborne-Einstellungen",
    "app.title.firstrun": "Thoughtborne-Einrichtung",
    "welcome.heading": "Willkommen bei Thoughtborne",
    "welcome.sub": ("Kurz einrichten – ein API-Key, die Hotkeys, ein paar "
                    "Einstellungen. Alles hier lässt sich später in genau diesem "
                    "Fenster wieder ändern."),
    "lang.de": "Deutsch",
    "lang.en": "English",
    "btn.back": "Zurück",
    "btn.next": "Weiter",
    "btn.cancel": "Abbrechen",
    "btn.save_restart": "Speichern & neu starten",
    "btn.restarting": "Wird neu gestartet…",

    # ---- welcome / overview tab ----
    "welcome.tab": "Überblick",
    "welcome.intro.heading": "Was Thoughtborne macht",
    "welcome.intro.body": (
        "Thoughtborne macht aus Sprache Text – in jedem Windows-Programm. Du "
        "diktierst, und das Transkript erscheint genau dort, wo dein Cursor steht, "
        "als hättest du es getippt. Gebaut ist es vor allem fürs Sprechen mit KI: "
        "Der Text soll gut genug sein, um ihn ungelesen an ein Sprachmodell zu "
        "schicken."),
    "welcome.loop.body": (
        "Der ganze Ablauf: in ein Textfeld klicken, {start} drücken, sprechen, dann "
        "{stop} drücken – und der Text steht da. Das funktioniert in jeder "
        "Anwendung."),
    "welcome.loop.link": "▸ So diktierst du, ausführlich",
    "welcome.console.heading": "Die Thoughtborne-Konsole ist eine Statusanzeige",
    "welcome.console.body": (
        "Das schwarze Konsolenfenster ist ein Status-Monitor: Es zeigt, was "
        "Thoughtborne gerade tut, während du diktierst. Gesteuert wird alles über "
        "Hotkeys, getippt wird hier nie. Im normalen Betrieb kann das Fenster "
        "deshalb ausgeblendet bleiben; du schaust nur hinein, wenn du etwas "
        "überprüfen willst."),
    "welcome.byok.link": "▸ Anbieter & API-Key",
    "welcome.next.heading": "Jetzt einrichten",
    "welcome.step1.heading": "1 – Einen API-Key holen",
    "welcome.step1.body": (
        "Ohne ihn funktioniert Diktieren nicht. Er ist die einzige Voraussetzung. "
        "Thoughtborne hat kein Abo und keinen Zwischenhändler: Du nutzt dein "
        "eigenes Konto bei einem Transkriptionsanbieter, und das geht auch "
        "dauerhaft kostenlos. Ein Key genügt zum Start, drei Anbieter sind "
        "integriert: Mit Groq kannst du kostenlos diktieren; Soniox ist der "
        "Qualitäts-Weg und wird nach Verbrauch bezahlt; ElevenLabs erreicht "
        "dieselbe Qualität, zu eigenen Bedingungen. Der Anbieter-Tab führt dich "
        "durch: Key holen und eintragen."),
    "welcome.step2.heading": "2 – Hotkeys wählen",
    "welcome.step2.body": (
        "Das mitgelieferte Ctrl+Alt-Schema ist das eigene Setup des Autors – "
        "gebaut für einhändiges Diktieren. Übernehmen oder auf dem Hotkeys-Tab "
        "jede Kombi anpassen."),
    "welcome.step3.heading": "3 – Optional: Start & Fenster",
    "welcome.step3.body": (
        "Optionaler Feinschliff: welche Engine beim Start läuft, wie Thoughtborne "
        "mit Windows startet und wie du die Konsole in den Tray schickst."),
    "welcome.link.hotkeys": "▸ Hotkeys",
    "welcome.link.behavior": "▸ Start & Fenster",
    "welcome.link.readme": "▸ Vollständiges README (öffnet im Browser)",
    "url.readme": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                   "main/README.de.md"),

    # ---- provider tab ----
    "provider.tab": "Anbieter & API-Key",
    "provider.keys.heading": "Was ist ein API-Key?",
    "provider.keys.body": (
        "Ein API-Key ist ein persönlicher Zugangscode für einen Cloud-Dienst – "
        "eine lange Zeichenkette, die man einmal in der Web-Konsole des Anbieters "
        "erstellt und unten einfügt. Thoughtborne schickt damit die Aufnahmen an "
        "den Transkriptionsdienst: Die Nutzung läuft über das eigene Konto, direkt "
        "beim Anbieter – kein Zwischenhändler, kein Abo. Der Key liegt nur auf "
        "diesem PC, in der Datei .env im Thoughtborne-Ordner, und geht an niemanden "
        "außer an den Anbieter, zu dem er gehört."),
    "provider.lanes.body": (
        "Ein Key genügt für den Start. Groq ist der kostenlose Weg: Transkription "
        "im Free Tier von Groq kostet nichts, und genutzt wird das bekannte Modell "
        "Whisper mit ordentlicher Qualität. Soniox ist der Qualitäts-Weg, dafür "
        "zahlst du beim Anbieter nach Verbrauch. ElevenLabs erreicht dieselbe "
        "Qualität und ist auch bei langen Diktaten schnell. Für ElevenLabs gelten "
        "eigene Bedingungen (siehe seine Karte). Mit allen drei Keys stehen dir alle "
        "fünf Engines bereit, umschaltbar beim Diktieren."),
    "provider.groq.heading": "Groq – der kostenlose Weg",
    "provider.groq.body": (
        "Für Transkription kostenlos, keine Kreditkarte nötig (Stand Dezember 2026). "
        "Auf console.groq.com registrieren, auf der API-Keys-Seite einen Key "
        "erstellen und hier einfügen – er wird nur einmal angezeigt, also gleich "
        "kopieren. Versorgt die beiden Groq-Whisper-Engines. Im Free Tier sind mit "
        "jeder davon bis zu 100 Diktate am Tag (10 pro Minute) und 2 Stunden Audio "
        "am Tag (30 Minuten pro Stunde) möglich, gezählt über dein ganzes "
        "Groq-Konto. Für durchschnittliche Nutzung reicht das."),
    "provider.soniox.heading": "Soniox – der Qualitäts-Weg",
    "provider.soniox.body": (
        "Zahlung nach Verbrauch, kein Abo (Stand Juli 2026): 0,12 $ pro Stunde "
        "Audio bei der Echtzeit-Engine (Soniox Live), 0,10 $ bei Datei-Uploads – "
        "abgerechnet nach tatsächlicher Nutzung (du zahlst nur für das gesendete "
        "Audio). Rund 25 Stunden Diktat im Monat ergeben etwa 3 $. Neue Konten "
        "bekommen kein Startguthaben: Nach der Registrierung auf console.soniox.com "
        "zuerst in der Console ein kleines Guthaben aufladen – der Key allein "
        "transkribiert noch nicht. Versorgt die beiden Soniox-Engines."),
    "provider.elevenlabs.heading": "ElevenLabs – hervorragende Qualität, schnell",
    "provider.elevenlabs.body": (
        "Bezahlt wird über einen Monatstarif oder Prepaid-Guthaben. Der "
        "Listenpreis von ElevenLabs liegt bei 0,20 $ pro Stunde Audio, mit "
        "Erkennungs-Vokabular bei 0,25 $ (Stand November 2026); was du zahlst, "
        "hängt vom Tarif ab. Auf elevenlabs.io registrieren, auf der "
        "API-Keys-Seite einen Key erstellen und hier einfügen. ElevenLabs darf "
        "das, was du sendest, standardmäßig zum Training seiner Modelle "
        "verwenden. Schalte das vor deinem ersten Diktat ab: Profilsymbol → Terms "
        "and privacy → Data use → „Improve the models for everyone“ aus, dann "
        "„Update your choice“. Was du vorher gesendet hast, erfasst die "
        "Abschaltung nicht. Versorgt die ElevenLabs-Scribe-Engine."),
    "provider.field.groq": "Groq-API-Key",
    "provider.field.soniox": "Soniox-API-Key",
    "provider.field.elevenlabs": "ElevenLabs-API-Key",
    "provider.reveal.show": "Anzeigen",
    "provider.reveal.hide": "Verbergen",
    "provider.keep_note": (
        "Diese Felder zeigen die gespeicherten Keys, und gespeichert wird genau "
        "das, was sie zeigen. Zum Entfernen eines Keys das Feld leeren und "
        "speichern."),
    "btn.test_key": "Key testen",
    "test.testing": "Teste…",
    "test.valid": "Key funktioniert",
    "test.valid.soniox_balance": (
        "Das prüft den Key, nicht dein Guthaben – ein neues Soniox-Konto muss erst "
        "Guthaben aufladen, sonst scheitert das erste Diktat mit einem Zahlungsfehler."),
    "test.invalid": "Key abgelehnt – auf Tippfehler prüfen oder frisch beim Anbieter kopieren.",
    "test.inconclusive": (
        "Der Server hat die Prüfung abgelehnt – das ist kein Netzwerkproblem und kein "
        "Urteil über den Key: Zum Diktieren kann er trotzdem funktionieren. Speichern "
        "geht ohnehin; der Key wurde nur nicht geprüft."),
    "test.unreachable": (
        "Server nicht erreichbar – Internetverbindung prüfen. Speichern geht "
        "trotzdem; der Key wurde nur nicht geprüft."),
    "url.groq_keys": "https://console.groq.com/keys",
    "url.soniox_console": "https://console.soniox.com",
    "url.elevenlabs_keys": "https://elevenlabs.io/app/developers/api-keys",

    # ---- hotkeys tab ----
    "hotkeys.tab": "Hotkeys",
    "hotkeys.intro": (
        "Thoughtborne wird über globale Hotkeys gesteuert. Sie funktionieren in "
        "jeder Anwendung, egal in welchem Fenster du gerade aktiv bist. Darunter "
        "zuerst die Entscheidung, ob Push-to-talk als zweiter Weg zum Diktieren "
        "dazukommt; danach als Basis ein Hotkey-Schema wählen und einzelne "
        "Aktionen ändern, falls eine Kombination mit etwas kollidiert, das man "
        "nutzt."),
    "hotkeys.ptt.heading": "Push-to-talk – beim Sprechen eine Taste halten",
    "hotkeys.ptt.body": (
        "Ein zweiter Weg zu diktieren, gedacht für kurze Einwürfe: die linke "
        "Ctrl-Taste kurz antippen, loslassen, dann gleich darauf erneut drücken und "
        "halten. Solange sie gehalten wird, läuft die Aufnahme; beim Loslassen wird "
        "das Transkript an der Cursorposition eingefügt – genau wie bei den "
        "Stopp-Hotkeys. Das erste Antippen ist der Schutz: ein einzelner "
        "Ctrl-Druck löst nie etwas aus, Ctrl+C, Ctrl+V und jede andere "
        "Ctrl-Kombination bleiben unberührt. Auf deutschen Tastaturen wird "
        "zusätzlich AltGr herausgefiltert (Windows meldet es als Ctrl+Alt), sodass "
        "@ \\ { } [ ] | € ~ nie eine Aufnahme starten."),
    "hotkeys.ptt.off": "Aus – nur über die Hotkeys diktieren",
    "hotkeys.ptt.on": "An – Ctrl doppelt tippen und halten zum Diktieren",
    "hotkeys.ptt.fine": (
        "Standardmäßig aus: solange es an ist, wertet Thoughtborne jeden Ctrl-Druck "
        "aus. Trigger-Taste (linke Ctrl, rechte Ctrl oder linke Alt), der "
        "Einfüge-Weg und die drei Zeitschwellen bleiben im Block „push_to_talk“ in "
        "personal_settings.json von Hand einstellbar. Eine Kollision, die man kennen "
        "sollte: In JetBrains-IDEs öffnet doppeltes Ctrl „Run Anything“ – wenn das "
        "stört, in den Advanced Settings der IDE „Disable double modifier key "
        "shortcuts“ aktivieren."),
    "hotkeys.presets.heading": "Zwei Schemas zur Wahl",
    "hotkeys.preset.ctrl_alt.title": "Ctrl+Alt-Buchstaben – der Auslieferungszustand",
    "hotkeys.preset.ctrl_alt.body": (
        "Ctrl+Alt halten und einen Buchstaben drücken: W startet die Aufnahme, "
        "A/D/H/Y liefern das Transkript ab, X bricht ab, P pausiert die Aufnahme "
        "und setzt sie fort. Das ist das eigene Setup "
        "des Autors – Ctrl+Alt-Kombinationen sind von anderen Windows-Programmen "
        "selten belegt, und die Tasten für Start und Stopp liegen auf der linken "
        "Tastaturhälfte: Sie gehen einhändig, die rechte Hand bleibt an der Maus. "
        "Die Pause auf P braucht die zweite Hand, und eine pausierte Aufnahme "
        "lässt sich auch mit W fortsetzen. "
        "Funktioniert auf jeder Tastatur, Laptops eingeschlossen, und lässt die "
        "F-Tasten-Reihe frei, die IDEs fürs Debuggen nutzen – die sichere "
        "Allround-Wahl. Das F-Tasten-Schema unten geht noch einen Schritt weiter: "
        "Aufnahme mit einem einzelnen Tastendruck. Dieses Schema anzuwenden ist "
        "zugleich der Weg zurück zu den Defaults."),
    "hotkeys.preset.fkeys.title": "F-Tasten – ein Tastendruck statt Griff",
    "hotkeys.preset.fkeys.body": (
        "Drei F-Tasten, drei Familien: F8 Engine, F9 Aufnahme, F10 Abliefern. Die "
        "blanke Taste ist der Alltag (F9 startet, F10 fügt ein), Ctrl der wichtige "
        "Geschwister-Fall (abbrechen, senden, nächste Engine), Ctrl+Alt der "
        "seltene technische; die Pause (Ctrl+Alt+P), die Tastenkombinationen der "
        "einzelnen Engines und die Verwaltungs-Tasten (History, Selbsttest, "
        "Beenden) bleiben wie im Buchstaben-Schema."),
    "hotkeys.preset.fkeys.caveat": (
        "Ein Vorbehalt: Das Band F5–F11 ist in den meisten IDEs mit Debug-Aktionen "
        "belegt – wer viel debuggt, bleibt beim Buchstaben-Schema oder passt "
        "einzelne Tasten an. Auf dem Laptop ggf. Fn-Lock aktivieren (meist "
        "Fn+Esc), damit F9/F10 direkt feuern."),
    "btn.use_preset": "Dieses Schema übernehmen",
    "hotkeys.custom.heading": "Einzelne Aktionen",
    "hotkeys.custom.body": (
        "Neben einer Aktion auf Ändern klicken und die neue Kombination drücken "
        "– mit oder ohne Modifier. Buchstaben, Ziffern, F1–F24, Navigations- und "
        "Pfeiltasten, Ziffernblock, Pause und Rollen funktionieren."),
    "hotkeys.col.action": "Aktion",
    "hotkeys.col.combo": "Tastenkombination",
    "hotkeys.capture_limit": (
        "Eine Kombination, die eine andere Anwendung systemweit belegt, lässt sich "
        "hier nicht aufnehmen – Windows reicht den Tastendruck an diese Anwendung "
        "weiter, statt ihn hier ankommen zu lassen. Wähle eine Kombination, die "
        "kein anderes Programm nutzt."),
    "btn.change_key": "Ändern…",
    "capture.prompt": "Kombination drücken … (Esc)",
    "capture.unbindable": (
        "Diese Taste lässt sich nicht belegen – Buchstaben, Ziffern, F1–F24, "
        "Navigations- und Pfeiltasten, Ziffernblock, Pause oder Rollen "
        "verwenden."),
    "capture.invalid": "Keine verwendbare Kombination ({detail}).",
    "capture.collision": "Schon vergeben an „{action}“",
    "capture.toggle_pair": "Diese Kombination startet und stoppt jetzt die Aufnahme.",
    "hotkeys.mouse.title": "Tipp: Eine Maustaste als Hotkey verwenden",
    "hotkeys.mouse.body": (
        "Nutze Maustasten wie Vor-/Zurück-Tasten als Hotkey, indem du die "
        "Tastenkombination in deiner Maussoftware für die jeweilige Taste "
        "einstellst. Auch Mausgesten sind eine coole Möglichkeit, die "
        "Spracheingabe immer „zur Hand“ zu haben. Wenn du keine Maussoftware "
        "hast, kannst du das kostenlose Tool X-Mouse Button Control (XMBC) "
        "benutzen, um die Shortcuts für deine Maus einzustellen."),
    "hotkeys.mouse.link": "▸ README: Maustasten als Hotkeys verwenden",
    "url.mouse_hotkeys": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                          "main/README.de.md#maustasten-als-hotkeys"),
    "action.start_recording": "Aufnahme starten",
    "action.stop_recording_clipboard": "Stopp + einfügen (Zwischenablage)",
    "action.stop_recording_send": "Stopp + einfügen + Enter (senden)",
    "action.stop_recording_no_insert": "Stopp + nur transkribieren (später einfügen)",
    "action.stop_recording_keyboard": "Stopp + einfügen (simuliertes Tippen)",
    "action.cancel_recording": "Aufnahme abbrechen",
    "action.pause_recording": "Aufnahme pausieren / fortsetzen",
    "action.retry_last_failed": "Letzte Transkription wiederholen",
    "action.switch_api": "Nächste Engine",
    "action.select_engine_elevenlabs": "Engine: ElevenLabs Scribe v3",
    "action.select_engine_soniox_live": "Engine: Soniox Live v6",
    "action.select_engine_soniox": "Engine: Soniox v6",
    "action.select_engine_groq_large": "Engine: Groq Whisper Large v3",
    "action.select_engine_groq": "Engine: Groq Whisper Turbo v3",
    "action.open_history": "History-Ordner öffnen",
    "action.open_settings": "Einstellungen öffnen (Zahnrad)",
    "action.test_transcription": "Selbsttest (mitgeliefertes Test-Audio)",
    "action.exit_program": "Thoughtborne beenden",

    # ---- behavior tab ----
    "behavior.tab": "Start & Fenster",
    "behavior.engine.heading": "Engine beim Start",
    "behavior.engine.body": (
        "Wie Thoughtborne beim Start seine Engine wählt – zwei Modi zur Wahl. "
        "Entweder mit der Engine starten, auf die du zuletzt gewechselt hast "
        "(Thoughtborne merkt sie sich), oder immer mit einer festen Engine starten, "
        "egal was du beim Diktieren umschaltest. In beiden Fällen kannst du im "
        "laufenden Betrieb jederzeit wechseln: mit der Tastenkombination, die unter "
        "jeder Engine steht, oder Schritt für Schritt mit der Taste „Nächste Engine“ "
        "(standardmäßig Ctrl+Alt+L). Die Engines unterscheiden sich in Qualität und "
        "Tempo; Details in der Modell-Aufstellung im README."),
    "behavior.engine.mode.remember": "Mit der zuletzt gewählten Engine starten",
    "behavior.engine.mode.fixed": "Immer starten mit:",
    "behavior.engine.remember.current": "Zurzeit gemerkt: {engine}",
    "behavior.engine.remember.none": (
        "Noch kein Wechsel gemerkt – startet auf dem Standard ({engine}) oder auf "
        "der nächsten Engine mit Key"),
    "engine.desc.elevenlabs": "hervorragende Qualität, schnell",
    "engine.desc.soniox-live": "sehr gute Qualität, sofort fertig",
    "engine.desc.soniox": "hervorragende Qualität, braucht länger",
    "engine.desc.groq-large": "gute Qualität, schnell, kostenlos",
    "engine.desc.groq": "ordentliche Qualität, am schnellsten, kostenlos",
    "behavior.notices.heading": "Hinweise",
    "behavior.notices.mic": "Drei kurze Töne, wenn vom Mikrofon nichts kommt",
    "behavior.notices.mic.note": (
        "Wenn rund zehn Sekunden ab Beginn nichts ankommt oder das Mikrofon wegfällt."),
    "behavior.notices.release": "Beim Start prüfen, ob es eine neuere Version gibt",
    "behavior.notices.release.note": (
        "Fragt GitHub und sagt dir in der Konsole Bescheid. Lädt und installiert nichts."),
    "behavior.autostart.heading": "Mit Windows starten",
    "behavior.autostart.body": (
        "Damit Thoughtborne bei jeder Windows-Anmeldung von selbst startet: Win+R "
        "drücken, shell:programs eingeben und Enter drücken. In dem Ordner, der sich "
        "öffnet, den Eintrag „Thoughtborne“ kopieren und in den Unterordner "
        "„Autostart“ einfügen (kopieren, nicht verschieben, sonst fehlt er im "
        "Startmenü). Zum Abschalten die Kopie in „Autostart“ wieder löschen."),
    "behavior.autostart.body2": (
        "So gestartet läuft Thoughtborne ohne Administratorrechte. Für Admin-Fenster "
        "beende es und starte es als Administrator neu; wie das geht, steht weiter "
        "unten bei „In Admin-Fenster diktieren“. Ist beim Eintrag dauerhaft „Als "
        "Administrator ausführen“ angehakt, nimm den Haken in der Kopie heraus "
        "(Rechtsklick, „Eigenschaften“, „Erweitert“), sonst startet Windows sie bei "
        "der Anmeldung womöglich nicht."),
    "behavior.autostart.body3": (
        "Hast du Thoughtborne als Git-Clone statt mit dem Installer eingerichtet, "
        "gibt es noch keinen Eintrag „Thoughtborne“ zum Kopieren. Wie du eine "
        "Verknüpfung anlegst, steht im README im Tipp „per Tastatur starten“."),
    "behavior.autostart.link": "README – Der erste Start",
    "url.autostart": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                      "main/README.de.md#der-erste-start"),
    "behavior.tray.heading": "Konsole aus der Taskleiste (Tray)",
    "behavior.tray.body": (
        "Die Konsole ist ein Status-Monitor; Diktieren funktioniert auch bei "
        "verstecktem Fenster. Läuft die Konsole in Windows Terminal (dem Standard "
        "unter Windows 11), erledigen zwei von Terminals eigenen Einstellungen den "
        "Umzug in den Tray: Terminals Einstellungen öffnen (Ctrl + Komma), zur "
        "Seite „Darstellung“ wechseln und dort beide aktivieren – „Immer ein "
        "Symbol im Infobereich anzeigen“ und „Terminal bei Minimierung im "
        "Infobereich ausblenden“."),
    "behavior.tray.body2": (
        "Minimieren schickt das Fenster dann in den Tray; ein Klick aufs Tray-Icon "
        "holt es zurück (neue Tray-Icons parkt Windows zunächst hinter dem "
        "^-Ausklappmenü – das Icon einmal in den sichtbaren Bereich ziehen)."),
    "behavior.tray.body3": (
        "Zwei ehrliche Grenzen: Beide Schalter wirken auf jedes "
        "Windows-Terminal-Fenster, und unter dem alten Windows-Konsolenfenster "
        "(conhost) gibt es sie nicht. Läuft Thoughtborne noch dort, mach Windows "
        "Terminal zur standardmäßigen Terminalanwendung (in Terminals "
        "Einstellungen unter „Starten“); das sieht ohnehin hübscher aus. "
        "Thoughtborne ändert Terminals Einstellungen bewusst nicht selbst; der "
        "Button unten führt nur hin."),
    "btn.open_terminal": "Windows Terminal öffnen",
    "behavior.tray.no_wt": (
        "Windows Terminal wurde auf diesem System nicht gefunden – der Tray-Weg "
        "braucht es (kostenlos im Microsoft Store)."),
    "behavior.admin.heading": "In Admin-Fenster diktieren",
    "behavior.admin.body": (
        "Hotkeys und Text-Einfügung erreichen kein Fenster, das als Administrator "
        "läuft; Windows blockiert dort Eingaben von nicht-erhöhten Prozessen. Die "
        "Lösung: Thoughtborne selbst erhöht starten. Dazu im Startmenü "
        "Thoughtborne rechtsklicken und „Als Administrator ausführen“ wählen. "
        "Details stehen im README unter Troubleshooting."),
    "behavior.admin.link": "README – Troubleshooting",
    "url.admin_recipe": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                         "main/README.de.md#troubleshooting"),

    # ---- machine room tab ----
    "machine.tab": "Maschinenraum",
    "machine.install.heading": "Diese Installation",
    "machine.version.body": "Hier läuft Thoughtborne {version}.",
    "machine.folder.body": (
        "Thoughtborne liegt in einem einzigen Ordner – das Programm selbst, deine "
        "zwei Einstellungsdateien, das Log und jede Aufnahme unter history/:"),
    "btn.open_folder": "Ordner öffnen",
    "machine.files.heading": "Deine zwei Einstellungsdateien",
    "machine.files.body": (
        "Deine Einstellungen liegen in zwei Dateien. In der .env stehen deine "
        "API-Keys; nur aus dieser Datei liest Thoughtborne sie. In der "
        "personal_settings.json steht alles andere: Hotkeys, Push-to-talk, "
        "Erkennungs-Vokabular, Soniox-Endpointing, die Engine beim Start, die "
        "Hinweise und die Sprache dieses Fensters. Dieses Fenster schreibt genau "
        "diese zwei Dateien; alle weiteren im Ordner gehören dem Programm."),
    "machine.files.body2": (
        "Beide lassen sich auch von Hand bearbeiten; die Kommentare in "
        ".env.example und personal_settings.example.json daneben erklären jede "
        "Einstellung. Eine Änderung greift beim nächsten Start."),
    "machine.vocab.heading": "Erkennungs-Vokabular",
    "machine.vocab.body": (
        "Wiederkehrende Eigennamen, Fachbegriffe oder Abkürzungen erkennen die "
        "Soniox-Engines und ElevenLabs Scribe zuverlässiger, wenn sie hinterlegt "
        "sind: dazu den Abschnitt „vocabulary“ in personal_settings.json "
        "bearbeiten. Scribe liest davon nur die Liste „terms“; die Groq-Engines "
        "ignorieren den Abschnitt."),
    "machine.reset.heading": "Auf Standard zurücksetzen",
    "machine.reset.body": (
        "Setzt die Einstellungen, die dieses Fenster schreibt, auf den "
        "Auslieferungszustand zurück: die Hotkeys, Push-to-talk, die Engine beim "
        "Start, die Hinweise (eingeschaltet) und die Sprache dieses Fensters. Deine "
        "API-Keys bleiben, und alles, was du selbst in die personal_settings.json "
        "geschrieben hast, bleibt auch – das Erkennungs-Vokabular, der "
        "Soniox-Endpointing-Block, die Trigger-Taste und die Zeitschwellen von "
        "Push-to-talk, deine eigenen Kommentare. Thoughtborne startet danach neu, "
        "damit die Standardwerte greifen."),
    "machine.reset.body2": (
        "Zwei Dinge passieren dabei nicht. Die Engine, zu der du zuletzt gewechselt "
        "hast, bleibt gemerkt – das ist eine Aufzeichnung dessen, was du getan hast, "
        "keine Einstellung. Und ein Löschen ist es nicht: Wer wirklich bei null "
        "anfangen will, beendet Thoughtborne und löscht .env und "
        "personal_settings.json im Ordner oben."),
    "btn.reset_defaults": "Zurücksetzen & neu starten",
    "machine.update.heading": "Aktualisieren",
    "machine.update.body": (
        "Es gibt kein Auto-Update: Thoughtborne lädt und installiert nie von selbst "
        "eine neue Version. Bei jedem Start fragt es GitHub nach der Nummer des "
        "neuesten Releases und sagt dir in der Konsole Bescheid, wenn deine Version "
        "älter ist. Abschalten kannst du das im Reiter „Start & Fenster“ unter "
        "„Hinweise“. Aktualisieren heißt, den Installationsbefehl noch einmal "
        "auszuführen. Auf thoughtborne.app steht immer der aktuelle Befehl."),
    "machine.update.body2": (
        "Ein Update ersetzt die Programmdateien und ergänzt neue; gelöscht wird "
        "nie. Deine .env, deine personal_settings.json, das Log und history/ "
        "bleiben unangetastet – ein Wert, den du im Programmcode geändert hast, ist "
        "danach aber weg. Die personal_settings.json ist die Datei, die bleibt."),
    "machine.update.link": "▸ thoughtborne.app – der aktuelle Befehl",
    "url.update": "https://thoughtborne.app/#installation",
    "machine.license.heading": "Lizenz",
    "machine.license.body": (
        "Thoughtborne ist Open Source unter der MIT-Lizenz: benutzen, ändern, "
        "weitergeben – ohne Gewährleistung."),
    "machine.license.link": "▸ MIT-Lizenz",
    "url.license": ("https://github.com/timwessels/thoughtborne-windows/blob/"
                    "main/LICENSE"),

    # ---- done / closing tab ----
    "done.tab": "So diktierst du",
    "done.heading.firstrun": "Fertig – so diktierst du",
    "done.heading.settings": "So diktierst du",
    "done.loop.body": (
        "In ein Textfeld klicken, {start} drücken, sprechen, dann {stop} drücken – "
        "das Transkript erscheint an der Eingabemarke. Das funktioniert in jeder "
        "Anwendung; die Konsole zeigt nur an, was gerade passiert."),
    "done.controls.body": (
        "{exit_key} beendet Thoughtborne. {settings_key} öffnet dieses "
        "Einstellungsfenster wieder, solange das Tool läuft."),
    "done.startkey.body": (
        "Um Thoughtborne per Tastendruck zu starten: im Startmenü den Eintrag "
        "Thoughtborne rechtsklicken → Eigenschaften → ins Feld „Tastenkombination“ "
        "klicken und eine freie Kombination drücken (z. B. Ctrl+Alt+1). Windows "
        "berücksichtigt sie nur bei Startmenü- und Desktop-Verknüpfungen."),
    "done.threewindow.body": (
        "Ein noch offenes schwarzes Setup-Fenster kannst du schließen – Thoughtborne "
        "läuft in seiner eigenen Konsole."),

    # ---- dialogs & warnings ----
    "dlg.nokey.title": "Kein API-Key",
    "dlg.nokey.body": (
        "Es ist kein API-Key eingetragen, und nach diesem Speichern ist keiner "
        "hinterlegt – ohne Key kann Thoughtborne nicht transkribieren. "
        "Deine Hotkeys und Einstellungen "
        "werden trotzdem gespeichert, und Thoughtborne startet neu, damit sie greifen "
        "– solange kein Key hinterlegt ist, öffnet sich diese Einrichtung danach "
        "wieder. Einen Key kannst du jederzeit ergänzen – öffne die Einstellungen "
        "aus dem laufenden Tool (standardmäßig mit Ctrl+Alt+G). Jetzt speichern "
        "und neu starten?"),
    "dlg.nokey.title_unreadable": "Key-Datei nicht lesbar",
    "dlg.nokey.body_unreadable": (
        "Es ist kein API-Key eingetragen, und die Datei .env im Thoughtborne-Ordner "
        "konnte nicht gelesen werden – steht ein Key darin, kann Thoughtborne ihn "
        "nicht nutzen. Das Speichern fasst die Datei nicht an: Eine nicht lesbare "
        "Datei wird nie überschrieben. Möglicherweise ist sie in einem anderen "
        "Programm geöffnet, das sie sperrt, oder nicht als UTF-8 gespeichert (etwa "
        "ANSI oder UTF-16) – schließe das andere Programm oder speichere die Datei "
        "erneut als UTF-8. Deine Hotkeys und Einstellungen werden trotzdem "
        "gespeichert, und Thoughtborne startet neu, damit sie greifen – solange die "
        "Datei nicht lesbar ist, öffnet sich diese Einrichtung danach wieder. Jetzt "
        "speichern und neu starten?"),
    "dlg.reset.title": "Auf Standard zurücksetzen",
    "dlg.reset.body": (
        "Hotkeys, Push-to-talk, die Engine beim Start, die Hinweise (eingeschaltet) "
        "und die Sprache dieses Fensters gehen zurück auf den Auslieferungszustand. "
        "Deine API-Keys bleiben unangetastet, und ebenso alles, was du selbst in die "
        "personal_settings.json geschrieben hast – das Erkennungs-Vokabular, der "
        "Soniox-Endpointing-Block, die Trigger-Taste und die Zeitschwellen von "
        "Push-to-talk, deine eigenen Kommentare. Was in diesem Fenster eingetragen "
        "und noch nicht gespeichert ist, geht dabei verloren. Thoughtborne startet "
        "gleich danach neu. Jetzt zurücksetzen?"),
    "dlg.reset.body_corrupt": (
        "Die personal_settings.json lässt sich gerade nicht lesen – sie ist kein "
        "gültiges JSON oder nicht als UTF-8 gespeichert. Das Zurücksetzen benennt "
        "sie zuerst in eine Datei personal_settings.backup-….json im selben Ordner "
        "um und schreibt dann eine saubere Datei – alles von Hand Geschriebene "
        "darin (Vokabular, Endpointing, deine eigenen Kommentare) bleibt in diesem "
        "Backup erhalten. Deine API-Keys bleiben in beiden Fällen unangetastet. "
        "Thoughtborne startet gleich danach neu. Jetzt zurücksetzen?"),
    "dlg.savefail.title": "Speichern fehlgeschlagen",
    "dlg.savefail.body": (
        "Die Einstellungen konnten nicht gespeichert werden. Jede Datei wird atomar "
        "geschrieben – erst im Ganzen ersetzt –, sodass keine halb geschrieben oder "
        "beschädigt zurückbleibt; möglicherweise ist eine Datei gesperrt oder nicht "
        "lesbar. Das technische Detail:"),
    "dlg.readfail.title": "Datei nicht lesbar",
    "dlg.readfail.body": (
        "Die Datei {file} konnte nicht gelesen werden, deshalb wurde nichts "
        "geändert – eine nicht lesbare Datei wird nie überschrieben, alles darin ist "
        "also noch da. Möglicherweise ist sie in einem anderen Programm geöffnet, das "
        "sie sperrt, oder in einer anderen Kodierung als UTF-8 gespeichert (etwa ANSI, "
        "nach einer Bearbeitung in einem älteren Editor). Schließe das andere Programm "
        "oder speichere die Datei erneut als UTF-8, dann versuch es noch einmal. Das "
        "technische Detail:"),
    "dlg.loadfail.title": "Einstellungen nicht lesbar",
    "dlg.loadfail.body": (
        "Die gespeicherten Einstellungen konnten nicht gelesen werden – "
        "Thoughtborne startete mit den Standardwerten, und es wurde nichts "
        "geändert. Möglicherweise ist die Datei in einem anderen Programm geöffnet, "
        "das sie sperrt; Speichern bleibt blockiert, bis sie wieder lesbar ist. "
        "Das technische Detail:"),
    "dlg.startfail.title": "Start fehlgeschlagen",
    "dlg.startfail.body": (
        "Die Einstellungen wurden gespeichert, aber Thoughtborne ließ sich von "
        "hier nicht starten – bitte über Thoughtborne.bat starten."),
    "dlg.restarttimeout.title": "Nicht neu gestartet",
    "dlg.restarttimeout.body": (
        "Deine Einstellungen wurden gespeichert. Thoughtborne hat sich aber nicht "
        "innerhalb weniger Sekunden beendet und wurde deshalb nicht neu gestartet – "
        "die Änderungen gelten ab dem nächsten Start. Bitte beende oder starte es "
        "selbst neu (standardmäßig Strg+Alt+4 in seiner Konsole, oder das Fenster "
        "schließen)."),
    "dlg.restartfail.title": "Nicht neu gestartet",
    "dlg.restartfail.body": (
        "Deine Einstellungen wurden gespeichert, aber die Neustart-Anfrage konnte "
        "nicht geschrieben werden – Thoughtborne läuft unverändert weiter. Die "
        "Änderungen gelten ab dem nächsten Start; bitte starte es selbst neu."),
}

_TABLES = {"en": _EN, "de": _DE}


def available_languages() -> tuple:
    """The UI languages this module carries, DE first (the tool's own default)."""
    return ("de", "en")


def language_for_langid(langid: int) -> str:
    """'de' when a Windows LANGID's primary language (its low 10 bits) is German
    (0x07) -- every German display language counts, whatever the country --
    else 'en'."""
    return "de" if (langid & 0x3FF) == 0x07 else "en"


def _windows_ui_langid() -> int:
    """The user's Windows display language (GetUserDefaultUILanguage). Raises off
    Windows: ctypes has no WinDLL there."""
    import ctypes
    kernel32 = ctypes.WinDLL("kernel32")   # own instance: no restype on ctypes.windll
    kernel32.GetUserDefaultUILanguage.restype = ctypes.c_ushort
    return kernel32.GetUserDefaultUILanguage()


def default_ui_language() -> str:
    """The window language when no `ui.language` is stored (D-033). Any failure --
    off Windows always -- answers 'en'; the locale environment is never read, so a
    developer machine's LANG cannot flip the off-Windows ladder."""
    try:
        return language_for_langid(_windows_ui_langid())
    except Exception:
        return "en"


def t(key: str, lang: str = "de") -> str:
    """Look up `key` in `lang`, falling back to English, then to the key itself.

    The key-itself last resort means a mistyped or not-yet-translated key renders
    visibly (as its dotted name) instead of raising -- a missing string is never a
    crash. An unknown `lang` resolves against the English table."""
    table = _TABLES.get(lang, _EN)
    value = table.get(key)
    if value is not None:
        return value
    value = _EN.get(key)          # EN fallback
    if value is not None:
        return value
    return key                    # last resort: the visible key name
