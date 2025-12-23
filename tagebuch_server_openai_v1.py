from flask import Flask, request, send_from_directory, jsonify
import os
import json
import spotify_module
from dotenv import load_dotenv
from openai import OpenAI
import difflib
import unicodedata
import logging
import requests
from flask import request, jsonify
import os
import datetime
import csv
from flask_cors import CORS

load_dotenv("/home/pi/tagebuch/spotify.env")
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("TagebuchGPT")


app = Flask(__name__)
CORS(app, resources={
    r"/generate-playlist": {"origins": "*"},
    r"/upload-playlist": {"origins": "*"}
})
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

#######################################################################################
# --- tagebuch_server_openai_v1.py erweitert um Rezeptbuch ---

from flask import Flask, request, jsonify, render_template_string, redirect, url_for
import os
import json
from datetime import datetime

app = Flask(__name__)

# === REZEPTBUCH SETUP ===
REZEPT_DIR = '/home/pi/tagebuch/rezepte'
REZEPT_DATEI = os.path.join(REZEPT_DIR, 'rezepte.json')
os.makedirs(REZEPT_DIR, exist_ok=True)

# Rezepte laden
if os.path.exists(REZEPT_DATEI):
    with open(REZEPT_DATEI, 'r', encoding='utf-8') as f:
        rezepte = json.load(f)
else:
    rezepte = []

# === ROUTE: Startseite Rezeptbuch ===
@app.route('/rezepte')
def rezepte_home():
    rezeptliste = '<ul>' + ''.join([
        f"<li><strong>{r['titel']}</strong> – {r['kategorie']}</li>"
        for r in rezepte]) + '</ul>'
    return render_template_string('''
        <h1>📚 Rezeptbuch</h1>
        <form method="post" action="/rezepte/hinzufuegen">
            <input name="titel" placeholder="Titel"><br>
            <input name="kategorie" placeholder="Kategorie"><br>
            <textarea name="beschreibung" placeholder="Beschreibung"></textarea><br>
            <button type="submit">Rezept hinzufügen</button>
        </form>
        <hr>
        <h2>Rezepte:</h2>
        {{ rezeptliste | safe }}
    ''', rezeptliste=rezeptliste)

# === ROUTE: Rezept hinzufügen ===
@app.route('/rezepte/hinzufuegen', methods=['POST'])
def rezept_hinzufuegen():
    neues_rezept = {
        'titel': request.form['titel'],
        'kategorie': request.form['kategorie'],
        'beschreibung': request.form['beschreibung'],
        'datum': datetime.now().isoformat()
    }
    rezepte.append(neues_rezept)
    with open(REZEPT_DATEI, 'w', encoding='utf-8') as f:
        json.dump(rezepte, f, ensure_ascii=False, indent=2)
    return redirect(url_for('rezepte_home'))

##########################################################################################

@app.route('/load')
def load_entry():
    datum = request.args.get('datum')
    if not datum:
        return "Kein Datum angegeben", 400
    pfad = os.path.join(BASE_DIR, datum[:4], datum[5:7], f"{datum}.json")
    if not os.path.exists(pfad):
        return jsonify({})
    with open(pfad, "r") as f:
        return jsonify(json.load(f))

@app.route('/')
def index():
    return send_from_directory(BASE_DIR, 'portal.html')

