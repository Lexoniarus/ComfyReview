# ComfyReview Implementation Audit

**Dokumentklasse:** `CURRENT_CODE`.

## Vergleichsbasis und Umfang

Die Standalone-Trennung beginnt beim ursprünglichen Experimentcommit
`34c4aba`. Sein Dateistand ist unverändert auf
`reference/character-chronicles-experiments-2026-11-02` erhalten, nach der lokal
freigegebenen Datenbankbereinigung unter `5e9157a7b9199c3ef40d08695607176fbed01a58`.
Die Originalhistorie liegt im externen Backup. Der Arbeitsbranch
`refactor/comfyreview-standalone` führt nur ComfyReviews Bildwerkzeuge weiter.
Die Git-Differenz zur Referenz zeigt entfernte Experimentbereiche und die
angepassten gemeinsamen Grenzen. Die Datenbankversion bleibt v18.

## Erhaltene Runtime

- Review, Ranking, Arena-Bildvergleich, Curation und deren V2-API.
- Bild-/Generation-UIDs, unveränderliche Prompt-/LoRA-Revisionen und Provenienz.
- Katalog, Inhaltsstufen, Scope-Abfragen und Bild-/Render-Analytics.
- Generator, versionierte Blueprints, Compiler, ComfyUI-Provider,
  asynchrone Beobachtung, Output-Collection und explizite Recovery.
- Aktuelle Katalogkompatibilität, historische Snapshot-/Adaptionsübernahme,
  Katalog-Recovery und Generatorzustands-Reparatur.

## Nachweisgrenzen

Ein grünes Gate belegt den tatsächlich geprüften Stand und Testumfang.
Es ist keine reale Hardware-, Bedien-, Privatdaten- oder Cutover-Abnahme.
Frühere CI-Ergebnisse sind keine Freigabe des neuen Branches.

## Prüfung der Standalone-Trennung am 2026-11-02

`python scripts/quality.py` wurde auf dem aus `34c4aba` abgeleiteten
Standalone-Arbeitsstand ausgeführt und endete mit `quality gate passed`:

- 766 Python-Tests bestanden.
- 183 Frontend-Tests in 36 Dateien bestanden.
- 15 Playwright-Browserregressionen bestanden.
- 5.515 Statements im definierten Python-Core, keine fehlenden Statements,
  100 % Statement-Coverage; Scope und Grenzwert bleiben unverändert.
- Formatierung, Linting, mypy, Pyright, Frontend-Typprüfung, Architektur und
  Funktionsmanifest sind Bestandteil des ausgeführten Gates. Die bestehende
  Legacy-Diagnosebaseline wurde nicht vergrößert.
- Dokumentationsprüfer und Linktests bestanden separat.

Der zusätzliche Standalone-Verhaltenstest verwendet die echte
Kompositionswurzel und eine temporäre Canonical-v18-Datenbank. Er verbietet
externe HTTP-Verbindungen, erhält absichtlich ungültige lokale
Experimentdateien unverändert, rendert die Kernoberflächen und prüft 404 für
die entfernten Spielendpunkte. Historische Operatorberichte behalten ihre
geprüften Originalkörper. Lokale Cocos-Editor-/Build-Caches bleiben ignoriert.

Diese Nachweise ersetzen keine manuelle Produkt- oder echte ComfyUI-Abnahme.

## Integrationsprüfung am 2026-11-03

Integrationsziel ist nach Bestätigung des Projektinhabers `master`, dessen
Remote-Stand bei dieser Prüfung `190cec7` ist. Der frühere Standalone-Branch
hat 473 zusätzliche Vorfahren gegenüber diesem Ziel und wird deshalb nicht
als vollständige Commit-Kette übernommen. Der neue Integrationsbranch erhält
einen einzelnen Standalone-Integrationscommit direkt auf `origin/master`.
Sein Dateibaum entspricht dem geprüften Stand einschließlich Cache-Korrektur;
die bisherigen Standalone- und Experimentreferenzen bleiben erhalten.

Der vollständige Quality-Gate besteht mit 771 Python-, 183 Frontend- und
15 Playwright-Tests sowie 100 % Statement-Coverage für 5.524 Core-Statements.
Ein zusätzlich aus dem Git-Index exportierter Dateibaum ohne `.git`, lokale
`.env`, Runtime-Datenbanken oder Editor-/Build-Caches besteht ebenfalls alle
771 Python-Tests. Die Entwicklungsabhängigkeiten stammen dabei aus derselben
installierten virtuellen Umgebung; dies ist kein frischer Paketinstallations-
oder plattformübergreifender CI-Nachweis.

