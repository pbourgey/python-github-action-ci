from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import smtplib
import sys
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests

# Chemins relatifs au script : la tâche planifiée Windows ne garantit pas le
# répertoire courant.
BASE_DIR = Path(__file__).resolve().parent
SEEN_FILE = BASE_DIR / "seen_ids.txt"
ENV_FILE = BASE_DIR / ".env"
LOG_FILE = BASE_DIR / "check_offers.log"

log = logging.getLogger("check_offers")


def load_env_file(path):
  """Charge les lignes CLE=VALEUR d'un fichier .env.

  Les variables déjà définies dans l'environnement restent prioritaires.
  """
  if not path.exists():
    return
  with open(path, "r", encoding="utf-8-sig") as f:
    for line in f:
      line = line.strip()
      if not line or line.startswith("#") or "=" not in line:
        continue
      key, value = line.split("=", 1)
      value = value.strip()
      if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
      os.environ.setdefault(key.strip(), value)


load_env_file(ENV_FILE)

# Depuis le 30/11/2026, l'ancienne adresse
# (civiweb-api-prd.azurewebsites.net) répond « 403 Ip Forbidden » : le site
# appelle désormais celle-ci. Modifiable via API_URL dans .env.
API_URL = (
    os.environ.get("API_URL")
    or "https://api-mon-vie-via.businessfrance.fr/api/Offers/search"
)
API_KEY = os.environ.get(
    "API_KEY", "l+KwpoLPiXlsjxNT/NQ2iOFz8+iuygxAODs9FeAEWYM="
)

# Configuration E-mail
SMTP_HOST = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
# Sans SMTP_PORT, on essaie 465 (SSL direct) puis 587 (STARTTLS) : certains
# antivirus ou réseaux interceptent l'un des deux ports.
SMTP_PORTS = (
    [int(os.environ["SMTP_PORT"])] if os.environ.get("SMTP_PORT") else [465, 587]
)
SMTP_TIMEOUT = 20  # secondes
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASS = os.environ.get("SMTP_PASS")
EMAIL_TO = os.environ.get("EMAIL_TO") or SMTP_USER

# Au démarrage du PC, le Wi-Fi peut ne pas être encore connecté.
NETWORK_RETRIES = 5
NETWORK_RETRY_DELAY = 30  # secondes

PAYLOAD = {
    "limit": 50,
    "skip": 0,
    "query": None,
    "specializationsIds": ["212"],
    "missionsTypesIds": ["VIA", "VIE"],
    "missionsDurations": [
        "6",
        "7",
        "8",
        "9",
        "10",
        "11",
        "12",
        "13",
        "14",
        "15",
        "16",
        "17",
        "18",
        "19",
        "20",
        "21",
        "22",
        "23",
        "24",
    ],
    "geographicZones": ["7", "1", "2", "3", "4", "6"],
    "studiesLevelId": ["3", "4"],
    "teletravail": ["0"],
    "porteEnv": ["0"],
    "activitySectorId": [],
    "countriesIds": [],
    "companiesSizes": [],
    "entreprisesIds": [0],
    "missionStartDate": None,
}

HEADERS = {"Content-Type": "application/json", "x-api-key": API_KEY}

MONTHS_FR = {
    1: "Janvier",
    2: "Février",
    3: "Mars",
    4: "Avril",
    5: "Mai",
    6: "Juin",
    7: "Juillet",
    8: "Août",
    9: "Septembre",
    10: "Octobre",
    11: "Novembre",
    12: "Décembre",
}


def setup_logging():
  handlers = [
      RotatingFileHandler(
          LOG_FILE, maxBytes=500_000, backupCount=1, encoding="utf-8"
      )
  ]
  # Avec pythonw.exe (tâche planifiée sans fenêtre), il n'y a pas de console.
  if sys.stdout is not None:
    handlers.append(logging.StreamHandler(sys.stdout))
  logging.basicConfig(
      level=logging.INFO,
      format="%(asctime)s %(levelname)s %(message)s",
      handlers=handlers,
  )


def format_date(iso_string):
  if not iso_string:
    return "Non précisée"
  try:
    date_part = iso_string.split("T")[0]
    dt = datetime.strptime(date_part, "%Y-%m-%d")
    return f"{MONTHS_FR[dt.month]} {dt.year}"
  except Exception:
    return iso_string.split("T")[0]


class MailConnectionError(Exception):
  """Serveur SMTP injoignable (antivirus, pare-feu ou réseau)."""


def smtp_connect(port):
  if port == 465:
    return smtplib.SMTP_SSL(SMTP_HOST, port, timeout=SMTP_TIMEOUT)
  server = smtplib.SMTP(SMTP_HOST, port, timeout=SMTP_TIMEOUT)
  try:
    server.starttls()
  except Exception:
    server.close()
    raise
  return server


