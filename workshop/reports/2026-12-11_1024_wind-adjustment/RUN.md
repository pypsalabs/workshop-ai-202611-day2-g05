# Lauf: Wind adjustment

- Gestartet: 2026-12-11 10:24
- Von: u10
- Commit: 41c9475 Switch the offshore wake model on (OFFSHORE_WAKES = True)
- Config-Dateien: config/config.backcast.yaml
- Modell entspricht dem Commit (keine offenen Änderungen).

## Scores

|                        |   2025-01-06 |   2025-06-23 |
|:-----------------------|-------------:|-------------:|
| Preis MAE EUR/MWh      |         25.3 |         21.8 |
| Preis Bias             |          6.4 |         -6.6 |
| Preis Modell           |         96.9 |         57   |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         37.6 |         37.9 |
| Abregelung Modell GWh  |         58.7 |        495.3 |
| Abregelung real GWh    |        321.9 |        230.1 |
