# Résultats expérimentaux — MedChain (campagne finale)

5 graine(s) par configuration ; valeurs « moyenne ± écart-type ». Charge de base : au moins 400 transactions (≥ 3 s simulées) par configuration, 80 % clinique, 15 % génétique, 5 % urgence, arrivées de Poisson, temps simulé. Charge E2–E6 : 100 tx/s.

## E1 — Réseau sain avec charge progressive (7 validateurs)

| charge_tx_s | tps | lat_moy_ms | lat_p95_ms | lat_urgence_ms | lat_clinique_ms | lat_genetique_ms | msgs_par_tx | equite_jain |
|---|---|---|---|---|---|---|---|---|
| 25 | 24.3 ± 0.8 | 120.1 ± 2.2 | 253.0 ± 5.8 | 103.0 ± 5.1 | 103.7 ± 0.8 | 209.5 ± 7.2 | 14.6 ± 0.7 | 0.952 ± 0.018 |
| 50 | 48.2 ± 1.5 | 128.2 ± 3.3 | 263.1 ± 6.4 | 114.8 ± 6.7 | 111.2 ± 2.1 | 219.6 ± 4.1 | 8.66 ± 0.288 | 0.947 ± 0.031 |
| 100 | 95.1 ± 3.4 | 132.6 ± 2.9 | 258.8 ± 3.7 | 117.0 ± 4.6 | 117.0 ± 2.1 | 217.4 ± 8.5 | 4.8 ± 0.122 | 0.929 ± 0.027 |
| 200 | 185.8 ± 7.6 | 136.6 ± 1.9 | 245.8 ± 9.2 | 127.1 ± 2.8 | 123.3 ± 1.0 | 208.4 ± 4.1 | 2.72 ± 0.13 | 0.873 ± 0.066 |
| 400 | 370.3 ± 10.1 | 145.9 ± 2.0 | 242.5 ± 4.5 | 133.6 ± 3.4 | 134.4 ± 1.3 | 209.0 ± 1.5 | 1.44 ± 0.055 | 0.907 ± 0.026 |
| 800 | 542.7 ± 3.8 | 834.5 ± 47.6 | 1421.6 ± 62.7 | 139.4 ± 3.0 | 995.1 ± 67.5 | 210.1 ± 2.9 | 0.8 | 0.905 ± 0.068 |


## E2 — Nœuds byzantins et crash (10 validateurs), impact de la réputation

| faute | proportion | reputation | taux_finalite_blocs | blocs_rejetes | violations_surete | tps | lat_moy_ms | lat_urgence_ms | quarantaines | detection_ms_moy |
|---|---|---|---|---|---|---|---|---|---|---|
| byzantine | 0 % | oui | 1.0 | 0 | 0 | 94.9 ± 4.2 | 136.4 ± 3.3 | 121.1 ± 3.9 | 0 | — |
| byzantine | 0 % | non | 1.0 | 0 | 0 | 94.0 ± 4.2 | 136.4 ± 3.2 | 122.3 ± 7.0 | 0 | — |
| byzantine | 10 % | oui | 0.996 ± 0.009 | 0.2 ± 0.447 | 0 | 94.5 ± 4.2 | 135.0 ± 2.5 | 119.6 ± 7.3 | 2 | 34.1 ± 1.1 |
| byzantine | 10 % | non | 0.923 ± 0.028 | 4 ± 1.414 | 0 | 94.8 ± 3.8 | 144.3 ± 2.5 | 128.9 ± 8.5 | 0 | — |
| byzantine | 20 % | oui | 0.992 ± 0.01 | 0.4 ± 0.548 | 0 | 94.3 ± 4.0 | 135.8 ± 2.8 | 121.1 ± 7.5 | 4 | 34.1 ± 1.1 |
| byzantine | 20 % | non | 0.743 ± 0.07 | 13.2 ± 3.7 | 0 | 94.1 ± 2.9 | 172.2 ± 18.3 | 155.1 ± 22.4 | 0 | — |
| byzantine | 33 % | oui | 0.996 ± 0.008 | 0.2 ± 0.447 | 0 | 94.5 ± 3.7 | 132.4 ± 3.2 | 115.1 ± 10.8 | 6 | 31.9 ± 4.8 |
| byzantine | 33 % | non | 0.702 ± 0.049 | 15.6 ± 3.3 | 0 | 93.5 ± 6.2 | 181.6 ± 20.2 | 179.8 ± 36.0 | 0 | — |
| crash | 10 % | oui | 1.0 | 0 | 0 | 94.7 ± 4.0 | 136.1 ± 3.3 | 125.2 ± 4.2 | 0 | — |
| crash | 10 % | non | 1.0 | 0 | 0 | 94.8 ± 4.0 | 136.2 ± 3.1 | 122.4 ± 7.9 | 0 | — |
| crash | 20 % | oui | 1.0 | 0 | 0 | 94.3 ± 4.1 | 136.4 ± 3.5 | 123.0 ± 5.3 | 0 | — |
| crash | 20 % | non | 1.0 | 0 | 0 | 94.5 ± 4.2 | 136.1 ± 3.6 | 122.2 ± 5.7 | 0 | — |
| crash | 33 % | oui | 1.0 | 0 | 0 | 94.5 ± 4.2 | 136.1 ± 3.0 | 122.2 ± 6.7 | 0 | — |
| crash | 33 % | non | 1.0 | 0 | 0 | 94.8 ± 4.0 | 136.0 ± 3.5 | 122.4 ± 6.0 | 0 | — |


