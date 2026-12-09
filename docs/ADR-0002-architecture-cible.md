# ADR-0002 — Architecture cible et arbitrages en suspens

Date : 09 décembre 2026  
Statut : **PROPOSITION — à valider après recette mobile et inventaire matériel**

## Besoin vérifié et contraintes

Le porteur du projet a confirmé deux PC sous Windows (Windows 11 présumé), une imprimante, alimentation et LAN, et un test local PC1/PC2 évalué 5/5. La connexion à Tailscale a été bloquée sur le réseau de l'école ; l'accès Android depuis la 4G reste à essayer au domicile. L'Internet du magasin peut être instable : les ventes doivent fonctionner quand le LAN local et le PC serveur restent disponibles.

## Topologie recommandée au stade POC

- Un PC/mini-PC toujours allumé dans la boutique : serveur API et base locale.
- PC1/PC2 : sessions distinctes via navigateur, catalogue et ventes centrés sur une base unique.
- Android : consultation propriétaire par tunnel privé Tailscale Serve en HTTPS, avec comptes autorisés et mesures d'authentification fortes.
- Pas de partage d'une base fichier SQLite directement via SMB. La base reste sur le disque du serveur, seule l'API est partagée.
- Pas de publication du port du serveur ou de la base SQL sur Internet, pas de Tailscale Funnel.
- Écran du propriétaire limitant les données financières (recettes/bénéfices) aux personnes autorisées : contrôle API indépendant de l'interface.

### Compromis

SQLite, utilisé dans J02 à J03-C, simplifie la preuve de faisabilité mais exige un protocole de sauvegarde cohérent et des tests de charge/écriture simultanée. PostgreSQL pourrait faciliter des évolutions plus complexes ; **le choix définitif reste à trancher**, notamment selon performances du PC serveur, coût de maintenance, sauvegardes, modes de panne et maîtrise Windows. Ne pas migrer une base sans copie et test de restauration.

### Conditions de panne

| Situation | Attendu |
|---|---|
| Internet extérieur coupé, LAN/serveur actifs | Ventes locales possibles ; accès Android depuis 4G indisponible |
| Serveur arrêté | PC2 et Android ne peuvent plus vendre, pas de fausse confirmation |
| Wi-Fi isolant les appareils | Utiliser LAN/routeur autorisant explicitement PC1-PC2, tester sur place |
| Redémarrage / mise à jour | Données cohérentes et migrations sûres, restauration prouvée avant production |

## Réserves empêchant la mise en production

J03-C reste en HTTP sur le LAN, sans MFA propriétaire, sans audit central sécurisé, sans application Windows installée en service automatique et sans supervision de disponibilité. Les sauvegardes démo sont à destination explicite, **non planifiées** ; il manque le cycle de sauvegardes séparées hors machine, la restauration avec critères de reprise, la politique de rétention et l'accès distant qualifié. Conformité fiscale ivoirienne, tickets/factures, caisse réelle, crédit client, moyens de paiement et politique RGPD/données personnelles à définir avec le commerçant. Aucun mot de passe ne doit être transmis via les conversations.

## Décision conditionnelle

Conserver le POC séparé pour le test Android et la validation métier. Exécuter un POC 4G/Tailscale, coupure Internet et restauration ; seulement ensuite décider SQLite durci vs PostgreSQL et la méthode d'hébergement / mise à jour locale. Pas de vente réelle tant que ces exigences ne sont pas prouvées.