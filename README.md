# Librairie du Bord Chez Ouatt — Prototype J03-C

**Version 0.4.0-demo — 09 décembre 2026 — utilisation de données fictives uniquement.**

Logiciel de gestion de ventes de fournitures scolaires, bureautique et divers à Abengourou (Côte d'Ivoire). Ce dépôt contient les sources du prototype **J03-C**, et non un produit prêt à la production.

## Fonctions de démonstration

- Simulation de vente avec contrôle de stock et refus des transactions concurrentes invalides.
- Catalogue de produits et mouvements de stock tracés.
- Comptes nominatifs, rôles propriétaire / administrateur / caissier / gestionnaire de stock, permissions côté API et audit.
- Sauvegarde SQLite cohérente, empreinte SHA256, vérification d'intégrité et restauration de copie sans écrasement.

## Démarrage Windows

Installer Python 3.11+ (sans Docker). Extraire ou cloner ce dépôt dans un dossier **neuf**, arrêter les anciens POC sur le port 8765, puis exécuter `DEMARRER_J03_C_WINDOWS.bat`. Conserver **localement** le mot de passe propriétaire généré au premier démarrage, ne jamais le publier dans GitHub ou dans une discussion. Ouvrir `http://127.0.0.1:8765`.

La base démo est créée dans `%LOCALAPPDATA%\OUATT_LIBRAIRIE_J03C\data`. Les données J02/J03-A/J03-B sont distinctes et ne sont pas écrasées.

Tests : `TESTS_J03_C_WINDOWS.bat` ou `python -m unittest discover -s tests -p 'test_*.py' -v`.

Sauvegarde démo : `SAUVEGARDER_J03_C_WINDOWS.bat` puis `python ops/backup_cli.py verify --backup CHEMIN.db`. Le `restore-copy` écrit dans un nouveau fichier, jamais dans la base active.

## État des lots

J02 réseau local PC1–PC2 accepté 5/5 ; accès Android en 4G via Tailscale, coupure Internet et restauration terrain encore à vérifier. J03-A Produits/Stocks et J03-B comptes/permissions acceptés par le porteur. J03-C : 41 tests locaux réussis avant publication ; vérifier séparément les résultats des GitHub Actions et la recette Windows.

## Sécurité et limites

**Ne pas utiliser ce logiciel pour des ventes réelles, données clients, paiements ou factures.** HTTP LAN, sessions de démonstration, aucun MFA ni sauvegarde externe automatique. Ne jamais exposer le port 8765 sur Internet ni activer Tailscale Funnel.

Le dépôt est actuellement **public** à la demande du porteur. Ne jamais committer de base SQLite, fichiers `.env`, sauvegardes, mots de passe, clés, exports clients ou journaux locaux. Utiliser des branches et Pull Requests ; la CI est configurée en lecture seule.

Documentation complète : répertoire `docs/`. Le dossier Google Drive du projet conserve les documents de cadrage et de recette.