## E3 — Consensus adaptatif vs modes fixes (10 validateurs)

« tout STANDARD » valide les données génétiques avec une simple majorité en 1 phase (garantie insuffisante) ; « tout STRICT » est sûr mais coûteux.

| charge_tx_s | configuration | tps | lat_urgence_ms | lat_clinique_ms | lat_genetique_ms | msgs_par_tx | lat_p95_ms |
|---|---|---|---|---|---|---|---|
| 100 | adaptatif (CMC) | 94.2 ± 2.8 | 120.4 ± 6.9 | 118.9 ± 1.6 | 215.1 ± 9.4 | 9.26 ± 0.385 | 256.6 ± 6.9 |
| 100 | tout STRICT | 94.1 ± 3.6 | 154.9 ± 4.8 | 154.6 ± 1.5 | 155.4 ± 2.5 | 19.4 ± 0.7 | 201.2 ± 1.3 |
| 100 | tout STANDARD | 95.9 ± 3.5 | 103.1 ± 1.7 | 104.1 ± 1.6 | 104.1 ± 4.3 | 2.72 ± 0.084 | 134.4 ± 1.2 |
| 400 | adaptatif (CMC) | 378.1 ± 6.9 | 139.8 ± 2.6 | 136.1 ± 1.4 | 210.2 ± 4.9 | 2.76 ± 0.089 | 245.4 ± 5.8 |
| 400 | tout STRICT | 376.8 ± 9.3 | 172.9 ± 6.4 | 171.0 ± 3.9 | 172.1 ± 4.8 | 4.5 ± 0.141 | 222.3 ± 5.0 |
| 400 | tout STANDARD | 384.1 ± 7.7 | 111.6 ± 3.5 | 112.3 ± 1.7 | 113.5 ± 1.4 | 0.6 | 145.6 ± 1.4 |


## E4 — Basculement de modes et variation du nombre de validateurs

Pendant la phase « routine » : +2 validateurs au bloc 5, −1 validateur au bloc 12.

| phase | validateurs | taux_finalite_blocs | violations_surete | tps | lat_moy_ms | lat_p95_ms | msgs_par_tx |
|---|---|---|---|---|---|---|---|
| routine | 8 | 1.0 | 0 | 82.9 ± 8.6 | 101.4 ± 4.3 | 132.5 ± 2.6 | 2.54 ± 0.219 |
| rafale urgences | 8 | 1.0 | 0 | 79.7 ± 8.7 | 94.7 ± 3.1 | 122.0 ± 1.7 | 1.18 ± 0.084 |
| rafale génétique | 8 | 1.0 | 0 | 78.9 ± 6.6 | 152.2 ± 2.3 | 195.0 ± 3.2 | 14.8 ± 1.1 |
| retour routine | 8 | 1.0 | 0 | 83.2 ± 7.8 | 102.8 ± 1.9 | 131.5 ± 2.9 | 2.46 ± 0.251 |