@app.route('/save', methods=['POST'])
def save_entry():
    data = request.json
    datum = data.get('datum')
    if not datum:
        return "Kein Datum erhalten", 400

    pfad = os.path.join(BASE_DIR, datum[:4], datum[5:7])
    os.makedirs(pfad, exist_ok=True)
    dateipfad = os.path.join(pfad, f"{datum}.json")
    with open(dateipfad, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return "Eintrag erfolgreich gespeichert!"

@app.route('/Tagebuch.html')
def serve_tagebuch():
    return send_from_directory(BASE_DIR, 'Tagebuch.html')

@app.route('/auth')
def auth():
    return spotify_module.spotify_auth()

@app.route('/callback')
def callback():
    return spotify_module.spotify_callback()

@app.route('/create_playlist', methods=['POST'])
def create_playlist():
    return spotify_module.create_playlist()

@app.route('/PlaylistGen03.html')
def serve_playlist():
    return send_from_directory(BASE_DIR, 'PlaylistGen03.html')

@app.route('/generate-playlist', methods=['POST'])
def generate_playlist():
    prompt = request.json.get("prompt")
    if not prompt:
        return jsonify({"error": "Kein Prompt erhalten"}), 400

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {
                    "role": "system",
                    "content": "Erstelle eine Spotify-Playlist im JSON-Format. Felder: playlistName, playlistDescription, songs. Gib nur reines JSON zurück."
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.7
        )

        result_text = response.choices[0].message.content

        logger.info("==== GPT-ANTWORT BEGINN ====")
        logger.info(repr(result_text))
        logger.info("==== GPT-ANTWORT ENDE ====")

        # Entferne mögliche Markdown-Wrapper wie ```json
        clean_text = result_text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:].lstrip()  # entfernt auch das \n
        elif clean_text.startswith("```"):
            clean_text = clean_text[3:].lstrip()

        if clean_text.endswith("```"):
            clean_text = clean_text[:-3].rstrip()

        # Jetzt parse als JSON
        return jsonify(json.loads(clean_text))


    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/PlaylistGen_OpenAI.html')
def serve_openai_playlist():
    return send_from_directory(BASE_DIR, 'PlaylistGen_OpenAI.html')

