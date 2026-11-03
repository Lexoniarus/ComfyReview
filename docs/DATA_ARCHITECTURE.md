# Datenmodell

Die Laufzeit hat eine kanonische schreibbare SQLite-Datenbank:
standardmäßig `data/comfyreview.sqlite3`, überschreibbar durch
`COMFYREVIEW_DATABASE`. Der implementierte Schematyp ist **v18**. Das ist
keine Aussage über den Versionsstand einer privaten vorhandenen Datenbank.

Die maßgeblichen DDL- und Upgrade-Verträge stehen in
[`canonical_schema.py`](../comfyreview/repositories/sqlite/canonical_schema.py).
Dieses Dokument beschreibt Besitz und Semantik; es dupliziert kein
vollständiges SQL-Schema oder historisches Upgrade-Protokoll.

## Identitäten und kanonische Fakten

| Bereich | Kanonische Daten |
| --- | --- |
| Generation | `generations`, Sampler-Stufen, Prompt-/LoRA-Bindungen, Status und Provenienz |
| Bild | `images` mit `image_uid`, Generierungsbezug, Output-Rolle, Hash und aktuellen Dateipfaden |
| Review | Append-only `review_events` mit Bewertung, Löschen und Wiederherstellung |
| Vergleich | `arena_matches` mit Bildreferenzen |
| Kuration | Eine aktuelle `curation_assignments`-Zuordnung je Bild |
| Prompt-Katalog | Komponenten, unveränderliche Revisionen, Atomverwendungen und explizite Kompositionen |
| LoRA-Katalog | Stabile Definitionen, unveränderliche Trigger-/Default-Revisionen und tatsächliche Generierungsverwendung |
| Inhaltsstufen | Katalog-/Generierungswerte und manuelle Bildklassifikationsereignisse |
| Generatorzustand | Render-/Seed-Singleton, Prompt-Rollen und geordnete revisionierte LoRAs |
| Workspace | Darstellungs-, Inhalts- und Kurationspräferenzen |

`image_uid`, `generation_uid`, Komponenten- und Revisions-IDs sind Identität.
PNG-/Sidecar-Pfade sind veränderliche Attribute. Eine Verschiebung erzeugt
keine neue Bildidentität und ändert keine historischen Beziehungen.

## Bewertung und aktueller Zustand

`review_events` ist die unveränderliche Entscheidungshistorie. Aktuelle
Bewertung, Löschstatus, Summen und Ranglisten sind daraus abgeleitet.
Wiederbewertung eines gelöschten Bildes schreibt `restore` und `rating` in
derselben Transaktion. Arena-Entscheidung und ihre Bewertungen sind atomar.

`images.deleted_at`, `current_image_reviews`, `image_review_summary` und
weitere Aggregate sind Projektionen. Die alten Namen `image_reviews` und
`deleted_images` sind Kompatibilitätsansichten, keine zweite schreibbare
Bewertungsquelle. Bewertung und Löschung schreiben keine vollständigen
Prompt-/Bild-Metadaten als neue Wahrheit pro Ereignis.

## Prompt-Rezepte und aktuelle Komposition

Ein Atom besitzt kanonischen Text. Position, Scope und Gewicht gehören zur
jeweiligen Verwendung; `weight_milli` speichert das Gewicht numerisch.
Eine Revision ist ein unveränderliches geordnetes Rezept. Gerenderte ganze
Prompts bleiben reproduzierbare Snapshots und sind keine zweite frei
editierbare Quelle.

Der Standard einer Komponente folgt dem neuesten Promotion-Fakt.
`latest_revision` bezeichnet die historische Revisionsnummerierung.
Dedupplizierte Kandidaten und eine eigene append-only Historie der manuellen
Variantenauswahl erhalten auch die Folge A → B → A korrekt. Eine redaktionelle
Auswahl ist nicht erst nach ihrer ersten Generierung relevante Domänendaten.

Die ursprüngliche Generierungskomposition und deren vollständiger Prompt
bleiben unverändert. Eine versionierte aktuelle Bild-Katalogkomposition kann
die heutige Zuordnung für Handoff, Analyse und Attribution bestimmen.
Globale Qualitäts-/Inhaltspolicies sind versioniert und an Generationen
gebunden. Nur ausdrücklich ausgewählte oder verwendete Kompositionen werden
persistiert; kein vollständiges kartesisches Produkt aller Möglichkeiten.