def send_mail(subject, body):
  if not SMTP_USER or not SMTP_PASS:
    raise RuntimeError(
        "SMTP_USER / SMTP_PASS manquants : renseigne-les dans le fichier"
        f" {ENV_FILE}"
    )

  msg = MIMEMultipart()
  msg["From"] = SMTP_USER
  msg["To"] = EMAIL_TO
  msg["Subject"] = subject
  msg.attach(MIMEText(body, "plain", "utf-8"))

  errors = []
  for port in SMTP_PORTS:
    try:
      server = smtp_connect(port)
    except (OSError, smtplib.SMTPException) as e:
      log.warning("SMTP %s:%d injoignable : %s", SMTP_HOST, port, e)
      errors.append(f"port {port} : {e}")
      continue
    # Une erreur d'identifiants ici ne sert à rien de réessayer sur un autre
    # port : elle remonte directement.
    with server:
      server.login(SMTP_USER, SMTP_PASS)
      server.send_message(msg)
    return

  raise MailConnectionError(
      f"Impossible de joindre {SMTP_HOST} ({' ; '.join(errors)}). La"
      " protection e-mail d'un antivirus, un pare-feu ou le réseau bloque"
      " l'envoi."
  )


def send_email(new_offers):
  subject = f"🚨 {len(new_offers)} nouvelle(s) offre(s) V.I.E détectée(s) !"

  lines = []
  for o in new_offers:
    link = f"https://mon-vie-via.businessfrance.fr/offres/{o['id']}"
    duration = o.get("missionDuration", "N/C")
    start_date = format_date(o.get("missionStartDate"))

    lines.append(
        f"• {o.get('organizationName')} — {o.get('missionTitle')}\n"
        f"  Lieu : {o.get('cityName')}, {o.get('countryName')} | Indemnité :"
        f" {o.get('indemnite')} €/mois\n"
        f"  Durée : {duration} mois | Début : {start_date}\n"
        f"  Lien : {link}\n"
    )

  body = (
      f"Bonjour,\n\nVoici les nouvelles offres correspondant aux critères"
      f" :\n\n"
      + "\n".join(lines)
  )

  send_mail(subject, body)


def send_test_email():
  send_mail(
      "✅ Test surveillance V.I.E",
      "Bonjour,\n\nLa surveillance des offres V.I.E est bien configurée sur"
      " ce PC.\nTu recevras un e-mail à chaque nouvelle offre.\n",
  )
  log.info("E-mail de test envoyé à %s.", EMAIL_TO)


def fetch_offers():
  for attempt in range(1, NETWORK_RETRIES + 1):
    try:
      resp = requests.post(API_URL, json=PAYLOAD, headers=HEADERS, timeout=20)
    except (requests.ConnectionError, requests.Timeout) as e:
      if attempt == NETWORK_RETRIES:
        raise
      log.warning(
          "Réseau indisponible (tentative %d/%d) : %s. Nouvel essai dans %d s.",
          attempt,
          NETWORK_RETRIES,
          e,
          NETWORK_RETRY_DELAY,
      )
      time.sleep(NETWORK_RETRY_DELAY)
      continue
    resp.raise_for_status()
    data = resp.json()
    # Si le format change, mieux vaut une erreur visible qu'un « aucune
    # nouvelle offre » silencieux.
    if not isinstance(data, dict) or not isinstance(data.get("result"), list):
      raise RuntimeError(f"Réponse inattendue de l'API : {str(data)[:300]}")
    return data["result"]


def save_seen_ids(ids):
  # Écriture atomique : le fichier reste intact si le PC s'éteint pendant
  # l'écriture.
  tmp = SEEN_FILE.with_suffix(".tmp")
  with open(tmp, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(sorted(ids)))
  os.replace(tmp, SEEN_FILE)


def main():
  seen_ids = set()
  if SEEN_FILE.exists():
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
      seen_ids = set(f.read().splitlines())

  offers = fetch_offers()

  new_offers = [o for o in offers if str(o["id"]) not in seen_ids]

  if new_offers and seen_ids:
    log.info(
        "%d nouvelle(s) offre(s) trouvée(s). Envoi du mail...", len(new_offers)
    )
    send_email(new_offers)
  elif not seen_ids:
    log.info(
        "Initialisation : %d offres enregistrées sans notification.",
        len(offers),
    )
  else:
    log.info("Aucune nouvelle offre détectée (%d offres).", len(offers))

  current_ids = {str(o["id"]) for o in offers}
  save_seen_ids(seen_ids.union(current_ids))


if __name__ == "__main__":
  setup_logging()
  try:
    if "--test-email" in sys.argv[1:]:
      send_test_email()
    else:
      main()
  except smtplib.SMTPAuthenticationError as e:
    log.error(
        "Gmail refuse SMTP_USER / SMTP_PASS (mot de passe d'application"
        " attendu) : %s",
        e,
    )
    sys.exit(2)
  except MailConnectionError as e:
    log.error("Échec de l'envoi de l'e-mail : %s", e)
    sys.exit(3)
  except Exception:
    log.exception("Échec de la vérification des offres")
    sys.exit(1)
