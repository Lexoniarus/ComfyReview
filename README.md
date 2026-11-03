# ComfyReview

ComfyReview bewertet und vergleicht Bilder aus ComfyUI. Es verbindet
Bildübersichten, Bewertungen und Kuration mit einem Prompt-/LoRA-Katalog,
Analysen der Generierungseinstellungen und einem eigenen ComfyUI-Generator.

## Was die Anwendung bietet

- **Prüfen:** Bilder bewerten oder löschen; Entscheidungen bleiben als
  Bewertungshistorie erhalten.
- **Top / Worst und Arena:** bewertete Bilder durchsuchen und Bilder paarweise
  vergleichen.
- **Kuration:** Bilder vorhandenen Sets zuordnen und verschieben, ohne ihre
  Identität oder Bewertungshistorie zu verlieren.
- **Katalog:** Prompt-Komponenten und LoRAs mit unveränderlichen Revisionen,
  expliziten Gewichten und Inhaltsstufen bearbeiten.
- **Analyse:** beobachtete Prompt-Kombinationen und Render-Einstellungen anhand
  vorhandener Bildbewertungen untersuchen. Berechnete Empfehlungen sind als
  solche gekennzeichnet.
- **Generator:** Prompts, LoRAs und Sampler-Einstellungen zusammenstellen,
  Varianten vorbereiten, prüfen und an ComfyUI senden. Bildübernahmen können
  einen historischen Snapshot erhalten oder ausdrücklich an den aktuellen
  Katalog angepasst werden.

## Einrichtung

Für die Anwendung werden Python 3.11 oder neuer und eine separat laufende
ComfyUI-Instanz benötigt. Node.js 24 wird nur für die Entwicklung und die
Frontend-Prüfungen gebraucht. Die folgenden Befehle im Repository-Verzeichnis
ausführen:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Unter macOS/Linux die Umgebung mit `source .venv/bin/activate` aktivieren und
die Beispielkonfiguration mit `cp .env.example .env` kopieren. Eine vorhandene
lokale `.env` beibehalten und gezielt anpassen.

In `.env` mindestens die Verbindung und den gemeinsamen Bildausgabeordner
prüfen. `COMFYREVIEW_OUTPUT_ROOT` muss auf die Dateien zeigen, die ComfyUI
tatsächlich erzeugt. Bei einer entfernten ComfyUI-Instanz muss dieses
Verzeichnis auch für ComfyReview zugänglich sein.

| Einstellung | Standard / Bedeutung |
| --- | --- |
| `COMFYREVIEW_COMFYUI_BASE_URL` | `http://127.0.0.1:8188` |
| `COMFYREVIEW_OUTPUT_ROOT` | `output/` im Repository; an ComfyUI anpassen |
| `COMFYREVIEW_DATABASE` | `data/comfyreview.sqlite3` |
| `COMFYREVIEW_DATA_DIR` | `data/` für lokale Daten und Cache |
| `COMFYREVIEW_WORKFLOWS_DIR` | `<Datenverzeichnis>/workflows/` |
| `COMFYREVIEW_HOST`, `COMFYREVIEW_PORT` | `127.0.0.1`, `8000` |
| `COMFYREVIEW_SOFT_DELETE_TO_TRASH` | `false`; bei `true` gelöschte Dateien im Papierkorb behalten |

Umgebungsvariablen überschreiben `.env`-Einträge. Weitere Einstellungen stehen
in [`.env.example`](.env.example) und
[`comfyreview/settings.py`](comfyreview/settings.py).

Der mitgelieferte [Standard-Blueprint](data/workflows/default-character/v4.json)
benötigt die dort aufgeführten ComfyUI-Nodes und das Upscale-Modell
`4x-AnimeSharp.pth`. Dazu gehören unter anderem `StringConcatenate`,
`ImageSharpen` und `ImageScale`. Fehlende Fähigkeiten werden vor der
Generierung geprüft. Ein Metadaten-Export-Custom-Node oder JSON-Sidecar ist
für neue Generierungen nicht erforderlich.

```powershell
python main.py
```

Anschließend [http://127.0.0.1:8000](http://127.0.0.1:8000) öffnen. Unter
**Einstellungen → ComfyUI** lässt sich die Verbindung prüfen.

## Bilder und Daten

ComfyReview liest seinen Bildbestand aus einer kanonischen SQLite-Datenbank,
aktuell Schema v18. Neue Generatorausgaben werden dort registriert. Das
Einstellen eines Ausgabeordners allein importiert keine vorhandenen Bilder;
für unterstützte historische Daten gibt es explizite Audit-/Importbefehle.

Eine neue Datenbank wird beim Start angelegt. Vorhandene ältere oder unbekannte
Schemata werden nicht automatisch migriert. Datenbankdateien, Bilder, Modelle,
Backups und Zugangsdaten gehören nicht ins Git-Repository.

**Löschen verändert auch die Bilddateien.** Mit
`COMFYREVIEW_SOFT_DELETE_TO_TRASH=true` bleiben sie unter `_trash` im
Ausgabeordner erhalten; andernfalls werden die vorgemerkten Dateien nach dem
erfolgreichen Datenbankeintrag entfernt. Ein fehlgeschlagener Datenbankeintrag
löst die Rücknahme des Dateiverschiebens aus.

Wartung, Import und Wiederherstellung: [Betrieb](docs/OPERATIONS.md).

## Entwicklung

```powershell
python -m pip install -r requirements-dev.txt
npm ci
npx playwright install chromium
python scripts/quality.py
```

Das gemeinsame Gate prüft Formatierung, Linting, Typen, Python- und
Frontendtests, Browserregressionen, Core-Coverage, Architektur und das
Funktionsmanifest. Es verwendet isolierte Testdaten und einen lokalen
ComfyUI-Testanbieter. Die abschließende Prüfung der echten Oberfläche,
ComfyUI-Instanz und privaten Daten übernimmt der Projektinhaber.

| Dokument | Inhalt |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Verbindliche Engineering-Regeln |
| [Architektur](docs/ARCHITECTURE.md) | Module und Zuständigkeiten |
| [Datenmodell](docs/DATA_ARCHITECTURE.md) | Identitäten, Fakten und Projektionen |
| [Betrieb](docs/OPERATIONS.md) | Wartungs- und Wiederherstellungsbefehle |
| [Offene Arbeiten](docs/REFACTOR_PLAN.md) | Verbleibende Bereinigung und Abnahme |

## Repository-Umfang

Der Hauptbranch ist `master`. Er enthält das eigenständige ComfyReview
einschließlich Generator. Card Battler und Character Chronicles werden nicht
als Anwendungsteile mitgeführt. Ihre bestehenden Branches bleiben erhalten;
die Referenzen sind im [Betriebsdokument](docs/OPERATIONS.md#git-referenzen)
benannt.
