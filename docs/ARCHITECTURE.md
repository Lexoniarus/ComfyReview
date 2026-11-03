# Architektur

ComfyReview ist eine FastAPI-/Jinja-Anwendung mit nativen JavaScript-Modulen.
Der aktive Umfang ist Bildbewertung, Vergleich, Kuration, Katalog, Analyse und
ComfyUI-Generation. Verbindliche Regeln stehen in [AGENTS.md](../AGENTS.md),
noch offene Abweichungen im [Bereinigungsplan](REFACTOR_PLAN.md).

## Einstieg und Lebenszyklus

`app.py` stellt `app` für ASGI bereit; `main.py` startet Uvicorn mit den
konfigurierten Netzwerk-/SSL-Einstellungen. Beide verwenden dieselbe
Kompositionswurzel in `comfyreview/bootstrap.py`.

`build_application_container()` verdrahtet Einstellungen, Repositories,
Provider und Anwendungsschnittstellen. `create_app()` registriert Routen,
statische Dateien und genau eine Jinja-Umgebung je App. Diese verwendet
`Settings.templates_directory`; Seiten werden über
`comfyreview.api.templates.render_page()` gerendert. Weder das aktuelle
Arbeitsverzeichnis noch eine zweite App bestimmen ihren Template-Pfad.

Der FastAPI-Lifespan bereitet Laufzeitverzeichnisse vor, validiert oder
initialisiert die kanonische Datenbank und startet den Generation-Worker.
Beim Beenden wird dessen begrenzter Shutdown angefordert. Schema-Upgrades
sind separate Wartungsbefehle.

## Module

| Bereich | Zuständigkeit |
| --- | --- |
| `routers/` | HTTP-Eingaben, Antworten und Seitenrouten |
| `comfyreview/api/` | HTTP-Präsentation, Zugriff auf App-Ressourcen, Templates |
| `comfyreview/application/` | Anwendungsfälle, Policies, typisierte Ports und Ergebnisse |
| `comfyreview/domain/` | Prompt-Atome und ihre fachlichen Werte |
| `comfyreview/repositories/` | SQLite-Persistenz und Dateiquellen für Blueprints/Cache |
| `comfyreview/providers/` | ComfyUI, Ausgabedateien und externe Dateisystemoperationen |
| `comfyreview/importers/` | Explizite Offline-Audits, Import und Recovery |
| `services/` | Verbleibende Präsentationsadapter und noch umzuziehende Altteile |
| `static/js/` | Browser-Komponenten, Controller und gemeinsamer API-Client |

Die Zielrichtung ist HTTP → Anwendung → injizierter Port → Adapter. Einige
Generator-Abläufe liegen noch im Router; außerdem enthält `services/` noch
Dateisystemlogik. Diese Stellen sind technische Schulden, keine Vorlagen für
neuen Code.

## Bildbewertung und Kuration

Die Oberflächen verwenden `ImageContextQueryService` und kanonische Bild-UIDs.
Der Review-Resolver prüft zugehörige Dateien innerhalb des Ausgabeordners.
Ein JSON-Sidecar ist für ein kanonisch registriertes Bild optional.

`ReviewService` validiert die Entscheidung und koordiniert Persistenz und
gegebenenfalls Löschvormerkung. Der Repository-Eintrag referenziert bestehende
Bild-/Generierungsidentitäten; eine Bewertung erzeugt keine neue Provenienz.
Wiederbewertung eines gelöschten Bildes protokolliert Wiederherstellung und
Bewertung atomar. Arena schreibt Vergleich und zugehörige Bewertungsereignisse
ebenfalls in einer Transaktion.

Dateilöschung und Kuration verwenden reversible Verschiebungen. Die
Dateioperation geschieht ohne offene SQLite-Schreibtransaktion. Scheitert der
anschließende Datenbankeintrag, wird die Verschiebung zurückgenommen;
Kompensationsfehler werden gesondert gemeldet. Bildidentitäten bleiben bei
Dateiverschiebungen stabil.

## Katalog und Generator

Prompt-Komponenten und LoRAs haben stabile IDs und unveränderliche Revisionen.
Atomtext und numerisches Gewicht sind getrennt. Eine Inhaltsänderung kann
einen Kandidaten erzeugen; der durch Promotion gewählte Standard bleibt davon
unabhängig. Historische Generationen behalten ihre konkreten Revisionen.

Die aktuelle Katalog-API überträgt eine explizite Inhaltsstufe. Alte
Formular-Updates ohne dieses Feld erhalten die gespeicherte Stufe. Das
Repository liest den bisherigen Wert innerhalb derselben Schreibtransaktion,
die Name, Tags und gegebenenfalls Prompt-Kandidat aktualisiert.

Der Generator besitzt seinen Zustand direkt: Prompt-Auswahl, LoRAs, Seed und
Render-Einstellungen. Historischer Bild-Snapshot und Anpassung an den
aktuellen Katalog sind unterschiedliche Quellenmodi. Varianten bleiben bis
zur ausdrücklichen Generierung vorübergehende Vorbereitungen.

`WorkflowCompiler` übersetzt fachliche Einstellungen und Blueprint-Rollen
in einen API-Graph. Der ComfyUI-Provider übernimmt Submission, Status,
History und rohe Output-Beschreibungen. `GenerationOutputCollector` validiert
Dateien über seine Dateiquelle und persistiert die kanonischen Outputs.
Eine Zeitüberschreitung beim Client bedeutet keine gescheiterte Generierung;
unklare Submission-Zustände bleiben explizit abzugleichen.

`GenerationLifecycleWorker` beobachtet aktive Generierungen. Recovery kann
vorhandene Ausgaben erneut erfassen, ohne automatisch einen neuen Auftrag zu
senden. Neue Generierungen benötigen weder Sidecar noch Export-Custom-Node.

## Analyse und Fähigkeiten

`RenderGuidanceService` berechnet die aktiven Render-Empfehlungen für Analyse
und Generator. Beobachtete Ergebnisse und berechnete Kandidaten bleiben
unterscheidbar. Prompt-Kompositionen haben eigene kanonische Abfragen.
Ältere, nicht mehr aufgerufene Analysewege sind noch abzubauen.

`ComfyUiCapabilityService` besitzt den gemeinsamen Capability-Snapshot und
den einzigen Cache-Schreibweg. Diagnose und Generator projizieren diesen
Snapshot für ihre Ansichten; sie besitzen keine getrennten Cache-Schreiber.

## Browser und Prüfungen

Jinja rendert Seiten und Bootstrap-Werte. ES-Module greifen über den
gemeinsamen `ApiClient` auf `/api/v2` zu. Stateful Komponenten verwalten ihre
Listener, Timer und Requests und geben sie über `dispose()` frei.

Python-Verhaltenstests prüfen temporäre Datenbanken und Provider-Fakes.
Vitest prüft Browser-Module; Playwright prüft die echten Seiten gegen die
Produktions-Kompositionswurzel mit einer isolierten Datenbank und einem
lokalen ComfyUI-Testanbieter. Request-Tracing verbindet HTTP-Anfrage,
Anwendung und Hintergrundarbeit über strukturierte Logs.

[Datenmodell](DATA_ARCHITECTURE.md) · [Betrieb](OPERATIONS.md) · [README](../README.md)
