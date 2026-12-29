# Librairie du Bord Chez Ouatt — Prototype J04-A

**Version 0.5.0-demo — données fictives uniquement.** Catalogue et stocks, comptes et ventes de démonstration (Abengourou, Côte d'Ivoire). Ce lot n'est pas prêt à la production.

## J04-A — catalogue
- Référence SKU unique ; chaque variante vendable dispose de sa propre référence, prix, unité de vente et stock.
- Variante facultative (80 caractères), code-barres facultatif unique (1–64 caractères alphanumériques, - et _, insensible à la casse ; les zéros initiaux sont conservés). Pas de contrôle GTIN ni de matériel de scan certifié à ce stade.
- Unités existantes : unité, boîte, paquet, rame, lot. Le stock est exprimé dans l'unité de vente de chaque référence ; aucune conversion automatique entre unités.
- Recherche par SKU, nom, variante, code-barres, catégorie ou unité. Création réservée aux rôles déjà autorisés, coût non exposé aux comptes non propriétaires.

## Démarrage Windows
Python 3.11+. Extraire le dépôt dans un nouveau dossier, arrêter l'ancien serveur, puis lancer `DEMARRER_J04_A_WINDOWS.bat`. Ouvrir `http://127.0.0.1:8765`. Un nouvel identifiant/mot de passe propriétaire est initialisé localement lors du premier démarrage (garder le mot de passe privé).

Base J04-A indépendante : `%LOCALAPPDATA%\OUATT_LIBRAIRIE_J04A\data\ouatt_j04a.db`. Ne pas utiliser le lanceur J03-C depuis ce lot. La base active J03-C reste accessible avec son ancienne archive. Ne pas écraser les sauvegardes. Une copie renommée de schéma 3 peut être migrée uniquement via l'option explicite `--db` ; migration en schéma 4 avec instantané de la copie avant modification. Ne jamais viser une base J03 active. Lancement standard = base neuve.

Tests : `TESTS_J04_A_WINDOWS.bat` ou `python -m unittest discover -s tests -p 'test_*.py' -v`.
Sauvegarde : `SAUVEGARDER_J04_A_WINDOWS.bat` ; l'outil `ops/backup_cli.py` conserve le format de manifeste compatible J03-C et vérifie la version du schéma.

## État de recette
- J03-C : 43/43 sur PC1 Windows ; vente fictive et sauvegarde, intégrité, restauration indépendante, refus d'écrasement validés le 29 décembre 2026.
- PC2 indisponible : poursuite J04 autorisée avec réserve maintenue (#3) ; Android/4G et coupure WAN restent à tester (#2).
- J04-A : recette locale et CI à confirmer avant fusion, puis recette fonctionnelle terrain (#4).
- J04-B : historique des prix et permissions, photos, inventaire avancé restant à développer. Pas de conversion d'unités ni de production à ce stade.

## Sécurité
Dépôt public : ne jamais committer bases, sauvegardes, fichiers .env, secrets, exports clients ou journaux locaux. Ne pas ouvrir 8765 sur Internet ni activer Funnel ; pas de données clients, paiements ni facturation réels. HTTPS, MFA, sauvegardes externes et service Windows restent des réserves avant exploitation (#5).

Documentation détaillée : `docs/` et dossier Drive projet. Conserver l'ancienne archive J03-C pour sa recette PC2.
