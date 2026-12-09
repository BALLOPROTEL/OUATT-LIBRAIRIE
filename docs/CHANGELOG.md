# Journal des versions

## J03-C / 0.4.0-demo — 09 décembre 2026
- Retour utilisateur J03-B : test de recette validé « 5/5 ».
- Paquet J03-C séparé de J03-B ; base de démonstration isolée.
- Scripts de sauvegarde SQLite cohérente en WAL, manifeste SHA256, vérification et restauration dans un fichier nouveau (jamais d'écrasement).
- Tests automatiques de sauvegarde/restauration, anti-écrasement et altération du fichier.
- Workflow CI GitHub : Python 3.11–3.13 et vérification JS ; dépôt distant encore à créer, CI hébergée non exécutée.
- Guide GitHub et ADR-0002 d'architecture de référence. Aucun changement de fonctionnalité commerciale de production.

## J03-B / 0.3.0-demo
- Comptes nominatifs, rôles, audit et permissions d'accès côté API.

## J03-A / 0.2.0-demo
- Produits, mouvements de stock, sauvegarde préalable migration v1→v2.

## J02 / 0.1.0-demo
- POC caisse locale et tests de concurrence.