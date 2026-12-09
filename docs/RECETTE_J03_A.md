# Recette J03-A — scénario manuel sur données de démonstration

1. Conserver J02 installé. Lancer J03-A sur le PC serveur ; confirmer que son chemin de base contient `OUATT_LIBRAIRIE_J03`, et non `OUATT_LIBRAIRIE_POC`.
2. Ouvrir la page sur PC1 et PC2. Se connecter avec le mot de passe temporaire visible sur PC1.
3. Dans **Produits**, créer la référence `CAH-200-TEST`, nom « Cahier 200 pages test », prix achat 700 FCFA, vente 1000 FCFA, stock 10, seuil 3. **Attendu** : référence affichée et quantité 10 sur les deux appareils après actualisation.
4. Créer le même SKU une deuxième fois. **Attendu** : erreur « Référence déjà utilisée » ; aucun doublon.
5. Dans **Stock**, sélectionner l'article ; appliquer `-4`, motif « Inventaire de démonstration ». **Attendu** : stock 6 et ligne de mouvement 10 → 6.
6. Appliquer `-10` sur ce même article. **Attendu** : refus « Stock négatif interdit » ; stock inchangé 6.
7. Sur PC2, actualiser la page. **Attendu** : même quantité et même historique que PC1.
8. Effectuer une vente fictive d'une unité depuis le tableau de bord. **Attendu** : stock 5 sur les deux appareils et vente affichée dans l'historique.
9. Redémarrer le serveur et se reconnecter. **Attendu** : produit, stock, ventes et mouvements conservés.
10. Lancer les tests automatisés avec `TESTS_J03_WINDOWS.bat`. **Attendu** : 12 tests réussis.

**À compléter par le testeur** : date et PC : _____ ; résultats 1–10 : _____ ; anomalies et captures : _____.

**Non couvert** : retour stock, annulation de vente, crédits, factures conformes, droits par rôle, sécurité de production, Tailscale mobile, restauration sur matériel réel.