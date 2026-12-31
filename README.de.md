<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/thoughtborne-pixel-lockup-dark.svg">
    <img src="assets/logo/thoughtborne-pixel-lockup.svg" alt="Thoughtborne" width="560">
  </picture>
</p>

# Thoughtborne

[![Tests](https://github.com/timwessels/thoughtborne-windows/actions/workflows/tests.yml/badge.svg)](https://github.com/timwessels/thoughtborne-windows/actions/workflows/tests.yml) [![CodeQL](https://github.com/timwessels/thoughtborne-windows/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/timwessels/thoughtborne-windows/actions/workflows/github-code-scanning/codeql) [![Latest release](https://img.shields.io/github/v/release/timwessels/thoughtborne-windows)](https://github.com/timwessels/thoughtborne-windows/releases) [![License: MIT](https://img.shields.io/github/license/timwessels/thoughtborne-windows)](LICENSE)

**[English version](README.md)** · **Website: [thoughtborne.app](https://thoughtborne.app)**

Hotkey-gesteuertes Voice-to-Text-Tool für Windows. Hotkey drücken, sprechen, zweiten Hotkey drücken — und das Transkript landet an der Cursor-Position in der gerade aktiven Anwendung, als wäre es getippt. Optimiert für Deutsch, gebaut zuallererst für einen Job: mit KI sprechen. Es ist seit 2023 das tägliche Diktierwerkzeug seines Maintainers, und daraus folgen zwei Regeln: Ein Diktat geht nie verloren, und die Konsole meldet nur — bedient wird sie nicht.

Der Qualitätsmaßstab ist einfach: Transkripte müssen **gut genug sein, um sie ungelesen an ein LLM zu schicken** — ohne Korrekturlese-Durchgang. Warum es das Tool gibt, was seine Entscheidungen leitet und was es bewusst nicht ist (kein poliertes GUI-Produkt, keine Cross-Platform-App, kein Abo-Dienst), steht in [VISION.md](VISION.md) (englisch). API-Keys bringt man selbst mit und zahlt nach Verbrauch — oder nimmt den kostenlosen Weg (siehe [Modell-Aufstellung](#die-modell-aufstellung)).

<p align="center"><img src="docs/assets/screenshot-terminal.png" width="600" alt="Thoughtborne im Terminal: oben die Bereitschaftsanzeige mit dem Modell-Karussell der vier Engines und der Tastenübersicht, darunter eine Aufnahme vom REC-Hinweis bis zur Bestätigung des eingefügten Texts."></p>

## Die Modell-Aufstellung

Fünf Transkriptions-APIs, zur Laufzeit umschaltbar: Jede hat [ihren eigenen Hotkey](#hotkeys), und `Ctrl+Alt+L` schaltet zur nächsten weiter. Die Aufstellung folgt dem, was im praktischen Einsatz für Deutsch am besten abschneidet, alle paar Monate neu bewertet ([VISION.md](VISION.md)). Die Engines unterscheiden sich in Qualität, im Tempo und darin, wie der Text sich liest: ElevenLabs Scribe und Soniox sind die beiden genauesten, und in den Tests des Maintainers lieferte Scribe noch bessere Ergebnisse als Soniox. Scribe ist die schnellere der beiden und glättet den Text; Soniox braucht länger und bleibt nah am Gesprochenen. Soniox Live kommt nah heran und ist im Moment des Stopps fertig, und die beiden kostenlosen Groq-Engines sind schnell, machen aber mehr Fehler ([verschiedene Engines, verschiedene Stärken](VISION.md#different-engines-different-strengths)). Die Tabelle folgt der Reihenfolge von `Ctrl+Alt+L`; der kostenlose Einstieg ist Groq, und ElevenLabs bringt eigene Bedingungen mit ([API-Keys](#api-keys)).

| API | Kurz | Was sie tut | Geschwindigkeit | Key & Kosten |
|-----|------|-------------|-----------------|--------------|
| **ElevenLabs Scribe v3** | hervorragende Qualität · schnell (Default) | Schickt das Audio nach dem Stopp und transkribiert die ganze Aufnahme in einer Anfrage. In den Tests des Maintainers lieferte sie noch bessere Ergebnisse als Soniox, und sie ist die eine Engine, die den Text glättet: Füllwörter, Fehlstarts und Wiederholungen fallen weg, und der Ton wird etwas förmlicher (aus "mal" wird "einmal"). ElevenLabs darf das, was du sendest, standardmäßig zum Training seiner Modelle verwenden. Siehe [API-Keys](#api-keys). | ~1–6 s (Datei-Upload) | ElevenLabs (Tarif oder Prepaid-Guthaben) |
| **Soniox Live v6** | sehr gute Qualität · sofort fertig | Transkribiert während der Aufnahme — das Transkript ist im Moment des Stopps fertig, nah an dem, wie du wirklich gesprochen hast (nur die reinen "ähm"/"äh" werden herausgefiltert); ideal, um mit KI zu sprechen. | ~0,5 s nach Stopp | Soniox (Prepaid) |
| **Soniox v6** | hervorragende Qualität · braucht länger | Schickt das Audio nach dem Stopp und transkribiert die ganze Aufnahme in einem Durchgang. Sie bleibt wie Soniox Live nah an dem, wie du gesprochen hast (nur die reinen "ähm"/"äh" werden herausgefiltert). Sie passt dort, wo der eigene Wortlaut stehen bleiben soll und ein falsches Wort mehr kostet als das Warten. | ~3–12 s (Datei-Upload + Polling) | Soniox (Prepaid) |
| **Groq Whisper Large v3** | gute Qualität · schnell · kostenlos | Die genauere der beiden kostenlosen Optionen — der empfohlene Weg, Thoughtborne ohne Bezahlung auszuprobieren. | ~1 s | Groq (Free Tier) |
| **Groq Whisper Turbo v3** | ordentliche Qualität · am schnellsten · kostenlos | Die schnellste Option, für Notizen zwischendurch — Genauigkeit unterhalb der anderen vier. | ~0,7 s | Groq (Free Tier) |

**Der kostenlose Weg:** Beide Groq-Einträge laufen im Free Tier von Groq (Stand Dezember 2026, pro Modell: 10 Anfragen/Minute, 100 Anfragen/Tag, 1.800 Audio-Sekunden/Stunde, 7.200 Audio-Sekunden/Tag) — damit lässt sich Thoughtborne ausprobieren, ohne irgendwen zu bezahlen. Soniox hat keinen Free Tier (Stand Juli 2026): Ein kleines Prepaid-Guthaben aufladen und dann nach Verbrauch zahlen ([soniox.com/pricing](https://soniox.com/pricing)) — 0,12 $ pro Stunde Audio bei der Echtzeit-Engine (Soniox Live), 0,10 $ bei asynchronen Datei-Uploads (Soniox). Der Listenpreis von ElevenLabs für Scribe liegt bei 0,20 $ pro Stunde Audio, dazu 0,05 $, wenn Vokabular-Begriffe mitgeschickt werden (Stand November 2026, [elevenlabs.io/pricing/api](https://elevenlabs.io/pricing/api)). Was Soniox kostet, bleibt in der Praxis gering: Der Maintainer diktiert rund 25 Stunden Audio im Monat (Schnitt der letzten sechs Monate), was dort etwa 3 $ ergibt; leichtere regelmäßige Nutzung liegt eher bei einem Dollar. Kein Abo: ein Bruchteil dessen, was Abo-Diktier-Tools kosten (etwa 12–15 $ im Monat), und man zahlt nur für das, was man tatsächlich nutzt ([VISION.md](VISION.md)).

Engines, für Neugierige: `scribe_v3` (ElevenLabs Scribe v3) · `stt-rt-v6` (Soniox Live v6) · `stt-async-v6` (Soniox v6 — die Datei-Upload-Engine) · `whisper-large-v3` (Groq Whisper Large v3) · `whisper-large-v3-turbo` (Groq Whisper Turbo v3).

## Voraussetzungen

- **Windows.** Das Tool ist bewusst Windows-only (globale Hotkeys, Audio-Aufnahme und Text-Einfügung sind Win32); für macOS gibt es einen früheren Ableger, der aber archiviert und nicht mehr betreut wird (siehe [Projekt & Links](#projekt--links)).
- **Ein Mikrofon**, mit erlaubtem Mikrofonzugriff in Windows (Einstellungen > Datenschutz und Sicherheit > Mikrofon).
- **Mindestens ein API-Key** — Groq (kostenlos), Soniox (Prepaid) oder ElevenLabs (Tarif oder Prepaid-Guthaben); siehe [API-Keys](#api-keys).
- **Internet.** Die Transkription läuft über die APIs; der erste Start lädt außerdem einmalig Python und die Dependencies.
- **Kein Python nötig** auf dem Standard-Weg — uv lädt automatisch ein passendes. (pip-Fallback: Python 3.11–3.12 oder 3.13.1+, nicht 3.14.)

## Installation

<!-- quick-start (#51): guided installer -->

### Schnellstart

Der schnellste Einstieg ist der Installer — er braucht kein git und kein manuell installiertes Python. Ein Terminal öffnen und eine Zeile einfügen.

**PowerShell:**

```
irm https://github.com/timwessels/thoughtborne-windows/releases/latest/download/setup.ps1 | iex
```

**cmd** (funktioniert in PowerShell wie in cmd):

```
powershell -c "irm https://github.com/timwessels/thoughtborne-windows/releases/latest/download/setup.ps1 | iex"
```

Unklar, welche Konsole gerade offen ist? Die cmd-Form nutzen — sie läuft in beiden.

Das Skript installiert [uv](https://docs.astral.sh/uv/) (einen Python-Projektmanager) falls nötig, lädt Thoughtborne nach `%LOCALAPPDATA%\Programs\Thoughtborne`, legt den Startmenü-Eintrag **Thoughtborne** an, registriert das Programm unter Einstellungen > Installierte Apps und startet das Tool — was bei einer frischen Installation ohne Key den Einrichtungs-Assistenten öffnet, in dem man einen Anbieter wählt und einen API-Key einfügt. Kein Adminrecht an irgendeinem Punkt. Das Skript ist offen — [vorher hineinlesen](https://github.com/timwessels/thoughtborne-windows/blob/main/setup.ps1), wer mag.

**Oder: herunterladen und doppelklicken.** Lieber keinen Befehl einfügen? `thoughtborne.zip` vom [neuesten Release](https://github.com/timwessels/thoughtborne-windows/releases/latest) herunterladen, im Explorer Rechtsklick → **Alle extrahieren**, dann im entpackten Ordner **`setup.bat`** doppelklicken — dasselbe Setup läuft von dort. Ein Sicherheitsdialog erscheint (eine unsignierte Datei aus dem Internet); der hervorgehobene Standard-Button ist **Abbrechen**, also nicht einfach Enter drücken, sondern bewusst auf **Ausführen** klicken. Die entpackten Dateien sind nur ein Träger für `setup.bat`, das die aktuelle Release-Version übers Netz lädt — dieser Weg braucht also ebenfalls Internet, ein Offline-Versuch scheitert genau hier. *Nur* `setup.bat` ausführen: Der Ordner enthält auch `Thoughtborne.bat`, und ein Doppelklick darauf aus dem Downloads-Ordner würde eine fehlplatzierte Kopie mit eigener `.env`, eigenem `history/` und eigenem `.venv` starten (es warnt vorher, die Warnung lässt sich aber wegklicken). Ist das Setup fertig, startet es Thoughtborne selbst; danach startet der Startmenü-Eintrag **Thoughtborne** das Tool.

**Auf einem verwalteten oder Firmengerät** kann eine maschinenweite Gruppenrichtlinie die Ausführungsrichtlinie des Skripts überschreiben und es blockieren. Schlägt der Installer dort fehl, einen der manuellen Wege unten nutzen oder die IT-Abteilung fragen.

<details>
<summary><b>Smart App Control</b></summary>

**Smart App Control** kann unsignierte Installationsskripte blockieren — die ZIP-Spur genauso wie den Einzeiler. Nachsehen unter Windows-Sicherheit > App- und Browsersteuerung > Smart App Control; ist die Funktion eingeschaltet, lässt sie sich für die Installation ausschalten und danach wieder einschalten (Letzteres nur auf Windows 11 24H2 oder neuer mit den Updates ab April 2026 und nur bei aktivierten optionalen Diagnosedaten — sonst bleibt sie bis zum Zurücksetzen oder Neuinstallieren von Windows aus).

</details>

**Aktualisieren.** Den Einzeiler erneut ausführen oder `setup.bat` im Installationsordner — kein manueller Download nötig; Aufnahmen, Keys und `personal_settings.json` bleiben erhalten, Änderungen am Programmcode nicht ([Aktualisieren](#aktualisieren)).

**Deinstallieren.** Thoughtborne registriert sich wie jedes andere Programm: **Einstellungen > Installierte Apps > Thoughtborne > Deinstallieren**. Das entfernt die Programmdateien, den Startmenü-Eintrag und, falls angelegt, dessen Kopie im Autostart-Ordner. Aufnahmen, Transkripte und API-Key bleiben erhalten — es sei denn, man setzt das Häkchen, das sie mitlöscht. Kein Adminrecht.

**Bereits einen Git-Clone in Benutzung?** Der Installer legt eine *separate* Kopie unter `%LOCALAPPDATA%\Programs\Thoughtborne` an, mit eigener `.env`, eigenem `history/` und eigenem `.venv` — die vorhandenen Daten bleiben unberührt, und der Clone läuft unverändert weiter (weiter mit `git pull` aktualisieren). Zum Umstieg zuerst `.env`, `personal_settings.json` und `history/` in den neuen Ordner kopieren.

**Python lieber selbst einrichten oder von einem Git-Clone aus arbeiten?** Die Wege unten sind die manuellen Alternativen zum Installer oben — einen wählen. Die Befehle funktionieren in PowerShell wie in cmd.

### Standard-Setup (uv)

Thoughtborne nutzt [uv](https://docs.astral.sh/uv/) als Python-Projektmanager: uv lädt automatisch ein passendes Python und alle Dependencies in ein lokales `.venv` — ein vorinstalliertes Python ist nicht nötig.

1. **uv installieren** (einmalig):

   ```
   winget install --id=astral-sh.uv -e
   ```

   Danach ein neues Terminal öffnen — ein bereits offenes Fenster sieht den PATH-Eintrag von winget noch nicht (`Thoughtborne.bat` findet uv ohnehin selbst).

   Ohne winget: die [uv-Installationsanleitung](https://docs.astral.sh/uv/getting-started/installation/) nutzen.

2. **Code holen:**

   ```
   git clone https://github.com/timwessels/thoughtborne-windows.git
   cd thoughtborne-windows
   ```

   Oder das Quell-ZIP von GitHub herunterladen und entpacken (der grüne **Code**-Button — nicht das Release-Asset `thoughtborne.zip` oben); der entpackte Ordner heißt `thoughtborne-windows-main`, das `cd` entsprechend anpassen.

3. **API-Keys einrichten:** `.env.example` als `.env` kopieren und mindestens einen Key eintragen — wo es die Keys gibt, steht unter [API-Keys](#api-keys). Oder diesen Schritt überspringen: Beim ersten Start ohne Key öffnet sich [die Einstellungs-App](#die-einstellungs-app) und führt hindurch.

   ```
   copy .env.example .env
   notepad .env
   ```

4. **Starten:**

   ```
   uv run thoughtborne.py
   ```

   Oder Doppelklick auf `Thoughtborne.bat` — sie startet das Tool über uv und bietet die uv-Installation an, falls uv fehlt. Der erste Start lädt einmalig Python und die Dependencies; danach hält uv alles automatisch aktuell — auch nach einem `git pull` mit neuen Dependencies sind keine manuellen Schritte nötig.

### Setup mit einem KI-Coding-Agenten

Wer mit einem KI-Coding-Agenten arbeitet (Claude Code, Cursor, Codex …), kann ihm das Setup übergeben — [`llms-install.md`](llms-install.md) führt den Agenten durch Installation, API-Keys und Selbsttest. Im geklonten Repo dem Agenten einfach sagen:

```text
Read llms-install.md and guide me through the setup. Ask before running commands.
```

`llms-install.md` ist gewöhnliches, menschenlesbares Markdown — wer mag, liest selbst hinein.

### Klassisch mit pip + venv (Fallback)

Ohne uv funktioniert der klassische Weg weiterhin. Wichtig: **Python 3.11–3.12 oder 3.13.1+, nicht 3.14** — PyAudio liefert für 3.14 noch keine vorkompilierten Wheels, die Installation bricht dort mit einem Build-Fehler ab.

```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python thoughtborne.py
```

## Aktualisieren

Es gibt kein Auto-Update: Thoughtborne lädt und installiert nie von selbst eine neue Version. Bei jedem Start fragt es GitHub nach der Nummer des neuesten Releases und sagt dir in der Konsole Bescheid, wenn deine Version älter ist. Die Anfrage enthält keinen Key, keine Aufnahme und nichts über deine Nutzung; wie bei jedem Webzugriff sieht GitHub deine IP-Adresse. Zum Abschalten entfernst du das Häkchen in der Einstellungs-App (`Ctrl+Alt+G`), im Tab **Start & Fenster** unter *Hinweise*, oder setzt in der `personal_settings.json` im Block `updates` den Wert `check` auf `false`.

Aktualisieren heißt, den Installationsbefehl erneut auszuführen — denselben Einzeiler wie unter [Schnellstart](#schnellstart) oder einen Doppelklick auf `setup.bat` im Installationsordner. Beide Wege holen die aktuelle Release-Version selbst; von Hand ist nichts herunterzuladen. Bei einem Git-Clone ist `git pull` das Update — uv synchronisiert die Dependencies beim nächsten Start nach.

**Die beiden eigenen Dateien überleben alles, Änderungen am Programmcode nicht.** `.env` (die Keys) und `personal_settings.json` (Vokabular, Hotkeys, Push-to-talk, Engine beim Start, Mikrofon-Töne, Update-Prüfung) werden nie überschrieben, ebenso wenig `history/`, `runtime_state.json` und `thoughtborne.log`. Alles andere ist Programmcode und wird ersetzt — ein Wert, der in `config.py` geändert wurde, ist nach einem Update also weg. Was bleiben soll, gehört in die `personal_settings.json` (siehe [Anpassung](#anpassung)). Die eine Ausnahme: Wer andere Sprachen als Deutsch und Englisch diktiert, trägt sie bei `DICTATION_LANGUAGES` in der `config.py` ein und muss das nach einem Update wiederholen.

Ein Update ersetzt die Dateien, die die neue Version mitbringt, und ergänzt die hinzugekommenen; gelöscht wird nie. Eine Datei, die eine ältere Version hinterlassen hat, bleibt im Ordner liegen — totes Gewicht, das niemandem im Weg steht.

**Woanders installiert als im Standardordner?** Das Setup aktualisiert die Installation, die es zuletzt eingerichtet hat, egal wo sie liegt. Mit der Variable `THOUGHTBORNE_INSTALL_DIR` bestimmst du den Ordner selbst. Öffne PowerShell, gib diese Zeile mit deinem eigenen Pfad ein und führe im selben Fenster den Einzeiler aus dem [Schnellstart](#schnellstart) aus:

```
$env:THOUGHTBORNE_INSTALL_DIR = 'D:\Tools\Thoughtborne'
```

Danach gehen Updates in diesen Ordner, und das Startmenü startet die Installation dort. Hast du eine Kopie im Autostart-Ordner angelegt, startet sie nach einem Ordnerwechsel weiter die alte Installation. Ersetze sie dann durch eine neue. Keys, Einstellungen und Aufnahmen verschiebt das Setup nicht von einem Ordner in den anderen. Du brauchst die Zeile in diesen Fällen:

- Du installierst zum ersten Mal in einen eigenen Ordner.
- Du aktualisierst von Version 1.3.0 oder älter. Diese Versionen haben nicht nachgesehen, wo deine Installation liegt. Ohne die Variable legte ein Update eine zweite, leere Installation im Standardordner an, auch beim Doppelklick auf die `setup.bat` in deinem eigenen Ordner.
- Du hast deinen Ordner verschoben, Thoughtborne deinstalliert oder Windows neu installiert. Dann findet das Setup den Ordner nicht mehr von selbst.
- Du willst in einen anderen Ordner wechseln. Für den Standardordner gibst du als Pfad `"$env:LOCALAPPDATA\Programs\Thoughtborne"` ein, mit den doppelten Anführungszeichen.

Schienen nach einem früheren Update deine Keys, Einstellungen und Aufnahmen verschwunden, liegen sie weiterhin in deinem eigenen Ordner, und die Zeile oben bringt dich dorthin zurück. Was du mit der zweiten Installation diktiert hast, liegt unter `%LOCALAPPDATA%\Programs\Thoughtborne` im Ordner `history`. Sieh dort nach, bevor du die zweite Installation löschst. Lösch dafür ihren Ordner im Explorer und nicht über „Installierte Apps“: Dieser Eintrag gehört jetzt zu deinem eigenen Ordner.

## Die Einstellungs-App

Die Konfiguration hat eine grafische Eingangstür: eine kleine Einstellungs-App — ein Fenster, das zugleich Erststart-Assistent und alltäglicher Einstellungsdialog ist, auf Deutsch oder Englisch (umschaltbar im Kopfbereich). Beim ersten Start ohne API-Key öffnet Thoughtborne sie automatisch und führt durch ihre Seiten — Transkriptionsanbieter & API-Key (mit Live-Prüfung „Key testen"), Hotkeys (Push-to-talk an oder aus, zwei Ein-Klick-Preset-Schemata oder jede Kombination pro Aktion per Tastendruck aufnehmen), Start & Fenster (die Engine beim Start, die Hinweise auf ein stummes Mikrofon und auf eine neuere Version, dazu Wegweiser für den Start mit Windows, für Tray und Admin-Fenster), Maschinenraum (diese Installation: Version, Installationsordner, die zwei eigenen Dateien, Aktualisieren, Lizenz und eine Schaltfläche, die die Einstellungen auf den Auslieferungszustand zurücksetzt — deine API-Keys und alles, was du selbst in die `personal_settings.json` geschrieben hast, bleiben). Später, sobald ein Key gespeichert ist, öffnest du dasselbe Fenster jederzeit aus dem laufenden Tool mit **`Ctrl+Alt+G`** — es ist Teil von Thoughtborne, kein eigenes Programm. Speichern heißt **Speichern & neu starten**: Es speichert, startet das Tool für dich neu, und die Änderungen greifen sofort — du musst nicht daran denken, es selbst neu zu starten (eine laufende Aufnahme wird vorher gesichert und lässt sich nach dem Neustart mit dem Wiederhol-Hotkey erneut transkribieren). Ohne Key gilt das genauso — das Tool kommt zurück und öffnet dieses Fenster wieder, bis ein Key eingetragen ist. Beendet sich das Tool nicht innerhalb weniger Sekunden, sagt sie das und lässt es unangetastet weiterlaufen; es wird nie etwas erzwungen geschlossen.

<p align="center"><img src="assets/screenshots/settings-provider.png" width="520" alt="Die Einstellungs-App im Reiter Provider &amp; API key: oben die Erklärung, was ein API-Key ist, darunter eine Karte für Groq — der kostenlose Weg — mit verdecktem Key-Feld und den Schaltflächen Show und Test key, darunter eine Karte für Soniox — der Qualitäts-Weg."></p>

Die App schreibt dieselben zwei Dateien, die sich auch von Hand pflegen lassen — `.env` (die Keys) und `personal_settings.json` (Hotkeys, Engine beim Start, Push-to-talk, Hinweise) — und bearbeitet sie chirurgisch: Handgepflegtes wie das Erkennungs-Vokabular und jeder Kommentar bleiben unangetastet, und Hotkeys landen nur dort in der Datei, wo sie von den Defaults abweichen. Ein laufendes Thoughtborne übernimmt Änderungen beim nächsten Start (kein Live-Reload). Alles, was die App tut, bleibt von Hand editierbar — sie ist ein Frontend für die genannten Dateien, kein Ersatz (siehe [Anpassung](#anpassung)).

## API-Keys

Die Keys gehören einem selbst — die Anmeldung läuft direkt beim Anbieter. Audio geht an die gewählte Transkriptions-API und nirgendwo darüber hinaus; Aufnahmen und Transkripte werden lokal archiviert, nirgendwo sonst. Jede integrierte API muss mindestens ein Opt-out vom Training auf Nutzerdaten bieten ([VISION.md](VISION.md)). Zum Transkribieren ist mindestens ein Key nötig. Ganz ohne Key startet das Tool trotzdem und öffnet das Einstellungsfenster, damit du einen eintragen kannst.

**Groq** (kostenlos): Auf [console.groq.com](https://console.groq.com) registrieren → API-Keys-Seite ([console.groq.com/keys](https://console.groq.com/keys)) → Key erstellen und sofort kopieren (er wird nur einmal angezeigt) → in die Zeile `GROQ_API_KEY=` der `.env` eintragen.

**Soniox** (Prepaid): Auf [soniox.com](https://soniox.com) registrieren → in der Console ([console.soniox.com](https://console.soniox.com)) ein kleines Prepaid-Guthaben aufladen (nötig, bevor die API funktioniert) → Key erstellen und kopieren → in die Zeile `SONIOX_API_KEY=` der `.env` eintragen.

**ElevenLabs** (Tarif oder Prepaid-Guthaben): Auf [elevenlabs.io](https://elevenlabs.io) registrieren → API-Keys-Seite ([elevenlabs.io/app/developers/api-keys](https://elevenlabs.io/app/developers/api-keys)) → Key erstellen und kopieren (wird der Key eingeschränkt, braucht er weiterhin Speech to Text) → in die Zeile `ELEVENLABS_API_KEY=` der `.env` eintragen. Vor dem ersten Diktat zwei Dinge beachten:

- **Modell-Training abschalten.** ElevenLabs darf gesendete Daten standardmäßig zum Training seiner Modelle verwenden (ausgenommen sind Enterprise-Konten). In der Web-App von ElevenLabs oben rechts auf das Profilsymbol klicken → **Bedingungen und Datenschutz** → **Datennutzung**, **Modelle für alle verbessern** ausschalten und mit **Ihre Auswahl aktualisieren** bestätigen. In der englischen Oberfläche heißen die Stellen **Terms and privacy** → **Data use**, **Improve the models for everyone** und **Update your choice** ([Anleitung von ElevenLabs](https://elevenlabs.io/docs/help-center/legal/is-my-data-used-to-improve-eleven-labs-ai-models), englisch). Was vorher gesendet wurde, erfasst die Abschaltung nicht — also zuerst erledigen. Thoughtborne kann diesen Schalter weder setzen noch prüfen.
- **Was gelöscht wird und was offen ist.** Kurz nach jedem Diktat fordert Thoughtborne ElevenLabs auf, das gespeicherte Transkript zu löschen. Diese Aufforderung geht einmal hinaus und wird nicht wiederholt: Eine Kopie kann liegen bleiben, wenn die Aufforderung scheitert, wenn ein Diktat in das Zeitlimit des Tools läuft oder beim Beenden des Tools noch transkribiert wird oder wenn das Tool unmittelbar nach einem Diktat abgewürgt wird, statt normal zu enden, etwa weil sein Konsolenfenster geschlossen wird. Ob mit dem Transkript auch das hochgeladene Audio verschwindet, sagt die Dokumentation von ElevenLabs nicht, und eine Aufbewahrungsfrist nennt sie nicht. Zero Retention und EU-Datenresidenz gibt es dort nur für Enterprise-Kunden. Laut Datenschutzerklärung von ElevenLabs werden personenbezogene Daten zur Speicherung in die USA übertragen.

Nur ein Groq-Key? Nichts umzustellen: Der Start überspringt automatisch die Engines, für die kein Key da ist, zeigt sie in der Engine-Übersicht ausgegraut und startet auf der ersten, die einen hat. Wer den Start fest auf Groq legen will, trägt `"api": "groq-large"` in den `defaults`-Block der `personal_settings.json` ein (unten) — nur das gilt als *konfiguriert* und schlägt damit auch die Engine, die sich Thoughtborne vom letzten Wechsel gemerkt hat; `DEFAULT_API = "groq-large"` in der `config.py` funktioniert ebenfalls, hat gegenüber einer gemerkten Engine aber das Nachsehen.

## Der erste Start

Das Tool starten — über den Startmenü-Eintrag **Thoughtborne** (wer den Installer genutzt hat), per Doppelklick auf `Thoughtborne.bat` oder mit `uv run thoughtborne.py`. Ein Konsolenfenster öffnet sich mit einem Start-Banner, das die aktive API und die Hotkey-Liste zeigt; Details landen in `thoughtborne.log`.

<details>
<summary><b>Tipp — per Tastatur starten</b></summary>

Wer mit dem Einzeiler oder ZIP installiert hat, findet den Eintrag **Thoughtborne** bereits im Startmenü — um ihn per Tastendruck zu starten, Rechtsklick darauf → **Eigenschaften** → ins Feld **Tastenkombination** klicken und eine freie Kombination drücken (`Ctrl+Alt+1` ist frei; keiner der In-App-Hotkeys nutzt es), und ein Druck startet das Tool. Bei einem Git-Clone gibt es noch keinen Startmenü-Eintrag: eine Windows-Verknüpfung auf `Thoughtborne.bat` anlegen, im Startmenü oder auf dem Desktop ablegen (Windows berücksichtigt Tastenkürzel nur dort) und ihr dasselbe Kürzel geben. Diese Verknüpfung auf `C:\Windows\System32\cmd.exe /c "C:\Pfad\zu\Thoughtborne.bat"` statt direkt auf die `.bat` zeigen lassen — der Start ist identisch, aber der Eintrag bietet dann per Rechtsklick auch *Als Administrator ausführen* an, was eine Verknüpfung direkt auf die `.bat` nie bekommt (der Eintrag des Installers nutzt diese Form bereits). Siehe den Admin-Fenster-Hinweis unter Troubleshooting.

</details>

<details>
<summary><b>Tipp — mit Windows starten</b></summary>

`Win+R` drücken, `shell:programs` eingeben und Enter drücken. In dem Ordner, der sich öffnet, den Eintrag **Thoughtborne** kopieren und in den Unterordner **Autostart** einfügen. Wirklich kopieren, nicht verschieben, sonst fehlt der Eintrag im Startmenü. Von da an startet Thoughtborne bei jeder Windows-Anmeldung von selbst. Zum Abschalten die Kopie in **Autostart** wieder löschen.

Bei einem Git-Clone gibt es noch keinen Eintrag **Thoughtborne** zum Kopieren. Dann zuerst eine Verknüpfung anlegen, wie im Tipp darüber beschrieben, und diese nach **Autostart** kopieren.

So gestartet läuft Thoughtborne ohne Administratorrechte. Wer in Admin-Fenster diktieren will, beendet es und startet es als Administrator neu, wie unter [Troubleshooting](#troubleshooting) beschrieben. Ist beim Eintrag dauerhaft *Als Administrator ausführen* angehakt, den Haken in der Kopie herausnehmen (Rechtsklick → **Eigenschaften** → **Erweitert**), sonst startet Windows sie bei der Anmeldung womöglich nicht.

</details>

Dann diktieren:

1. Ein beliebiges Textfeld fokussieren (das einfache Notepad eignet sich gut).
2. `Ctrl+Alt+W` drücken und einen Satz sprechen — die Konsole bestätigt die laufende Aufnahme.
3. `Ctrl+Alt+A` drücken — das Transkript erscheint an der Cursor-Position.

**Selbsttest:** `Ctrl+Alt+T` transkribiert die mitgelieferte `test_audio.mp3` über die aktive API und fügt das Ergebnis an der Cursor-Position ein (vorher ein Textfeld fokussieren) — so lässt sich am schnellsten prüfen, ob alles funktioniert.

Die eigenen Daten bleiben lokal: Jedes Diktat liegt in einem gemeinsamen `history/`-Ordner im Projektverzeichnis — Aufnahmen als MP3 in `history/audio/`, Transkripte in `history/transcripts/`, gepaart über den Zeitstempel. Jeder Dateiname trägt zusätzlich ein Engine-Kürzel — `Scribe-v3`, `SonLive-v6`, `Son-v6`, `GWhisperTur-v3` oder `GWhisperLar-v3` —, das die erzeugende Engine benennt (nie transkribierte Aufnahmen behalten den reinen Zeitstempel-Namen; Dateien aus der Zeit vor einem Modellwechsel behalten das Kürzel, mit dem sie geschrieben wurden, etwa `-v5`). Das Start-Banner zeigt den Pfad und `Ctrl+Alt+6` öffnet den Ordner; beim Update von einer älteren Version werden die bisherigen Ordner `voice_archive/` und `text_archive/` beim ersten Start automatisch dorthin migriert. Schlägt eine Transkription fehl, wiederholt `Ctrl+Alt+R` sie aus der archivierten Aufnahme — und zwar mit der gerade gewählten Engine, sofern diese eine Datei erneut einlesen kann, sodass sich eine vorübergehend gestörte API umgehen lässt, indem man per `Ctrl+Alt+L` die Engine wechselt und erneut `Ctrl+Alt+R` drückt. An eine nicht transkribierte Aufnahme erinnert das Tool nur einmal — beim nächsten Start danach; anschließend bleibt sie per `Ctrl+Alt+R` abrufbar, ohne erneut daran zu erinnern. Kommt eine Transkription leer zurück, ohne dass dabei etwas schiefging, enthielt die Aufnahme keine Sprache — sie bleibt in `history/` erhalten, und das Tool sagt das ehrlich, statt eine sinnlose Wiederholung anzubieten.

`thoughtborne.log` ist ein lokales Debug-Log. Es hält fest, was das Tool getan hat, und nicht, was diktiert wurde: Diktierter Text, der Inhalt der Zwischenablage und Fenstertitel stehen nicht darin. Anonym ist es trotzdem nicht: Es nennt Uhrzeiten, die beteiligten Programme, das Mikrofon und Dateipfade, die den Windows-Benutzernamen enthalten können. In Warnungen steht manchmal auch ein Wert aus den Einstellungen, etwa ein Begriff aus dem Vokabular. Vor dem Weitergeben lohnt sich deshalb ein kurzer Blick hinein. Die Zwischenablage-Wege (`Ctrl+Alt+A` und `Ctrl+Alt+D`) schicken das Transkript durch die Windows-Zwischenablage; es taucht damit auch im Zwischenablageverlauf und in der Cloud-Synchronisierung der Zwischenablage auf, sofern diese Funktionen eingeschaltet sind. Der vorherige Inhalt der Zwischenablage wird danach zurückgeschrieben — aber nur, wenn es Text war; ein Bild oder eine Dateiauswahl kommt nicht zurück.

`Ctrl+Alt+4` beendet das Tool.

## Hotkeys

| Hotkey | Funktion |
|--------|----------|
| `Ctrl+Alt+W` | Aufnahme starten (geht auch, während eine vorherige Aufnahme noch transkribiert wird) |
| `Ctrl+Alt+A` | Stopp + an der Cursor-Position einfügen (über die Zwischenablage — schneller) |
| `Ctrl+Alt+D` | Stopp + einfügen + Enter drücken (Senden mit einem Tastendruck, für Chats) |
| `Ctrl+Alt+Y` | Stopp + nur transkribieren — später mit `A` oder `H` einfügen |
| `Ctrl+Alt+H` | Stopp + an der Cursor-Position einfügen (simuliertes Tippen) |
| `Ctrl+Alt+X` | Aufnahme abbrechen (nichts wird eingefügt) |
| `Ctrl+Alt+P` | Aufnahme pausieren, erneut drücken setzt sie fort (was dazwischen gesagt wird, wird nicht aufgenommen) |
| `Ctrl+Alt+R` | Letzte Aufnahme noch einmal transkribieren, mit der gerade gewählten Engine (eine fehlgeschlagene hat Vorrang) |
| `Ctrl+Alt+L` | Zur nächsten Engine weiterschalten, in der Reihenfolge der fünf Zeilen darunter; Engines ohne Key werden übersprungen |
| `Ctrl+Alt+Shift+1` | ElevenLabs Scribe v3 wählen |
| `Ctrl+Alt+Shift+2` | Soniox Live v6 wählen |
| `Ctrl+Alt+Shift+3` | Soniox v6 wählen |
| `Ctrl+Alt+Shift+4` | Groq Whisper Large v3 wählen |
| `Ctrl+Alt+Shift+5` | Groq Whisper Turbo v3 wählen |
| `Ctrl+Alt+6` | Den Ordner mit Aufnahmen & Transkripten (`history/`) im Explorer öffnen |
| `Ctrl+Alt+G` | Die Einstellungs-App öffnen (Zahnrad) |
| `Ctrl+Alt+T` | Selbsttest: die mitgelieferte `test_audio.mp3` transkribieren |
| `Ctrl+Alt+4` | Programm beenden |

Transkripte werden immer in Aufnahme-Reihenfolge eingefügt, auch wenn mehrere Aufnahmen parallel verarbeitet werden.

**Eine Aufnahme pausieren.** `Ctrl+Alt+P` pausiert die laufende Aufnahme und setzt sie fort, und auch `Ctrl+Alt+W` setzt eine pausierte Aufnahme fort (außer wenn die Start-Taste als Umschalter eingerichtet ist, dann stoppt ihr zweiter Druck wie immer und liefert ab). Was während der Pause gesagt wird, wird nicht aufgenommen, und am Ende steht trotzdem eine Aufnahme mit einem Transkript. Die Stopp-Tasten und das Abbrechen wirken aus der Pause heraus wie während der Aufnahme, ein Stopp liefert also alles ab, was vor der Pause gesagt wurde. Das Mikrofon bleibt in der Pause offen: Windows zeigt es weiter als verwendet an, und ein Bluetooth-Headset bleibt im Headset-Modus. Die Konsole meldet den Beginn der Pause mit einem `PAUSED`-Streifen. Ein Druck auf die Start-Taste nach einer vergessenen Pause setzt die alte Aufnahme fort, statt eine neue zu beginnen. Bei Soniox Live beendet die erste Pause die Live-Sitzung, und der Text dieser Aufnahme kommt dann aus dem gespeicherten Audio über die Soniox-Datei-Engine, einige Sekunden später statt sofort.

**Eine Engine wählen, ohne hinzusehen.** `Ctrl+Alt+Shift+1` bis `5` wählen immer dieselbe Engine, egal welche gerade aktiv ist. Die Konsole und die Einstellungs-App zeigen die Kombination bei jeder Engine an. Ist die Wahl nicht möglich, zum Beispiel weil der API-Key fehlt, hörst du einen längeren, tiefen Ton, und die bisherige Engine bleibt. Ein Key, der da ist, aber nicht stimmt, fällt erst beim nächsten Diktat auf. Auch wenn ein anderes Programm die Kombination belegt, kommt kein Ton, denn dann erreicht der Tastendruck Thoughtborne nie; die Konsole nennt solche Kombinationen beim Start (siehe [Troubleshooting](#troubleshooting)). Die Engine, die beim Stopp gewählt ist, transkribiert die ganze Aufnahme, auch wenn du mittendrin gewechselt hast. Lass Shift nicht zu früh los: `Ctrl+Alt+4` beendet Thoughtborne.

**Drei kurze Töne bedeuten, dass vom Mikrofon nichts kommt.** Entweder haben rund zehn Sekunden Aufnahme überhaupt kein Geräusch gebracht und die Aufnahme läuft weiter, oder das Mikrofon ist weg und die Aufnahme ist beendet; was davon zutrifft, steht in der Konsole. Zum Abschalten der Töne entfernst du ihr Häkchen in der Einstellungs-App (`Ctrl+Alt+G`), im Tab **Start & Fenster** unter *Hinweise*, oder setzt in der `personal_settings.json` im Block `sounds` den Wert `microphone_alarm` auf `false`.

**Der Tipp-Einfügeweg hat eine Längenbegrenzung.** `Ctrl+Alt+H` fügt per simuliertem Tippen ein — der Ausweichweg für Apps, die Einfügen (Paste) blockieren. Windows verwirft bei sehr langem simuliertem Tippen den Großteil der Zeichen still, sobald die Ziel-App nicht mehr hinterherkommt; deshalb ist dieser Weg bewusst auf **4.000 Zeichen** begrenzt (rund sieben Minuten ununterbrochenes Diktat). Oberhalb der Grenze endet der getippte Text mit einem kurzen Hinweis in eckigen Klammern — verloren geht nichts: das vollständige Transkript bleibt in `history/` und lässt sich in einem Stück über den Zwischenablage-Hotkey (`Ctrl+Alt+A`) einfügen. Die Zwischenablage-Wege (`A`/`D`) sind nicht betroffen.

## Anpassung

Das meiste davon lässt sich auch grafisch in [der Einstellungs-App](#die-einstellungs-app) erledigen — sie schreibt genau die unten beschriebenen Dateien, beides ist frei kombinierbar.

**Erkennungs-Vokabular** (empfohlen): `personal_settings.example.json` als `personal_settings.json` kopieren und den `vocabulary`-Block mit eigenen Namen, Fachbegriffen und häufigen Fremdwörtern füllen — sie werden dem Sprachmodell als Kontext mitgegeben und verbessern die Erkennung spürbar. Soniox Live und Soniox nutzen den ganzen Block. ElevenLabs Scribe bekommt nur die `terms`-Liste, und nur innerhalb der Grenzen von ElevenLabs (höchstens 1.000 Begriffe, jeder bis 50 Zeichen und fünf Wörter, keiner mit `<`, `>`, `{`, `}`, `[`, `]` oder einem Backslash). Ein Begriff außerhalb dieser Grenzen wird mit einer Warnung beim Start weggelassen, und das Diktat läuft durch. ElevenLabs berechnet einen Aufschlag, wenn Begriffe mitgeschickt werden (0,05 $ pro Stunde Audio, Stand November 2026). Die Groq-APIs ignorieren das Vokabular. Die Beispieldatei enthält Platzhalter-Begriffe („Project Name", „Acronym", …) — alle ersetzen und Ungenutztes löschen, sonst gehen die Platzhalter als echtes Vokabular an das Sprachmodell. Fehlt die Datei, läuft das Tool einfach ohne Personalisierung.

```
copy personal_settings.example.json personal_settings.json
```

**Push-to-talk (optional):** ein zweiter Weg zu diktieren, für kurze, schnelle Einwürfe. **Links-Strg** tippen, loslassen, dann gleich darauf Links-Strg **drücken und halten** — die Aufnahme läuft, solange gehalten wird, und beim Loslassen wird das Transkript an der Cursor-Position eingefügt (genau wie bei den Hotkeys). Standardmäßig **aus**; einschalten in der Einstellungs-App (`Ctrl+Alt+G`) im Tab **Hotkeys**, wo die Geste erklärt wird, oder über `enabled` im `push_to_talk`-Block der `personal_settings.json`. Weil Strg der Auslöser ist, sorgt ein zwingender AltGr-Filter dafür, dass deutsche QWERTZ-Zeichen (`@ \ { } [ ] | € ~`) ihn nie auslösen — AltGr ist `Strg+Alt`, und die Geste zählt nur ein *bloßes* Strg (kein Alt, keine andere Taste gedrückt), sodass auch `Strg+C` → `Strg+V` und jede andere Strg-Kombination unberührt bleiben. Im selben Block konfigurierbar: die Auslöser-Taste (`lctrl`, `rctrl` oder `lalt`), der Einfüge-Pfad (`clipboard` wie `A` ist der Standard; `type` wie `H` ist der Fallback für Apps, die Einfügen blockieren; außerdem `send` wie `D` oder `no_insert`) und die drei Zeit-Schwellen. **JetBrains-IDEs:** Doppel-Strg ist dort der Shortcut „Run Anything" und kollidiert daher, wenn eine IDE der IntelliJ-Familie den Fokus hat — die Option „Disable double modifier key shortcuts" in den Advanced Settings der IDE *aktivieren*, um diese Kollision abzuschalten. Hinweis: Wie alle Hotkeys erreicht auch Push-to-talk kein Fenster, das mit erhöhten Rechten (als Administrator) läuft — Windows blockiert dort die Eingabe von nicht-erhöhten Prozessen. Das ist dieselbe Grenze wie bei den bestehenden Hotkeys, keine neue Einschränkung.

**Soniox-Live-Endpointing (optional):** Ein standardmäßig inaktiver `soniox_endpointing`-Block in der `personal_settings.json` justiert, wann die Soniox-Live-Engine einen gesprochenen Satz als beendet ansieht (Endpoint-Erkennung) — etwa wie lange sie bei einer Pause wartet, bevor sie den Satz abschließt. Die Felder, ihre Wertebereiche und die von Soniox dokumentierte Ausgangsempfehlung fürs Diktieren stehen im Kommentar des Blocks in `personal_settings.example.json`; ohne den Block wird nichts gesendet und es gelten unverändert die Soniox-Defaults.

**Hotkeys & Engine beim Start (optional):** Die Tastenkombinationen und die beim Start gewählte Engine lassen sich in der `personal_settings.json` überschreiben, ohne Code zu ändern — ein `hotkeys`-Block (Teil-Überschreibung nach Aktionsnamen) und ein `defaults`-Block (`"api"`, eine der fünf Engines). Belegbare Tasten: Buchstaben, Ziffern, F-Tasten `f1`–`f24`, der Navigationsblock (`insert`, `delete`, `home`, `end`, `pageup`, `pagedown`), die Pfeiltasten (`left`, `up`, `right`, `down`), der Ziffernblock (`num0`–`num9`, `numdecimal`, `numdivide`, `nummultiply`, `numsubtract`, `numadd`), `pause` und `scrolllock` — jede davon blank (wie `f9` oder `pause`) oder mit `ctrl`/`alt`/`shift`/`win`. Zwei Arten von Kombinationen sind davon ausgenommen, weil die Texteingabe selbst auf ihnen liegt. Das blanke `ctrl+v` ist das Einfügen, das Thoughtborne selbst sendet, um ein Transkript einzusetzen — ein Hotkey darauf schluckt die eigene Ausgabe des Tools. Und `ctrl+alt` mit `q`, `e`, `m`, `2`, `3`, `7`, `8`, `9` oder `0` ist genau das, was das Tippen von `@ € µ ² ³ { [ ] }` auf deutschen Tastaturen sendet, denn AltGr **ist** Strg+Alt — ein Hotkey darauf schluckt dieses Zeichen in jeder Anwendung. Beide Arten werden mit einer Warnung abgelehnt, die den Mechanismus nennt, und die Aktion behält ihren Default; alles andere bleibt deine Entscheidung, auch ein blanker Buchstabe oder eine Kombination, die das Kürzel eines anderen Programms überdeckt. `config.py` behält die eingebauten Defaults; eine gelistete Aktion oder eine gültige `api` ersetzt sie, und eine unbekannte Aktion, eine nicht parsbare Kombination, eine Kollision (mit einer bewussten Ausnahme: Die Start-Kombination darf zusätzlich auf genau einer Stopp-Aktion liegen — der Umschalter weiter unten) oder eine unbekannte Engine wird mit einer Warnung in `thoughtborne.log` ignoriert, sodass das Tool immer startet. Die Kommentare in `personal_settings.example.json` listen die gültigen Aktionsnamen und das Format. Fünf Dinge, die man über die Sondertasten wissen sollte:

- Rollen (Scroll Lock) schaltet seinen Sperrzustand (und die Tastatur-LED) weiterhin um, wenn es als Hotkey feuert.
- Pause und Rollen lassen sich nicht mit Ctrl kombinieren — bei gehaltenem Ctrl liefert Windows einen anderen Tastencode, eine solche Kombination könnte also nie feuern; sie wird wie jeder ungültige Eintrag mit einer Warnung abgelehnt.
- Ein Ziffernblock-Hotkey braucht eingeschaltetes Num Lock; bei ausgeschaltetem Num Lock senden dieselben physischen Tasten stattdessen die Navigations-Codes — Ziffernblock-7 löst dann einen auf `home` gelegten Hotkey aus.
- Shift verträgt sich nicht mit den Ziffern des Ziffernblocks und der Komma-Taste: Gehaltenes Shift setzt Num Lock aus, die Taste kommt als ihr Navigations-Zwilling an, und die Kombination feuert nie — stillschweigend, denn sie registriert sich wie jede andere.
- In einer Remote-Desktop-Sitzung sind `Ctrl+Alt+Home`/`End`/`Pause` und `Ctrl+Alt` + Ziffernblock-Plus/Minus eigene Kürzel des RDP-Clients und erreichen das Tool nicht.

**Eine Taste für Start und Stopp (optional):** Die Kombination von `start_recording` lässt sich zusätzlich auf genau eine der vier Stopp-Aktionen legen — dann wird diese Taste zum Umschalter: einmal drücken startet die Aufnahme, noch einmal drücken beendet sie und liefert den Text genau so aus, wie es die eigene Taste dieser Stopp-Aktion täte, und der nächste Druck startet die nächste Aufnahme. Das ist die einzige Dopplung, die die Kollisionsregel zulässt: Der Aufnahmezustand entscheidet, welche der beiden Aktionen feuert, es geht also nichts still verloren.

```json
"hotkeys": { "start_recording": "pause", "stop_recording_clipboard": "pause" }
```

Es genügt auch, nur die Stopp-Hälfte einzutragen — dann wird die ausgelieferte Start-Kombination zum Umschalter (`"stop_recording_clipboard": "ctrl+alt+w"`). Zwei Folgen gehören zum Entwurf dazu: Die eigene Standard-Kombination der Partner-Aktion (hier `Ctrl+Alt+A`) ist danach nicht mehr belegt, und diese Aktion fügt den letzten Text nicht mehr erneut ein, wenn man sie außerhalb einer Aufnahme drückt — ein Druck startet dann immer eine neue Aufnahme. Das nachträgliche Einfügen bleibt über die übrigen Stopp-Tasten verfügbar.

**Die zuletzt gewählte Engine wird gemerkt (automatisch):** Unabhängig von diesem Block merkt sich Thoughtborne, welche Engine zuletzt per Hotkey gewählt wurde, und startet beim nächsten Mal darauf — ganz ohne Einstellung. Festgehalten wird dieser eine Wert in `runtime_state.json` neben dem Log: vom Tool selbst geschrieben, keine Einstellungsdatei und gefahrlos löschbar (beim nächsten Wechsel steht sie wieder da). Gemerkt wird nur ein selbst ausgelöster Wechsel; überspringt der Start eine Engine, weil deren Key fehlt, ist das eine Störung und keine Entscheidung — und wird nie festgehalten. Eine selbst gesetzte `defaults.api` behält das letzte Wort: Die bewusste Festlegung schlägt das Gedächtnis, das nur dort einspringt, wo nichts konfiguriert ist. Die Einstellungs-App passt dazu. Ihr Feld **Engine beim Start** bietet zwei ausdrückliche Modi: *mit der zuletzt gewählten Engine starten* — die gemerkte, schreibgeschützt angezeigt — oder *immer mit einer festen Engine starten*, was eine `defaults.api` schreibt, die das Gedächtnis schlägt. Eine feste Engine bleibt dann über Neustarts hinweg bestehen, auch nach einem späteren Wechsel per Hotkey (den Standard eingeschlossen); zurück auf *zuletzt gewählt* entfernt die Festlegung. Das Feld unangetastet zu lassen ändert in beiden Modi nichts.

<details>
<summary><b>Konsole aus der Taskleiste (optional)</b></summary>

Thoughtborne läuft in einem Konsolenfenster, das wie jedes andere in der Taskleiste sitzt. Um es aus dem Weg zu räumen — läuft weiter, ein Klick zurück —, wenn dieses Fenster in **Windows Terminal** läuft (dem Standard-Konsolenhost auf aktuellem Windows 11), erledigen das zwei von Terminals eigenen Einstellungen, ohne Zusatz-Tool und ohne Admin-Rechte. Terminals Einstellungen öffnen (`Ctrl+,`) und unter **Darstellung** beide aktivieren:

- „Immer ein Symbol im Infobereich anzeigen" (`alwaysShowNotificationIcon`) — hält ein dauerhaftes Tray-Icon als Anker bereit: Ein Einzelklick stellt das Fenster wieder her, ein Rechtsklick listet es auf.
- „Terminal bei Minimierung im Infobereich ausblenden" (`minimizeToNotificationArea`) — Minimieren schickt das Fenster dann in den Infobereich (den System-Tray) statt in die Taskleiste: Der Taskleisten-Button verschwindet und alles läuft weiter, das Diktieren eingeschlossen (es ist hotkey-gesteuert und funktioniert bei verstecktem Fenster).

Einmaliger Handgriff: Windows steckt ein neues Tray-Icon zunächst ins Überlauf-Ausklappmenü (das `^`-Chevron) — das Terminal-Icon einmal von dort in den sichtbaren Tray-Bereich ziehen, damit es erreichbar bleibt. Zwei ehrliche Grenzen: Beide Einstellungen sind **global**, wirken also auf *jedes* Windows-Terminal-Fenster (und Minimieren trayt immer das ganze Fenster, nie einen einzelnen Tab) — belanglos, wenn man das Terminal sonst nicht nutzt, eine bewusste Wahl, wenn doch; und der Weg braucht Windows Terminal — unter dem klassischen `conhost`-Host (ältere Setups oder wenn man das Standard-Terminal umgestellt hat) gibt es diese Schalter nicht. Unter Windows 10 ist Terminal installierbar und als Standard-Terminal setzbar. Die GUI-Schalter sind der saubere Weg — Terminals `settings.json` von Hand zu editieren ist nicht nötig.

</details>

**Einstellungen in `config.py`:** Die Konfiguration besteht bewusst aus einfachen Konstanten mit Kommentaren. Was die meisten anpassen:

- `DEFAULT_API` — die API beim Start, wenn weder eine `defaults`-Überschreibung noch eine gemerkte Engine greift (`"elevenlabs"`, `"soniox-live"`, `"soniox"`, `"groq-large"`, `"groq"`); ohne Code-Änderung überschreibbar im `defaults`-Block der `personal_settings.json` (oben).
- `DICTATION_LANGUAGES` — die Sprachen, die du diktierst, Default `["de", "en"]`. Zwischen Deutsch und Englisch musst du nichts umstellen. Artefakt-Filter und Tuning zielen auf Deutsch. Die Groq-Engines erkennen die Sprache selbst und lesen diesen Wert nicht.
- `HOTKEYS` — die Standard-Tastenkombinationen. Zum Ändern besser den `hotkeys`-Block der `personal_settings.json` nutzen (oben); `config.py` hält die Defaults. Tasten sind Buchstaben, Ziffern, F-Tasten, Navigations- und Pfeiltasten, der Ziffernblock, Pause und Rollen — alle mit festen Tastencodes auf jedem Layout. Alles andere (Sonderzeichen wie `#`, Nicht-ASCII-Buchstaben) wird mit einer Warnung in `thoughtborne.log` abgelehnt, und der Default bleibt.

Weitere Einstellungen (parallele Transkriptionen, Audio-Trimming, …) sind als Kommentare direkt in `config.py` dokumentiert.

**Oder dem Coding-Agenten sagen.** Die Konfigurations-Strategie des Projekts ist lesbarer Code statt einer ausufernden Konfigurationsfläche ([VISION.md](VISION.md)): die gewünschte Änderung dem eigenen KI-Coding-Agenten beschreiben — [`AGENTS.md`](AGENTS.md) gibt ihm die Spielregeln für dieses Repo.

### Maustasten als Hotkeys

Auch Maustasten können Thoughtborne steuern — der Weg führt über die Maussoftware: Bei den meisten Mäusen lässt sich in der Software des Herstellers (oft schon installiert, sonst dort herunterladbar) einer Taste eine Tastenkombination zuweisen. Dort einfach die gewünschte Thoughtborne-Kombination eintragen — beim Druck auf die Maustaste sendet die Maus dann die Kombination, und Thoughtborne erkennt sie wie einen normalen Hotkey.

Ein cooler Tipp sind auch Mausgesten, wenn deine Maussoftware sie anbietet: die Maustaste gedrückt halten und in eine Richtung ziehen. So passt das komplette Diktieren auf eine einzige Taste — zum Beispiel die mittlere: nach oben ziehen startet die Aufnahme, nach links ziehen fügt ein, nach rechts ziehen fügt ein und drückt Enter, nach unten ziehen transkribiert nur (zum späteren Einfügen). Ob Gesten verfügbar sind, hängt von Software und Mausmodell ab — mit Logitechs Options+ geht es zum Beispiel.

Wenn du keine Maussoftware hast: Das kostenlose [X-Mouse Button Control (XMBC)](https://www.highrez.co.uk/downloads/XMouseButtonControl.htm) belegt die Tasten jeder Maus mit Tastenkombinationen, unabhängig vom Hersteller (unterstützt allerdings keine Gesten, nur Tastenbelegung).

## Troubleshooting

**PyAudio-Installation schlägt fehl (pip-Weg).** PyAudio liefert offizielle Windows-Wheels für Python 3.11–3.13 — `pip install` braucht dort keinen Compiler. Ein Build-Fehler heißt meist Python 3.14: auf 3.13 wechseln oder den uv-Weg nutzen (uv wählt automatisch ein passendes Python).

**Die Einstellungs-App öffnet sich unter Python 3.13.0 nicht.** Genau dieser CPython-Patch hat einen Fehler, der tkinter in einer virtuellen Umgebung unter Windows zerstört — das Einstellungs-/Onboarding-Fenster stürzt beim Start ab (`Can't find a usable init.tcl`); das Diktier-Tool selbst ist nicht betroffen. Python 3.13.1 oder neuer nutzen, oder ein beliebiges 3.11–3.12; jede Version außer 3.13.0 ist in Ordnung. Der uv-Weg umgeht das bereits (er baut auf 3.13.0 keine venv); auf dem pip-Weg den Interpreter selbst wählen (z. B. `py -3.12 -m venv .venv`).

**`python` öffnet den Microsoft Store.** Das ist der Store-Alias-Stub auf einem Rechner ohne Python — den `py`-Launcher nutzen (wie in den pip-Befehlen oben) oder den uv-Weg.

**`winget` nicht gefunden.** uv über die [offizielle Installationsanleitung](https://docs.astral.sh/uv/getting-started/installation/) installieren oder den pip-Weg nehmen.

**Das Tool startet, aber kein Audio / leere Transkripte.** Mikrofon-Berechtigung in Windows prüfen (Einstellungen > Datenschutz und Sicherheit > Mikrofon) und das Standard-Eingabegerät; `thoughtborne.log` protokolliert, welches Eingabegerät genutzt wurde.

**Mit einem Bluetooth-Headset fehlt der Anfang des Diktats.** Zu Beginn einer Aufnahme muss ein Bluetooth-Headset meist erst vom Musik- in den Telefonbetrieb umschalten, und so lange liefert sein Mikrofon keinen Ton. Das kann eine Sekunde oder länger dauern, während die Konsole die Aufnahme schon als laufend anzeigt. Verkürzen kann Thoughtborne das Umschalten nicht. Es hilft, vor dem Sprechen einen Moment zu warten. Oder du wählst in Windows (Einstellungen > System > Sound) ein USB- oder eingebautes Mikrofon als Standard-Eingabegerät und nutzt das Headset nur zum Hören.

**Ein Hotkey registriert sich nicht** (eine `FAILED:`-Zeile im Start-Log). Ein anderes Programm besitzt die Kombination bereits — globale Hotkeys sind in Windows exklusiv. Die Kombination im `hotkeys`-Block der `personal_settings.json` ändern (`config.py` hält die Defaults) — siehe [Anpassung](#anpassung).

**Einfügen bewirkt in einem bestimmten Fenster nichts.** Die Ziel-App läuft mit erhöhten Rechten (als Administrator), und Windows' User Interface Privilege Isolation (UIPI) blockiert simulierte Eingaben aus einem nicht-erhöhten Prozess — das Transkript entsteht, landet aber nirgends, das Diktat scheint also zu verschwinden. Um in Admin-Fenster zu diktieren, Thoughtborne selbst mit erhöhten Rechten starten: Rechtsklick auf `Thoughtborne.bat` im Explorer — oder auf den Startmenü-Eintrag **Thoughtborne** (der Installer legt ihn in der `cmd.exe /c`-Form an, sodass *Als Administrator ausführen* per Rechtsklick angeboten wird; eine selbst angelegte Verknüpfung braucht dieselbe Form — siehe den Start-Tipp) — und *Als Administrator ausführen* wählen; der UAC-Dialog nennt *Windows-Befehlsprozessor*, weil Windows Batch-Dateien über `cmd.exe` ausführt. Es kann immer nur eine Instanz laufen — globale Hotkeys sind in Windows exklusiv. Startet man Thoughtborne, während es schon läuft, bemerkt das zweite Fenster das, zeigt einen kurzen Hinweis und schließt sich selbst; die laufende Instanz behält die Tasten. Vor dem Start einer erhöhten Kopie ist also nichts aufzuräumen — soll aber die *erhöhte* die Tasten halten, zuerst die laufende Instanz schließen (`Strg+Alt+4`), dann erhöht starten.

**Erster Start sehr langsam oder schlägt offline fehl.** uv lädt einmalig Python und die Dependencies; dafür braucht es dieses eine Mal Internet.

**API-Fehler.** Keys in der `.env` und die Internetverbindung prüfen; im Free Tier die [Limits](#die-modell-aufstellung) im Blick behalten.

## Für Entwickler

Thoughtborne ist schlichtes Python — ein Skript, das man startet, kein Paket, das man installiert — mit acht Laufzeit-Dependencies und ohne Framework. Die Teile, die es nur unter Windows geben kann, sprechen über `ctypes` direkt mit Win32: die globalen Hotkeys in `hotkey_manager.py`, die Zwischenablage und die simulierten Tastenanschläge in `output_handler.py` (die Audio-Aufnahme läuft über PyAudio). Alles, was nicht zwingend Windows braucht, ist bewusst in kleine, reine Stdlib-Module mit je einem eigenen Test-Treiber herausgezogen — `typed_cap.py`, `hotkey_parse.py`, `engine_memory.py`, `restart_signal.py`, `console_ui.py` —, eine Konvention dieses Repos und kein Zufall: Genau diese Trennung macht ein Windows-Tool von einem Linux-Rechner aus prüfbar. Die fünf Transkriptions-Engines liegen hinter einer gemeinsamen `AbstractTranscriber`-Schnittstelle in `transcriber.py`, erzeugt von einer Factory anhand der Engine-ID; die Einstellungs-App (`thoughtborne_settings.py`) ist schlichtes tkinter, auch dort kein Framework.

Es gibt keine pytest-Suite: Verifiziert wird über eine Leiter aus 29 eigenständigen Test-Treibern, die weder Windows noch ein Test-Framework brauchen. `python3 run_tests.py` fährt sie alle in unter einer Minute durch und gibt pro Treiber eine Urteilszeile aus, und [GitHub Actions](.github/workflows/tests.yml) führt denselben Befehl bei jedem Push und jedem Pull Request aus (Python 3.11 und 3.12, unter Xvfb, damit die display-abhängigen Einstellungs-Prüfungen wirklich laufen statt übersprungen zu werden). Über der Leiter stehen die zwei Dinge, die sie nicht erreicht: eine [Windows-Sandbox-Prüfstrecke](sandbox/README.md), die Thoughtborne in eine Wegwerf-VM installiert und bis zu einem echten, transkribierenden Selbsttest treibt, und Prüfungen von Hand für das, was nur ein echter Windows-Desktop zeigt.

- [`DECISIONS.md`](DECISIONS.md) — die getroffenen Produktentscheidungen; vor jeder Verhaltensänderung nachzulesen, damit eine bereits gefällte Entscheidung nicht unbemerkt wieder aufgemacht wird.
- [`RELEASING.md`](RELEASING.md) — das Release-Ritual.
- [`AGENTS.md`](AGENTS.md) — die Spielregeln für dieses Repo, für Menschen und KI-Coding-Agenten gleichermaßen.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`SECURITY.md`](SECURITY.md) — wie ein Pull Request aussehen sollte und wie sich Sicherheitsrelevantes vertraulich melden lässt.

Thoughtborne ist seit 2023 das tägliche Diktierwerkzeug seines Maintainers und um die Prioritäten eines täglichen Nutzers herum gebaut: Transkripte, die gut genug sind, um sie ungelesen an ein LLM zu schicken, und das zuerst auf Deutsch; ein Diktat, das nie verloren geht — jede Aufnahme wird archiviert, bevor sie transkribiert wird, und eine fehlgeschlagene Transkription lässt sich per `Ctrl+Alt+R` aus dem Archiv wiederholen; Bedienung ausschließlich per Hotkey, wobei die Konsole eine Statusanzeige ist und kein Bedienfeld; immer das beste verfügbare Modell für Deutsch, alle paar Monate neu bewertet; und nur Anbieter, die mindestens ein Opt-out vom Training auf Nutzerdaten bieten ([VISION.md](VISION.md)). Der Code entsteht mit KI-Coding-Agenten unter der Regie des Maintainers — die Commit-Trailer nennen sie — und wird an diesen Prioritäten gemessen wie jeder andere Beitrag auch: durch das Entscheidungslog oben und eine Testleiter, die bei jedem Push läuft.

## Projekt & Links

- [thoughtborne.app](https://thoughtborne.app) — die Projekt-Website.
- [VISION.md](VISION.md) — warum es das Tool gibt, der Qualitätsmaßstab, was Entscheidungen leitet (englisch).
- [CHANGELOG.md](CHANGELOG.md) — was sich geändert hat, Release für Release.
- [LICENSE](LICENSE) — MIT.
- Für KI-Coding-Agenten: [AGENTS.md](AGENTS.md) (Arbeiten in diesem Repo) · [llms-install.md](llms-install.md) (geführtes Setup).
- **macOS:** [thoughtborne-macos](https://github.com/timwessels/thoughtborne-macos) — ein früherer macOS-Ableger, archiviert und nicht mehr betreut. Wer heute ein aktuelles Thoughtborne auf macOS will, portiert sinnvollerweise die heutige Windows-Version, statt diesen Code weiterzuentwickeln — das macOS-Repo löst die macOS-spezifische Schicht bereits (globale Hotkeys, Audio-Aufnahme, Einfügen an der Cursor-Position). Forks sind willkommen.

Issues und Contributions sind willkommen — [`CONTRIBUTING.md`](CONTRIBUTING.md) sagt, was dabei hilft, und alles Sicherheitsrelevante läuft über [`SECURITY.md`](SECURITY.md) statt über den öffentlichen Tracker. Thoughtborne ist seit 2023 das tägliche Arbeitswerkzeug des Maintainers und wird aktiv gepflegt.