## E5 — Sensibilité des paramètres (10 validateurs, 100 tx/s)

### E5a — Seuil de risque déclenchant STRICT (mélange : 55 % clinique ρ=0,45, 20 % consentement ρ=0,51, 10 % administratif ρ=0,15, 10 % génétique, 5 % urgence)

| seuil_risque | part_strict | lat_clinique_ms | lat_consentement_ms | lat_genetique_ms | lat_urgence_ms | msgs_par_tx |
|---|---|---|---|---|---|---|
| 0.4 | 0.845 ± 0.013 | 185.2 ± 3.1 | 185.3 ± 4.8 | 185.9 ± 11.1 | 129.7 ± 6.8 | 14.1 ± 0.9 |
| 0.5 | 0.291 ± 0.024 | 120.6 ± 1.9 | 208.1 ± 6.5 | 207.1 ± 9.3 | 120.8 ± 5.0 | 10.7 ± 0.6 |
| 0.6 | 0.098 ± 0.01 | 117.8 ± 1.8 | 119.7 ± 3.6 | 230.3 ± 5.1 | 118.0 ± 3.7 | 9.0 ± 0.43 |
| 0.7 | 0.098 ± 0.01 | 118.3 ± 1.6 | 119.6 ± 4.1 | 229.4 ± 5.9 | 117.7 ± 4.0 | 9.0 ± 0.43 |
| 0.8 | 0.098 ± 0.01 | 117.8 ± 1.9 | 119.4 ± 3.6 | 229.0 ± 4.7 | 117.7 ± 4.7 | 9.0 ± 0.43 |

### E5b — Attente maximale d'un lot STRICT (`STRICT_MAX_WAIT_MS`)

| attente_max_ms | lat_genetique_ms | lat_clinique_ms | lat_urgence_ms | msgs_par_tx | tps |
|---|---|---|---|---|---|
| 50 | 166.2 ± 4.9 | 135.8 ± 3.6 | 144.8 ± 10.2 | 14.0 ± 1.0 | 94.9 ± 3.3 |
| 100 | 191.2 ± 5.7 | 122.7 ± 1.9 | 122.3 ± 5.3 | 10.6 ± 0.8 | 94.5 ± 4.6 |
| 150 | 219.7 ± 5.7 | 120.0 ± 2.1 | 122.5 ± 6.2 | 9.4 ± 0.458 | 94.8 ± 3.5 |
| 300 | 296.5 ± 7.8 | 113.5 ± 1.7 | 114.3 ± 3.3 | 7.08 ± 0.449 | 93.8 ± 3.8 |
| 600 | 435.6 ± 16.4 | 109.6 ± 2.3 | 111.1 ± 6.3 | 5.46 ± 0.288 | 93.4 ± 3.4 |

### E5c — Taille du comité URGENCE (25 tx/s, 1 byzantin sur 10)

| comite_urgence | lat_urgence_ms | msgs_bloc_urgence | taux_finalite_blocs | violations_surete |
|---|---|---|---|---|
| 3 | 104.8 ± 7.0 | 4 | 0.999 ± 0.002 | 0 |
| 4 | 108.5 ± 5.6 | 6 | 0.998 ± 0.003 | 0 |
| 5 | 108.3 ± 6.4 | 8 | 0.998 ± 0.003 | 0 |
| 7 | 108.1 ± 4.6 | 12 | 0.998 ± 0.003 | 0 |

### E5d — Seuil de quarantaine (10 validateurs : 2 byzantins, 1 attaquant lent k=10, 1 nœud honnête instable qui perd 30 % des tours)