@app.route('/upload-playlist', methods=['POST'])
def upload_playlist():
    from spotify_module import refresh_token

    def normalize_song(song):
        """Formatiert Song-Eintrag in ein Dict {title, artist, raw}."""
        if isinstance(song, dict):
            title = song.get("title") or song.get("name") or ""
            artist = song.get("artist") or song.get("artists") or ""
            return {"title": title.strip(), "artist": str(artist).strip(), "raw": f"{title} {artist}".strip()}
        # String-Variante: Versuche "Titel - Artist" zu splitten
        text = str(song)
        if " - " in text:
            parts = text.split(" - ", 1)
            return {"title": parts[0].strip(), "artist": parts[1].strip(), "raw": text.strip()}
        return {"title": text.strip(), "artist": "", "raw": text.strip()}

    def openai_match(requested, found, attempt):
        """Lässt OpenAI bewerten, ob der gefundene Track nah genug am Wunsch ist."""
        try:
            criteria = (
                "Versuch 1: Titel sehr ähnlich (Tippfehler ok) reicht. Künstler-Abweichungen sind erlaubt, "
                "aber wenn Künstler klar passt, ist das ein Plus. "
                "Versuch 2 oder 3: Titel ungefähr passend reicht; Künstler optional. "
                "Immer ablehnen, wenn es offensichtlich ein anderes Werk/Genre ist (z.B. Hörbuch/Podcast)."
            )
            prompt = (
                "Prüfe, ob der gefundene Spotify-Track zum gewünschten Track passt. "
                f"{criteria} "
                "Antworte NUR mit JSON: {\"match\": true|false, \"reason\": \"kurze Begründung\"}."
            )
            messages = [
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "requested": requested,
                            "found": found,
                            "attempt": attempt,
                        },
                        ensure_ascii=False,
                    ),
                },
            ]
            ai_resp = client.chat.completions.create(
                model="gpt-4o",
                temperature=0.0,
                messages=messages,
            )
            content = ai_resp.choices[0].message.content
            parsed = json.loads(content)
            return bool(parsed.get("match")), parsed.get("reason", "")
        except Exception as e:
            logger.warning("OpenAI-Abgleich fehlgeschlagen: %s", e)
            return False, "OpenAI-Abgleich fehlgeschlagen"

    def strip_accents(text):
        """Entfernt Akzente für robustere Vergleiche."""
        return "".join(
            c for c in unicodedata.normalize("NFD", text or "")
            if unicodedata.category(c) != "Mn"
        )

    def similarity(a, b):
        """Ähnlichkeit 0..1 auf Basis SequenceMatcher, case-/accent-insensitiv."""
        a_clean = strip_accents(a).lower()
        b_clean = strip_accents(b).lower()
        return difflib.SequenceMatcher(None, a_clean, b_clean).ratio()

    def pick_best_track(query, desired, market=None):
        """Suche bis zu 5 Tracks und wähle den besten nach Titel/Künstler-Ähnlichkeit."""
        search_response = requests.get(
            "https://api.spotify.com/v1/search",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"q": query, "type": "track", "limit": 5, **({"market": market} if market else {})},
        )
        items = search_response.json().get("tracks", {}).get("items", [])
        best = None
        best_score = 0.0

        for track in items:
            track_title = track.get("name", "")
            track_artists = ", ".join([a.get("name", "") for a in track.get("artists", [])])

            title_score = similarity(desired["title"], track_title)
            if desired["artist"]:
                artist_score = similarity(desired["artist"], track_artists)
                combined = 0.75 * title_score + 0.25 * artist_score
            else:
                combined = title_score

            if combined > best_score:
                best_score = combined
                best = track

        return best, best_score

    try:
        data = request.get_json()
        playlist_name = data.get("name")
        description = data.get("description", "")
        songs = data.get("songs", [])

        if not playlist_name or not songs:
            return jsonify({"error": "Fehlende Playlistdaten"}), 400

        access_token = refresh_token()
        if not access_token:
            return jsonify({"error": "Kein gültiger Zugriffstoken"}), 401

        # Spotify User-ID abfragen
        user_response = requests.get(
            "https://api.spotify.com/v1/me",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        if user_response.status_code != 200:
            return jsonify({"error": "Benutzerinfo konnte nicht abgerufen werden"}), 500

        user_id = user_response.json()["id"]

        # Playlist erstellen
        playlist_response = requests.post(
            f"https://api.spotify.com/v1/users/{user_id}/playlists",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            },
            json={"name": playlist_name, "description": description, "public": False}
        )
        if playlist_response.status_code != 201:
            return jsonify({"error": "Fehler beim Erstellen der Playlist"}), 500

        playlist_id = playlist_response.json()["id"]

        accepted = []
        skipped = []

        for song in songs:
            desired = normalize_song(song)
            attempts = 0
            position = len(accepted)  # geplanter Index in Playlist
            added_uri = None
            matched = False
            last_reason = ""

            # Suchqueries: spezifisch -> generischer
            queries = []
            if desired["title"] and desired["artist"]:
                queries.append(f'track:"{desired["title"]}" artist:"{desired["artist"]}"')
            if desired["title"] and desired["artist"]:
                queries.append(f'{desired["title"]} {desired["artist"]}')
            if desired["title"]:
                queries.append(f'"{desired["title"]}"')
            if desired["raw"]:
                queries.append(desired["raw"])

            while attempts < 3 and not matched:
                attempts += 1
                query = queries[min(attempts - 1, len(queries) - 1)] if queries else desired["raw"]

                track, score = pick_best_track(query, desired)
                if not track:
                    last_reason = "Kein Treffer bei Spotify-Suche"
                    continue

                # Schwellen pro Versuch
                thresholds = [0.7, 0.55, 0.45]
                required = thresholds[min(attempts - 1, len(thresholds) - 1)]
                if score < required:
                    last_reason = f"Beste Übereinstimmung zu niedrig (Score {score:.2f} < {required})"
                    continue

                # Ablehnen, wenn klar falsches Album-Genre (z.B. Hörbuch)
                album_type = track.get("album", {}).get("album_type", "")
                if album_type == "audio_book":
                    last_reason = "Spotify-Treffer ist ein Hörbuch/Podcast"
                    continue

                added_uri = track.get("uri")
                add_response = requests.post(
                    f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"uris": [added_uri]},
                )
                if add_response.status_code != 201:
                    last_reason = f"Fehler beim Hinzufügen (HTTP {add_response.status_code})"
                    continue

                # gelisteten Track aus der Playlist lesen
                playlist_track_resp = requests.get(
                    f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"offset": position, "limit": 1},
                )
                track_items = playlist_track_resp.json().get("items", [])
                if not track_items:
                    last_reason = "Hinzugefügter Track konnte nicht gelesen werden"
                    # Versuch, den Track direkt wieder zu entfernen
                    requests.delete(
                        f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks",
                        headers={"Authorization": f"Bearer {access_token}"},
                        json={"tracks": [{"uri": added_uri}]},
                    )
                    continue

                found_track = track_items[0].get("track", {}) or {}
                found_info = {
                    "title": found_track.get("name", ""),
                    "artist": ", ".join([a.get("name", "") for a in found_track.get("artists", [])]),
                    "album": found_track.get("album", {}).get("name", ""),
                    "album_type": found_track.get("album", {}).get("album_type", ""),
                }

                matched, reason = openai_match(desired, found_info, attempts)
                last_reason = reason

                if matched:
                    accepted.append({"requested": desired, "added": found_info, "attempts": attempts})
                else:
                    # Track wieder entfernen und neu versuchen
                    requests.delete(
                        f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks",
                        headers={"Authorization": f"Bearer {access_token}"},
                        json={"tracks": [{"uri": added_uri}]},
                    )

            if not matched:
                skipped.append({"requested": desired, "reason": last_reason})

        return jsonify({
            "success": True,
            "message": f"Playlist erstellt. {len(accepted)} Songs übernommen, {len(skipped)} übersprungen.",
            "playlist_id": playlist_id,
            "accepted": accepted,
            "skipped": skipped
        })

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

