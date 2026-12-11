# Lauf: Alle Optionen

- Gestartet: 2026-12-11 13:49
- Von: u09
- Commit: 7ced8fc Unit commitment short form: start-up/shut-down costs and minimum load, blocks >= 100 MW
- Config-Dateien: config/config.backcast.yaml config/backcast_all_options.yaml
- Modell entspricht dem Commit (keine offenen Änderungen).

## Scores

|                        |   2025-01-06 |   2025-06-23 |
|:-----------------------|-------------:|-------------:|
| Preis MAE EUR/MWh      |         19.3 |         21.8 |
| Preis Bias             |          5.3 |        -18.8 |
| Preis Modell           |         95.9 |         44.8 |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         32.8 |         20   |
| Abregelung Modell GWh  |         92.3 |        133.8 |
| Abregelung real GWh    |        321.9 |        230.1 |
