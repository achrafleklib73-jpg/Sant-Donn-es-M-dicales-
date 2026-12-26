# Pont MedChain -> EVM : cohérence et coût

Scénario : 17 opérations relayées depuis 18 blocs MedChain (nœud Hardhat local, Solidity 0.8.28, optimiseur 200 runs).

- Décisions identiques MedChain / EVM : **17/17**
- Empreintes ERC-721 identiques : **2/2**
- Entrées du journal d'audit on-chain : 16

| Fonction | Appels | Gas moyen | Gas min | Gas max |
|---|---|---|---|---|
| breakGlass | 2 | 275418 | 266832 | 284004 |
| grantConsent | 3 | 349859 | 316502 | 405639 |
| mintRecord | 2 | 210040 | 201456 | 218625 |
| requestAccess | 7 | 158060 | 140940 | 189325 |
| reviewBreakGlass | 2 | 158392 | 146801 | 169982 |
| revokeConsent | 1 | 156289 | 156289 | 156289 |
