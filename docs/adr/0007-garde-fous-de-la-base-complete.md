# ADR-0007 : Garde-fous de la base complète face aux anomalies de la source

## Statut
Accepté. Précise la décision 6 de l'ADR-0005 (contrôles à chaque extraction).

## Date
2026-12-21

## Contexte
L'ADR-0005 prévoit des contrôles à chaque extraction, et la comparaison arrête la chaîne
au-delà de 1 % de disparitions ou de 10 % de modifications. Ces seuils ont été ajoutés
après un bug réel : la détection implicite du partitionnement Hive par DuckDB avait
produit 19,5 millions de fausses modifications.

La publication de l'ADEME du 18 décembre 2026, première depuis le 1er décembre, a déclenché
deux arrêts successifs :

- **120 DPE actifs incomplets** : des DPE de logements existants reçus en janvier et
  février 2022 ont perdu leur étiquette énergie. Ils l'avaient le 1er décembre, et l'API
  la publie toujours. C'est une régression de l'export de la base complète, sur 0,0007 %
  des DPE actifs. Le contrôle exigeait zéro DPE incomplet.
- **17 522 970 DPE modifiés (89 %)** : l'ADEME a recalculé tous les DPE avec le coefficient
  de conversion de l'électricité applicable au 1er janvier 2027 (1,7 au lieu de 1,9).
  Mesures : la consommation au m² change pour 89 % des DPE, toujours à la baisse ; le
  rapport entre nouvelle et ancienne consommation vaut exactement 1,7 / 1,9 au 1er centile
  (médiane 0,983) ; la date de dernière modification ne change que pour 0,2 % des DPE ;
  1 924 270 DPE de logements existants gagnent une classe, aucun n'en perd, et 197 398
  sortent du statut de passoire.

Dans les deux cas, le garde-fou a fonctionné : rien n'a été écrit. Mais il ne distinguait
pas un défaut de la source, toléré, d'un recalcul légitime, à accepter, et d'un bug de la
chaîne, à bloquer.

## Décision
1. **Une tolérance pour les DPE incomplets** : l'extraction n'échoue qu'au-delà de 0,01 %
   des DPE actifs, signe d'une jointure cassée. En dessous, la photographie est écrite et un
   avertissement donne le nombre de DPE par valeur manquante et cinq exemples. Ces DPE
   restent en silver ; gold les ignore, toutes ses requêtes filtrant les étiquettes vides.
2. **Des seuils de comparaison inchangés pour les exécutions planifiées** : 1 % de
   disparitions, 10 % de modifications.
3. **Un relèvement manuel et ponctuel** du seuil de modifications, par un champ du
   lancement manuel du workflow (`seuil_modifications`) et l'option `--seuil-modifications`
   de la commande. Il n'est utilisé qu'après un diagnostic qui établit que les
   modifications sont réelles ; le job affiche alors un avertissement.
4. **Une procédure de diagnostic** avant tout relèvement : extraction locale avec le
   contrôle désactivé, comparaison colonne par colonne sur un échantillon de 1 % des DPE,
   puis examen des valeurs avant et après pour les colonnes en cause.
5. **Les modifications acceptées sont conservées comme les autres** dans bronze : elles
   permettent de mesurer l'effet d'un recalcul au DPE près.

## Alternatives considérées
- **Relever le seuil par défaut** : écarté. Les exécutions planifiées perdraient leur
  protection contre un bug de la chaîne, comme celui du partitionnement Hive.
- **Lancer la chaîne en local et publier sur S3 à la main** : écarté. Ni CI, ni journal,
  ni trace de la décision.
- **Normaliser les colonnes recalculées avant l'empreinte** : écarté. Les valeurs ont
  réellement changé ; les masquer ferait diverger silver de la source.
- **Exclure les DPE incomplets de la photographie** : écarté. Ils redeviendront complets
  quand l'ADEME corrigera son export, et leur disparition fausserait la comparaison.
- **Garder un seuil à zéro DPE incomplet** : écarté. Toute la plateforme s'arrêtait pour
  0,0007 % de données abîmées à la source.

## Conséquences

Positives :
- **Les trois cas sont distingués** : défaut ponctuel de la source (toléré et signalé),
  recalcul légitime (accepté par une décision humaine tracée), bug de la chaîne (bloqué).
- **Le diagnostic sort du journal** : le message d'erreur donne les valeurs manquantes et
  des exemples.
- **L'effet d'une réforme se mesure** à partir des changements conservés dans bronze.

Négatives :
- **Une intervention humaine** est nécessaire après chaque recalcul de masse ; d'ici là,
  la plateforme reste sur la publication précédente et le job échoue chaque jour.
- **Une publication recalculée occupe beaucoup de place dans bronze** : environ 17,5
  millions de modifications pour celle du 18 décembre.
- **Quelques DPE peuvent rester sans étiquette** tant que la source ne les corrige pas ;
  ils sont exclus des indicateurs.
- **Le seuil de 0,01 % est un choix** : assez bas pour qu'une jointure cassée échoue,
  assez haut pour tolérer quelques défauts. À revoir si la source se dégrade.
