<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/thoughtborne-pixel-lockup-dark.svg">
    <img src="assets/logo/thoughtborne-pixel-lockup.svg" alt="Thoughtborne" width="560">
  </picture>
</p>

# Thoughtborne

[![Tests](https://github.com/timwessels/thoughtborne-windows/actions/workflows/tests.yml/badge.svg)](https://github.com/timwessels/thoughtborne-windows/actions/workflows/tests.yml) [![CodeQL](https://github.com/timwessels/thoughtborne-windows/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/timwessels/thoughtborne-windows/actions/workflows/github-code-scanning/codeql) [![Latest release](https://img.shields.io/github/v/release/timwessels/thoughtborne-windows)](https://github.com/timwessels/thoughtborne-windows/releases) [![License: MIT](https://img.shields.io/github/license/timwessels/thoughtborne-windows)](LICENSE)

**[Deutsche Version](README.de.md)** · **Website: [thoughtborne.app](https://thoughtborne.app)**

Hotkey-driven voice-to-text for Windows. Press a hotkey, talk, press another — and the transcript lands at the cursor in whatever app is active, as if you had typed it. Optimized for German, built first and foremost for one job: talking to AI. It has been its maintainer's daily dictation tool since 2023, and two rules follow from that: a dictation is never lost, and the console only reports — it is not a window you operate.

The quality bar is simple: transcripts must be **good enough to send to an LLM unread** — no proofreading pass. Why the tool exists, what guides its decisions, and what it deliberately is not (a polished GUI product, a cross-platform app, a subscription service) is in [VISION.md](VISION.md). You bring your own API keys and pay per use — or take the free path (see [the model lineup](#the-model-lineup)).

<p align="center"><img src="docs/assets/screenshot-terminal.png" width="600" alt="Thoughtborne in the terminal: the ready screen with the four-engine model carousel and the key overview on top, below it a recording from the REC notice to the inserted-text confirmation."></p>

## The model lineup

Five transcription APIs, switchable at runtime: each has [a hotkey of its own](#hotkeys), and `Ctrl+Alt+L` steps to the next one. The lineup follows what tests best for German in hands-on use, re-evaluated every few months ([VISION.md](VISION.md)). The engines differ in quality, in speed, and in how the text reads: ElevenLabs Scribe and Soniox are the two most accurate, and in the maintainer's testing Scribe gave even better results than Soniox. Scribe is the faster of the two and tidies the text; Soniox takes longer and stays close to how you spoke. Soniox Live comes close and is ready the instant you stop, and the two free Groq engines are fast but make more mistakes ([different engines, different strengths](VISION.md#different-engines-different-strengths)). The table follows `Ctrl+Alt+L`'s cycle order; the free way in is Groq, and ElevenLabs comes with conditions of its own ([API keys](#api-keys)).

| API | In short | What it does | Speed | Key & cost |
|-----|----------|--------------|-------|------------|
| **ElevenLabs Scribe v3** | excellent quality · fast (default) | Sends the audio after you stop and transcribes the whole recording in one request. In the maintainer's testing it gave even better results than Soniox, and it is the one engine that tidies the text: fillers, false starts and repetitions are dropped, and the tone turns a little more formal (German "mal" becomes "einmal"). By default, ElevenLabs may use what you send it to train its models — see [API keys](#api-keys). | ~1–6 s (file upload) | ElevenLabs (plan or prepaid credit) |
| **Soniox Live v6** | very good quality · instant | Transcribes while you record — the transcript is ready the moment you stop, close to how you actually spoke (only the bare "ähm"/"äh" are filtered out); ideal for talking to AI. | ~0.5 s after stop | Soniox (prepaid) |
| **Soniox v6** | excellent quality · slower | Sends the audio after you stop and transcribes the whole recording in one pass — like Soniox Live, close to how you spoke (only the bare "ähm"/"äh" are filtered out); for when your own wording should stand and a wrong word costs more than the wait. | ~3–12 s (file upload + polling) | Soniox (prepaid) |
| **Groq Whisper Large v3** | good quality · fast · free | The more accurate of the two free options — the recommended way to try Thoughtborne without paying. | ~1 s | Groq (free tier) |
| **Groq Whisper Turbo v3** | decent quality · fastest · free | The fastest option, for quick notes — accuracy below the other four. | ~0.7 s | Groq (free tier) |

**The free path:** both Groq entries run on Groq's free tier (as of December 2026: per model, 10 requests/min, 100 requests/day, 1,800 audio-seconds/hour, 7,200 audio-seconds/day) — you can try Thoughtborne without paying anyone. Soniox has no free tier (as of July 2026): you top up a small prepaid balance and then pay as you go ([soniox.com/pricing](https://soniox.com/pricing)) — $0.12 per hour of audio for the real-time engine (Soniox Live), $0.10 for async file uploads (Soniox). ElevenLabs' list price for Scribe is $0.20 per hour of audio, plus $0.05 when vocabulary terms are sent along (as of November 2026, [elevenlabs.io/pricing/api](https://elevenlabs.io/pricing/api)). What Soniox costs stays small in practice: the maintainer dictates around 25 hours of audio a month (a six-month average), which comes to roughly $3 there; lighter regular use lands nearer a dollar. There is no subscription: a fraction of what subscription dictation tools charge (about $12–15 a month), and you pay only for what you actually use ([VISION.md](VISION.md)).

Engines, for the curious: `scribe_v3` (ElevenLabs Scribe v3) · `stt-rt-v6` (Soniox Live v6) · `stt-async-v6` (Soniox v6 — the file-upload engine) · `whisper-large-v3` (Groq Whisper Large v3) · `whisper-large-v3-turbo` (Groq Whisper Turbo v3).

## Requirements

- **Windows.** The tool is Windows-only by design (global hotkeys, audio capture, and text insertion are Win32); an earlier macOS variant exists, but it is archived and unmaintained (see [Project & links](#project--links)).
- **A microphone**, with Windows microphone access allowed (Settings > Privacy & security > Microphone).
- **At least one API key** — Groq (free), Soniox (prepaid) or ElevenLabs (plan or prepaid credit); see [API keys](#api-keys).
- **Internet.** Transcription runs through the APIs; the first start also downloads Python and the dependencies once.
- **No Python needed** on the standard path — uv downloads a suitable one automatically. (pip fallback: Python 3.11–3.12 or 3.13.1+, not 3.14.)

## Installation

<!-- quick-start (#51): guided installer -->

### Quick start

The quickest way in is the installer — it needs no git and no manually installed Python. Open any terminal and paste one line.

**PowerShell:**

```
irm https://github.com/timwessels/thoughtborne-windows/releases/latest/download/setup.ps1 | iex
```

**cmd** (works in PowerShell and cmd alike):

```
powershell -c "irm https://github.com/timwessels/thoughtborne-windows/releases/latest/download/setup.ps1 | iex"
```

Not sure which console is open? Use the cmd form — it runs in both.

The script installs [uv](https://docs.astral.sh/uv/) (a Python project manager) if it is missing, downloads Thoughtborne into `%LOCALAPPDATA%\Programs\Thoughtborne`, creates a **Thoughtborne** Start-menu entry, registers it under Settings > Installed apps, and starts the tool — which on a first install without a key opens the settings wizard, where you pick a provider and paste an API key. No administrator rights at any point. The script is open — [read it first](https://github.com/timwessels/thoughtborne-windows/blob/main/setup.ps1) if you like.

**Or: download and double-click.** Rather not paste a command? Download `thoughtborne.zip` from the [latest release](https://github.com/timwessels/thoughtborne-windows/releases/latest), right-click it in Explorer → **Extract all**, then double-click **`setup.bat`** in the extracted folder — the same setup runs from there. One security dialog appears (an unsigned file from the internet); its highlighted default button is **Cancel**, so don't just press Enter — click **Run** on purpose. The extracted files are only a carrier for `setup.bat`, which fetches the current release over the network — so this path needs internet too, and an offline attempt fails right here. Run *only* `setup.bat`: the folder also holds `Thoughtborne.bat`, and double-clicking that one from your Downloads folder would run a misplaced copy with its own `.env`, `history/`, and `.venv` (it warns you first, but the warning can be clicked past). Setup starts Thoughtborne for you when it finishes; from then on, the **Thoughtborne** Start-menu entry launches it.

**On a managed or corporate device**, a machine-wide group policy can override the script's execution-policy setting and block it. If the installer fails there, use one of the manual routes below, or ask your IT admin.

<details>
<summary><b>Smart App Control</b></summary>

**Smart App Control** can block unsigned install scripts — the ZIP route as much as the one-liner. Check under Windows Security > App & browser control > Smart App Control; if it is on, you can turn it off for the installation and back on afterwards (the latter only on Windows 11 24H2 or newer with the April 2026 updates or later, and only with optional diagnostic data switched on — otherwise it stays off until you reset or reinstall Windows).

</details>

**Updating.** Run the one-liner again, or `setup.bat` in the install folder — no manual download needed; your recordings, keys, and `personal_settings.json` are kept, code edits are not ([Updating](#updating)).

**Uninstalling.** Thoughtborne registers itself like any other program: **Settings > Installed apps > Thoughtborne > Uninstall**. That removes the program files, the Start-menu entry and, if you made one, its copy in the Startup folder. It keeps your recordings, transcripts, and API key — unless you tick the box offering to delete them too. No admin rights.

**Already using a git clone?** The installer puts a *separate* copy under `%LOCALAPPDATA%\Programs\Thoughtborne`, with its own `.env`, `history/`, and `.venv` — it does not touch your existing data, and your clone keeps working unchanged (keep updating it with `git pull`). To move over, copy `.env`, `personal_settings.json`, and `history/` into the new folder first.

**Prefer to set up Python yourself, or working from a git clone?** The routes below are the manual alternatives to the installer above — pick one. The commands work in PowerShell and cmd alike.

### Standard setup (uv)

Thoughtborne uses [uv](https://docs.astral.sh/uv/) as its Python project manager: uv downloads a suitable Python and all dependencies into a local `.venv` automatically — no pre-installed Python required.

1. **Install uv** (one-time):

   ```
   winget install --id=astral-sh.uv -e
   ```

   Then open a fresh terminal — a window that was already open does not see winget's PATH update (`Thoughtborne.bat` finds uv on its own either way).

   No winget? Use the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).

2. **Get the code:**

   ```
   git clone https://github.com/timwessels/thoughtborne-windows.git
   cd thoughtborne-windows
   ```

   Or download and unpack the source ZIP from GitHub (the green **Code** button — not the `thoughtborne.zip` release asset above); it unpacks as `thoughtborne-windows-main`, so adjust the `cd`.

3. **Set up API keys:** copy `.env.example` to `.env` and enter at least one key — where to get the keys is in [API keys](#api-keys). Or skip this step: on a first start without any key, [the settings app](#the-settings-app) opens and walks you through it.

   ```
   copy .env.example .env
   notepad .env
   ```

4. **Start:**

   ```
   uv run thoughtborne.py
   ```

   Or double-click `Thoughtborne.bat` — it starts the tool via uv and offers to install uv if it is missing. The first start downloads Python and the dependencies once; after that, uv keeps everything up to date automatically — even after a `git pull` with new dependencies, no manual steps are needed.

### Setup with an AI coding agent

Working with an AI coding agent (Claude Code, Cursor, Codex …)? Hand it the setup — [`llms-install.md`](llms-install.md) walks the agent through installation, API keys, and the self-test. In the cloned repo, just tell it:

```text
Read llms-install.md and guide me through the setup. Ask before running commands.
```

`llms-install.md` is ordinary, human-readable Markdown — feel free to read it yourself.

### Classic pip + venv (fallback)

Without uv, the classic way still works. Important: **Python 3.11–3.12 or 3.13.1+, not 3.14** — PyAudio ships no pre-built wheels for 3.14 yet, so installation fails there with a build error.

```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python thoughtborne.py
```

## Updating

There is no auto-update: Thoughtborne never downloads or installs a new version by itself. Each time it starts, it asks GitHub for the number of the latest release and tells you in the console if yours is older. The request contains no key, no recording and nothing about your use; as with any web request, GitHub sees your IP address. To switch it off, clear its checkbox in the settings app (`Ctrl+Alt+G`), under *Notices* on the **Startup & windows** tab, or set `check` to `false` in the `updates` block of `personal_settings.json`.

Updating *is* the install command again — the same one-liner as under [Quick start](#quick-start), or a double-click on `setup.bat` in the install folder. Either way the script fetches the current release itself; nothing has to be downloaded by hand. On a git clone, `git pull` is the update — uv re-syncs the dependencies on the next start.

**Your two files survive everything; code edits do not.** `.env` (your keys) and `personal_settings.json` (vocabulary, hotkeys, push-to-talk, startup engine, microphone tones, update check) are never overwritten, and neither are `history/`, `runtime_state.json`, or `thoughtborne.log`. Everything else is program code and gets replaced — so a value you changed in `config.py` is gone after an update. Whatever you want to keep belongs in `personal_settings.json` (see [Customization](#customization)). The one exception: if you dictate in languages other than German and English, set them in `DICTATION_LANGUAGES` in `config.py`, and again after an update.

An update replaces the files the new release carries and adds the ones it gained; it never deletes. A file an older release left behind stays in the folder — dead weight, nothing that gets in the way.

**Installed somewhere other than the default folder?** Setup updates the installation it set up last, wherever that is. With the variable `THOUGHTBORNE_INSTALL_DIR` you choose the folder yourself. Open PowerShell, enter this line with your own path, and run the one-liner from [Quick start](#quick-start) in the same window:

```
$env:THOUGHTBORNE_INSTALL_DIR = 'D:\Tools\Thoughtborne'
```

After that, updates go to this folder, and the Start menu starts the installation there. If you made a copy in the Startup folder, it still starts the old installation after a change of folder. Replace it with a new copy then. Setup does not move keys, settings or recordings from one folder to another. You need the line in these cases:

- You are installing into a folder of your own for the first time.
- You are updating from version 1.3.0 or older. Those versions did not check where your installation is. Without the variable, an update created a second, empty installation in the default folder, even when you double-clicked `setup.bat` in your own folder.
- You have moved your folder, uninstalled Thoughtborne or reinstalled Windows. Setup then no longer finds the folder by itself.
- You want to change to another folder. For the default folder, enter `"$env:LOCALAPPDATA\Programs\Thoughtborne"` as the path, with the double quotes.

If your keys, settings and recordings seemed to be gone after an earlier update, they are still in your own folder, and the line above takes you back to it. Anything you dictated with the second installation is in `%LOCALAPPDATA%\Programs\Thoughtborne`, in the folder `history`. Look there before you delete the second installation. To delete it, remove its folder in Explorer, not through Installed apps: that entry now belongs to your own folder.

## The settings app

Configuration has a graphical front door: a small settings app — one window that doubles as the first-run wizard and the everyday settings dialog, in German or English (switchable in the header). On a first start without any API key, Thoughtborne opens it automatically and walks you through its pages — transcription provider & API key (with a live "Test key" check), hotkeys (push-to-talk on or off, two one-click preset schemes, or capture any combo per action), startup & windows (the engine at startup, the notices about a silent microphone and a newer version, and pointers for starting with Windows, for the tray and for admin windows), machine room (this installation: version, install folder, your two files, updating, license, and one control that resets the settings to the shipped defaults — your API keys and everything you hand-wrote in `personal_settings.json` stay). Later, once a key is stored, open the same window any time from the running tool with **`Ctrl+Alt+G`** — it is part of Thoughtborne, not a separate program. Saving reads **Save & restart**: it saves, restarts the tool for you, and the changes take effect right away — no need to remember to restart it yourself (a recording in progress is saved first and can be re-transcribed with the retry hotkey after the restart). That holds without a key too — the tool comes back and opens this window again until a key is entered. If the tool doesn't close in a few seconds it says so and leaves it running untouched; it never force-closes anything.

<p align="center"><img src="assets/screenshots/settings-provider.png" width="520" alt="The settings app on its Provider &amp; API key tab: first an explanation of what an API key is, then a card for Groq — the free lane — with a masked key field and Show and Test key buttons, and below it a card for Soniox, the quality lane."></p>

The app writes the same two files you could edit by hand — `.env` (the keys) and `personal_settings.json` (hotkeys, startup engine, push-to-talk, notices) — and edits them surgically: hand-maintained content such as your recognition vocabulary and every comment stay untouched, and hotkeys are stored only where they differ from the defaults. A running Thoughtborne picks changes up on its next start (no live reload). Everything the app does remains hand-editable — it is a front end for the files below, not a replacement (see [Customization](#customization)).

## API keys

The keys are your own — you sign up directly with the providers. Audio goes to the transcription API you chose, and nowhere beyond that; recordings and transcripts are archived locally, nowhere else. Every integrated API must offer at least an opt-out from training on user data ([VISION.md](VISION.md)). At least one key is needed to transcribe — without any, the tool still starts and opens the settings window so you can enter one.

**Groq** (free): sign up at [console.groq.com](https://console.groq.com) → API Keys page ([console.groq.com/keys](https://console.groq.com/keys)) → create a key and copy it immediately (it is shown only once) → put it into the `GROQ_API_KEY=` line of `.env`.

**Soniox** (prepaid): sign up at [soniox.com](https://soniox.com) → in the console ([console.soniox.com](https://console.soniox.com)), top up a small prepaid balance (required before the API works) → create and copy a key → put it into the `SONIOX_API_KEY=` line of `.env`.

**ElevenLabs** (plan or prepaid credit): sign up at [elevenlabs.io](https://elevenlabs.io) → API keys page ([elevenlabs.io/app/developers/api-keys](https://elevenlabs.io/app/developers/api-keys)) → create and copy a key (if you restrict what it may do, it still needs speech to text) → put it into the `ELEVENLABS_API_KEY=` line of `.env`. Two things to know before your first dictation:

- **Switch off model training.** By default, ElevenLabs may use what you send it to train its models (enterprise accounts are excluded). In the ElevenLabs web app, click your profile icon in the top right → **Terms and privacy** → **Data use**, turn off **Improve the models for everyone** and click **Update your choice** ([ElevenLabs' own instructions](https://elevenlabs.io/docs/help-center/legal/is-my-data-used-to-improve-eleven-labs-ai-models)). The opt-out does not cover anything sent before it, so set it first. Thoughtborne can neither set nor check this switch.
- **What is deleted, and what is not known.** Shortly after each dictation, Thoughtborne asks ElevenLabs to delete the stored transcript. That request is sent once and not repeated: a copy can stay behind when the request fails, when a dictation runs into the tool's time limit or is still being transcribed as the tool closes, or when the tool is cut off right after a dictation instead of ending normally, for example because its console window is closed. ElevenLabs' documentation does not say whether the uploaded audio goes with it, and it names no retention period. Zero-retention mode and EU data residency are reserved for enterprise customers; according to ElevenLabs' privacy policy, personal information is transferred to the United States for storage.

Only a Groq key? Nothing to configure: startup automatically skips the engines it has no key for, greys them out in the engine lineup, and starts on the first one that has a key. To pin the start to Groq, put `"api": "groq-large"` in the `defaults` block of `personal_settings.json` (below) — that is the one place that counts as *configured*, so it also outranks the engine Thoughtborne remembers from your last switch; `DEFAULT_API = "groq-large"` in `config.py` works too, but a remembered engine takes precedence over it.

## First run

Start the tool — from the **Thoughtborne** Start-menu entry (if you used the installer), by double-clicking `Thoughtborne.bat`, or with `uv run thoughtborne.py`. A console window opens with a startup banner showing the active API and the hotkey list; details go to `thoughtborne.log`.

<details>
<summary><b>Tip — launch it from the keyboard</b></summary>

If you installed with the one-liner or ZIP, the **Thoughtborne** entry is already in the Start menu — to start it with a key press, right-click it → **Properties** → click the **Shortcut key** field and press a free combo (`Ctrl+Alt+1` is free; none of the in-app hotkeys use it), and one press starts the tool. On a git clone there is no Start-menu entry yet: make a Windows shortcut to `Thoughtborne.bat`, keep it in the Start menu or on the Desktop (Windows honors shortcut keys only there), and give it the same shortcut key. Point that shortcut at `C:\Windows\System32\cmd.exe /c "C:\path\to\Thoughtborne.bat"` rather than the `.bat` directly — it starts identically, but the entry then also offers *Run as administrator* on right-click, which a shortcut pointing straight at a `.bat` never gets (the installer's own entry already uses this form). See the admin-window note under Troubleshooting.

</details>

<details>
<summary><b>Tip — start it with Windows</b></summary>

Press `Win+R`, type `shell:programs` and press Enter. In the folder that opens, copy the **Thoughtborne** entry and paste it into the **Startup** subfolder. Copy it rather than moving it, so the Start menu keeps its entry. From then on, Thoughtborne starts each time you sign in to Windows. To turn that off, delete the copy in **Startup**.

On a git clone, there is no **Thoughtborne** entry to copy yet. Make a shortcut first, as described in the tip above, and copy that one into **Startup**.

Started this way, Thoughtborne runs without administrator rights. To dictate into admin windows, close it and start it again as administrator, as described under [Troubleshooting](#troubleshooting). If the entry is set to always *Run as administrator*, clear that checkbox in the copy (right-click → **Properties** → **Advanced**); otherwise Windows may not start it at sign-in.

</details>

Then dictate:

1. Focus any text field (plain Notepad works well).
2. Press `Ctrl+Alt+W` and say a sentence — the console confirms that the recording is running.
3. Press `Ctrl+Alt+A` — the transcript appears at the cursor.

**Self-test:** `Ctrl+Alt+T` transcribes the bundled `test_audio.mp3` through the active API and inserts the result at the cursor (focus a text field first) — the quickest way to check that everything works.

Your data stays with you: every dictation is kept in one `history/` folder in the project directory — recordings as MP3 in `history/audio/`, transcripts in `history/transcripts/`, paired by timestamp. Each filename also carries an engine token — `Scribe-v3`, `SonLive-v6`, `Son-v6`, `GWhisperTur-v3`, or `GWhisperLar-v3` — naming the engine that produced that transcript (recordings that never got transcribed keep the bare timestamp name; files from before a model switch keep the token they were written with, such as `-v5`). The startup banner shows the path and `Ctrl+Alt+6` opens the folder; updating from an older version migrates the previous `voice_archive/` and `text_archive/` folders into it automatically on first start. If a transcription fails, `Ctrl+Alt+R` retries it from the archived recording, using your selected engine when it can re-read a file — so switching engine with `Ctrl+Alt+L` and retrying routes around a temporarily broken API. An untranscribed recording is offered just once — on the next start after it happened; after that it stays retryable with `Ctrl+Alt+R` without reminding you again. If a transcription comes back empty with nothing having gone wrong, the recording simply held no speech: it's kept in `history/` and the tool says so, rather than offering a pointless retry.

`thoughtborne.log` is a local debug log. It records what the tool did, not what you dictated: dictated text, clipboard content and window titles are not in it. It is not anonymous, though: it names times, the programs involved, your microphone and file paths that can contain your Windows user name. A warning sometimes also contains a value from your settings, such as a term from the vocabulary. So give it a quick look before you hand it to anyone. The clipboard insert paths (`Ctrl+Alt+A` and `Ctrl+Alt+D`) put the transcript through the Windows clipboard, so it also turns up in Clipboard history and in cloud clipboard sync if you have those switched on. Whatever was on the clipboard before is put back afterwards — but only if it was text; an image or a list of files is not restored.

`Ctrl+Alt+4` exits the tool.

## Hotkeys

| Hotkey | Action |
|--------|--------|
| `Ctrl+Alt+W` | Start recording (works while a previous recording is still transcribing) |
| `Ctrl+Alt+A` | Stop + insert at the cursor (clipboard paste — faster) |
| `Ctrl+Alt+D` | Stop + insert + press Enter (one-press send, for chats) |
| `Ctrl+Alt+Y` | Stop + transcribe only — insert later with `A` or `H` |
| `Ctrl+Alt+H` | Stop + insert at the cursor (simulated typing) |
| `Ctrl+Alt+X` | Cancel the recording (nothing is inserted) |
| `Ctrl+Alt+P` | Pause the recording, press again to resume (nothing said in between is recorded) |
| `Ctrl+Alt+R` | Transcribe the last recording again with the current engine (a failed one comes first) |
| `Ctrl+Alt+L` | Step to the next engine, in the order of the five rows below; engines without a key are skipped |
| `Ctrl+Alt+Shift+1` | Select ElevenLabs Scribe v3 |
| `Ctrl+Alt+Shift+2` | Select Soniox Live v6 |
| `Ctrl+Alt+Shift+3` | Select Soniox v6 |
| `Ctrl+Alt+Shift+4` | Select Groq Whisper Large v3 |
| `Ctrl+Alt+Shift+5` | Select Groq Whisper Turbo v3 |
| `Ctrl+Alt+6` | Open the recordings & transcripts folder (`history/`) in Explorer |
| `Ctrl+Alt+G` | Open the settings app (G as in gear) |
| `Ctrl+Alt+T` | Self-test: transcribe the bundled `test_audio.mp3` |
| `Ctrl+Alt+4` | Exit |

Transcripts are always inserted in recording order, even when several recordings are processing in parallel.

**Pausing a recording.** `Ctrl+Alt+P` pauses the running recording and resumes it, and `Ctrl+Alt+W` resumes a paused recording as well (unless you made the start key a toggle, where its second press stops and delivers as always). What you say during the pause is not recorded, and the result is still one recording with one transcript. The stop keys and cancel work from a pause as they do while recording, so a stop delivers everything said before the pause. The microphone stays open while paused: Windows keeps showing it as in use, and a Bluetooth headset stays in its headset mode. The console prints a `PAUSED` strip when the pause begins. A start press after a forgotten pause continues the old recording instead of beginning a new one. With Soniox Live, the first pause ends the live session, and that recording's text then comes from the saved audio through the Soniox file engine, a few seconds later instead of at once.

**Selecting an engine without looking.** `Ctrl+Alt+Shift+1` to `5` always select the same engine, whichever is active, and the console and the settings app show the combination next to each engine. If the selection is not possible, for example because the API key is missing, you hear one longer, low tone and the previous engine stays. A key that is there but wrong only shows at the next dictation. There is no tone either if another program holds the combination, because then the key press never reaches Thoughtborne; the console names such combinations at startup (see [Troubleshooting](#troubleshooting)). The engine selected when you stop transcribes the whole recording, even if you switched in the middle of it. Don't let go of Shift too early: `Ctrl+Alt+4` exits Thoughtborne.

**Three short tones mean that the microphone delivers nothing.** Either about ten seconds of recording have brought no sound at all and the recording goes on, or the microphone is lost and the recording has ended; the console says which. To switch the tones off, clear their checkbox in the settings app (`Ctrl+Alt+G`), under *Notices* on the **Startup & windows** tab, or set `microphone_alarm` to `false` in the `sounds` block of `personal_settings.json`.

**The typing insert has a length cap.** `Ctrl+Alt+H` inserts by simulating keystrokes — the fallback for apps that block a paste. Windows silently drops most of a very long simulated-typing burst once the target app can't keep up, so this path is deliberately capped at **4,000 characters** (about seven minutes of continuous dictation). Past the cap the typed text ends with a short bracketed note, and nothing is lost: the full transcript stays in `history/` and can be inserted in one piece with the clipboard hotkey (`Ctrl+Alt+A`). The clipboard paths (`A`/`D`) are not affected.

## Customization

Most of what follows is also available graphically in [the settings app](#the-settings-app) — it writes the very same files described below, so you can mix the two freely.

**Recognition vocabulary** (recommended): copy `personal_settings.example.json` to `personal_settings.json` and fill the `vocabulary` block with your names, project terms, and frequent foreign words — they are passed to the speech model as context and noticeably improve recognition. Soniox Live and Soniox use the whole block. ElevenLabs Scribe gets the `terms` list only, within ElevenLabs' limits (at most 1,000 terms, each up to 50 characters and five words, none containing `<`, `>`, `{`, `}`, `[`, `]` or a backslash): a term outside them is left out with a warning at startup, and the dictation goes through. ElevenLabs adds a surcharge when terms are sent ($0.05 per hour of audio, as of November 2026). The Groq APIs ignore the vocabulary. The example ships placeholder terms ("Project Name", "Acronym", …) — replace them all and delete what you don't need, or the copy hands the placeholders to the speech model as real vocabulary. Without the file, the tool simply runs unpersonalized.

```
copy personal_settings.example.json personal_settings.json
```

**Push-to-talk (optional):** a second way to dictate, for quick short bursts. Tap **Left-Ctrl**, release, then right away **press and hold** Left-Ctrl — recording runs as long as you hold it, and releasing inserts the transcript at the cursor (just like the hotkeys). It is **off by default**; switch it on in the settings app (`Ctrl+Alt+G`) on the **Hotkeys** tab, where the gesture is explained, or set `enabled` in the `push_to_talk` block of `personal_settings.json`. Because Ctrl is the trigger, a mandatory AltGr filter makes sure German QWERTZ characters (`@ \ { } [ ] | € ~`) never set it off — AltGr is `Ctrl+Alt`, and the gesture only counts a *bare* Ctrl (no Alt, no other key down), so `Ctrl+C` → `Ctrl+V` and every other Ctrl combo are left alone too. Configurable in the same block: the trigger key (`lctrl`, `rctrl`, or `lalt`), the insert path (`clipboard` like `A` is the default; `type` like `H` is the fallback for apps that block paste; also `send` like `D` or `no_insert`), and the three timing thresholds. **JetBrains IDEs:** double-Ctrl is the IDE's "Run Anything" shortcut, so it collides when an IntelliJ-family IDE has focus — *enable* the "Disable double modifier key shortcuts" option in the IDE's Advanced Settings to switch that collision off. Note: as with all the hotkeys, push-to-talk cannot reach a window running elevated (as administrator) — Windows blocks input there for non-elevated processes. This is the same limitation the existing hotkeys have, not a new restriction.

**Soniox Live endpointing (optional):** an off-by-default `soniox_endpointing` block in `personal_settings.json` fine-tunes when the Soniox Live engine considers a spoken sentence finished (endpoint detection) — for example, how long it waits through a pause before closing the sentence. The fields, their value ranges, and Soniox's documented starting point for dictation are explained in the block's comment in `personal_settings.example.json`; without the block, nothing is sent and Soniox's own defaults apply unchanged.

**Hotkeys & startup engine (optional):** the key combinations and the engine selected at startup can be overridden in `personal_settings.json` without touching code — a `hotkeys` block (a partial override keyed by action name) and a `defaults` block (`"api"`, one of the five engines). Bindable keys: letters, digits, F-keys `f1`–`f24`, the navigation cluster (`insert`, `delete`, `home`, `end`, `pageup`, `pagedown`), the arrow keys (`left`, `up`, `right`, `down`), the numpad (`num0`–`num9`, `numdecimal`, `numdivide`, `nummultiply`, `numsubtract`, `numadd`), `pause` and `scrolllock` — any of them bare (like `f9` or `pause`) or with `ctrl`/`alt`/`shift`/`win`. Two kinds of combination are the exception, because text input itself depends on them. Plain `ctrl+v` is the paste Thoughtborne sends to insert a transcript — a hotkey on it swallows the tool's own output. And `ctrl+alt` with `q`, `e`, `m`, `2`, `3`, `7`, `8`, `9` or `0` is what typing `@ € µ ² ³ { [ ] }` sends on German keyboards, because AltGr **is** Ctrl+Alt — a hotkey on one of them swallows that character in every application. Both kinds are rejected with a warning that names the mechanism, and the action keeps its default; everything else stays your call, a bare letter or a combo that shadows another program's shortcut included. `config.py` keeps the built-in defaults; a listed action or a valid `api` replaces it, and an unknown action, an unparseable combo, a collision (with one deliberate exception: the start combo may additionally sit on exactly one stop action — the toggle described below), or an unknown engine is ignored with a warning in `thoughtborne.log` so the tool always starts. The `personal_settings.example.json` comments list the valid action names and the format. Five things worth knowing about the special keys:

- Scroll Lock still toggles its lock state (and its keyboard LED) whenever it fires as a hotkey.
- Pause and Scroll Lock cannot combine with Ctrl — with Ctrl held, Windows delivers a different key code, so such a combo could never fire; it is rejected with a warning like any invalid entry.
- A numpad hotkey needs Num Lock on to fire; with Num Lock off the same physical keys send the navigation codes instead — Numpad-7 then triggers a hotkey bound to `home`.
- Shift does not go with the numpad digits or the decimal key: held Shift suspends Num Lock, so the key arrives as its navigation twin and the combo never fires — silently, since it registers like any other.
- Inside a Remote Desktop session, `Ctrl+Alt+Home`/`End`/`Pause` and `Ctrl+Alt` + Numpad-Plus/Minus are the RDP client's own shortcuts and won't reach the tool.

**One key to start and stop (optional):** bind the `start_recording` combo to exactly one of the four stop actions as well, and that key becomes a toggle — press once to start, press again to stop and deliver the way that stop action's own key would, press again for the next recording. This is the one duplicate the collision rule allows: the recording state decides which of the two actions fires, so nothing is lost silently.

```json
"hotkeys": { "start_recording": "pause", "stop_recording_clipboard": "pause" }
```

Listing only the stop half works too and makes the shipped start combo the toggle (`"stop_recording_clipboard": "ctrl+alt+w"`). Two consequences come with the design: the partner's own default combo (here `Ctrl+Alt+A`) becomes unbound, and that action no longer re-inserts the last transcript when you press it outside a recording — a press then always starts one. Re-inserting stays available on the remaining stop keys.

**The last engine is remembered (automatic):** independently of that block, Thoughtborne notes the engine you last selected by hotkey and opens on it the next time it starts — no setting needed. It keeps that one value in `runtime_state.json` beside the log: written by the tool itself, not a settings file, and safe to delete (it comes back with your next switch). Only a switch you make yourself is remembered; when startup skips an engine because its key is missing, that is an outage rather than a choice and is never recorded. A `defaults.api` you set stays in charge — a deliberate pin outranks the memory, which only fills the gap where nothing is configured. The settings app agrees with all of this. Its **Engine at startup** field offers two explicit modes: *start with the engine you last switched to* — the remembered one, shown read-only — or *always start with* one fixed engine, which writes a `defaults.api` pin that outranks the memory. A fixed engine then sticks across restarts even through a later switch by hotkey (the built-in default included); switching back to *last switched to* removes the pin. Leaving the field untouched changes nothing either way, whichever mode it is in.

<details>
<summary><b>Console out of the taskbar (optional)</b></summary>

Thoughtborne runs in a console window that sits in the taskbar like any other. To move it out of the way — still running, one click back — when that window runs in **Windows Terminal** (the default console host on current Windows 11), two of Terminal's own settings handle it, with no extra tool and no admin rights. Open Terminal's settings (`Ctrl+,`) and, under **Appearance**, turn both on:

- "Always display an icon in the notification area" (`alwaysShowNotificationIcon`) — keeps a permanent tray icon as the anchor: a single click restores the window, a right-click lists it.
- "Hide Terminal in the notification area when it is minimized" (`minimizeToNotificationArea`) — minimizing then sends the window to the tray (the notification area) instead of the taskbar: the taskbar button disappears and everything keeps running, dictation included (it is hotkey-driven and works with the window hidden).

One-time detail: Windows first tucks a new tray icon into the overflow flyout (the `^` chevron) — drag the Terminal icon out of it into the visible tray once so it stays reachable. Two honest limits: both settings are **global**, so they affect *every* Windows Terminal window (and minimizing always trays the whole window, never a single tab) — irrelevant if you don't otherwise use Terminal, a deliberate choice if you do; and the route needs Windows Terminal specifically — under the classic `conhost` host (older setups, or if you changed the default terminal) these toggles don't exist. On Windows 10, Terminal is installable and can be set as the default terminal. The GUI toggles are the clean way — no need to hand-edit Terminal's `settings.json`.

</details>

**Settings in `config.py`:** the configuration is deliberately plain constants with comments. The ones most users touch:

- `DEFAULT_API` — the API at startup when neither a `defaults` override nor a remembered engine applies (`"elevenlabs"`, `"soniox-live"`, `"soniox"`, `"groq-large"`, `"groq"`); overridable without editing code in the `defaults` block of `personal_settings.json` (above).
- `DICTATION_LANGUAGES` — the languages you dictate in, default `["de", "en"]`. There is nothing to switch between German and English. The artifact filters and tuning target German. The Groq engines detect the language themselves and do not read this value.
- `HOTKEYS` — the default key combinations. To change one, prefer the `hotkeys` block of `personal_settings.json` (above); `config.py` holds the defaults. Keys are letters, digits, F-keys, the navigation and arrow keys, the numpad, Pause and Scroll Lock — all with fixed key codes on every layout. Anything else (special characters like `#`, non-ASCII letters) is rejected with a warning in `thoughtborne.log` and the default stays.

More settings (parallel transcriptions, audio trimming, …) are documented as comments in `config.py` itself.

**Or tell your coding agent.** The project's configurability strategy is readable code rather than a sprawling settings surface ([VISION.md](VISION.md)): describe the change you want to your AI coding agent — [`AGENTS.md`](AGENTS.md) gives it the ground rules for working in this repo.

### Mouse buttons as hotkeys

Mouse buttons can drive Thoughtborne too — the route runs through your mouse software: on most mice, the manufacturer's software (often already installed, otherwise downloadable there) can assign a key combination to a button. Enter the Thoughtborne combination you want, and pressing that mouse button sends the combination — Thoughtborne picks it up like any normal hotkey.

Mouse gestures are another neat trick if your mouse software offers them: hold the button down and drag in a direction. That fits the whole of dictation onto a single button — the middle one, say: drag up starts the recording, drag left inserts, drag right inserts and presses Enter, drag down transcribes only (to insert later). Whether gestures are available depends on the software and the mouse model — Logitech's Options+ does them, for example.

No mouse software? The free [X-Mouse Button Control (XMBC)](https://www.highrez.co.uk/downloads/XMouseButtonControl.htm) assigns key combinations to the buttons of any mouse, whatever the make (no gesture support, though — button assignments only).

## Troubleshooting

**PyAudio installation fails (pip path).** PyAudio ships official Windows wheels for Python 3.11–3.13 — `pip install` needs no compiler there. A build error usually means Python 3.14: switch to 3.13 or use the uv path (uv picks a suitable Python automatically).

**The settings app won't open on Python 3.13.0.** That exact CPython patch has a bug that breaks tkinter inside a virtual environment on Windows, so the settings/onboarding window crashes on launch (`Can't find a usable init.tcl`) — the dictation tool itself is unaffected. Use Python 3.13.1 or newer, or any 3.11–3.12; every version except 3.13.0 is fine. The uv path already avoids this (it won't build a venv on 3.13.0); on the pip path, pick the interpreter yourself (e.g. `py -3.12 -m venv .venv`).

**`python` opens the Microsoft Store.** That is the Store alias stub on a machine without Python — use the `py` launcher (as in the pip commands above) or the uv path.

**`winget` not found.** Install uv via the [official installer instructions](https://docs.astral.sh/uv/getting-started/installation/), or use the pip path.

**The tool starts, but no audio / empty transcripts.** Check Windows microphone permission (Settings > Privacy & security > Microphone) and the default input device; `thoughtborne.log` records which input device was used.

**With a Bluetooth headset, the start of a dictation is cut off.** When a recording starts, a Bluetooth headset usually has to switch from music to call mode first, and until it has, its microphone delivers no sound. This can take a second or more, while the console already shows the recording as running. Thoughtborne cannot shorten the switch. Either wait a moment before you speak, or choose a USB or built-in microphone as the default input device in Windows (Settings > System > Sound) and use the headset only for listening.

**A hotkey does not register** (a `FAILED:` line in the startup log). Another program already owns that combination — global hotkeys are exclusive in Windows. Change the combo in the `hotkeys` block of `personal_settings.json` (`config.py` keeps the defaults) — see [Customization](#customization).

**Insertion does nothing in one specific window.** The target app runs elevated (as administrator), and Windows' User Interface Privilege Isolation (UIPI) blocks synthesized input from a non-elevated process — the transcript is produced but never lands, so the dictation seems to vanish. To dictate into admin windows, start Thoughtborne itself elevated: right-click `Thoughtborne.bat` in Explorer — or the **Thoughtborne** Start-menu entry (the installer creates it in the `cmd.exe /c` form, so *Run as administrator* is offered on right-click; a shortcut you made yourself needs that same form — see the launch tip) — and choose *Run as administrator*; the UAC prompt names *Windows Command Processor* because Windows runs batch files through `cmd.exe`. Only one instance can run at a time — global hotkeys are exclusive in Windows. If you start Thoughtborne while it is already running, the second window notices, shows a brief note, and closes itself; the running instance keeps the keys. So there is nothing to clean up before launching an elevated copy — but if you want the *elevated* one to hold the keys, close the running instance first (`Ctrl+Alt+4`), then start elevated.

**First start is very slow, or fails offline.** uv downloads Python and the dependencies once; it needs internet that one time.

**API errors.** Check the keys in `.env` and your internet connection; on the free tier, mind the [rate limits](#the-model-lineup).

## For developers

Thoughtborne is plain Python — a script you run, not a package you install — with eight runtime dependencies and no framework. The parts that can only be Windows talk to Win32 directly through `ctypes`: the global hotkeys in `hotkey_manager.py`, and the clipboard and synthesized keystrokes in `output_handler.py` (audio capture goes through PyAudio). Everything that does not have to be Windows is deliberately lifted out into small, pure-stdlib modules with a test driver each — `typed_cap.py`, `hotkey_parse.py`, `engine_memory.py`, `restart_signal.py`, `console_ui.py` — a convention of this repo rather than an accident, because that extraction is what makes a Windows-only tool verifiable from a Linux box. The five transcription engines sit behind one `AbstractTranscriber` interface in `transcriber.py`, built by a factory from an engine id; the settings app (`thoughtborne_settings.py`) is plain tkinter, no framework there either.

There is no pytest harness: verification is a ladder of 29 standalone test drivers that need neither Windows nor a test framework. `python3 run_tests.py` runs all of them in under a minute and prints one verdict line per driver, and [GitHub Actions](.github/workflows/tests.yml) runs that same command on every push and pull request (Python 3.11 and 3.12, under Xvfb so the display-gated settings checks really run rather than skipping). Above the ladder sit the two things it cannot reach: a [Windows-Sandbox harness](sandbox/README.md) that installs Thoughtborne into a throwaway VM and drives it as far as a real transcribing self-test, and hands-on checks for what only a real Windows desktop shows.

- [`DECISIONS.md`](DECISIONS.md) — the settled product decisions, consulted before any behavior change so a call already made is not silently reopened.
- [`RELEASING.md`](RELEASING.md) — the release ritual.
- [`AGENTS.md`](AGENTS.md) — the working rules for this repository, for humans and AI coding agents alike.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`SECURITY.md`](SECURITY.md) — how to open a pull request, and how to report something security-relevant privately.

Thoughtborne has been its maintainer's daily dictation tool since 2023, and it is built around the priorities of a daily user: transcripts good enough to send to an LLM unread, in German first; a dictation that is never lost — every recording is archived before it is transcribed, and a failed one is retried from the archive with `Ctrl+Alt+R`; hotkey-only operation, with the console as a status display rather than a control panel; always the best available model for German, re-evaluated every few months; and only providers that at least let you opt out of training on your data ([VISION.md](VISION.md)). The code is written with AI coding agents under the maintainer's direction — the commit trailers name them — and it is held to those priorities the way any contribution would be: by the decision log above and a test ladder that runs on every push.

## Project & links

- [thoughtborne.app](https://thoughtborne.app) — the project website.
- [VISION.md](VISION.md) — why the tool exists, the quality bar, what guides decisions.
- [CHANGELOG.md](CHANGELOG.md) — what changed, release by release.
- [LICENSE](LICENSE) — MIT.
- For AI coding agents: [AGENTS.md](AGENTS.md) (working in this repo) · [llms-install.md](llms-install.md) (guided setup).
- **macOS:** [thoughtborne-macos](https://github.com/timwessels/thoughtborne-macos) — an earlier macOS variant, archived and unmaintained. For a current Thoughtborne on macOS, the sensible route is to port today's Windows version rather than extend that code — the macOS repo already solves the macOS-specific layer (global hotkeys, audio capture, insertion at the cursor). Forks are welcome.

Issues and contributions are welcome — [`CONTRIBUTING.md`](CONTRIBUTING.md) says what helps, and anything security-relevant goes through [`SECURITY.md`](SECURITY.md) rather than the public tracker. Thoughtborne has been the maintainer's daily tool since 2023 and is actively maintained.
