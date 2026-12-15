# Visual Preference Engine – Projektkonzept

**Status:** Konzept / offene Machbarkeitsprüfung, keine implementierte Funktion  
**Stand:** 15.12.2026  
**Ausgangsbasis:** ComfyReview `master`, Commit `5748ee8249560bb24cec5b2aba876b2f008422fc`

## 1. Vision und Abgrenzung

Eine eigenständige visuelle Präferenzanwendung soll aus wenigen Vergleichen
lernen, welche Gesichter eine Person individuell bevorzugt, und ihr anschließend
passende, bislang nicht gezeigte Gesichter aus einem validierten Bildpool
präsentieren können. Das Ziel ist weder ein allgemeingültiger Attraktivitätsscore
noch eine Bewertung realer Personen, sondern das Lernen einer subjektiven,
gegebenenfalls mehrgipfligen visuellen Präferenz.

Generative Bildmodelle bleiben Teil des Systems: Sie liefern kontrollierbare,
synthetische, vielfältige Beispiele. Die Generierung ist aber nicht der
Präferenzlernalgorithmus und erfolgt nicht bei jeder Nutzerentscheidung.
Der anfängliche Experimentierrahmen sind fotorealistische Gesichter eindeutig
erwachsener Frauen. Andere erwachsene Gesichtskategorien und Anime-Gesichter
sind denkbare spätere, getrennt validierte Domänen.

Ein späteres Produkt soll im Browser, auch auf Tablets, nutzbar sein. Zunächst
wird die Machbarkeit in kleinen Experimenten untersucht. Es wird keine
kostenpflichtige API, kein bezahlter GPU-Dienst und kein kostenpflichtiges
Hosting vorausgesetzt oder ohne ausdrückliche Freigabe genutzt. Bildproduktion
kann lokal erfolgen, Präferenzlernen soll ohne LLM-Aufruf und ohne Inferenz-
Tokenverbrauch pro Vergleich möglich sein. Strom, Speicher und späterer
öffentlicher Betrieb sind nicht automatisch kostenlos.

Dieses Konzept lebt bewusst auf einer separaten Feature-Branch, ähnlich den
früheren Card-Battler-Experimenten. Es ist keine Erweiterung des verbindlichen
Standalone-Produktumfangs von ComfyReview und kein Vorschlag, den vorhandenen
Master in eine öffentliche Mehrbenutzeranwendung umzubauen. Bei erfolgreichem
Nachweis kann daraus ein eigenständiges Projekt ausgegliedert werden.

## 2. Bestehende Basis und tatsächlich neue Komponenten

| ComfyReview-Bestand | Verwendungsabsicht bzw. Grenze |
| --- | --- |
| ComfyUI-Provider, WorkflowCompiler, Workflow-Blueprints | Produktionsinfrastruktur wiederverwenden; neuer bzw. austauschbarer Portrait-Workflow statt Bindung an einen bestimmten Checkpoint. |
| Prompt-Katalog, LoRA-Revisionen, Gewichte, Generierungssnapshots | Sollwerte und technische Herkunft dokumentieren; nicht als Beweis sichtbarer Merkmale behandeln. |
| GenerationOutputCollector, stabile Image-UIDs, Persistenz, Wiederherstellung | Bilder zuverlässig erfassen und neue Feature-Projektionen daran anbinden. |
| ArenaService, FairArenaPairingPolicy, Arena-Matches | Vorbild für Paarvergleiche und Historie. Aktuell faire Rotation und globale Rating-Ereignisse; keine nutzerspezifische aktive Lernlogik. |
| PromptVariantGuidanceService, RenderGuidanceService | Vorbild für beobachtete/errechnete Evidenz, Unsicherheit und Abdeckung. Heute auf Generierungsparametern und Ratings, nicht auf aus Bildern extrahierten Gesichtsmerkmalen. |
| ImageGeometryProjection | Bestehend, aber auf Auflösung und Seitenverhältnis bezogen; keine Gesichtsgeometrie. |

Neue fachliche Einheiten: **Visual Analysis Engine**, **Dataset/Pool Engine**
und **Preference Engine**. Die bestehende Bewertungshistorie wird nicht mit
individuellen Präferenzdaten vermischt. Die tatsächliche Wiederverwendung
erfolgt erst nach Prüfung der konkreten Schnittstellen, nicht durch Kopieren
des gesamten Repositories.

