# ADR (Architecture Decision Records)

## Rôle
Un ADR sert à tracer une décision. L'ensemble de tous les ADR du projet permet de constituer le journal de décision du projet.

## Principe de l'ADR
Un ADR accepté ne se modifie pas. Si la décision change, on écrit un nouvel ADR et l'ancien passe au statut remplacé par ADR-NNNN.
Les statuts possibles: Proposé, Accepté, Déprécié, Remplacé par ADR-NNNN

## Trame utilisée
- Titre (`# ADR-NNNN: Titre de la décision`)
- Statut
- Date
- Contexte
- Décision
- Alternatives considérées
- Conséquences

## Quand écrire un ADR
- La décision est structurante : elle impacte plusieurs parties du projet ;
- Elle est coûteuse à défaire ;
- Plusieurs options crédibles ont été comparées ;
- Quelqu'un pourrait plus tard se demander « pourquoi on a fait ça ? »

## Convention de nommage
`NNNN-titre-en-kebab-case.md` où `NNNN`est un numéro incrémentiel sur 4 chiffres (0001, 0002, 0003,...)

## Index ADR
| N° | Titre | Statut |
|---|---|---|
| [0001](0001-structure-du-projet.md) | Structure du projet et outillage Python | Accepté |
| [0002](0002-strategie-de-branches.md) | Stratégie de branches et d'intégration| Accepté |
| [0003](0003-acces-du-dashboard-aux-donnees-gold.md) | Accès du dashboard aux données gold | Accepté |
| [0004](0004-strategie-d-ingestion.md) | Stratégie d'ingestion des DPE | Partiellement remplacé par l'ADR-0005 |
| [0005](0005-source-et-stockage-de-l-historique.md) | Source et stockage de l'historique des DPE | Accepté |
| [0006](0006-declenchement-de-la-base-complete.md) | Déclenchement et datation de la photographie de la base complète | Accepté |
| [0007](0007-garde-fous-de-la-base-complete.md) | Garde-fous de la base complète face aux anomalies de la source | Accepté |
