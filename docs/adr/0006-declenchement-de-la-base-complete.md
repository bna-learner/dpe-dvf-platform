# ADR-0006 : Déclenchement et datation de la photographie de la base complète

## Statut
Accepté.

## Date
2026-12-16

## Contexte
L'ADR-0005 prévoit une photographie hebdomadaire de la base complète de l'ADEME. Le
workflow tournait une fois par semaine, le mardi à 6 h 23 UTC, et datait la
photographie par l'horloge du runner (`date -u +%F`).

Constats (novembre et décembre 2026) :
- **Les exécutions planifiées de GitHub ne sont pas fiables sur ce créneau** : quatre
  mardis sur quatre, le job est parti avec un retard de 11 h 30 à 21 h, parfois le
  lendemain. Sur la même période, l'ingestion du lundi à 4 h 17 UTC est partie à
  l'heure.
- **Dater par l'horloge produit des photographies fausses** : un job parti le
  mercredi a créé une photographie datée du mercredi, identique à celle de la veille.
- **La publication de l'ADEME n'est pas strictement hebdomadaire** : au 16 décembre,
  tous les fichiers dataient du 1er décembre. Les photographies datées du 2, du 8 et du
  16 décembre reprennent donc les données du 1er.
- **La date de publication se lit sur la source** : chaque fichier porte un en-tête
  `Last-Modified`. Le 1er décembre, les 32 fichiers Parquet des tables `dpe` et
  `dpe_t_adresse` ont été réécrits entre 1 h 39 min 15 s et 1 h 39 min 30 s UTC, le
  fichier `dpe.duckdb` à 1 h 43 min 51 s.
- **Le besoin est hebdomadaire** : un retard de quelques heures sur des indicateurs
  hebdomadaires n'a pas d'effet pour l'utilisateur du dashboard.

## Décision
1. **La photographie est datée par la publication de l'ADEME** : la date de dernière
   modification la plus récente parmi `dpe.duckdb` et les fichiers `part-X` des tables
   extraites (commande `dpe-date-publication`).
2. **Une publication incomplète arrête le job** : si les fichiers ont été modifiés à
   plus d'une heure d'intervalle, la publication est en cours ou partielle ; le job
   échoue sans rien extraire.
3. **Un déclenchement quotidien**, à 2 h 41 UTC : le job ne travaille que si la
   photographie de la dernière publication n'existe pas encore dans bronze ; sinon il
   s'arrête en succès, en une minute environ.
4. **Un lancement manuel recalcule toujours** la photographie de la dernière
   publication, pour corriger une erreur.
5. **Un avertissement** est émis dans le job quand la dernière publication date de plus
   de 8 jours.

## Alternatives considérées
- **Plusieurs crons le mardi, datés par l'horloge** : écarté. Réduit le risque
  d'exécution manquée, mais un job retardé au lendemain crée toujours une photographie
  mal datée.
- **Déclenchement externe** (EventBridge appelant l'API GitHub pour lancer le
  workflow) : écarté. Ponctuel, mais exige de stocker un jeton GitHub dans AWS : une
  nouvelle clé permanente, contraire à l'ADR-0003.
- **Exécuter la chaîne dans AWS** (Lambda, ECS ou Batch planifiés) : écarté à ce stade.
  Plus ponctuel, mais ajoute de l'infrastructure et un coût pour un besoin
  hebdomadaire.
- **Lire `finalizedAt` dans les métadonnées de l'API** : écarté. Ces métadonnées
  décrivent les jeux de données de l'API, pas les fichiers de la base complète.

## Conséquences

Positives :
- **Idempotence vis-à-vis de l'ordonnanceur** : une exécution retardée, en double ou
  lancée un autre jour retombe sur la même date et ne refait rien.
- **Une photographie par publication réelle** : plus de photographie en double quand
  l'ADEME ne publie pas.
- **Indépendance vis-à-vis du jour de publication** : une publication un autre jour que
  le mardi est traitée au plus tard le lendemain.
- **Une base à moitié publiée n'est jamais extraite.**

Négatives :
- **Un job par jour**, dont six sur sept ne font rien : environ une minute de runner
  chacun, gratuit pour un dépôt public.
- **Dépendance à l'en-tête `Last-Modified`** du stockage de l'ADEME : un changement
  d'hébergement pourrait le supprimer. Le job échoue alors explicitement.
- **Retard toujours possible** : les données peuvent arriver jusqu'à un ou deux jours
  après la publication, selon les retards de GitHub.
- **Les photographies du 2, du 8 et du 16 décembre** restent en double de celle du
  1er décembre jusqu'à leur expiration (35 jours) ; leurs fichiers de changements,
  vides, sont conservés.
