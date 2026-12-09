# Recette J03-B — comptes nominatifs / permissions

Statut : tests automatisés réussis, **recette terrain non encore exécutée**. Données fictives exclusivement.

| Test | Action | Résultat attendu | Terrain |
|---|---|---|---|
| B01 | Premier démarrage sur PC1 | Identifiant `proprietaire` et secret initial aléatoire affichés une seule fois | À vérifier |
| B02 | Connexion propriétaire | Accès au tableau financier, à Administration et au journal d'audit | À vérifier |
| B03 | Créer `vendeur01` (caissier) | Compte enregistré et session distincte sur PC2 | À vérifier |
| B04 | Caissier : vente fictive d'un cahier | Stock partagé et montant de sa vente retourné | À vérifier |
| B05 | Caissier : accéder aux recettes ou modifier stock | API répond 403 ; liens cachés | À vérifier |
| B06 | Stock : enregistrer +5 puis −2 unités fictives | Historique conserve l'auteur, le motif et les quantités | À vérifier |
| B07 | Stock : tenter une vente | API 403 ; bouton indisponible | À vérifier |
| B08 | Admin : modifier le propriétaire ou créer un admin | API 403 | À vérifier |
| B09 | Propriétaire : désactiver le caissier | Session caissier rejetée ensuite en 401 | À vérifier |
| B10 | Arrêter puis relancer J03-B | Comptes, produits, stocks et historique conservés | À vérifier |
| B11 | Tester le mauvais mot de passe 5 fois | Temporisation / refus 429 | À vérifier |
| B12 | Sauvegarde de la base fictive | Fichier de backup distinct cohérent | À vérifier |

**Réserves :** HTTP non chiffré sur LAN, protection CSRF non pertinente au jeton Bearer dans cet état mais sessions exposées en cas de réseau non fiable ; audit technique à compléter, stockage de sauvegarde hors machine, HTTPS et MFA propriétaire à préparer avant production. Les visuels du document de maquettes ne sont pas encore reproduits à l'identique.