| seuil_quarantaine | byz_isoles | lent_isole | faux_positifs | detection_ms_moy | taux_finalite_blocs | violations_surete | lat_moy_ms |
|---|---|---|---|---|---|---|---|
| 0.25 | 2 | 0 | 0 | 252.7 ± 102.0 | 0.993 ± 0.01 | 0 | 132.9 ± 2.2 |
| 0.35 | 2 | 1 | 0 | 348.7 ± 22.1 | 1.0 | 0 | 131.6 ± 1.9 |
| 0.45 | 2 | 1 | 0 | 168.2 ± 27.1 | 0.996 ± 0.008 | 0 | 133.1 ± 3.2 |
| 0.55 | 2 | 1 | 0 | 168.0 ± 27.2 | 0.996 ± 0.008 | 0 | 132.5 ± 2.6 |
| 0.75 | 2 | 1 | 0.2 ± 0.447 | 154.6 ± 211.7 | 1.0 | 0 | 130.5 ± 1.4 |


## E6 — Attaque de réputation lente (300 tours, 10 validateurs)

Un attaquant vote à l'inverse de la validité objective une fois sur k et se comporte honnêtement le reste du temps. `poids_relatif` = réputation moyenne de l'attaquant / réputation moyenne des honnêtes (son influence dans les quorums).

| attaquants | triche_1_sur | votes_frauduleux | detecte | tour_1re_quarantaine | quarantaines | temps_en_quarantaine | poids_relatif | taux_finalite_blocs | violations_surete |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | 12.0 | 1 | 1 | 11.0 | 0.967 | 0.389 | 1.0 | 0 |
| 1 | 2 | 11.0 | 1 | 3 | 10.0 | 0.94 | 0.413 | 1.0 | 0 |
| 1 | 5 | 14.0 | 1 | 14 | 8.0 | 0.773 | 0.421 | 1.0 | 0 |
| 1 | 10 | 13.0 | 1 | 29 | 6.0 | 0.58 | 0.488 | 1.0 | 0 |
| 1 | 20 | 12.0 | 1 | 119 | 2.0 | 0.193 | 0.593 | 1.0 | 0 |
| 1 | 50 | 6.0 | 0 | — | 0.0 | 0.0 | 0.816 | 1.0 | 0 |
| 3 | 10 | 13.0 | 1 | 29 | 6.0 | 0.58 | 0.488 | 1.0 | 0 |


## E7 — Attaques du domaine santé

| attaque | tentatives | bloquees | mecanisme |
|---|---|---|---|
| Rejeu d'une transaction déjà finalisée | 20 | 20 | nonce déjà consommé (contrôle d'admission) |
| Double soumission (transaction en attente) | 20 | 20 | (émetteur, nonce) déjà dans le mempool |
| Usurpation d'identité (révoquer au nom du patient) | 20 | 20 | clé publique ≠ clé enregistrée de l'émetteur |
| Modification d'une transaction signée | 20 | 20 | signature Ed25519 invalide |
| Accès sans consentement répétés | 20 | 20 | refusés et journalisés (20 entrées WARNING) ; réputation CHU-Casablanca 0,97 → 0,20 (quarantaine) |
| Break-glass abusif répété | 4 | 2 | 2 revues « abusif » → droit suspendu ; réputation CHU-Rabat 0,99 → 0,46 |
| ZKP : preuve rejouée (même défi) | 20 | 20 | défi à usage unique (20/20 preuves honnêtes acceptées) |
| ZKP : preuve forgée sans secret | 20 | 20 | équation de vérification Fiat-Shamir |
| ZKP : preuve après révocation | 20 | 20 | consentement retiré de l'ensemble d'anonymat |
| Rejeu inséré dans un bloc par un proposeur | 3 | 3 | bloc rejeté par les validateurs honnêtes, 3 proposeur(s) en quarantaine |
| Sûreté globale pendant les attaques | 52 | 52 | blocs sans violation de sûreté |

## E8 — Coût de la preuve de détention de consentement (temps réel, groupe 2048/256 bits)

| taille_anneau | preuve_ms | verification_ms | taille_preuve_octets |
|---|---|---|---|
| 1 | 4.5 ± 0.5 | 9.4 ± 1.0 | 64 |
| 5 | 47.0 ± 3.9 | 51.6 ± 5.7 | 319 |
| 10 | 107.0 ± 3.2 | 110.9 ± 8.2 | 639 |
| 25 | 269.2 ± 14.8 | 274.8 ± 10.3 | 1598 |
| 50 | 559.3 ± 24.8 | 554.5 ± 14.6 | 3196 |
