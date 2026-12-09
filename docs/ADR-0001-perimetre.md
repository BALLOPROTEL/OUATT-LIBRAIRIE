# ADR-0001 — Fondations évolutives après POC J02

**Statut** : provisoire ; validations techniques et métier incomplètes. **Date** : 09/12/2026.

## Faits retenus

Le porteur du projet a confirmé deux PC sous Windows (version exacte à confirmer), une imprimante, un LAN et une alimentation électrique utilisables. Il a validé la simulation de vente et un essai LAN PC1–PC2 « 5/5 ». L'accès Android depuis un autre réseau n'est pas encore validé : le Wi-Fi de l'école interfère avec la connexion Tailscale ; un nouvel essai sera effectué à domicile.

## Décisions temporaires pour J03-A

- Ne pas modifier le POC J02 ni sa base par défaut.
- Réutiliser la topologie prouvée : **un serveur central sur PC1**, clients navigateur PC1/PC2 ; base stockée uniquement côté serveur.
- Préparer la structure de données métier **produits / stock / ventes**, avec transactions, historique et migration versionnée.
- Conserver le serveur Python et SQLite **uniquement pour la démonstration**, afin d'avancer sur les règles métiers sans dépendances d'installation.
- Mettre en place GitHub Actions comme contrôle qualité après publication dans un dépôt privé ; aucun GitHub distant n'est encore créé.

## Décisions à prendre avant production

- Choix final du moteur PostgreSQL ou SQLite avec plan de sauvegarde/restauration, supervision et mises à jour.
- Comptes personnels, authentification robuste, permissions d'API (propriétaire, vendeur, gestionnaire), renouvellement de session et audit.
- Accès distant privé stable, résilience hors Internet, gestion des redémarrages et de la mise en veille du serveur PC1.
- Modalités d'impression et mentions réglementaires des pièces de vente en Côte d'Ivoire.
- Paiements acceptés (espèces, mobile money, mixte), ventes à crédit, retours, annulations, calcul du bénéfice, sauvegardes hors machine et confidentialité des données clients.

## Mesures de protection

Le serveur de démo ne doit pas être exposé directement sur Internet. Aucun secret codé en dur. Les données de démonstration ne sont pas de vraies données clients. Ne pas traiter des opérations commerciales réelles avec cette version.