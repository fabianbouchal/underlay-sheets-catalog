# Underlay Sheets — External Song Catalog (`underlay-sheets-catalog`)

This folder is a ready-to-publish template for **Repository 2 (`underlay-sheets-catalog`)** — the decoupled static song catalog consumed by **Tabletop Harp Underlay Sheets** (`underlay-sheets-app`).

Decoupling the song library from the web app lets you add hundreds of public-domain folk, holiday, children's, and classical pieces without rebuilding or redeploying the PWA.

---

## Folder Structure

```text
underlay-sheets-catalog/
├── catalog.json            # Auto-generated song index consumed by the web app
├── catalog.schema.json     # JSON Schema validation specification
├── songs/                  # Static compressed MusicXML (.mxl) and MIDI (.mid) files
│   ├── die-gedanken-sind-frei.mxl
│   ├── guten-abend-gut-nacht.mxl
│   └── greensleeves.mid
├── scripts/
│   └── build_catalog.py    # music21 batch converter, range analyzer & catalog builder
└── README.md
```

---

## `catalog.json` Entry Schema

Each item in `catalog.json` (either a top-level JSON array or `{ "songs": [...] }`) uses the following fields:

| Field | Type | Description |
| :--- | :--- | :--- |
| `id` | `string` | Unique URL-safe slug (e.g. `"die-gedanken-sind-frei"`) |
| `title` | `string` | Human-readable display title |
| `category` | `string` | One of `"Weihnachtslieder"`, `"Volkslieder"`, `"Kinderlieder"`, `"Klassik"` |
| `language` | `string` | ISO language code such as `"de"`, `"en"`, or `"instrumental"` |
| `semitoneSpan` | `number` | Distance in semitones (`highestMidi - lowestMidi`) of the primary melody |
| `fits18String` | `boolean` | `true` when `semitoneSpan <= 17` and a transposition places 100% of notes within `B3`–`E5` (MIDI `59`–`76`) |
| `bars` | `number` | Total measure count (songs `<= 24` bars comfortably fit on 1 single page) |
| `file` | `string` | Relative path from catalog root, e.g. `"songs/die-gedanken-sind-frei.mxl"` |

---

## Step-by-Step Manual Setup Guide

### 1. Create the Separate GitHub Repository
1. Go to [https://github.com/new](https://github.com/new).
2. Name the repository **`underlay-sheets-catalog`** and set visibility to **Public** (required for free GitHub Pages or jsDelivr CDN access with CORS headers).
3. Copy the contents of this `/catalog-template/` directory into a new folder on your computer, initialize Git, and push:
   ```bash
   cp -R catalog-template ../underlay-sheets-catalog
   cd ../underlay-sheets-catalog
   git init
   git branch -M main
   git add .
   git commit -m "Initial song catalog"
   git remote add origin https://github.com/<YOUR_GITHUB_USERNAME>/underlay-sheets-catalog.git
   git push -u origin main
   ```

### 2. Populate or Update the Catalog with `build_catalog.py`
1. Create a Python virtual environment and install `music21`:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install music21
   ```
2. Place raw `.xml`, `.musicxml`, `.mxl`, `.mid`, `.abc`, or `.krn` scores into an `input_scores/` folder (or pass `--from-corpus` to extract folk songs directly from the built-in `music21` public-domain corpus):
   ```bash
   # Convert a folder of raw public-domain scores into songs/*.mxl and generate catalog.json:
   python3 scripts/build_catalog.py --input ./input_scores --output .

   # Or also pull public-domain folk melodies from music21's built-in corpus:
   python3 scripts/build_catalog.py --input ./input_scores --output . --include-corpus --strict-filter
   ```
   - Omit `--strict-filter` to keep longer/wider songs in `catalog.json` with accurate `fits18String: false` metadata (so 25-string and 37-string harp players can still browse them).
   - Pass `--strict-filter` to exclude any song exceeding `17` semitones or `24` bars.

3. Commit and push the generated `songs/` and `catalog.json`:
   ```bash
   git add songs/ catalog.json
   git commit -m "Add new public-domain songs"
   git push
   ```

### 3. Choose Your Public Catalog Endpoint URL
You have two zero-cost hosting options with CORS enabled out of the box:

- **Option A — jsDelivr GitHub CDN (Instant, zero configuration):**
  ```text
  https://cdn.jsdelivr.net/gh/<YOUR_GITHUB_USERNAME>/underlay-sheets-catalog@main
  ```
- **Option B — GitHub Pages:**
  1. In `underlay-sheets-catalog` on GitHub, open **Settings → Pages**.
  2. Under **Build and deployment**, select **Deploy from a branch**, choose **`main`** and **`/ (root)`**, then click **Save**.
  3. Your base URL will be:
     ```text
     https://<YOUR_GITHUB_USERNAME>.github.io/underlay-sheets-catalog
     ```

### 4. Connect `underlay-sheets-app` to Your Catalog
In the `underlay-sheets-app` repository, create a `.env` file (or set the environment variable in your static host such as Cloudflare Pages, Netlify, Vercel, or GitHub Actions):

```ini
VITE_CATALOG_BASE_URL=https://cdn.jsdelivr.net/gh/<YOUR_GITHUB_USERNAME>/underlay-sheets-catalog@main
```

Rebuild and deploy `underlay-sheets-app` once. From then on, pushing new songs to `underlay-sheets-catalog` updates the in-app catalog automatically without redeploying the web app.
