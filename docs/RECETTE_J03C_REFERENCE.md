# Archive de référence J03-C — version antérieure

Ce document reproduit le README J03-C au commit `612eeafea3a7d7f0b24cb615f0c578276d185443`. Utiliser l'archive de ce commit pour reprendre la recette PC2 ; ne pas lancer J04-A sur la base J03-C active.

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

## Reprise de la recette Windows J03-C

1. Arrêter toute ancienne instance sur le port 8765, démarrer la version contenant le correctif de connexion (PR #6) et ouvrir `http://127.0.0.1:8765` en navigation privée. Se connecter avec l'identifiant `proprietaire` et le mot de passe J03-C conservé localement.
2. En cas de mot de passe perdu uniquement : arrêter le serveur, ouvrir PowerShell dans le dossier du prototype, vérifier la présence de la base J03-C et lancer la récupération hors ligne :

   ```powershell
   $db = Join-Path $env:LOCALAPPDATA 'OUATT_LIBRAIRIE_J03C\data\ouatt_j03c.db'
   if (Test-Path -LiteralPath $db -PathType Leaf) {
       py -3 src\poc_server.py --db "$db" --reset-owner
   } else { Write-Error 'Base J03-C introuvable ; ne pas poursuivre.' }
   ```

   Conserver le nouveau mot de passe localement, relancer le serveur et vérifier la connexion. Si le navigateur est en cause, la requête de connexion attendue est `POST /api/auth/login`, non `POST /api/login`. Ne partager aucun mot de passe ni contenu de base.
3. Exécuter `TESTS_J03_C_WINDOWS.bat`. Vérifier ensuite une vente fictive et la variation du stock depuis les deux PC, ainsi que les permissions des comptes et le journal d'audit.
4. Exécuter `SAUVEGARDER_J03_C_WINDOWS.bat`. Utiliser le chemin exact de la sauvegarde .db produite (avec son manifeste à côté) pour les commandes de vérification et de restauration :

   ```powershell
   $backup = Read-Host 'Chemin complet du fichier .db sauvegarde (sans guillemets)'
   $output = Join-Path (Split-Path -Parent $backup) ("RESTORE_TEST_" + [guid]::NewGuid().ToString("N") + ".db")
   py -3 ops\backup_cli.py verify --backup "$backup"
   if ($LASTEXITCODE -eq 0) {
       py -3 ops\backup_cli.py restore-copy --backup "$backup" --output "$output"
       if ($LASTEXITCODE -eq 0) {
           py -3 ops\backup_cli.py restore-copy --backup "$backup" --output "$output"
           if ($LASTEXITCODE -eq 0) { Write-Error 'ECHEC : ecrasement accepte' }
           else { Write-Host 'Refus de reecriture : confirmer le motif dans le message ERREUR.' }
       }
   }
   ```

   Vérifier les résultats et les données restaurées (ventes, stocks) sur la copie indépendante ; ne jamais remplacer la base active. Si le lanceur `py` est absent, utiliser `python` (3.11+).
5. Documenter les résultats réels PASS/FAIL, sans secrets, pour le ticket #3. Les tests Android/4G et coupure WAN restent dans le ticket #2 : ne pas exposer le port sur Internet ni activer Funnel.

## État des lots

J02 réseau local PC1–PC2 accepté 5/5 ; accès Android en 4G via Tailscale, coupure Internet et restauration terrain encore à vérifier. J03-A Produits/Stocks et J03-B comptes/permissions acceptés par le porteur. J03-C : 43 tests locaux réussis lors du correctif de connexion PR #6 ; CI post-fusion réussie sur les quatre jobs (Python 3.11/3.12/3.13 et JavaScript). La recette Windows demeure ouverte (#3), tout comme la recette Android/4G et WAN (#2). Aucun résultat terrain n'est présumé.

## Sécurité et limites

**Ne pas utiliser ce logiciel pour des ventes réelles, données clients, paiements ou factures.** HTTP LAN, sessions de démonstration, aucun MFA ni sauvegarde externe automatique. Ne jamais exposer le port 8765 sur Internet ni activer Tailscale Funnel.

Le dépôt est actuellement **public** à la demande du porteur. Ne jamais committer de base SQLite, fichiers `.env`, sauvegardes, mots de passe, clés, exports clients ou journaux locaux. Utiliser des branches et Pull Requests ; la CI est configurée en lecture seule.

Documentation complète : répertoire `docs/`. Le dossier Google Drive du projet conserve les documents de cadrage et de recette.
