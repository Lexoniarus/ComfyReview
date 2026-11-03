# Bestätigte ComfyReview-Grenzen

**Dokumentklasse:** `DECIDED_FOR_SCOPE`. Stand: 2026-11-02.

- Eigenständiges Werkzeug für Bilder, Prompts, LoRAs und Sampler inklusive
  native ComfyUI-Generation; keine Spiel-/Charakter-Laufzeit.
- Eine kanonische writable ComfyReview-SQLite, stabile Identitäten und
  reproduzierbare historische Generierungsdaten.
- Keine stillen Startup-Migrationen. Bestehende Datenbanken nur nach Backup
  und mit expliziter Migration in eine getrennte Ausgabedatei ändern.
- Lokale Bilder, Datenbanken, Modelle, Mappings und Geheimnisse nicht committen.
- Der erhaltene Experiment-Referenzstand wird nicht umgeschrieben.
- Keine kostenpflichtigen externen KI-Aufrufe für die Standalone-Trennung.
- Automatisierte Prüfungen und abschließende Owner-Abnahme getrennt halten.

[Engineering-Regeln](../AGENTS.md), [Betrieb](OPERATIONS.md).