Die Cache-Korrektur wird durch gemeinsame Diagnose-/Generator-Abläufe in beiden
Aufrufreihenfolgen, Offline-Fallback, leere Providerantworten, Lesefehler,
Schreibfehler und fehlgeschlagenen atomaren Dateiersatz geprüft.

Im aktuellen Dateibaum wurden keine versionierten Runtime-Datenbanken,
Modell-/Schlüsseldateien oder Treffer der verwendeten privaten Pfad-,
Private-Key-, GitHub-Token- und Credential-URL-Muster gefunden. Ein zusätzlicher
Musterscan über 428 Text-Blobs der bestehenden `master`-Historie ergab keine
Treffer der geprüften Credential-Muster. Das ist kein vollständiger
Secret-Scanner-Nachweis. Zum Zeitpunkt dieses Musterscans waren frühere
SQLite-Blobs von `arena.sqlite3` und `data/playground.sqlite3` noch enthalten.
Ihre anschließende lokale Entfernung ist unten gesondert dokumentiert; ein
vollständiger Nachweis aller denkbaren privaten Inhalte ist damit nicht gegeben.

Weder Remote-Branches noch GitHubs Standardbranch wurden verändert. Merge,
Push und manuelle Produktabnahme sind eigene nachfolgende Entscheidungen.

## Lokale Git-Historienbereinigung am 2026-11-03

Der Projektinhaber hat die Sicherung der gesamten bisherigen Historie samt
Experimenten und die anschließende lokale Entfernung alter Datenbankdateien
freigegeben. Push und Merge sind ausdrücklich ausgeschlossen.

- Externes Git-Bundle mit allen Referenzen und Reflog-Historie sowie zusätzlich
  ein vollständiges Archiv des ursprünglichen `.git`-Verzeichnisses erstellt.
  Ein separater Restore stimmt in allen 57 Referenzen mit dem Original überein;
  `git fsck --full` des Restores besteht. Bundle-SHA256:
  `c04d219ff9df33be6c60baf86c290cb85e45d195e3a7e4568bc9b9dc1e55ef92`.
- Mit isoliert installiertem `git-filter-repo` 2.47.0 ausschließlich die Pfade
  `arena.sqlite3` und `data/playground.sqlite3` aus der lokalen Historie entfernt.
  Alle 622 erreichbaren Commits behalten Elternbeziehungen, Autoren,
  Zeitstempel und Texte; jeder Dateibaum ist bis auf diese beiden Pfade identisch.
  Auch annotierte Tagtexte und alle bisherigen Referenznamen bleiben erhalten.
- Sämtliche erreichbaren Blob-Inhalte der bereinigten Historie auf den
  SQLite-Dateikopf geprüft: kein Treffer. Alle fünf historischen Datenbank-Blobs
  sind nach Bereinigung alter Reflogs und Garbage Collection im aktiven
  Repository auch über ihre Objekt-IDs nicht mehr vorhanden. Ein bereits zuvor
  vorhandenes, unvollständiges SQLite-Objektfragment aus einem abgebrochenen
  Git-Schreibvorgang ist ebenfalls extern gesichert und aus `.git` entfernt.
- Alle 57 lokalen Referenzen einschließlich Archiv-Tags, Stash, interner
  Referenzen und Remote-Tracking-Referenzen geprüft. Beide Worktrees behalten
  ihren Dateistand; der vorhandene Stash bleibt nutzbar. Alle 119 vorab erfassten
  ignorierten lokalen Datenbankdateien sind nach SHA256 unverändert.
- Die Commit-Zuordnung, Wiederherstellungsanleitung, ursprünglichen
  veröffentlichten Ref-IDs und detaillierten Prüfberichte liegen im externen
  Backup. Archivierte Operatorberichte im Repository bleiben unverändert.
- `python scripts/quality.py` nach der lokalen Umschreibung erneut erfolgreich:
  771 Python-, 183 Frontend- und 15 Browsertests, 100 % Statement-Coverage
  für 5.524 Core-Statements; Formatierung, Linting, Typen, Architektur und
  Funktionsmanifest bestanden. Dokumentationsprüfer und alle sieben Link-/
  Archivtests bestanden separat. Dies ersetzt keine manuelle Owner-Abnahme.

Die lokalen Remote-Tracking-Referenzen gehören nun zur bereinigten Historie;
GitHub enthält weiterhin die alten IDs. Ein normaler Fetch kann die alte
Historie erneut einführen. Die spätere Veröffentlichung braucht einen eigenen,
koordinierten Plan für die betroffenen Remote-Referenzen und weitere Klone.
Es gab keinen Push, Merge, privaten Daten-Cutover oder Wechsel des GitHub-
Standardbranches. [Wiederherstellung](OPERATIONS.md#git-historienbereinigung-vom-2026-11-03).
