# Offene ComfyReview-Entscheidungen

**Dokumentklasse:** `OPEN`.

- Welche alten Formular-POST-Endpunkte haben noch externe Verbraucher und
  benötigen einen begrenzten Kompatibilitätsadapter?
- Wann wird ein privater normalisierter Katalog nach Backup und Rehearsal
  ausdrücklich akzeptiert und umgestellt?
- Welche dormanten Profil-/Analytics-Schnittstellen können nach vollständiger
  Verbrauchersuche entfernt werden, ohne Migrationskompatibilität zu verlieren?
- Wie sollen die alten SQLite-Blobs von `arena.sqlite3` und
  `data/playground.sqlite3` aus der bereits veröffentlichten Historie entfernt
  werden? Dafür sind Sicherung und ein eigener Plan für sämtliche betroffenen
  veröffentlichten Referenzen nötig. Ein Squash neuer Arbeit oder eine
  `.gitignore`-Regel entfernt diese alten Git-Objekte nicht. Die unveränderte
  lokale Experimentreferenz darf nicht beiläufig umgeschrieben werden.

Der eigenständige Produktumfang ist bestätigt und keine offene Frage.
[Constraints](CONFIRMED_CONSTRAINTS.md), [Refactor](REFACTOR_PLAN.md).
