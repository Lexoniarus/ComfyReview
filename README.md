# ComfyReview

ComfyReview ist ein eigenständiges Werkzeug zum Bewerten, Vergleichen,
Kuratieren und Auswerten von ComfyUI-Bildern. Der native Generator gehört zum
Produkt: Prompts, LoRAs und Sampler-Einstellungen lassen sich bearbeiten,
vergleichen und anhand vorhandener Bilder wieder übernehmen.

## Funktionen

- Review mit unveränderlicher Bewertungshistorie und stabilen Bild-UIDs.
- Top/Worst, paarweiser Arena-Bildvergleich und Curation.
- Übersichten und Analysen für Prompt-Kombinationen und Render-Einstellungen.
- Versionierter Prompt-/LoRA-Katalog mit Inhaltsstufen und Bildbelegen.
- Generator mit ComfyUI-API, Workflow-Compiler, Verlauf und Output-Recovery.
- Historische Bildübernahme als exakter Snapshot oder ausdrücklich angepasst
  an den aktuellen Katalog; keine stillschweigende Umdeutung alter Prompts.

## Start

Python 3.11+ und eine eigene ComfyUI-Instanz mit den im Blueprint benötigten
Nodes und Modellen werden vorausgesetzt.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Standardadresse: `http://127.0.0.1:8000`. Unter macOS/Linux die Umgebung mit
`source .venv/bin/activate` aktivieren.

Konfiguration: [`.env.example`](.env.example) als lokale `.env` kopieren.
Umgebungsvariablen überschreiben Dateieinträge. Die Implementierung liegt in
[`comfyreview/settings.py`](comfyreview/settings.py).

| Variable | Aufgabe |
| --- | --- |
| `COMFYREVIEW_OUTPUT_ROOT` | ComfyUI-Bildausgabeverzeichnis |
| `COMFYREVIEW_DATABASE` | Kanonische ComfyReview-SQLite-Datei |
| `COMFYREVIEW_DATA_DIR` | Lokale Daten und Cache |
| `COMFYREVIEW_COMFYUI_BASE_URL` | ComfyUI-API, Standard `http://127.0.0.1:8188` |
| `COMFYREVIEW_WORKFLOWS_DIR` | Versionierte Workflow-Blueprints |
| `COMFYREVIEW_PORT` | HTTP-Port, Standard `8000` |

Neue Generatorausgaben benötigen keinen Metadaten-Export-Custom-Node und
keinen JSON-Sidecar. Historische Ausgaben können über den expliziten,
auditierten [Legacy-Import](docs/LEGACY_OUTPUT_IMPORT.md) übernommen werden.

## Daten und Betrieb

Die Anwendung verwendet eine kanonische SQLite-Datenbank, Schema v18.
Vorhandene unbekannte oder ältere Schemata werden beim Start nicht automatisch
migriert. Die Standalone-Trennung verändert keine bestehenden Datenbanken.
Backups, Migrationen und Cutover sind eigene Operatoraufgaben:
[Betrieb](docs/OPERATIONS.md) und [Datenarchitektur](docs/DATA_ARCHITECTURE.md).
Datenbanken, Bilder, lokale Pfade, Modelle und Zugangsdaten bleiben außerhalb
von Git. Alte Experimentdateien im lokalen Datenverzeichnis bleiben erhalten
und werden von der Standalone-Laufzeit nicht geöffnet.

## Entwicklung und Prüfungen

```powershell
pip install -r requirements-dev.txt
npm ci
npx playwright install chromium
python scripts/quality.py
```

Das gemeinsame Gate prüft Formatierung, Linting, Typen, Python- und
Frontendtests, Browserregressionen, Core-Coverage, Architektur und das
Funktionsmanifest. Manuelle Bedien- und echte ComfyUI-Abnahme führt der
Projektinhaber durch. [Engineering-Regeln](AGENTS.md).

## Erhaltene Experimentreferenz

Card Battler, Character Lab, Character Chronicles und der Cocos-Client sind
kein Bestandteil der Standalone-Anwendung. Deren Dateistand liegt unverändert
auf `reference/character-chronicles-experiments-2026-11-02`,
Commit `5e9157a7b9199c3ef40d08695607176fbed01a58`.
Die alte Git-Historie einschließlich Originalcommit `34c4aba` wurde vor der
lokalen Datenbankbereinigung vom 2026-11-03 extern gesichert und durch
Wiederherstellung geprüft. Die bereinigte Historie verwendet neue Commit-IDs.
Dieser Git-Branch enthält den versionierten Code und seine Dokumentation;
ignorierte lokale Datenbanken und Bilder werden durch Git nicht gesichert.
Die Historienbereinigung wurde nicht veröffentlicht.
[Betrieb und Wiederherstellung](docs/OPERATIONS.md#git-historienbereinigung-vom-2026-11-03),
[Dokumentationsübersicht](docs/README.md).
