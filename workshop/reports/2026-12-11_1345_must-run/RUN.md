# Lauf: must-run

- Gestartet: 2026-12-11 13:45
- Von: u10
- Commit: 30b4917 Run must-run: also German wind and solar bids below zero (res_bids on)
- Config-Dateien: config/config.backcast.yaml config/backcast_mustrun.yaml
- Nicht committete Änderungen am Modell (Diff in model.diff):
```
 M config/config.backcast.yaml
 M data/custom_extra_functionality.py
 M rules/backcast.smk
?? config/config.flowbased.yaml
```

## Scores

|                        |   2025-01-06 |   2025-06-23 |
|:-----------------------|-------------:|-------------:|
| Preis MAE EUR/MWh      |         20.6 |         24.1 |
| Preis Bias             |          4.5 |        -21.4 |
| Preis Modell           |         95.1 |         42.2 |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         34.6 |         20.6 |
| Abregelung Modell GWh  |         80   |        120.1 |
| Abregelung real GWh    |        321.9 |        230.1 |
