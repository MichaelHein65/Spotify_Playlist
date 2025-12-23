import os
import json
import requests
from flask import request, redirect, jsonify
from dotenv import load_dotenv

# Lade die Umgebungsvariablen direkt beim Modulstart
load_dotenv("/home/pi/tagebuch/spotify.env")

CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET")
REDIRECT_URI = os.environ.get("SPOTIFY_REDIRECT_URI")

AUTH_URL = "https://accounts.spotify.com/api/token"

# Route: Spotify Auth starten
def spotify_auth():
    auth_url = (
        "https://accounts.spotify.com/authorize"
        "?response_type=code"
        f"&client_id={CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}"
        "&scope=playlist-modify-public playlist-modify-private"
    )
    return redirect(auth_url)

# Route: Callback mit Code -> Token tauschen
TOKEN_FILE = "/home/pi/tagebuch/spotify_tokens.json"

def spotify_callback():
    code = request.args.get("code")
    if not code:
        return "Fehler: Kein Code erhalten", 400

    response = requests.post(
        AUTH_URL,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": REDIRECT_URI,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )

    if response.status_code != 200:
        return "Token-Anfrage fehlgeschlagen", 500

    tokens = response.json()

    # 🧠 Debug-Log einfügen
    print("Token erhalten:", tokens)

    # 👉 Datei schreiben
    with open(TOKEN_FILE, "w") as f:
        json.dump(tokens, f)

    return jsonify(tokens)

def refresh_token():
    if not os.path.exists(TOKEN_FILE):
        return None

    with open(TOKEN_FILE, "r") as f:
        tokens = json.load(f)

    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        return None

    response = requests.post(
        AUTH_URL,
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"}
    )

    if response.status_code != 200:
        return None

    new_tokens = response.json()
    tokens.update(new_tokens)  # Nur access_token und ggf. neue Laufzeit

    # Zurückspeichern
    with open(TOKEN_FILE, "w") as f:
        json.dump(tokens, f)

    return tokens.get("access_token")

# Route: Playlist erstellen
def create_playlist():
    # Nutzerinfo holen
    user_response = requests.get(
        "https://api.spotify.com/v1/me",
        headers={"Authorization": f"Bearer {access_token}"}
    )

    if user_response.status_code != 200:
        return jsonify({"error": "Nutzerinfo konnte nicht abgerufen werden"}), 500

    user_id = user_response.json()["id"]

    data = request.get_json()
    access_token = refresh_token()
    if not access_token:
        return jsonify({"error": "Kein gültiger Zugriffstoken verfügbar"}), 401

    tracks = data.get("tracks", [])
    playlist_name = data.get("name", "Meine Playlist")

    # Playlist erstellen
    playlist_response = requests.post(
        f"https://api.spotify.com/v1/users/{user_id}/playlists",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        },
        json={"name": playlist_name, "public": False}
    )

    if playlist_response.status_code != 201:
        return jsonify({"error": "Fehler beim Erstellen der Playlist"}), 500

    playlist_id = playlist_response.json()["id"]

    # Tracks hinzufügen
    track_uris = [f"spotify:track:{track_id}" for track_id in tracks]
    add_response = requests.post(
        f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"uris": track_uris}
    )

    if add_response.status_code != 201:
        return jsonify({"error": "Tracks konnten nicht hinzugefügt werden"}), 500

    return jsonify({"success": True, "playlist_id": playlist_id})
