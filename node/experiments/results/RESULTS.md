# Résultats expérimentaux préliminaires — MedChain

Charge : au moins 400 transactions (et ≥ 3 s simulées) par configuration (80 % clinique, 15 % génétique, 5 % urgence), arrivées de Poisson, graine fixe, temps simulé. Charge E2–E4 : 100 tx/s.

## E1 — Réseau sain avec charge progressive (7 validateurs)

| charge_tx_s | tps | lat_moy_ms | lat_p95_ms | lat_urgence_ms | lat_clinique_ms | lat_genetique_ms | msgs_par_tx | equite_jain |
|---|---|---|---|---|---|---|---|---|
| 25 | 23.7 | 119.3 | 246.1 | 101.0 | 104.8 | 201.1 | 14.6 | 0.983 |
| 50 | 47.2 | 126.8 | 257.4 | 107.3 | 110.7 | 217.0 | 8.7 | 0.987 |
| 100 | 92.8 | 131.7 | 266.6 | 115.3 | 117.0 | 214.1 | 5.0 | 0.973 |
| 200 | 182.7 | 137.1 | 251.7 | 118.9 | 123.7 | 211.9 | 2.8 | 0.961 |
| 400 | 379.3 | 146.5 | 240.6 | 133.3 | 134.8 | 209.5 | 1.4 | 0.776 |
| 800 | 543.8 | 838.9 | 1393.5 | 140.9 | 1002.4 | 214.8 | 0.8 | 0.981 |

## E2 — Nœuds byzantins et crash (10 validateurs), impact de la réputation

| faute | proportion | reputation | taux_finalite_blocs | blocs_rejetes | violations_surete | tps | lat_moy_ms | lat_urgence_ms | quarantaines | detection_ms_moy |
|---|---|---|---|---|---|---|---|---|---|---|
| byzantine | 0 % | oui | 1.0 | 0 | 0 | 91.2 | 136.7 | 124.8 | 0 | — |
| byzantine | 0 % | non | 1.0 | 0 | 0 | 90.6 | 135.8 | 125.2 | 0 | — |
| byzantine | 10 % | oui | 1.0 | 0 | 0 | 91.2 | 135.2 | 118.2 | 2 | 34.7 |
| byzantine | 10 % | non | 0.887 | 6 | 0 | 92.6 | 150.5 | 135.4 | 0 | — |
| byzantine | 20 % | oui | 1.0 | 0 | 0 | 91.1 | 134.1 | 127.2 | 4 | 34.6 |
| byzantine | 20 % | non | 0.774 | 12 | 0 | 91.1 | 177.8 | 162.5 | 0 | — |
| byzantine | 33 % | oui | 1.0 | 0 | 0 | 91.4 | 133.0 | 128.0 | 6 | 23.5 |
| byzantine | 33 % | non | 0.635 | 19 | 0 | 90.6 | 185.4 | 182.6 | 0 | — |
| crash | 10 % | oui | 1.0 | 0 | 0 | 90.5 | 135.9 | 119.4 | 0 | — |
| crash | 10 % | non | 1.0 | 0 | 0 | 91.1 | 136.7 | 125.9 | 0 | — |
| crash | 20 % | oui | 1.0 | 0 | 0 | 90.6 | 135.6 | 122.6 | 0 | — |
| crash | 20 % | non | 1.0 | 0 | 0 | 91.0 | 137.4 | 124.9 | 0 | — |
| crash | 33 % | oui | 1.0 | 0 | 0 | 91.1 | 136.8 | 127.3 | 0 | — |
| crash | 33 % | non | 1.0 | 0 | 0 | 90.7 | 135.9 | 125.1 | 0 | — |

## E3 — Consensus adaptatif vs modes fixes (10 validateurs)

« tout STANDARD » valide les données génétiques avec une simple majorité en 1 phase (garantie insuffisante) ; « tout STRICT » est sûr mais coûteux et ne protège pas la latence des urgences quand la charge monte.

| charge_tx_s | configuration | tps | lat_urgence_ms | lat_clinique_ms | lat_genetique_ms | msgs_par_tx | lat_p95_ms |
|---|---|---|---|---|---|---|---|
| 100 | adaptatif (CMC) | 92.1 | 132.9 | 121.2 | 210.5 | 9.7 | 255.8 |
| 100 | tout STRICT | 91.0 | 157.2 | 155.9 | 157.5 | 19.8 | 203.3 |
| 100 | tout STANDARD | 92.8 | 103.7 | 104.0 | 108.7 | 2.8 | 136.9 |
| 400 | adaptatif (CMC) | 372.9 | 142.5 | 138.4 | 210.6 | 2.8 | 246.0 |
| 400 | tout STRICT | 381.5 | 175.6 | 173.8 | 177.4 | 4.4 | 224.9 |
| 400 | tout STANDARD | 391.5 | 115.9 | 113.1 | 113.4 | 0.6 | 146.2 |

## E4 — Basculement de modes et variation du nombre de validateurs

Pendant la phase « routine » : +2 validateurs au bloc 5, −1 validateur au bloc 12.

| phase | validateurs | taux_finalite_blocs | violations_surete | tps | lat_moy_ms | lat_p95_ms | msgs_par_tx |
|---|---|---|---|---|---|---|---|
| routine | 8 | 1.0 | 0 | 76.5 | 99.1 | 132.6 | 2.7 |
| rafale urgences | 8 | 1.0 | 0 | 76.3 | 96.4 | 121.7 | 1.2 |
| rafale génétique | 8 | 1.0 | 0 | 74.4 | 154.9 | 197.5 | 15.5 |
| retour routine | 8 | 1.0 | 0 | 75.9 | 102.2 | 129.1 | 2.7 |
