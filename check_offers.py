from datetime import datetime
import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests

# Depuis le 30/11/2026, l'ancienne adresse (civiweb-api-prd.azurewebsites.net)
# répond « 403 Ip Forbidden » : le site passe désormais par celle-ci.
API_URL = "https://api-mon-vie-via.businessfrance.fr/api/Offers/search"
API_KEY = os.environ.get(
    "API_KEY", "l+KwpoLPiXlsjxNT/NQ2iOFz8+iuygxAODs9FeAEWYM="
)

# Configuration E-mail
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", 587))
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASS = os.environ.get("SMTP_PASS")
EMAIL_TO = os.environ.get("EMAIL_TO", SMTP_USER)

SEEN_FILE = "seen_ids.txt"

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


def format_date(iso_string):
  if not iso_string:
    return "Non précisée"
  try:
    date_part = iso_string.split("T")[0]
    dt = datetime.strptime(date_part, "%Y-%m-%d")
    return f"{MONTHS_FR[dt.month]} {dt.year}"
  except Exception:
    return iso_string.split("T")[0]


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

  msg = MIMEMultipart()
  msg["From"] = SMTP_USER
  msg["To"] = EMAIL_TO
  msg["Subject"] = subject
  msg.attach(MIMEText(body, "plain", "utf-8"))

  with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
    server.starttls()
    server.login(SMTP_USER, SMTP_PASS)
    server.send_message(msg)


def main():
  seen_ids = set()
  if os.path.exists(SEEN_FILE):
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
      seen_ids = set(f.read().splitlines())

  resp = requests.post(API_URL, json=PAYLOAD, headers=HEADERS, timeout=20)
  resp.raise_for_status()
  data = resp.json()
  # Si le format change, mieux vaut un run en échec qu'un « aucune nouvelle
  # offre » silencieux.
  if not isinstance(data, dict) or not isinstance(data.get("result"), list):
    raise RuntimeError(f"Réponse inattendue de l'API : {str(data)[:300]}")
  offers = data["result"]

  new_offers = [o for o in offers if str(o["id"]) not in seen_ids]

  if new_offers and seen_ids:
    print(f"{len(new_offers)} nouvelle(s) offre(s) trouvée(s). Envoi du mail...")
    send_email(new_offers)
  elif not seen_ids:
    print(
        f"Initialisation : {len(offers)} offres enregistrées sans notification."
    )
  else:
    print("Aucune nouvelle offre détectée.")

  current_ids = {str(o["id"]) for o in offers}
  updated_ids = seen_ids.union(current_ids)
  with open(SEEN_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(sorted(updated_ids)))


if __name__ == "__main__":
  main()