Referenzen: [Architektur](ARCHITECTURE.md),
[Datenarchitektur](DATA_ARCHITECTURE.md), [Engineering-Regeln](../AGENTS.md),
[Arena](../comfyreview/application/arena.py),
[Render Guidance](../comfyreview/application/render_guidance.py),
[Prompt Variant Guidance](../comfyreview/application/prompt_variant_guidance.py),
[Image Geometry](../comfyreview/application/image_geometry.py),
[Output Collection](../comfyreview/application/generation_outputs.py).

## 3. Architektur und geschlossener Loop

```mermaid
flowchart TD
    G[ComfyReview / Generierungsprovider] --> I[Generierter Kandidat mit Provenienz]
    I --> A[Visual Analysis Engine]
    A --> Q{Qualität und Merkmale validiert?}
    Q -->|Nein| R[Quarantäne, Fehlgrund und Generator-Evidenz]
    Q -->|Ja| P[Versionierter Bild- und Merkmalsbestand]
    P --> S[Adaptive Auswahl vorhandener Bilder]
    S --> U[Nutzerpräferenz: A / B / gleich / überspringen]
    U --> L[Persönliches Präferenzmodell]
    L --> S
    L --> O[Empfehlung und Unsicherheit]
    P --> C[Dataset Engine: tatsächliche Abdeckung]
    L --> C
    R --> C
    C --> D{Nachgewiesener Bedarf und Budget?}
    D -->|Ja, gezielter Produktionsbatch| G
    D -->|Nein| P
```

Der Online-Lernloop und der Offline-Produktionsloop werden entkoppelt.
Bereits geeignete Bilder werden über Nutzer und Sitzungen hinweg
wiederverwendet. Die Website benötigt im Normalfall nur freigegebene Bilder,
Merkmalsvektoren, Paarvergleiche und das leichte Präferenzmodell. Private
Generierungsdaten, Modellgewichte und ComfyUI selbst sind kein notwendiger
Teil des öffentlichen Online-Betriebs.

## 4. Visual Analysis Engine: Sollwert ist nicht Istwert

Zu einem Bild werden getrennte Daten geführt:

- **GenerationIntent / GenerationProvenance:** angeforderte Merkmale,
  Workflow- und Modellrevision, Prompt-Komponenten, Seed und tatsächlich
  verwendete Renderparameter.
- **VisualFeatureObservation:** aus dem fertigen Bild gemessene bzw.
  geschätzte Merkmale, Merkmalsvektor, Extraktorversion, Messqualität,
  Konfidenz und ggf. nicht verfügbare Merkmale.
- **ValidationResult:** akzeptiert, eingeschränkt verwendbar oder abgelehnt,
  jeweils mit nachvollziehbarem Grund; zusätzlich Soll-Ist-Abweichung.
- **PoolMembership:** tatsächliche Eignung und Merkmalsabdeckung, nicht die
  bloße Tatsache, dass ein bestimmter Prompt generiert wurde.

Kandidaten für die Merkmalsrepräsentation sind normalisierte Landmark- und
Geometrieverhältnisse (Gesichtsform, Kontur, relative Augen-/Nasen-/Mund-
Positionen), visuelle Embeddings und getrennt erfasste Erscheinungsmerkmale.
Licht, Pose, Perspektive, Mimik, Haare, Make-up, Hintergrund, Bildstil und
technische Bildqualität können Störvariablen oder eigenständige Präferenzen
sein. Sie müssen bewusst kontrolliert oder getrennt modelliert werden.
Die Erfassung von Gesichtseigenschaften soll nicht der Identifizierung
realer Personen dienen. Es werden keine Persönlichkeit, Gesundheit,
Ethnie oder anderen sensiblen Eigenschaften aus Gesichtern abgeleitet.

