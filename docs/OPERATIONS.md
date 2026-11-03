# Betrieb und Wiederherstellung

Die folgenden Befehle sind die implementierten Wartungsschnittstellen.
Konfiguration und Einstieg stehen im [README](../README.md), fachliche
Datenverträge im [Datenmodell](DATA_ARCHITECTURE.md). Die Hilfe eines
Unterbefehls zeigt dessen Optionen:

```powershell
python -m comfyreview --help
python -m comfyreview canonical-db upgrade --help
```

Schreibende Wartung auf privaten Daten erfordert ein geprüftes Backup und die
für den jeweiligen Befehl vorgesehene Quellenprüfung. Die Anwendung vor
Import, Installation oder Austausch ihrer Datenbank beenden. Die Beispiele
hier sind keine Aussage, dass eine private Migration ausgeführt wurde.

## Kanonische Datenbank

```powershell
python -m comfyreview canonical-db validate
python -m comfyreview canonical-db upgrade `
  --output data/rehearsals/comfyreview-upgraded.sqlite3 `
  --backup-dir data/backups/canonical
```

Das Upgrade erzeugt eine neue Ausgabe; die Quelle wird nicht überschrieben.
Der optionale Parameter `--generator-state` importiert ausdrücklich einen
validierten historischen Generatorzustand. Ein alter JSON-Zustand ist kein
Laufzeit-Fallback. Vor Installation die Ausgabe prüfen und mit der echten
Anwendung getrennt erproben.

Die abgeleitete Bildgeometrie kann neu aufgebaut werden:

```powershell
python -m comfyreview canonical-db rebuild-image-geometry
```

Dieser Befehl liest PNG-Abmessungen und ersetzt die Geometrieprojektion.
Quelldateien und Bildpfade bleiben unverändert.

## Historische Daten importieren

Audit und schreibender Import sind getrennte Schritte. Die Reports halten
Quellen, Hashes und Konflikte fest; Import validiert diese Evidenz erneut und
legt vor seinen kanonischen Schreibvorgängen ein Backup an.

```powershell
python -m comfyreview legacy-output audit
python -m comfyreview legacy-output import --backup-dir data/backups/legacy-output
python -m comfyreview legacy-features audit
python -m comfyreview legacy-features import --backup-dir data/backups/legacy-features
python -m comfyreview legacy-prompts audit
python -m comfyreview legacy-prompts import --backup-dir data/backups/legacy-prompts
python -m comfyreview legacy-compositions audit
python -m comfyreview legacy-compositions import --backup-dir data/backups/legacy-compositions
```

- `legacy-output` übernimmt unterstützte historische PNG-/Custom-Node-Sidecar-
  Paare und Provenienz; es ist kein beliebiger PNG-Ordnerimport. Native
  Generatorausgaben benötigen diesen Pfad nicht.
- `legacy-features` übernimmt vorhandene Bewertungs-, Arena- und Kurationsdaten.
- `legacy-prompts` übernimmt den früheren Playground-Katalog.
- `legacy-compositions` ergänzt nur eindeutig beweisbare Revisionsbindungen;
  zusätzliche oder unklare historische Promptteile werden nicht erfunden.

Ein normaler Schreibfehler löst Transaktions-Rollback aus. Eine Wiederherstellung
aus Backup erfolgt, wenn der resultierende Datenbankzustand nicht sicher
validiert werden kann. Quellen und Bilddateien werden durch diese Importe
nicht redaktionell umgeschrieben. Reports und Backups bleiben lokal.

Historische getrennte Datenbanken lassen sich ausdrücklich warten:

```powershell
python -m comfyreview legacy-db validate
python -m comfyreview legacy-db upgrade --backup-dir data/backups/legacy
```

Sie sind keine zweite Datenbankarchitektur der normalen Anwendung.

## Katalog normalisieren und Provenienz wiederherstellen

```powershell
python -m comfyreview catalog-normalization audit
python -m comfyreview catalog-normalization rebuild `
  --output data/rehearsals/comfyreview-normalized.sqlite3
