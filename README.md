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

## Dépannage

**`Connection unexpectedly closed: timed out` / « serveurs Gmail injoignables »** :
la connexion à `smtp.gmail.com` est interceptée avant même la vérification du
mot de passe. Le script essaie déjà les ports 465 (SSL) puis 587 (STARTTLS).
Si les deux échouent :

- désactiver la **protection e-mail** de l'antivirus (Avast / AVG :
  « Agent Courrier » ou « Mail Shield », ESET : « Protection du client de
  messagerie », Kaspersky : « Antivirus Courrier »), puis relancer
  `install_windows.bat` ;
- essayer depuis un autre réseau (partage de connexion du téléphone) : les
  réseaux d'entreprise, d'école ou certains Wi-Fi publics bloquent l'envoi de
  mails ;
- couper le VPN s'il y en a un.

Test rapide des deux ports depuis le dossier du dépôt (PowerShell) :

```powershell
.venv\Scripts\python.exe -c "import smtplib; print(smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=15).noop())"
.venv\Scripts\python.exe -c "import smtplib; s = smtplib.SMTP('smtp.gmail.com', 587, timeout=15); print(s.noop())"
```

Chaque ligne doit afficher `(250, ...)`. Pour forcer un port, ajouter
`SMTP_PORT=465` (ou `587`) dans `.env`.

**`Gmail refuse SMTP_USER / SMTP_PASS`** : il faut un mot de passe
d'application (<https://myaccount.google.com/apppasswords>), pas le mot de
passe du compte. L'installeur efface alors `.env` : le relancer pour
ressaisir les identifiants.
