# Offene Arbeiten und Abnahme

Stand: 2026-11-03. Dieses Dokument führt die verbleibenden Arbeiten am
eigenständigen ComfyReview zusammen. Aktuelle Zuständigkeiten stehen in der
[Architektur](ARCHITECTURE.md), verbindliche Regeln in [AGENTS.md](../AGENTS.md).

## Erledigter Umfang

- Bildbewertung, Top/Worst, Arena-Vergleich, Kuration, Katalog, Analytics und
  nativer ComfyUI-Generator bilden den aktiven Umfang.
- Spiele-/Charakter-Laufzeiten und ihre Ressourcen sind aus der Anwendung
  entfernt. Bestehende Experimentbranches und lokale ignorierte Daten bleiben
  erhalten.
- Die Originalhistorie ist extern gesichert; die historischen Datenbankdateien
  sind aus den lokalen Git-Referenzen und dem aktiven Objektbestand entfernt.
- Capability-Diagnose und Generator verwenden einen gemeinsamen Cache-Besitzer.
- Alle Seiten verwenden eine gemeinsame, pro App konfigurierte Jinja-Umgebung.
  Der Template-Pfad hängt nicht vom Arbeitsverzeichnis ab.
- Katalog-Updates ohne neue Inhaltsstufe erhalten den gespeicherten Wert
  innerhalb derselben Transaktion. Eine explizite neue Stufe bleibt möglich.
- Historische Protokolle, Entwürfe und doppelte Status-/Regeldokumente sind aus
  dem aktiven Dokumentbaum entfernt und auf einer Referenz erhalten.

## Nächste Bereinigungsschritte

1. **Ungenutzte Helfer entfernen:** `prompt_store.py`, alte Metadatenansichten,
   Prompt-Label-Service, Placeholder-Helfer und unbenutzte Pfad-/Dropdown-
   Funktionen. Zugehörige Tests und Container-Existenzprüfungen gezielt abbauen.
2. **Dormante Profile stilllegen:** unbenutzten Python-/Repository-CRUD,
   Identitätsgenerator und Browser-Editor entfernen. V18-Tabellen zunächst
   erhalten; die Schemaänderung wäre ein eigener versionierter Schritt.
3. **Browser-Zustand vereinheitlichen:** die nur getestete `DraftSession`
   entfernen und verbleibende Abbruchverträge an der aktiven `VariantSession`
   prüfen. `GeneratorStatePersistence` bleibt erhalten.
4. **Alte Analytics-Kette abbauen:** unbenutzte Recommendations-/Parameter-
   Präsentation und ältere Berechnungswege entfernen. Aktive Scope-,
   Kompositions- und Render-Guidance-Abfragen samt Sichtbarkeitsregeln erhalten.
5. **Generator-Orchestrierung herauslösen:** Quellenwahl, Snapshot-Prüfung,
   LoRA-Auflösung und Prompt-Zusammensetzung von Einzel- und Batch-Vorbereitung
   zusammenführen. HTTP-Routen übersetzen anschließend nur ihre DTOs.
6. **Bild-Lesemodelle verkleinern:** den unbenutzten Listen-/Metadatenweg des
   Output-Katalogs abbauen; aktiven Review-Resolver, Dateiprüfung und stabile
   IDs erhalten. Nicht benötigte Metadaten aus dem Review-Vertrag entfernen.
7. **Importgrenzen schließen:** umfangreiche Paket-Reexports ausdünnen,
   Offline-Importer aus Runtime-Importketten lösen und Lösch-Dateioperationen
   aus `services/` hinter den vorhandenen Provider-Port verschieben.
8. **Kompatibilitätsrouten eingrenzen:** externe Verbraucher alter Formular-
   und Playground-Endpunkte klären. Beibehaltene Adapter führen auf dieselben
   fachlichen Verträge; nicht mehr benötigte Endpunkte ausdrücklich stilllegen.

Jeder Schritt aktualisiert Funktionsmanifest, Coverage-Listen und bestehende
Diagnosebaseline passend zum entfernten Code. Grenzwerte werden nicht
abgesenkt. Gemischte Testdateien werden aufgeteilt; aktive UID-, Provenienz-,
Abbruch-, Rollback- und Sichtbarkeitsverträge bleiben erhalten.

Größere Aufteilungen von CLI, Schema-Migrationen und wiederholtem Fixture-
Aufbau sind nachgelagerte Arbeiten. Unterstützte Importpfade und deren
Quellschutz werden nicht wegen ihres historischen Namens entfernt.

## Prüf- und Abnahmegrenzen

Die automatisierte Nachprüfung vom 2026-11-03 besteht nach der Bereinigung:
778 Python-, 183 Frontend- und 15 Browsertests; 100 % Statement-Coverage für
5.524 Core-Statements. Das vollständige Gate endet mit `quality gate passed`.
Formatierung, Linting, Typen, Architektur und Funktionsmanifest bestehen.

Vor Integration läuft `python scripts/quality.py` vollständig, zusätzlich
Dokumentationsprüfer und Linktests. Die beiden Fehlerkorrekturen besitzen
Regressionen gegen die tatsächliche App-Konfiguration beziehungsweise echte
temporäre SQLite-Datenbanken. Tests verwenden keine privaten Runtime-Dateien.

Die abschließende reale Bedien-, ComfyUI- und Privatdatenabnahme bleibt beim
Projektinhaber. Private Katalog-Normalisierung und Cutover sind nicht durch
diese Code-/Dokumentationsarbeit ausgeführt oder freigegeben.

Der bereinigte Stand wurde am 2026-11-03 auf GitHubs `master` veröffentlicht;
`master` ist dort der Standardbranch. Die bestehenden Experimentbranches und
Archivtags bleiben unverändert. Ihre historischen Git-Objekte und weitere Klone
sind dadurch nicht bereinigt; siehe [Betrieb](OPERATIONS.md#git-referenzen).
