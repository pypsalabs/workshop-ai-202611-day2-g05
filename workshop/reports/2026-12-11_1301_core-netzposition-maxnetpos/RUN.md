# Lauf: Core-Netzposition (maxNetPos)

- Gestartet: 2026-12-11 13:01
- Von: u10
- Commit: fc947af Market run: limit the Core net position of DE-LU to maxNetPos
- Config-Dateien: config/config.backcast.yaml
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
| Preis MAE EUR/MWh      |         24.3 |         21.7 |
| Preis Bias             |          6   |         -7.9 |
| Preis Modell           |         96.5 |         55.7 |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         37.6 |         35.8 |
| Abregelung Modell GWh  |         58.7 |        480.2 |
| Abregelung real GWh    |        321.9 |        230.1 |