```

Der Audit erzeugt einen Report und ein privates redaktionelles Mapping.
Rebuild verlangt ein vollständiges geprüftes Mapping und unveränderte
Quellhashes. Er erhält Character-Daten und baut die übrigen auswählbaren
Katalogteile nach dem Mapping neu auf; alte generation-only Provenienz bleibt
von der aktuellen Auswahl getrennt. Bewertungs-/Vergleichs-/Kurationszustände
können dabei planmäßig neu aufgebaut beziehungsweise zurückgesetzt werden.
Das Verfahren ist keine verlustfreie Umbenennung des gesamten Bestands.

Eine Ausgabe lässt sich mit der Produktions-Kompositionswurzel auf einem
separaten Port erproben:

```powershell
$env:COMFYREVIEW_DATABASE=(Resolve-Path data/rehearsals/comfyreview-normalized.sqlite3).Path
$env:COMFYREVIEW_PORT="8016"
python main.py
```

Nach dem Beenden die temporären Umgebungsvariablen entfernen. Eine durch
Probebewertungen veränderte Rehearsal-Datei wird nicht installiert.

`catalog-normalization rebuild --replace` ist die explizite Installation
eines frisch erzeugten Ergebnisses. Sie erzeugt **kein zusätzliches Backup**.
Vorher müssen ein unabhängiges geprüftes Backup, unveränderte Quellen und das
überprüfte Mapping vorliegen; die Anwendung muss beendet und das Ergebnis
vom Projektinhaber akzeptiert sein. Dieses Dokument führt den Cutover nicht aus.

Weitere gezielte Werkzeuge sind vorhanden:

| Befehl | Aufgabe |
| --- | --- |
| `catalog-normalization recovery-audit` / `recovery-rebuild` | Katalog und Bildbelege aus expliziten Evidenzquellen rekonstruieren; `--evidence` bewusst angeben |
| `catalog-normalization repair-generator-state` | Generatorzustand aus vorhandenem kanonischem Bestand in eine neue Ausgabe übernehmen |
| `legacy-provenance audit` / `recover` | Nachgewiesene historische Rezepte in einer neuen Datenbank vervollständigen |
| `content-levels audit` / `recover` | Geprüfte redaktionelle Inhaltsstufen in eine neue Ausgabe übernehmen |

`recover`-/Rebuild-Ausgaben sind getrennte Dateien. Private Mappings und
Rekonstruktionsberichte sind kein Bestandteil dieses Repositorys.

## Generierung und Promotion abgleichen

```powershell
python -m comfyreview generation reconcile GENERATION_UID
python -m comfyreview generation reconcile GENERATION_UID --prompt-id PROMPT_ID
python -m comfyreview prompt-promotions audit
python -m comfyreview prompt-promotions reconcile
```

Generierungs-Reconciliation kann Status und vorhandene Outputs abgleichen,
sendet aber nicht automatisch einen neuen Auftrag. `--prompt-id` nur mit
bestätigter externer Identität verwenden. Ein weiterhin ungeklärter Zustand
bleibt `reconciliation_required`.

Promotion-Audit ist lesend; `reconcile` kann Promotion-Fakten ergänzen.
Fehlgeschlagene Promotions rollen eine bereits gespeicherte Bewertung nicht
zurück. Die Ableitung lässt sich idempotent wiederholen.

## Git-Referenzen

`master` ist der GitHub-Standardbranch für das eigenständige ComfyReview.
Bestehende Card-Battler-/Character-Branches werden durch die Dokumentations-
und Fehlerbereinigung nicht verändert oder gelöscht.

Die folgenden zusätzlichen Referenzen sind lokal erhalten:

- `reference/character-chronicles-experiments-2026-11-02` erhält den früheren
  Experiment-Dateistand unter `5e9157a7b9199c3ef40d08695607176fbed01a58`.
- `reference/comfyreview-before-documentation-cleanup-2026-11-03` erhält unter
  `ed2742f` sämtliche Dokumente vor ihrer Zusammenführung, einschließlich
  unveränderter historischer Berichte und der bisherigen Designreferenz.

Die am 2026-11-03 lokal entfernten alten Datenbank-Blobs sind weiterhin im
externen Originalarchiv gesichert. Archivkennung: `2026-11-03-120202`.
Es enthält Git-Bundle, vollständiges ursprüngliches `.git`-Archiv,
SHA256-Manifest, Commit-Zuordnung und Wiederherstellungsanleitung. Der Restore
aller 57 damaligen Referenzen und `git fsck --full` wurden vor der Bereinigung
geprüft. Ignorierte lokale Runtime-Bilder und Datenbanken selbst sind kein
Bestandteil des Git-Bundles.

Aus dem Archivverzeichnis lässt sich die Originalhistorie nach Hashprüfung
in einen **neuen** Mirror wiederherstellen:

```powershell
git clone --mirror ComfyReview-before-db-cleanup.bundle recovered-original.git
git -C recovered-original.git fsck --full
```

Das Archiv enthält absichtlich die alten Datenbank-Blobs und bleibt privat.
Am 2026-11-03 wurde die bereinigte Historie ausschließlich auf GitHubs
`master` veröffentlicht und `master` als Standardbranch gesetzt. Die bisherige
Remote-Spitze wurde vor dem gezielten Push gegen die geprüfte Originalsicherung
abgeglichen; eine exakt gebundene Lease schützt vor gleichzeitigem Überschreiben
neuer Remote-Arbeit.

Die vorhandenen Card-Battler-/Experimentbranches und Archivtags behalten ihre
ursprünglichen Referenzen. Alte Datenbankobjekte können darüber weiterhin auf
GitHub erreichbar sein; die Veröffentlichung ist keine Bereinigung sämtlicher
GitHub-Referenzen oder weiterer Klone. Ein Fetch dieser Historien kann die alten
Objekte lokal erneut einführen. Diese Referenzen wurden weder gelöscht noch
mit einem Mirror-/Sammel-Force-Push überschrieben.