Detaillierung und Zuverlässigkeit der Merkmale sind offene technische Fragen.
Ein Embedding ist nicht automatisch ein gutes Modell menschlicher
Gesichtspräferenz. Messungen müssen auf synthetischen Testbildern
überprüft werden, u. a. durch variierende Beleuchtung und Perspektive desselben
synthetischen Gesichts sowie sichtbare Strukturvariationen bei konsistenter
Darstellung. Nach Möglichkeit erfolgt zusätzlich unabhängige manuelle
Stichprobenvalidierung. Fehlende oder unsichere Messungen bleiben fehlend
bzw. unsicher; sie werden nicht aus dem Prompt als Tatsachen aufgefüllt.

Anime benötigt ggf. einen eigenen Extraktor, eigene Kontrollvariablen und
einen separaten Pool. Die Architektur soll dies zulassen, ohne
Gleichwertigkeit verschiedener Modellräume zu unterstellen.

## 5. Dataset Engine: begrenzter Pool und kontrollierte Nachproduktion

Die theoretische Kombinatorik von Merkmalen ist groß. Es wird weder ein Bild
für jede Merkmalskombination erzeugt noch ein vollständiges kartesisches
Produkt materialisiert. Stattdessen wird eine hinreichend repräsentative
Abdeckung des **beobachteten**, validierten Merkmalsraums angestrebt.

- Initialer, diverser, begrenzter Produktionsbatch aus synthetischen Bildern.
- Qualitätsprüfung, Deduplikation bzw. Erkennung sehr ähnlicher Kandidaten,
  Überprüfung der Eignung und Merkmalsabdeckung.
- Abdeckung und Sättigung anhand der beobachteten Vektoren und relevanter
  Merkmalsdimensionen bestimmen, nicht nach Prompt-Kategorien zählen.
- Lücken nur priorisieren, wenn sie für Vielfalt, Lernunsicherheit oder
  Vorhersagequalität relevant sind und bestehende Bilder nicht genügen.
- Für jede Lücke ein explizites Ziel mit Toleranzbereich, maximale Versuche
  und Produktionsbudget vorsehen. Keine Dauerschleife.
- Eine annähernde Generierung verbessert ggf. die Abdeckung eines anderen
  Bereichs, zählt aber nicht als Erfüllung der Ziellücke.
- Historie gewünschter und erreichter Merkmale als Evidenz über die
  tatsächliche Steuerbarkeit eines Workflow-/Modellstandes erfassen.
- Bei wiederholten Fehlschlägen Ziel als derzeit nicht ausreichend
  erreichbar bzw. ungesichert markieren. Andere Workflows, kontrollierte
  Morph-/Referenzvarianten, inpainting oder bildkonditionierte Generierung
  können später getestet werden; deren Ergebnisse erneut unabhängig messen.
- Erst nach neuer Evidenz, verbesserten Verfahren oder expliziter Freigabe
  eine bislang nicht erreichbare Lücke erneut bearbeiten.

Erfolgszustand ist kein hypothetisch vollständiger Bildraum. Ein Pool gilt
für einen festgelegten Zweck als ausreichend, wenn die validierte Abdeckung
und die gemessene Empfehlungsqualität genügen und weitere Bilder unter
gegebenem Budget wenig zusätzlichen Nutzen bringen. Der Pool bleibt
versionierbar und kann gezielt erweitert werden, ohne jede Sitzung neu
generieren zu müssen.

Morphing kann als kontrollierter Versuch nützlich sein, ist aber keine
Garantie, dass Zwischenbilder plausibel sind oder im Merkmalsraum linear
interpolieren. Auch diese Bilder müssen dieselbe Prüfung durchlaufen.

## 6. Preference Engine: lernende Auswahl statt Rankings

Nutzer sehen jeweils zwei geeignete Bilder. Antworten: A bevorzugt,
B bevorzugt, etwa gleich attraktiv, überspringen/keine Aussage. Gleichstand
und Überspringen haben unterschiedliche Bedeutung. Die Nutzerentscheidung
ist ein unverändertes Vergleichsereignis, kein künstlich abgeleitetes
absolutes Rating. Positionen werden ausgeglichen, Wiederholungen und
nahe Duplikate begrenzt.

