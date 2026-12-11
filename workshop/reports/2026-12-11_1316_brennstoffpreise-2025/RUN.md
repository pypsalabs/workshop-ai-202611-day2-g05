# Lauf: Brennstoffpreise 2025

- Gestartet: 2026-12-11 13:16
- Von: u09
- Commit: 19cac89 Fuel and CO2 prices of the day; switches for must-run and unit commitment
- Config-Dateien: config/config.backcast.yaml config/backcast_fuel_prices_on_maxnetpos.yaml
- Nicht committete Änderungen am Modell (Diff in model.diff):
```
?? config/backcast_without_trade_limits.yaml
```

## Scores

|                        |   2025-01-06 |   2025-06-23 |
|:-----------------------|-------------:|-------------:|
| Preis MAE EUR/MWh      |         24.1 |         20.7 |
| Preis Bias             |         10.8 |         -6.2 |
| Preis Modell           |        101.3 |         57.4 |
| Preis real             |         90.6 |         63.6 |
| Abregelung MAE GWh/Tag |         36   |         36.1 |
| Abregelung Modell GWh  |         70.1 |        482.9 |
| Abregelung real GWh    |        321.9 |        230.1 |
