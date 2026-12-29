# Librairie du Bord Chez Ouatt — Prototype J04-B

**Version 0.6.0-demo — données fictives uniquement.** Catalogue et stocks, comptes et ventes de démonstration (Abengourou, Côte d'Ivoire). Ce lot n'est pas prêt à la production.

## J04-A — catalogue
- Référence SKU unique ; chaque variante vendable dispose de sa propre référence, prix, unité de vente et stock.
- Variante facultative (80 caractères), code-barres facultatif unique (1–64 caractères alphanumériques, - et _, insensible à la casse ; les zéros initiaux sont conservés). Pas de contrôle GTIN ni de matériel de scan certifié à ce stade.
- Unités existantes : unité, boîte, paquet, rame, lot. Le stock est exprimé dans l'unité de vente de chaque référence ; aucune conversion automatique entre unités.
- Recherche par SKU, nom, variante, code-barres, catégorie ou unité. Création réservée aux rôles déjà autorisés, coût non exposé aux comptes non propriétaires.

## J04-B — tarifs et historique
- Seul le propriétaire peut consulter les prix d'achat et l'historique, et changer les prix des références existantes. La création de produits conserve les permissions J04-A.
- Prix de vente et d'achat entiers FCFA, motif obligatoire, auteur, date UTC, anciennes et nouvelles valeurs et numéro de révision. Modification et journal dans la même transaction ; conflit si une autre modification a eu lieu.
- Le premier enregistrement constitue un état initial, pas une reconstitution des anciens tarifs. L'interface affiche les 100 dernières entrées par produit ; toutes sont conservées en base.
- Les ventes passées ne sont jamais recalculées. L'interface envoie le prix affiché à la caisse et une vente avec un prix devenu obsolète est refusée ; l'API historique reste compatible si ce champ est omis.

## Démarrage Windows
Python 3.11+. Extraire le dépôt dans un nouveau dossier, arrêter l'ancien serveur, puis lancer `DEMARRER_J04_B_WINDOWS.bat`. Ouvrir `http://127.0.0.1:8765`. Un nouvel identifiant/mot de passe propriétaire est initialisé localement lors du premier démarrage (garder le mot de passe privé).

Base J04-B indépendante : `%LOCALAPPDATA%\OUATT_LIBRAIRIE_J04B\data\ouatt_j04b.db`. Ne pas utiliser les lanceurs des lots précédents depuis ce lot. Les bases actives J03-C et J04-A restent accessibles avec leurs archives précédentes. Ne pas écraser les sauvegardes. Une copie renommée de schéma 3 ou 4 peut être migrée uniquement via l'option explicite `--db` ; migration en schéma 5 avec instantané de la copie avant chaque modification. Ne jamais viser une base J03 ou J04-A active. Lancement standard = base neuve.

Tests : `TESTS_J04_B_WINDOWS.bat` ou `python -m unittest discover -s tests -p 'test_*.py' -v`.
Sauvegarde : `SAUVEGARDER_J04_B_WINDOWS.bat` ; l'outil `ops/backup_cli.py` conserve le format de manifeste compatible J03-C et vérifie la version du schéma.

## État de recette
- J03-C : 43/43 sur PC1 Windows ; vente fictive et sauvegarde, intégrité, restauration indépendante, refus d'écrasement validés le 29 décembre 2026.
- PC2 indisponible : poursuite J04 autorisée avec réserve maintenue (#3) ; Android/4G et coupure WAN restent à tester (#2).
- J04-A : 48/48 sur le PC Windows du porteur et CI post-fusion 5/5. Recette visuelle de création/recherche encore ouverte (#4). Archive de référence au commit 84cb14fe6534fa79c580322a5eb701b3d262564c.
- J04-B : historique des prix et permissions développé ; CI et recette terrain à confirmer. J04-C : photos et inventaire avancé restant à développer. Pas de conversion d'unités ni de production à ce stade.

## Sécurité
Dépôt public : ne jamais committer bases, sauvegardes, fichiers .env, secrets, exports clients ou journaux locaux. Ne pas ouvrir 8765 sur Internet ni activer Funnel ; pas de données clients, paiements ni facturation réels. HTTPS, MFA, sauvegardes externes et service Windows restent des réserves avant exploitation (#5).

Documentation détaillée : `docs/` et dossier Drive projet. Conserver l'ancienne archive J03-C pour sa recette PC2.