# neue Route für tempdruck.html
@app.route('/tempdruck.html')
def serve_tempdruck():
    return send_from_directory(BASE_DIR, 'tempdruck.html')


DATA_BASE = "/mnt/meineplatte/Temperatur"

@app.route('/api/tempdruck')
def api_tempdruck():
    day_param  = request.args.get('day')   # 'YYYY-MM-DD'
    week_param = request.args.get('week')  # 'YYYY-WW'
    year_param = request.args.get('year')  # 'YYYY'

    result = []
    try:
        # --- Tag ---
        if day_param:
            # Pfad: /.../Temperatur/2025/07/01.csv
            y, m, d = day_param.split('-')
            csv_path = os.path.join(DATA_BASE, y, m, f"{d}.csv")
            if os.path.isfile(csv_path):
                with open(csv_path) as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        # ISO-Timestamp erzeugen
                        timestamp = f"{day_param}T{row['Zeit']}:00"
                        result.append({
                            "time": timestamp,
                            "temp": float(row["Temperatur_C"]),
                            "press": float(row["Luftdruck_hPa"])
                        })

        # --- Woche ---
        elif week_param:
            year_str, week_str = week_param.split('-W')
            year_i = int(year_str)
            week_i = int(week_str)
            # Montag der ISO-Woche ermitteln
            first = datetime.date.fromisocalendar(year_i, week_i, 1)
            for i in range(7):
                day = first + datetime.timedelta(days=i)
                day_str = day.isoformat()  # 'YYYY-MM-DD'
                y,m,d = day_str.split('-')
                csv_path = os.path.join(DATA_BASE, y, m, f"{d}.csv")
                if not os.path.isfile(csv_path):
                    continue
                with open(csv_path) as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        timestamp = f"{day_str}T{row['Zeit']}:00"
                        result.append({
                            "time": timestamp,
                            "temp": float(row["Temperatur_C"]),
                            "press": float(row["Luftdruck_hPa"])
                        })

        # --- Jahr ---
        elif year_param:
            year_i = int(year_param)
            for month in range(1, 13):
                m_str = f"{month:02d}"
                folder = os.path.join(DATA_BASE, year_param, m_str)
                if not os.path.isdir(folder):
                    continue
                for fname in sorted(os.listdir(folder)):
                    if not fname.endswith('.csv'):
                        continue
                    d = fname[:-4]  # '01', '02', ...
                    day_str = f"{year_param}-{m_str}-{d}"
                    with open(os.path.join(folder, fname)) as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            timestamp = f"{day_str}T{row['Zeit']}:00"
                            result.append({
                                "time": timestamp,
                                "temp": float(row["Temperatur_C"]),
                                "press": float(row["Luftdruck_hPa"])
                            })

        else:
            # kein Parameter angegeben
            return jsonify([])

    except Exception as e:
        # für die ersten Tests: Fehlermeldung im Log sichtbar machen
        app.logger.error(f"api_tempdruck error: {e}", exc_info=True)
        return jsonify({"error": str(e)}), 500

    # nach Zeit sortieren
    result.sort(key=lambda x: x["time"])
    return jsonify(result)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
