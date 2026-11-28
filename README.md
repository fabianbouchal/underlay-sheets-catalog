# Underlay Sheets — Public-Domain Song Catalog (`underlay-sheets-catalog`)

Decoupled static song catalog consumed by **Tabletop Harp Underlay Sheets** (`underlay-sheets-app`).

Contains **510 verified public-domain songs** (`95%+` directly playable on compact **18-string chromatic tabletop harps** on **1 single DIN A4 page**), spanning German & Austrian folk traditions, Wienerlieder & Chansons, Celtic/international folk airs, children's songs, classical/operetta themes, and holiday carols.

Keeping the song catalog in its own repository lets new songs go live in the web app via `git push` without rebuilding or redeploying the PWA.

---

## Repository Structure

```text
underlay-sheets-catalog/
├── catalog.json                 # Alphabetically sorted song index consumed by the web app
├── catalog.schema.json          # JSON Schema specification for catalog.json
├── songs/                       # Compressed MusicXML (.mxl) and MIDI (.mid) score files
└── scripts/
    ├── build_500_catalog.py     # Multi-corpus PD builder, German title normalizer & 18-string filter
    ├── fetch_public_songs.py    # Wikibooks Liederbuch & MuseTrainer MusicXML fetcher/converter
    └── build_catalog.py         # Standalone music21 converter for custom local input_scores/
```

---

## `catalog.json` Schema

Each entry in `catalog.json` conforms to [`catalog.schema.json`](./catalog.schema.json):

| Field | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `id` | `string` | Yes | Unique URL-safe slug (e.g. `"wien-wien-nur-du-allein"`) |
| `title` | `string` | Yes | Display title sorted `A–Z` |
| `composer` | `string` | No | Composer, lyricist, collection, or regional origin (e.g. `"Rudolf Sieczyński (1914, †1952)"`, `"Volkslied (Tirol)"`) |
| `category` | `string` | Yes | One of `"Volkslieder"`, `"Lieder & Chansons"`, `"Weltmusik & Folklore"`, `"Klassik"`, `"Kinderlieder"`, `"Weihnachtslieder"` |
| `language` | `string` | Yes | ISO 639-1 code (`"de"`, `"en"`, `"fr"`, `"it"`, `"la"`) or `"instrumental"` |
| `semitoneSpan` | `integer` | Yes | Semitone distance (`highestMidi - lowestMidi`) of the melody |
| `fits18String` | `boolean` | Yes | `true` when `semitoneSpan <= 17` and `bars <= 28` (100% playable on an 18-string `B3`–`E5` harp on 1 A4 page) |
| `bars` | `integer` | Yes | Measure count |
| `file` | `string` | Yes | Relative asset path from repo root (e.g. `"songs/wien-wien-nur-du-allein.mxl"`) |

---

## Copyright & Public-Domain Policy

Because this repository is publicly hosted and distributed via CDN, **only public-domain / CC0 works** may be committed (under EU/German/Austrian 70-year *post mortem auctoris* law, all authors/composers/arrangers must have died in **1955 or earlier**, or the piece must be traditional public-domain folklore).

For personal copyrighted music files, use the **multi-file drag-and-drop import** inside the web app, which stores sheets privately in the browser's local storage without uploading them here.

---

## Working Locally with the Sibling Web App

When checked out side-by-side with `underlay_sheets`:

```text
underlay_sheets/                 # Parent workspace folder
├── underlay_sheets/             # Web app repository
└── underlay-sheets-catalog/     # This catalog repository
```

1. **Live Local Preview:** Running `npm run dev` inside `../underlay_sheets` automatically serves this local folder at `/__local-catalog`, so edits to `catalog.json` or `songs/` appear immediately on `localhost` before committing.
2. **Validate All Songs Against the App Parser & Harp Layout Engine:**
   ```bash
   cd ../underlay_sheets
   npm test
   ```
   This parses every score in `catalog.json` and verifies that every song marked `fits18String: true` produces `0` out-of-range notes on the 18-String Compact Harp.

---

## Adding or Rebuilding Songs

### Option A — Convert Custom Public-Domain Scores (`build_catalog.py`)
Place `.xml`, `.musicxml`, `.mxl`, `.mid`, `.abc`, or `.krn` files in `input_scores/` (requires `pip install music21`):

```bash
python3 scripts/build_catalog.py --input ./input_scores --output .
```

### Option B — Rebuild the 510-Song Public-Domain Catalog (`build_500_catalog.py`)
Zero external Python packages required (uses standard library `xml`, `zipfile`, `struct`):

```bash
python3 scripts/build_500_catalog.py --cache /path/to/pd_cache --output . --target 510
```

### Publishing Updates
Commit and push changes to `main`:

```bash
git add songs/ catalog.json
git commit -m "Update song catalog"
git push
```

The live web app resolves the latest commit SHA on `main` automatically, so pushed songs appear in production right away without redeploying the web app.