Als erste überprüfbare Baseline ist ein regularisiertes paarweises
Präferenzmodell denkbar: Ein Score aus beobachteten Features, wobei
die Differenz der Scores eine Wahlwahrscheinlichkeit für zwei Bilder
liefert (z. B. logistische Paarvergleichsmodellierung). Das ist zunächst
eine Hypothese, keine Festlegung auf ein endgültiges Modell. Falls Präferenzen
nichtlinear oder mehrgipflig sind, sind lokale/nichtlineare Modelle als
Vergleichskandidaten zu untersuchen. Modelle können mit Merkmalen und
Vergleichsevents berechnet werden, ohne je Vergleich einen LLM-Prompt
zu erzeugen.

Die Paarwahl beginnt vielfältig und balanciert danach:

- Exploration bislang wenig bekannter Bereiche.
- Informative Vergleiche bei relevanter Modellunsicherheit.
- Feinunterscheidung zwischen ähnlichen, möglicherweise bevorzugten Bildern.
- Kontrolle von Darstellungsvariablen und informative Variation statt rein
  zufälliger oder vollständiger Paarlisten.
- Optional wiederholte Kontrollvergleiche zur Schätzung von Konsistenz;
  keine erzwungene Eindeutigkeit.

Der Nutzer erhält Empfehlungen aus bislang nicht bewerteten Bildern,
nachvollziehbare Präferenztendenzen dort, wo die Daten das tragen, und
erkennbare Unsicherheit. Es wird kein universelles Schönheitsideal und
keine fixe Aussage über reale Menschen erzeugt. Wenn es für das persönliche
Modell nicht genügend geeignete Bilder gibt, melden wir dies; das System
simuliert keine Präzision.

## 7. Datengrenzen und Betrieb

Canonical facts bleiben in ihren jeweiligen fachlichen Zuständigkeiten.
Vorgeschlagene Datenverträge (keine bereits implementierten Tabellen):

| Daten | Identität bzw. Verantwortung |
| --- | --- |
| Generierung und Bild | ComfyReview, stabile Image-UID / Content-Hash, Provenienz |
| Feature-Beobachtung | Image-UID + Extraktor-/Schema-Version, rebuildbare Feature-Projektion aus Bild und Modell |
| Validierung und Pool | Bild-/Feature-Version, Qualitätsstatus, freigegebene Pool-Version |
| Generierungsziel/-versuch | Zielmerkmale, Toleranz, Workflow-Version, Budget, Ist-Ergebnis/Fehlergrund |
| Vergleichsevent | Eigene pseudonyme Session-/Nutzer-ID, Bild-UIDs, gezeigte Seite, Antwort, Zeitpunkt, Pool-Version |
| Präferenzmodell | Nutzer/Session, Feature- und Algorithmusversion, aus Events reproduzierbarer Modellzustand |

Keine personenbezogenen Daten, privaten Bilder, Bilderzeugnisse,
lokalen Datenbanken, Modellgewichte oder Zugangsdaten ins Git-Repository.
Für später öffentlich nutzbare Bilder/Datasets/Checkpoint- und Modellgewichte
müssen die jeweiligen Nutzungs- und Weitergaberechte geprüft werden.
Zunächst ausschließlich synthetische, eindeutig erwachsene Darstellung.
Datensparsame Sitzungen, freiwillige Speicherung, Export und Löschung
persönlicher Präferenzen sind bei einem späteren Online-Produkt vorzusehen.
Die private ComfyReview-Datenbank wird nicht direkt ins Internet gestellt.
Die Online-Persistenz und das Hosting sind offene Entscheidungen;
eine lokale bzw. browserseitige Auswertung soll soweit sinnvoll möglich sein.

Komponenten werden über typisierte Ports/Provider und stabile Bild-IDs
angebunden. Die verbindlichen Engineering-Regeln gelten für jede spätere
Codeänderung. Keine neue SQL-Logik in Services/Views, keine schreibende
Transaktion während externer Arbeit, nachvollziehbare Versionierung und
reproduzierbare Tests. Alle neuen Core-Verhaltensgrenzen erhalten Tests
einschließlich Fehlerfällen; bestehende Qualitätsanforderungen bleiben bestehen.

## 8. Experimentplan und Entscheidungspunkte

1. **Konzepttest:** zunächst kleine kontrollierte Portrait-Batches und
   Nutzervergleiche im Chat; Diversität der Gesichter und einheitlicher
   neutraler Darstellungsrahmen. Kein dauerhaftes Studio-Look-Ziel.
