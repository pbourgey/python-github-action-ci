# Surveillance des offres V.I.E

`check_offers.py` interroge l'API Business France (Civiweb) et envoie un e-mail
à chaque nouvelle offre V.I.E / V.I.A correspondant aux critères de `PAYLOAD`.
Les offres déjà vues sont stockées dans `seen_ids.txt`.

Depuis le 30/11/2026, l'API bloque les serveurs GitHub (`403 Ip Forbidden`) :
la surveillance tourne donc **en local sur Windows**. Le workflow GitHub reste
disponible en lancement manuel uniquement.

## Installation sur Windows

Prérequis :

- **Python 3** depuis <https://www.python.org/downloads/> (cocher
  « Add python.exe to PATH » à l'installation) ;
- un **mot de passe d'application Gmail** (<https://myaccount.google.com/apppasswords>,
  validation en deux étapes requise). C'est la valeur de l'ancien secret
  GitHub `SMTP_PASS`.

1. Récupérer le dépôt dans un dossier qui ne bougera plus, par exemple
   `C:\Users\<toi>\surveillance-vie` (`git clone` ou « Code > Download ZIP »
   sur GitHub, puis extraire).
2. Double-cliquer sur **`install_windows.bat`**.
3. Saisir l'adresse Gmail, le mot de passe d'application et l'adresse de
   réception. Un e-mail de test est envoyé pour vérifier.

Le script crée :

- `.venv\` : environnement Python avec `requests` ;
- `.env` : identifiants e-mail (jamais commité) ;
- la tâche planifiée **« Surveillance VIE »** : lancée 1 minute après
  l'ouverture de session Windows, puis **toutes les heures** tant que le PC est
  allumé. Si le PC était en veille, l'exécution manquée est rattrapée au réveil.

## Au quotidien

- Journal : `check_offers.log` dans le dossier du dépôt.
- Lancer une vérification tout de suite : Planificateur de tâches >
  « Surveillance VIE » > Exécuter, ou
  `schtasks /Run /TN "Surveillance VIE"`.
- Changer les identifiants : supprimer `.env` puis relancer `install_windows.bat`.
- Désinstaller : `install_windows.bat -Uninstall` dans un terminal ouvert dans
  le dossier.
- Ne pas déplacer le dossier après l'installation (sinon supprimer `.venv` et
  relancer `install_windows.bat` depuis le nouvel emplacement).
