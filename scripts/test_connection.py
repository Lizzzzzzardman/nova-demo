"""Minimaler Test, ob iCloud CalDAV mit gespeicherten Anmeldeinformationen funktioniert."""

import caldav
from dotenv import load_dotenv
import os

# Lade Umgebungsvariablen aus einer .env-Datei, falls vorhanden.
load_dotenv()

# Erwarte die iCloud-Zugangsdaten in den Umgebungsvariablen.
username = os.getenv("ICLOUD_USERNAME")
password = os.getenv("ICLOUD_APP_PASSWORD")

url = "https://caldav.icloud.com"

# Erstelle einen einfachen CalDAV-Client und lese die Principal-Informationen.
client = caldav.DAVClient(url=url, username=username, password=password)
principal = client.principal()

# Prüfe, ob Kalender verfügbar sind und zeige ihre Namen an.
calendars = principal.calendars()
print("Verbindung erfolgreich! Gefundene Kalender:")
for cal in calendars:
    print(f"- {cal.get_display_name()}")