2. **Offline-Analyse-PoC:** unterschiedliche geeignete Generierungsverfahren
   und Merkmalsextraktoren evaluieren; Ist-Geometrie gegen visuelle
   Stichproben, Wiederholbarkeit, Störvariablen und bewusst variierten
   Strukturmerkmalen prüfen. Dazu vorhandene synthetische Beispiele
   nutzen, bevor zusätzliche Bilder produziert werden.
3. **Präferenz-PoC:** denselben validierten Pool für verschiedene persönliche
   Lernmodelle nutzen. Zufällige/faire Paarwahl als Baseline gegen adaptive
   Paarwahl testen. Vergleiche und Merkmalsextraktion sind getrennte Schritte.
4. **Pool-Loop:** tatsächliche Lücken simulieren und gezielte Produktion
   begrenzen. Prüfen, ob neue Kandidaten den Zielbereich tatsächlich füllen,
   ob ein Workflow in bestimmten Bereichen scheitert und ob Nachproduktion
   Vorhersagen verbessert.
5. **UI-Prototyp:** erst bei hinreichender Evidenz ein eigenständiges,
   tabletfreundliches Frontend (ggf. zunächst eine ChatGPT-Site) entwerfen.
   Produktionsdaten nur über validierten Export/definierte Schnittstellen
   anbinden. Spätere Ausgliederung und Hosting separat entscheiden.

Vorgeschlagene Messgrößen: Anteil valide extrahierbarer/akzeptierter Bilder,
Robustheit gegenüber Darstellungsvariation, Duplikatquote, Abdeckung im
gemessenen Merkmalsraum, Anteil erfolgreich erfüllter Produktionsziele,
Versuche je Erfolg, Kalibrierung/Unsicherheit, Vorhersagegenauigkeit auf
zurückgehaltenen Paarentscheidungen und neuen Gesichtern (keine Leckage
über Duplikate), Lernkurve in Vergleichen statt Token, Laufzeit,
Speicherbedarf und Zusatzkosten. Schwellenwerte und Poolgrößen werden
vor einem aussagekräftigen Versuch festgelegt; keine Leistungsbehauptung
ohne gemessene Ergebnisse. Die Modellwahl kann anhand erreichbarer
Ergebnisse auch verworfen werden.

## 9. Offene Entscheidungen

- Geeigneter Portrait-Checkpoint und Workflow bzw. alternative
  Generierungsverfahren, jeweils unter Berücksichtigung von Lizenz,
  Hardware und Steuerbarkeit.
- Merkmalsmodell, Extraktoren, Datenbasis und Testverfahren für kontrollierte
  Gesichtsvariationen; keine Festlegung auf ein konkretes Dataset.
- Umgang mit Stil-/Darstellungsbias, Mehrgipfligkeit persönlicher Präferenzen,
  Grenzfällen und Bildqualitätskonfundierungen.
- Konkret begrenzte Poolgröße, Produktionsbudget, Akzeptanztoleranzen,
  Abbruchbedingungen und Evaluationsschwellen.
- Ab wann eine nutzerbezogene Lücke tatsächlich eine allgemeine
  Pool-Erweiterung rechtfertigt.
- Eingrenzung des eigenständigen Projekts, Export-/API-Vertrag,
  langfristige Plattform und geeignete Hosting-Optionen.
- Ob weitere visuelle Domänen, insbesondere Anime, ausreichend robust
  und mit geeigneten Daten analysiert werden können.

**Leitentscheidung:** ComfyReview als bestehende Produktions- und
Kuratorbasis betrachten. Generative Modelle als Lieferanten von Kandidaten
nutzen, tatsächliche Bilder unabhängig analysieren, persönliche Präferenzen
auf der beobachteten Darstellung lernen und nur dann gezielt nachproduzieren,
wenn der validierte Bestand einen relevanten Bedarf nicht deckt.

Die Arbeit an dieser Branch besteht zunächst ausschließlich aus diesem
Konzept. Kein neuer Laufzeitcode, keine Migration, keine Generierung und
keine externe kostenpflichtige Inferenz wurden im Rahmen dieser
Dokumentation durchgeführt.
