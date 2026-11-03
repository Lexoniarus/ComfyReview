# Bestätigte ComfyReview-Grenzen

**Dokumentklasse:** `DECIDED_FOR_SCOPE`. Stand: 2026-11-03.

- Eigenständiges Werkzeug für Bilder, Prompts, LoRAs und Sampler inklusive
  native ComfyUI-Generation; keine Spiel-/Charakter-Laufzeit.
- Eine kanonische writable ComfyReview-SQLite, stabile Identitäten und
  reproduzierbare historische Generierungsdaten.
- Keine stillen Startup-Migrationen. Bestehende Datenbanken nur nach Backup
  und mit expliziter Migration in eine getrennte Ausgabedatei ändern.
- Lokale Bilder, Datenbanken, Modelle, Mappings und Geheimnisse nicht committen.
- Die Originalhistorie einschließlich der Experimente bleibt im externen,
  wiederherstellungsgeprüften Git-Backup erhalten. Die am 2026-11-03 ausdrücklich
  freigegebene lokale Umschreibung entfernt historische Datenbankdateien;
  der Dateistand der Experimentreferenz bleibt dabei unverändert.
- Keine Veröffentlichung oder Integration dieser Historienbereinigung ohne
  gesonderten Auftrag.
- Keine kostenpflichtigen externen KI-Aufrufe für die Standalone-Trennung.
- Automatisierte Prüfungen und abschließende Owner-Abnahme getrennt halten.

[Engineering-Regeln](../AGENTS.md), [Betrieb](OPERATIONS.md).
