# Recette J03-C — CI, sauvegardes et infrastructure

Statut : **tests locaux passés — recette Windows, GitHub et Android en attente.**

## Sur Windows 11 (PC de test, aucune donnée réelle)

1. Conserver intact J03-B ; décompresser J03-C dans un nouveau dossier `C:\OUATT_J03_C`.
2. Arrêter J03-B pour libérer le port 8765. Lancer `DEMARRER_J03_C_WINDOWS.bat`.
3. Vérifier le propriétaire généré au premier démarrage, les rôles, une vente fictive et un mouvement stock. Base J03-C stockée séparément sous `%LOCALAPPDATA%\OUATT_LIBRAIRIE_J03C\data\ouatt_j03c.db`.
4. Double-cliquer sur `SAUVEGARDER_J03_C_WINDOWS.bat`. Un dossier de test est créé dans `Documents\OUATT_J03C_SAUVEGARDES_TEST` (attention, ce n'est pas une sauvegarde externe de production).
5. Dans PowerShell, vérifier la sauvegarde et restaurer **uniquement dans un fichier neuf** :

```powershell
cd C:\OUATT_J03_C
py -3 ops\backup_cli.py verify --backup "C:\CHEMIN\OUATT_DEMO_XXXX.db"
py -3 ops\backup_cli.py restore-copy --backup "C:\CHEMIN\OUATT_DEMO_XXXX.db" --output "C:\OUATT_J03_C\restauration_fictive_verifiee.db"
```

6. Vérifier la copie restaurée, puis supprimer cette **copie de test** après validation si elle ne sert plus. Ne pas écraser la base active ; ne jamais renommer une sauvegarde sur une base ouverte.
7. Exécuter `TESTS_J03_C_WINDOWS.bat`, relever le total des tests et toute éventuelle anomalie. La CI GitHub ne peut être marquée validée qu'après publication et exécution réelle sur GitHub.
8. Au domicile : login Tailscale, PC serveur et Android dans le même tailnet ; configurer Serve privé et tester Android en 4G. Puis tester Internet coupé (en préservant le LAN), reprise du serveur, accès des utilisateurs.

## Cases de recette (à compléter)

- [ ] J03-B toujours opérationnel dans son propre dossier / base.
- [ ] Nouveau serveur J03-C démarré, compte initial créé.
- [ ] Produits, stocks, vente fictive et permissions cohérents sur PC1/PC2.
- [ ] Sauvegarde créée avec manifeste SHA256 et intégrité contrôlée.
- [ ] Restauration dans un **nouveau fichier** réussie et non destructive.
- [ ] Test d'écrasement d'un fichier existant : refusé.
- [ ] Publication dans dépôt GitHub **public**, sans secret ni données personnelles, pas de base ni secrets poussés.
- [ ] CI GitHub : tests Python et syntaxe JS réellement verts.
- [ ] Test distant Android 4G via Tailscale privé et coupure WAN qualifiés.

Attention : ces vérifications sont à faire sur les appareils réels. Le serveur HTTP POC n'est pas sécurisé pour les clients réels ni pour un accès Internet public.