# ECB fixtures

Euro foreign exchange reference rates from the ECB Data Portal, downloaded on
2026-12-16 with the request `EcbClient` makes (ADR 15):

    https://data-api.ecb.europa.eu/service/data/EXR/D..EUR.SP00.A?startPeriod={year}-01-01&endPeriod={year}-12-31&format=csvdata&detail=dataonly

Trimmed to the currencies the slice reports in besides EUR (USD, DKK, GBP): the
header line and every line whose CURRENCY is one of them, unchanged and in order:

    awk -F, 'NR==1 || $3=="USD" || $3=="DKK" || $3=="GBP"' exr-{year}.csv > exr_{year}.csv

| File | SHA-256 of the full download |
| --- | --- |
| exr_2024.csv | 398871962b83667ea3561d7a9d978bc538a6a990f003090281fde2945dd40a41 |
| exr_2025.csv | f044371c1cff23cfd3c268fc01ccec120dd857cec9203b21f11b90f547a8c955 |
