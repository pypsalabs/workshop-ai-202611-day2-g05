# Lauf: Nordic boundary nodes

- Gestartet: 2026-12-11 10:01
- Von: u10
- Commit: 8d8f8b9 Add Norway and Sweden (NO2, SE3, SE4) as price-elastic boundary nodes
- Config-Dateien: config/config.backcast.yaml
- Modell entspricht dem Commit (keine offenen Änderungen).

## Scores

|                        |   2025-01-06 |   2025-06-23 |
|:-----------------------|-------------:|-------------:|
| Preis MAE EUR/MWh      |         22.8 |         20.9 |
| Preis Bias             |          3.2 |         -7   |
| Preis Modell           |         93.7 |         56.6 |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         30.4 |         51.5 |
| Abregelung Modell GWh  |        109.1 |        586.3 |
| Abregelung real GWh    |        321.9 |        230.1 |
