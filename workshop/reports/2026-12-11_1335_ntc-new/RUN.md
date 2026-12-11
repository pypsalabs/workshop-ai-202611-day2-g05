# Lauf: NTC new

- Gestartet: 2026-12-11 13:35
- Von: u10
- Commit: a14df49 Config of run NTC new: schedule caps on top of Brennstoffpreise 2025 (no must-run, no unit commitment)
- Config-Dateien: config/config.backcast.yaml config/backcast_ntc_new.yaml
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
| Preis MAE EUR/MWh      |         22.3 |         22.3 |
| Preis Bias             |          7.4 |        -17   |
| Preis Modell           |         98   |         46.6 |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         36   |         18   |
| Abregelung Modell GWh  |         70.1 |        170.4 |
| Abregelung real GWh    |        321.9 |        230.1 |
