# ComfyReview Projektstatus

**Dokumentklasse:** `CURRENT_STATUS`. Scope-Entscheidung: 2026-11-02.

ComfyReview wird als eigenständiges Bildwerkzeug weitergeführt. Review,
Ranking, paarweiser Arena-Vergleich, Curation, Prompt-/LoRA-Katalog,
Analytics und Generator sind der aktive Produktumfang.

Die vorherige Experimentbasis ist mit unverändertem Dateistand als lokaler
Referenz-Branch gesichert. Ihre ursprüngliche Historie (`34c4aba`) liegt im
externen Git-Backup vor der Datenbankbereinigung. Die Trennung entfernt deren
Laufzeitabhängigkeiten, Oberflächen und Ressourcen, ohne lokale Datenbanken zu
ändern. Neuere ComfyReview-
Generator-/Katalogkorrekturen bleiben erhalten.

Automatisierte Prüfung, manuelle Produktabnahme und privater Daten-Cutover
sind getrennte Nachweise. Details: [Implementation Audit](IMPLEMENTATION_AUDIT.md),
[Refactor](REFACTOR_PLAN.md) und [aktuelle Arbeit](ACTIVE_WORK.md).

Das gemeinsame Quality-Gate der Integrationsprüfung vom 2026-11-03 besteht mit
771 Python-,
183 Frontend- und 15 Browsertests sowie 100 % Statement-Coverage im definierten
Python-Core. Die [genauen Prüfgrenzen](IMPLEMENTATION_AUDIT.md) bleiben relevant;
manuelle Bedien-/Provider-Abnahme und weitere interne Bereinigung sind offen.

`master` ist als zukünftiger Hauptbranch bestätigt. Ein neuer lokaler
Integrationsbranch enthält den geprüften Standalone-Dateistand und einen
Dokumentationsnachtrag auf dem lokal bereinigten `master`; bestehende
Experiment-/Standalone-Branches bleiben mit ihren Dateiständen erhalten. Die
Capability-Snapshots haben einen gemeinsamen Besitzer. Push,
Merge und die Umstellung von GitHubs Standardbranch sind noch nicht erfolgt.
Die alten SQLite-Blobs von `arena.sqlite3` und `data/playground.sqlite3` sind
nach ausdrücklicher Freigabe am 2026-11-03 aus allen lokalen Git-Referenzen und
dem aktiven Objektbestand entfernt. Die ursprüngliche Historie ist extern
vollständig gesichert und wiederherstellungsgeprüft. GitHub enthält weiterhin
die ursprüngliche Historie; ein Fetch kann sie lokal wieder einführen.
Details und Prüfgrenzen: [Implementation Audit](IMPLEMENTATION_AUDIT.md).
