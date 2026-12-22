# dpe-dvf-platform

[![CI](https://github.com/bna-learner/dpe-dvf-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/bna-learner/dpe-dvf-platform/actions/workflows/ci.yml)

Plateforme de données sur AWS qui suit les **diagnostics de performance énergétique (DPE)** publiés par l'ADEME : plus de 17,5 millions de DPE de logements, depuis juillet 2021. Elle détecte chaque nouvelle publication, la transforme en couches bronze, silver et gold, et l'expose dans un dashboard public sur les **passoires thermiques**.

**Dashboard : [dpe-france-natchia.streamlit.app](https://dpe-france-natchia.streamlit.app/)**
*(hébergement gratuit : s'il est en veille, un clic le réveille en quelques secondes)*

**Retours d'expérience :** [l'architecture de la V1](https://www.natchiadata.dev/blog/architecture-v1-plateforme-dpe) · [ingérer une API qui ne dit jamais ce qui est nouveau](https://www.natchiadata.dev/blog/ingestion-incrementale-fenetre-glissante)

---

## Architecture

```mermaid
flowchart LR
    BASE["Base complète de l'ADEME<br/>Parquet"]
    PHOTO[("S3 bronze<br/>photographie")]
    CHG[("S3 bronze<br/>changements")]
    SILVER[("S3 silver<br/>Parquet typé")]
    GOLD[("S3 gold<br/>indicateurs agrégés")]
    DASH["Dashboard<br/>Streamlit"]
    API["API ADEME"]
    CTRL[("S3 bronze et silver<br/>de contrôle")]

    BASE -->|"vérifiée chaque jour<br/>GitHub Actions + DuckDB"| PHOTO
    PHOTO -->|"comparée à<br/>la précédente"| CHG
    PHOTO -->|"validation pydantic"| SILVER
    SILVER -->|"SQL Athena"| GOLD
    GOLD -->|"clé en lecture seule"| DASH
    API -.->|"chaque lundi"| CTRL
```

- **Déclenchement** : un workflow GitHub Actions lit chaque jour la date de publication de la base de l'ADEME. S'il n'y a rien de nouveau, il s'arrête en une minute environ.
- **Bronze** : une photographie de la base (une ligne par DPE, valeurs brutes), gardée cinq semaines, et les changements par rapport à la précédente (ajouts, modifications, disparitions), gardés sans limite de durée.
- **Silver** : DPE actifs, validés et typés avec pydantic, en Parquet au schéma explicite. Les lignes invalides partent en quarantaine.
- **Gold** : indicateurs calculés en SQL par Athena et matérialisés en Parquet.
- **Contrôle** : l'ingestion par l'API, source de la V1, tourne encore chaque lundi pendant la transition. Elle n'alimente plus le dashboard.
- **Infrastructure** : buckets, catalogue Glue, workgroup Athena et droits décrits en Terraform, avec un state distant et verrouillé sur S3.

## Chiffres clés

| | |
|---|---|
| DPE servis | plus de 17,5 millions, logements existants et neufs, depuis juillet 2021 |
| Extraction de la base complète | 2 à 3 minutes, moins de 8 Go de mémoire, photographie de 1,65 Go |
| Chaîne complète, de l'extraction à gold | 12 à 15 minutes |
| Concordance avec l'API | plus de 99,88 % sur chaque champ, mesurée sur 1 247 235 DPE |
| Tests | 140 tests, 94 % de couverture |
| Coût AWS mensuel | moins d'1 $ (estimation, surtout du stockage S3) |

*Mesures de novembre et décembre 2026.*

## Décisions fondées sur des mesures

Les choix structurants sont documentés dans des [ADR](docs/adr/), et reposent sur des mesures plutôt que sur des hypothèses.

**1. Lire la base complète à la source, plutôt que l'API.**
L'API est bridée à environ 500 ko/s : l'historique complet aurait pris plusieurs jours, et une ingestion par fenêtre glissante ne voit ni les corrections tardives ni les DPE remplacés. L'ADEME publie aussi toute sa base en Parquet, que DuckDB lit à distance, sans restaurer le dump PostgreSQL de 71,5 Go ([ADR-0005](docs/adr/0005-source-et-stockage-de-l-historique.md)).

**2. Regarder comment la donnée est rangée avant d'ajouter de la machine.**
En une seule requête, l'extraction dépassait 24,8 Go de mémoire et échouait. Les fichiers de l'ADEME sont découpés en seize selon l'identifiant du DPE, sauf les adresses. Une jointure fichier par fichier, puis une redistribution par adresse, font le même travail en 2 à 3 minutes sous 8 Go, sans Spark ni cluster.

**3. Garder les changements, pas les copies.**
Conserver toutes les photographies coûterait environ 86 Go par an. Chacune est comparée à la précédente avec une empreinte par ligne, et seuls les DPE ajoutés, modifiés ou disparus sont conservés dans la durée.

**4. Arrêter la chaîne plutôt que publier un chiffre douteux.**
Au-delà de 1 % de DPE disparus ou de 10 % de DPE modifiés, rien n'est publié. Ce second seuil est né d'un bug : DuckDB lisait la date du dossier comme une colonne, ce qui avait produit 19,5 millions de fausses modifications. En décembre 2026, il a arrêté la chaîne sur 17,5 millions de modifications, bien réelles cette fois : l'ADEME avait recalculé sa base avec un nouveau coefficient pour l'électricité. Le seuil ne se relève qu'à la main, pour une exécution, après vérification ([ADR-0007](docs/adr/0007-garde-fous-de-la-base-complete.md)).

**5. Dater une photographie par sa publication, pas par l'horloge.**
Quatre mardis sur quatre, GitHub a lancé le job avec 11 h 30 à 21 h de retard, et une photographie a été enregistrée au mauvais jour. La date vient maintenant des fichiers de l'ADEME : une exécution en retard ou en double ne refait rien ([ADR-0006](docs/adr/0006-declenchement-de-la-base-complete.md)).

**6. Dimensionner une fenêtre d'ingestion sur une mesure (V1).**
Avec une fenêtre de 8 jours, l'ingestion par l'API aurait perdu **47 858 DPE en une semaine**, sans aucune erreur : la médiane du retard de publication est de 11 jours, et le maximum mesuré de 31. La fenêtre est passée à 35 jours ([ADR-0004](docs/adr/0004-strategie-d-ingestion.md)).

**7. Écarter une valeur plutôt que rejeter une ligne.**
Une année de construction impossible (2028, par exemple) est écartée et comptée, et le DPE est conservé. Un département absent est déduit du code postal, avec une colonne qui indique la source : en V1, de 96 106 DPE sans département à 9.

**8. Une seule clé permanente, réduite au minimum.**
Le dashboard, hébergé hors d'AWS, ne peut pas utiliser l'OIDC. Son utilisateur IAM ne peut que lire le bucket gold : une fuite ne donnerait accès qu'à des agrégats de données ouvertes ([ADR-0003](docs/adr/0003-acces-du-dashboard-aux-donnees-gold.md)).

## Stack

- **Python 3.12** : uv · DuckDB · pydantic · httpx · pyarrow · boto3 · pytest · ruff · mypy (strict)
- **AWS** : S3, Glue Data Catalog, Athena, IAM (OIDC)
- **Autour** : Terraform · GitHub Actions · Streamlit

## Structure du dépôt

```
dpe-dvf-platform/
├── src/dpe_dvf/
│   ├── base_complete/    # Date de publication, extraction DuckDB, comparaison, silver
│   ├── ingestion/        # Client de l'API ADEME, modèle DPE, fenêtres, écriture bronze
│   └── transformation/   # Validation et Parquet, règles géographiques, gold (Athena)
├── sql/
│   ├── athena/           # Vues courantes et requêtes de contrôle
│   └── gold/             # Une requête par indicateur du dashboard
├── dashboard/            # Application Streamlit
├── infra/                # Terraform : S3, Glue, Athena, IAM, OIDC
│   └── bootstrap/        # Bucket du state Terraform
├── scripts/              # Études et mesures citées dans les ADR
├── tests/                # Tests unitaires, sans réseau
├── docs/
│   ├── adr/              # Décisions d'architecture
│   └── correspondance-base-complete.md   # Règles pour retrouver les valeurs de l'API
└── .github/workflows/    # CI, base complète (chaque jour), ingestion par l'API (chaque lundi)
```

## Démarrage

### Prérequis

- [uv](https://docs.astral.sh/uv/)
- [AWS CLI](https://docs.aws.amazon.com/cli/) ≥ 2.32 et [Terraform](https://developer.hashicorp.com/terraform) ≥ 1.10, pour la partie cloud

### Installation et tests

```bash
uv sync
uv run pre-commit install
uv run pytest
```

### Pipeline en local

La base complète, lue directement chez l'ADEME (environ 10 minutes, 8 Go de mémoire et 8 Go d'espace disque) :

```bash
uv run dpe-date-publication    # date de la dernière publication de l'ADEME
uv run dpe-base-complete --date "$(uv run dpe-date-publication)"   # photographie, changements et silver, dans data/base_complete
```

Un lot de l'API, puis gold :

```bash
cp .env.example .env    # puis renseigner les valeurs
uv run dpe-ingestion --dataset neuf --debut 2026-08-01 --fin 2026-09-01
uv run dpe-silver
uv run dpe-gold         # nécessite des identifiants AWS et DPE_DVF_BUCKET_GOLD
```

### Dashboard en local

Créer `.streamlit/secrets.toml` (non versionné) avec une section `[aws]` : `access_key_id`, `secret_access_key`, `region`, `bucket_gold`. Puis :

```bash
uv run --group dashboard streamlit run dashboard/app.py
```

### Infrastructure

```bash
cp infra/backend.hcl.example infra/backend.hcl   # puis renseigner le bucket de state

cd infra/bootstrap
terraform init -backend-config=../backend.hcl
terraform plan

cd ..
terraform init -backend-config=backend.hcl
terraform plan
```

## Qualité et sécurité

- **CI obligatoire** sur chaque PR : ruff, mypy strict, pytest avec couverture minimale de 90 %. La branche `main` est protégée.
- **Aucune clé AWS dans GitHub** : les workflows obtiennent des identifiants temporaires par OIDC, limités à la branche `main`.
- **Moindre privilège** : chaque identité n'a que les permissions nécessaires ; le pipeline ne peut pas supprimer de fichiers dans bronze ni dans silver.
- **Garde-fous de coût** : budget AWS avec alertes (créé dans la console), limite d'1 Go lu par requête Athena, expiration automatique des photographies et des fichiers temporaires.
- **Contrôles automatiques à chaque photographie** : publication complète, seize fichiers par table, une ligne par DPE, DPE incomplets, seuils de disparitions et de modifications.

## Limites connues

- Un DPE n'est établi qu'à la vente, à la location ou à la construction : la base **n'est pas représentative** de l'ensemble du parc immobilier.
- En décembre 2026, l'ADEME a recalculé les DPE avec le coefficient de l'électricité applicable au 1er janvier 2027 (1,7 au lieu de 1,9). Parmi les logements existants, la part de passoires est passée de 9,8 % à 8,5 % **sans travaux** : les chiffres d'avant et d'après ne se comparent pas directement.
- L'extraction dépend d'un découpage de fichiers que l'ADEME ne documente pas. S'il change, elle s'arrête.
- Deux modifications d'un même DPE entre deux publications n'en font qu'une.
- Les requêtes de contrôle de l'ingestion par l'API (retard de publication, fraîcheur) se lancent encore à la main dans Athena.
- Le dashboard n'est pas encore couvert par des tests.

## Feuille de route

- **Historique des versions** de chaque DPE, construit à partir des changements conservés dans bronze.
- **Valeurs foncières (DVF)** : rapprochement DPE ↔ ventes, pour mesurer la « valeur verte » d'un logement.
- **Industrialisation** : dbt avec l'arrivée de DVF, pour des modèles qui dépendent les uns des autres ; Airflow pour orchestrer des sources aux rythmes différents (base DPE vérifiée chaque jour, DVF publiée quelques fois par an) ; Spark, sur Databricks, pour les documents de diagnostic et d'audit, et un banc d'essai Spark contre DuckDB sur le rapprochement DPE ↔ ventes. Chaque outil entre avec un ADR qui justifie son arrivée.
- **IA générative** : recommandations de travaux de rénovation, appuyées sur les bouquets de travaux des DPE.

## Données

Données DPE : [ADEME](https://data.ademe.fr/), sous [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence).

---

Réalisé par **Bienvenu Natchia**, data engineer · [natchiadata.dev](https://natchiadata.dev) · [LinkedIn](https://www.linkedin.com/in/natchia-data-engineer-ia/)
