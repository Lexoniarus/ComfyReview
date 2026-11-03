# ComfyReview Bereinigung und Abnahme

**Dokumentklasse:** `CURRENT_STATUS`.

## Aktueller Schnitt

Eigenständiges ComfyReview aus dem erhaltenen Experimentstand ableiten.
Bewertung, paarweiser Bildvergleich, Ranking, Curation, Prompt-/LoRA-Katalog,
Analytics und der native Generator bleiben aktiv. Die Canonical-v18-
Persistenz und lokale Daten bleiben erhalten. Der unveränderte Referenzstand
ist im [README](../README.md) benannt.

Der Schnitt entfernt die Spiele-/Charakter-/LM-Studio-Laufzeit, UI, Ressourcen,
CLI-Kommandos und ihre exklusiven Tests. Offline-Importfilter für historische
Experimentausgaben bleiben zum Schutz des normalen Bildbestandes bestehen.

## Danach getrennt bearbeiten

- Unbenutzte Prompt-/Metadaten-Helfer und Frontend-Komponenten abbauen.
- Dormante Profil-CRUD- und alte Analytics-Pfade prüfen und stilllegen.
- Fachliche Generator-Orchestrierung aus HTTP-Routen herauslösen.
- Importwege, Template-Laden und Fixture-Zuständigkeiten vereinheitlichen.
- CLI und Schema-Migrationsadapter fokussieren, ohne Daten zu verwerfen.

Diese Folgearbeiten sind mit der Scope-Trennung nicht automatisch erledigt.

## Abnahme

Das gemeinsame Quality-Gate bleibt für den neuen Umfang verpflichtend.
Python-Core-Coverage und Funktionsmanifest werden nicht abgeschwächt.
Verhaltenstests müssen weiterhin Bewertung/Restore/Delete, Vergleich,
Curation-Rollback, Revisionen, Sichtbarkeit, Generator-Handoff, ComfyUI-
Submission, asynchrone Beobachtung und Recovery schützen.

Der Projektinhaber prüft anschließend reale Bedienung und ComfyUI-Generation.
Kein automatisierter Test ersetzt private Daten-/Cutover- oder Hardwareabnahme.

## Integrationsprüfung am 2026-11-03

`master` ist als zukünftiger Hauptbranch bestätigt. Der bisherige
Standalone-Branch enthält noch die Experimenthistorie als Vorfahren. Er darf
nicht unverändert per normalem Merge auf `master` übernommen werden.
Ein neuer Integrationsbranch wird direkt auf `origin/master` aufgebaut und
übernimmt nur den abschließend geprüften Standalone-Dateistand. Bestehende
Branches und die Experimentreferenz behalten ihre Dateistände. Ihre
ursprünglichen Commit-IDs sind im externen Backup gesichert; die lokale
Datenbankbereinigung vom 2026-11-03 schreibt ihre Vorfahren um. GitHubs derzeitiger
Standardbranch ist noch `refactor/review-boundary`; seine spätere Umstellung
auf `master` gehört zur gesonderten Veröffentlichung/Integration.

Der bestätigte Capability-Cache-Fehler ist durch einen gemeinsamen Besitzer,
typisierte Cache-Snapshots, atomaren Dateiersatz und verbraucherübergreifende
Verhaltenstests behoben. Die übrigen Folgearbeiten oben bleiben offen.

Die freigegebene lokale Historienbereinigung vom 2026-11-03 ist abgeschlossen:
`arena.sqlite3` und `data/playground.sqlite3` sind nach geprüftem externem Backup
aus allen lokalen Referenzen und dem aktiven Git-Objektbestand entfernt.
Die ursprüngliche Historie bleibt vollständig wiederherstellbar. GitHub und
weitere Klone sind damit noch nicht bereinigt; Veröffentlichung und Integration
bleiben offen. [Nachweise](IMPLEMENTATION_AUDIT.md).