`prompt_components.catalog_role` trennt auswählbare Katalogeinträge von
generation-only Provenienz. Frühere Komponenten dürfen dadurch erhalten
bleiben, ohne unbemerkt wieder in den aktuellen Katalog zu gelangen.

## LoRAs und Inhaltsstufen

Neue Generierungen binden die tatsächlich gewählte LoRA-Revision samt
Model-/CLIP-Stärken. Eine normalisierte Verwendung benötigt einen wirksamen
Graph-Zweig und exakten Triggernachweis im passenden Prompt-Scope.
Unverbundene, wirkungslose oder nicht belegte Loader bleiben allenfalls rohe
Provenienz; sie bestimmen keine Inhaltsstufe.

Die automatische Generierungsstufe folgt den verwendeten Prompt-Komponenten
und wirksamen LoRA-Revisionen. Eine explizite Bildüberschreibung hat Vorrang.
Ein gemeinsames SQLite-Sichtbarkeitsprädikat filtert die Bild-Lesemodelle nach
der effektiven Stufe. Die aktivierte Workspace-Auswahl muss mindestens eine
Stufe enthalten; `standard` ist nicht verpflichtend.

Ein Katalog-Update ohne neue Inhaltsstufe erhält den gespeicherten Wert
innerhalb der Transaktion. Eine explizit angegebene Stufe kann ihn ersetzen.

## Provenienz und Outputs

Native Generierungen verwenden ComfyUI-API-Status, History und rohe
Output-Beschreibungen. Identität, Output-Rolle, Hash und normalisierte
Generierungsdaten werden kanonisch persistiert. Bewegte Dateien ändern diese
Identität nicht. Ein JSON-Sidecar ist keine Voraussetzung für neue Ausgaben.

Rohe Workflows und historische Metadaten können zur Nachvollziehbarkeit
erhalten bleiben. Historische Custom-Node-Sidecars sind ausschließlich
Audit-/Importquellen. Nicht eindeutige oder unvollständige historische
Zuordnungen bleiben unbekannt und werden nicht aus aktuellen Revisionen
erraten.

## Abgeleitete Daten und Kompatibilität

Geometrie, Bewertungsaggregate, aktuelle Zustände und Lernprojektionen sind
als abgeleitete Daten identifizierbar. `image_geometry_projection` lässt sich
aus PNG-Abmessungen neu aufbauen. Evidenzbaselines und aktuelle Projektionen
ersetzen nicht die zugrunde liegenden Ereignisse oder Prompt-Revisionen.

Profil-Tabellen und einige frühere Spalten bleiben in v18 als ruhende
Migrationskompatibilität erhalten. Generierungsprofile sind keine aktive
Oberfläche oder API. Die geplante Entfernung unbenutzten CRUD-Codes ist von
einer künftigen versionierten Schemaänderung zu trennen.

Alte separate SQLite-Dateien sind nur explizite Audit-/Importquellen oder
Gegenstand von `legacy-db`-Wartung. Die normale Review-/Arena-/Kurations-
Laufzeit schreibt nicht parallel in diese Dateien. Ignorierte lokale
Experimentdatenbanken sind keine Laufzeiteingaben.

## Änderungen und Wiederherstellung

Startup validiert ein vorhandenes unterstütztes Schema oder initialisiert
eine neue Datenbank. Upgrades bestehender Datenbanken sind explizit,
versioniert und erzeugen zunächst eine getrennte Ausgabedatei. Backup,
validierte Ausgabe und endgültiger privater Cutover sind eigene Schritte.
Diese Repository-Bereinigung migriert keine privaten Daten.

Importbefehle binden ihre Berichte an Quellhashes und prüfen diese vor dem
Schreiben erneut. Die jeweilige Transaktion umfasst zusammengehörende
Mutationen; ComfyUI- und Dateisystemzugriffe finden außerhalb offener
SQLite-Schreibtransaktionen statt. Befehle und deren konkrete Backup-
Eigenschaften stehen im [Betriebsdokument](OPERATIONS.md).

[Architektur](ARCHITECTURE.md) · [Offene Arbeiten](REFACTOR_PLAN.md)
