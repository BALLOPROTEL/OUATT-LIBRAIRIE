# GitHub — OUATT-LIBRAIRIE

Dépôt existant : https://github.com/BALLOPROTEL/OUATT-LIBRAIRIE

**Visibilité actuelle : public, choisie par le porteur du projet.** Toute personne sur Internet peut lire les commits et télécharger le code. Ne pas publier de secrets, données client, bases SQLite, sauvegardes, fichiers `.env` ou mots de passe dans le dépôt, ni dans l'historique Git.

## Structure et branches

- `main` : branche stable après revue et CI.
- `feat/j03c-import-foundations` : import initial J03-C, à fusionner après vérification des tests GitHub Actions.
- Lots suivants : une branche et une PR par fonctionnalité (`feat/j04-catalogue`, puis caisse, crédits, rapports...).
- `.github/workflows/ci.yml` : exécute les tests Python 3.11–3.13 et la vérification syntaxique JavaScript sur chaque PR vers `main`.

## Télécharger / travailler

```powershell
git clone https://github.com/BALLOPROTEL/OUATT-LIBRAIRIE.git
cd OUATT-LIBRAIRIE
git switch main
python -m unittest discover -s tests -p "test_*.py" -v
```

Sous Windows, le lanceur `DEMARRER_J03_C_WINDOWS.bat` crée ses données de démonstration **hors du dépôt** dans `%LOCALAPPDATA%\OUATT_LIBRAIRIE_J03C\data`. Les autres bases J02, J03-A, J03-B restent séparées.

La protection de la branche `main` est à configurer dans Settings → Rules / Branches : exiger les PR, les tests CI, interdire les push forcés et limiter les contournements selon les règles disponibles sur le compte.

## Limitations

GitHub Actions teste le code ; le workflow ne déploie ni serveur commercial, ni données personnelles. Le vrai accès Android en 4G, les coupures Internet, l'impression et la restauration terrain sont à vérifier. HTTPS, MFA et sauvegardes externes restent nécessaires avant toute utilisation réelle.

Références : https://docs.github.com/en/actions ; https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches
