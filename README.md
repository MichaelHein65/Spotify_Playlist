# Spotify Playlist Generator (Flask + OpenAI)

Ein kleiner Web-Dienst, der aus einer Prompt-Idee Playlists baut (OpenAI) und sie nach Spotify hochlädt. Frontend: `PlaylistGen03.html`. Backend: `tagebuch_server_openai_v1.py`.

## Voraussetzungen
- Python 3.11+
- Spotify API Credentials (`SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REDIRECT_URI`)
- OpenAI API Key (`OPENAI_API_KEY`)

## Setup
```bash
cd /Users/michaelhein/Pi5/tagebuch
python -m venv venv
source venv/bin/activate
pip install flask flask-cors python-dotenv openai requests

# Umgebungsvariablen in spotify.env (nicht commiten)
cat > spotify.env <<'EOF'
SPOTIFY_CLIENT_ID=...
SPOTIFY_CLIENT_SECRET=...
SPOTIFY_REDIRECT_URI=http://localhost:5000/callback
OPENAI_API_KEY=...
EOF
```

## Start
```bash
source venv/bin/activate
python tagebuch_server_openai_v1.py  # läuft auf 0.0.0.0:5000
```
Das HTML `PlaylistGen03.html` wird vom Server ausgeliefert (`/PlaylistGen03.html`). Portal-Link liegt in `portal.html`.

## Nutzung (Kurzfassung)
1. Browser: Idee eingeben → „Playlist generieren“. Der Server ruft OpenAI (`gpt-4o`) auf und liefert `playlistName`, `playlistDescription`, `songs`.
2. Songs sind im Frontend anpassbar (Drag & Drop / Entfernen).
3. „Playlist an Spotify übertragen“ ruft `/upload-playlist` auf.

## API-Endpunkte (Backend)
- `POST /generate-playlist` – Body: `{"prompt": "<Idee>"}` → JSON mit Name/Beschreibung/Songs.
- `POST /upload-playlist` – Body: `{"name": "...", "description": "...", "songs": [...]}` → legt Playlist bei Spotify an und versucht die Songs hochzuladen; Rückgabe enthält `accepted`/`skipped`.
- `GET /auth` / `GET /callback` – Spotify OAuth, Tokens landen in `spotify_tokens.json` (ignored).

## Upload-Logik (Qualitätssicherung)
1. Playlist anlegen (privat).
2. Pro Song bis zu 3 Versuche:
   - Mehrstufige Spotify-Suche (track/artist-Qualifier, kombiniert, Titel-only), bis zu 5 Ergebnisse.
   - Fuzzy-Scoring (Titel/Künstler, akzentunabhängig). Schwellen: 0.70 → 0.55 → 0.45.
   - Hörbücher/Podcasts (album_type audio_book) werden verworfen.
   - Kandidat wird hinzugefügt, anschließend per OpenAI-Abgleich bewertet (Titel/Interpret, falsches Genre ablehnen).
   - Bei Nicht-Match: Track wieder entfernen, neuer Versuch. Nach 3 Fehlversuchen → `skipped`.
3. Response enthält `accepted` (inkl. Spotify-Treffer/Versuche) und `skipped` mit Gründen. Frontend zeigt das grün/rot an.

## Hinweise
- `spotify.env` und `spotify_tokens.json` enthalten Secrets – bleiben lokal (.gitignore).
- Persönliche Daten (Jahresordner) sind ebenfalls ausgeschlossen.
- Bei neuen Dependencies ggf. `pip freeze > requirements.txt` ergänzen.
