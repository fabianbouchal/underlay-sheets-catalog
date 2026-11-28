#!/usr/bin/env python3
"""
fetch_public_songs.py — Public-Domain Song Catalog Builder

Fetches, verifies, and converts public-domain folk, holiday, children's, and
classical songs from:
  1. Wikibooks Liederbuch (https://de.wikibooks.org/wiki/Liederbuch) via the
     official MediaWiki API & Wikimedia's LilyPond-compiled MIDI scores + lyrics.
  2. musetrainer/library public-domain MusicXML classical scores on GitHub.

Outputs clean compressed MusicXML (.mxl) files into songs/ and writes catalog.json.
Zero third-party Python dependencies required.
"""

from __future__ import annotations

import json
import math
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

HEADERS = {
    "User-Agent": "UnderlaySheetsCatalog/1.0 (https://github.com/fabianbouchal/underlay-sheets-catalog; mailto:fabian@users.noreply.github.com)"
}

COMPACT_18_LOWEST_MIDI = 59
COMPACT_18_STRING_COUNT = 18
COMPACT_18_HIGHEST_MIDI = COMPACT_18_LOWEST_MIDI + COMPACT_18_STRING_COUNT - 1
MAX_SINGLE_PAGE_BARS = 24

PITCH_SHARP = [
    ("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0),
    ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0),
]
PITCH_FLAT = [
    ("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
    ("G", -1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0),
]

# Strictly vetted 100% public-domain Wikibooks Liederbuch pages:
# (page_title, clean_display_title, category, language)
CURATED_WIKIBOOKS_SONGS: list[tuple[str, str, str, str]] = [
    # --- Weihnachtslieder ---
    ("Liederbuch/ Alle Jahre wieder", "Alle Jahre wieder", "Weihnachtslieder", "de"),
    ("Liederbuch/ Am Weihnachtsbaum die Lichter brennen", "Am Weihnachtsbaum die Lichter brennen", "Weihnachtslieder", "de"),
    ("Liederbuch/ Es kommt ein Schiff geladen", "Es kommt ein Schiff, geladen", "Weihnachtslieder", "de"),
    ("Liederbuch/ Es wird schon gleich dumpa", "Es wird schon gleich dumpa", "Weihnachtslieder", "de"),
    ("Liederbuch/ God Rest Ye Merry, Gentlemen", "God Rest Ye Merry, Gentlemen", "Weihnachtslieder", "en"),
    ("Liederbuch/ Herbei, o ihr Gläubigen", "Herbei, o ihr Gläubigen", "Weihnachtslieder", "de"),
    ("Liederbuch/ Ich steh an deiner Krippe hier", "Ich steh an deiner Krippe hier", "Weihnachtslieder", "de"),
    ("Liederbuch/ Ihr Kinderlein Kommet", "Ihr Kinderlein, kommet", "Weihnachtslieder", "de"),
    ("Liederbuch/ Jingle Bells", "Jingle Bells", "Weihnachtslieder", "en"),
    ("Liederbuch/ Kling Glöckchen", "Kling, Glöckchen, klingelingeling", "Weihnachtslieder", "de"),
    ("Liederbuch/ Kommet, ihr Hirten", "Kommet, ihr Hirten", "Weihnachtslieder", "de"),
    ("Liederbuch/ Lasst uns froh und munter sein", "Lasst uns froh und munter sein", "Weihnachtslieder", "de"),
    ("Liederbuch/ Leise rieselt der Schnee", "Leise rieselt der Schnee", "Weihnachtslieder", "de"),
    ("Liederbuch/ Macht hoch die Tür", "Macht hoch die Tür", "Weihnachtslieder", "de"),
    ("Liederbuch/ Morgen Kinder wird's was geben", "Morgen, Kinder, wird's was geben", "Weihnachtslieder", "de"),
    ("Liederbuch/ Morgen kommt der Weihnachtsmann", "Morgen kommt der Weihnachtsmann", "Weihnachtslieder", "de"),
    ("Liederbuch/ Noël nouvelet", "Noël nouvelet", "Weihnachtslieder", "fr"),
    ("Liederbuch/ Nun komm, der Heiden Heiland", "Nun komm, der Heiden Heiland", "Weihnachtslieder", "de"),
    ("Liederbuch/ O du fröhliche", "O du fröhliche", "Weihnachtslieder", "de"),
    ("Liederbuch/ Schneeflöckchen, Weißröckchen", "Schneeflöckchen, Weißröckchen", "Weihnachtslieder", "de"),

    # --- Kinderlieder ---
    ("Liederbuch/ A B C die Katze lief im Schnee", "A, B, C, die Katze lief im Schnee", "Kinderlieder", "de"),
    ("Liederbuch/ Alle Vögel sind schon da", "Alle Vögel sind schon da", "Kinderlieder", "de"),
    ("Liederbuch/ Bruder Jakob für Gitarre", "Bruder Jakob (Frère Jacques)", "Kinderlieder", "de"),
    ("Liederbuch/ Brüderchen komm Tanz mit mir", "Brüderchen, komm tanz mit mir", "Kinderlieder", "de"),
    ("Liederbuch/ Der Kuckuck und der Esel", "Der Kuckuck und der Esel", "Kinderlieder", "de"),
    ("Liederbuch/ Die Blümelein sie schlafen", "Die Blümelein, sie schlafen", "Kinderlieder", "de"),
    ("Liederbuch/ Ein Männlein steht im Walde", "Ein Männlein steht im Walde", "Kinderlieder", "de"),
    ("Liederbuch/ Es tanzt ein Bi-Ba-Buzemann", "Es tanzt ein Bi-Ba-Butzemann", "Kinderlieder", "de"),
    ("Liederbuch/ Es war eine Mutter", "Es war eine Mutter", "Kinderlieder", "de"),
    ("Liederbuch/ Hopp hopp hopp Pferdchen lauf Galopp", "Hopp, hopp, hopp, Pferdchen lauf Galopp", "Kinderlieder", "de"),
    ("Liederbuch/ Hoppe hoppe Reiter", "Hoppe, hoppe, Reiter", "Kinderlieder", "de"),
    ("Liederbuch/ Hänschen klein", "Hänschen klein", "Kinderlieder", "de"),
    ("Liederbuch/ Hänsel und Gretel", "Hänsel und Gretel", "Kinderlieder", "de"),
    ("Liederbuch/ Ich geh mit meiner Laterne", "Ich geh mit meiner Laterne", "Kinderlieder", "de"),
    ("Liederbuch/ Kommt ein Vogel geflogen", "Kommt ein Vogel geflogen", "Kinderlieder", "de"),
    ("Liederbuch/ Old MacDonad Had a Farm", "Old MacDonald Had a Farm", "Kinderlieder", "en"),
    ("Liederbuch/ Weißt du wieviel Sternlein stehen", "Weißt du, wie viel Sternlein stehen", "Kinderlieder", "de"),

    # --- Volkslieder ---
    ("Liederbuch/ Amazing Grace", "Amazing Grace", "Volkslieder", "en"),
    ("Liederbuch/ Anke van Tharaw", "Ännchen von Tharau", "Volkslieder", "de"),
    ("Liederbuch/ Auf der schwäbschen Eisenbahne", "Auf der schwäb'sche Eisebahne", "Volkslieder", "de"),
    ("Liederbuch/ Auld Lang Syne", "Auld Lang Syne", "Volkslieder", "en"),
    ("Liederbuch/ Aura Lee", "Aura Lee", "Volkslieder", "en"),
    ("Liederbuch/ Banks of the Ohio", "Banks of the Ohio", "Volkslieder", "en"),
    ("Liederbuch/ Barbara Allen", "Barbara Allen", "Volkslieder", "en"),
    ("Liederbuch/ Bella Ciao", "Bella Ciao", "Volkslieder", "it"),
    ("Liederbuch/ Bunt sind schon die Wälder", "Bunt sind schon die Wälder", "Volkslieder", "de"),
    ("Liederbuch/ Camptown Races", "Camptown Races", "Volkslieder", "en"),
    ("Liederbuch/ Carrickfergus", "Carrickfergus", "Volkslieder", "en"),
    ("Liederbuch/ Danny Boy", "Danny Boy (Londonderry Air)", "Volkslieder", "en"),
    ("Liederbuch/ Die Gedanken sind frei", "Die Gedanken sind frei", "Volkslieder", "de"),
    ("Liederbuch/ Die Leinweber", "Die Leinweber", "Volkslieder", "de"),
    ("Liederbuch/ Down By The Sally Gardens", "Down by the Salley Gardens", "Volkslieder", "en"),
    ("Liederbuch/ Down In The Valley", "Down in the Valley", "Volkslieder", "en"),
    ("Liederbuch/ Early One Morning", "Early One Morning", "Volkslieder", "en"),
    ("Liederbuch/ Ein Jäger aus Kurpfalz", "Ein Jäger aus Kurpfalz", "Volkslieder", "de"),
    ("Liederbuch/ Ein Loch ist im Eimer", "Ein Loch ist im Eimer", "Volkslieder", "de"),
    ("Liederbuch/ Glück auf, der Steiger kommt", "Glück auf, der Steiger kommt", "Volkslieder", "de"),
    ("Liederbuch/ Go down Moses", "Go Down, Moses", "Volkslieder", "en"),
    ("Liederbuch/ Greensleeves", "Greensleeves", "Volkslieder", "en"),
    ("Liederbuch/ Hard Times Come Again No More", "Hard Times Come Again No More", "Volkslieder", "en"),
    ("Liederbuch/ Hejo spannt den Wagen an", "Hejo, spann den Wagen an", "Volkslieder", "de"),
    ("Liederbuch/ Jetzt fahrn wir übern See", "Jetzt fahrn wir übern See", "Volkslieder", "de"),
    ("Liederbuch/ Kein schöner Land", "Kein schöner Land in dieser Zeit", "Volkslieder", "de"),
    ("Liederbuch/ Lang, lang ist's her", "Lang, lang ist's her", "Volkslieder", "de"),
    ("Liederbuch/ Loch Lomond", "Loch Lomond", "Volkslieder", "en"),
    ("Liederbuch/ Molly Malone", "Molly Malone", "Volkslieder", "en"),
    ("Liederbuch/ My Bonnie Lies Over The Ocean", "My Bonnie Lies Over the Ocean", "Volkslieder", "en"),
    ("Liederbuch/ Oh My Darling Clementine", "Oh My Darling, Clementine", "Volkslieder", "en"),
    ("Liederbuch/ Oh Susanna", "Oh! Susanna", "Volkslieder", "en"),
    ("Liederbuch/ Scarborough Fair", "Scarborough Fair", "Volkslieder", "en"),
    ("Liederbuch/ Swing low, sweet chariot", "Swing Low, Sweet Chariot", "Volkslieder", "en"),
    ("Liederbuch/ The Skye Boat Song", "The Skye Boat Song", "Volkslieder", "en"),
    ("Liederbuch/ The Water Is Wide", "The Water Is Wide", "Volkslieder", "en"),
    ("Liederbuch/ Wayfaring Stranger", "Wayfaring Stranger", "Volkslieder", "en"),
    ("Liederbuch/ What shall we do with the drunken sailor", "Drunken Sailor", "Volkslieder", "en"),
    ("Liederbuch/ Zum Tanze da geht ein Mädel", "Zum Tanze, da geht ein Mädel", "Volkslieder", "de"),

    # --- Klassik (from Wikibooks) ---
    ("Liederbuch/ Brahms Gutenacht-Lied", "Guten Abend, gut' Nacht", "Klassik", "de"),
    ("Liederbuch/ Ave Maria (Bach-Gounod)", "Ave Maria (Bach / Gounod)", "Klassik", "la"),
    ("Liederbuch/ Musette von Bach", "Musette in D-Dur (BWV Anh. 126)", "Klassik", "instrumental"),
    ("Liederbuch/ Plaisir d'amour", "Plaisir d'amour (Martini)", "Klassik", "fr"),
    ("Liederbuch/ Spanische Romanze", "Spanische Romanze (Romance Anónimo)", "Klassik", "instrumental"),
    ("Liederbuch/ Tourdion", "Tourdion (1530)", "Klassik", "fr"),
]

# Public-domain Classical & Holiday MusicXML scores from musetrainer/library on GitHub:
# (repo_path, slug, display_title, composer, category, max_bars_excerpt)
CURATED_GITHUB_MXL_SONGS: list[tuple[str, str, str, str, str, int]] = [
    (
        "scores/Bach_Minuet_in_G_Major_BWV_Anh._114.mxl",
        "menuett-in-g-dur-bach",
        "Menuett in G-Dur (BWV Anh. 114)",
        "Christian Petzold / J. S. Bach (1725)",
        "Klassik",
        32,
    ),
    (
        "scores/Canon_in_D_easy.mxl",
        "kanon-in-d-pachelbel",
        "Kanon in D (Thema)",
        "Johann Pachelbel (um 1680)",
        "Klassik",
        24,
    ),
    (
        "scores/Fur_Elise_Easy_Piano.mxl",
        "fuer-elise-beethoven",
        "Für Elise (Thema)",
        "Ludwig van Beethoven (1810)",
        "Klassik",
        24,
    ),
    (
        "scores/Erik_Satie_-_Gymnopedie_No.1.mxl",
        "gymnopedie-nr-1-satie",
        "Gymnopédie Nr. 1",
        "Erik Satie (1888)",
        "Klassik",
        24,
    ),
    (
        "scores/Dance_of_the_sugar_plum_fairy.mxl",
        "tanz-der-zuckerfee-tschaikowski",
        "Tanz der Zuckerfee (Nussknacker)",
        "Pjotr Iljitsch Tschaikowski (1892)",
        "Klassik",
        24,
    ),
    (
        "scores/Carol_of_the_Bells_easy_piano.mxl",
        "carol-of-the-bells",
        "Carol of the Bells (Schtschedryk)",
        "Mykola Leontowytsch (1916)",
        "Weihnachtslieder",
        24,
    ),
    (
        "scores/Ave_Maria_D839_-_Schubert_-_Solo_Piano_Arrg..mxl",
        "ave-maria-schubert",
        "Ave Maria (Ellens Gesang III, D. 839)",
        "Franz Schubert (1825)",
        "Klassik",
        20,
    ),
    (
        "scores/Prelude_I_in_C_major_BWV_846_-_Well_Tempered_Clavier_First_Book.mxl",
        "praeludium-c-dur-bwv-846",
        "Präludium C-Dur (BWV 846)",
        "Johann Sebastian Bach (1722)",
        "Klassik",
        20,
    ),
    (
        "scores/J._S._Bach_-_Air_on_the_G_String_Piano_arrangement.mxl",
        "air-auf-der-g-saite-bach",
        "Air (Orchestersuite Nr. 3)",
        "Johann Sebastian Bach (um 1730)",
        "Klassik",
        18,
    ),
    (
        "scores/Hungarian_Dance_No_5_in_G_Minor.mxl",
        "ungarischer-tanz-nr-5-brahms",
        "Ungarischer Tanz Nr. 5",
        "Johannes Brahms (1869)",
        "Klassik",
        24,
    ),
    (
        "scores/Schubert_Serenade_-_Standchen_-_By_Lizst.mxl",
        "staendchen-serenade-schubert",
        "Ständchen (Leise flehen meine Lieder)",
        "Franz Schubert (1828)",
        "Klassik",
        24,
    ),
    (
        "scores/Sonata_No._16_1st_Movement_K._545.mxl",
        "klaviersonate-c-dur-kv-545-mozart",
        "Sonate facile C-Dur (KV 545)",
        "Wolfgang Amadeus Mozart (1788)",
        "Klassik",
        20,
    ),
    (
        "scores/Nocturne_in_E-flat_Major_Op._9_No._2_Easy.mxl",
        "nocturne-es-dur-op-9-nr-2-chopin",
        "Nocturne Es-Dur (Op. 9 Nr. 2)",
        "Frédéric Chopin (1832)",
        "Klassik",
        20,
    ),
]


def slugify(value: str) -> str:
    value = value.lower().strip()
    for src, dst in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("é", "e"), ("ë", "e")):
        value = value.replace(src, dst)
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "song"


def http_get_bytes(url: str, retries: int = 5) -> bytes:
    delay = 2.5
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return resp.read()
        except urllib.error.HTTPError as err:
            if err.code in (429, 502, 503, 504) and attempt < retries - 1:
                retry_after = err.headers.get("Retry-After")
                wait_s = float(retry_after) if (retry_after and retry_after.isdigit()) else delay
                wait_s = max(2.0, min(20.0, wait_s))
                time.sleep(wait_s)
                delay *= 1.8
                continue
            raise
        except Exception:
            if attempt < retries - 1:
                time.sleep(delay)
                delay *= 1.6
                continue
            raise
    raise RuntimeError(f"Failed to fetch {url}")


def http_get_json(url: str) -> dict[str, Any]:
    return json.loads(http_get_bytes(url).decode("utf-8"))


def read_vlq(buf: bytes, p: int) -> tuple[int, int]:
    val = 0
    while p < len(buf):
        b = buf[p]
        p += 1
        val = (val << 7) | (b & 0x7F)
        if not (b & 0x80):
            break
    return val, p


def parse_lilypond_midi(data: bytes) -> dict[str, Any] | None:
    """
    Parses a LilyPond-compiled Standard MIDI File and extracts:
    - ppq, time signature (beats, beat_type), tempo_bpm
    - the exact monophonic vocal/melody track notes [(start_tick, dur_tick, midi)]
    - tick-aligned lyric syllables [(tick, text)]
    """
    if len(data) < 18 or data[:4] != b"MThd":
        return None

    _magic, hdr_len, _fmt, ntrks, division = struct.unpack(">4sIHHH", data[:14])
    if division <= 0:
        division = 384

    pos = 8 + hdr_len
    ts_num, ts_den = 4, 4
    tempo_bpm = 100

    tracks_notes: list[dict[str, Any]] = []
    lyric_events: list[tuple[int, str]] = []

    for t_idx in range(ntrks):
        if pos + 8 > len(data):
            break
        t_magic, t_len = struct.unpack(">4sI", data[pos : pos + 8])
        pos += 8
        end = min(len(data), pos + t_len)
        if t_magic != b"MTrk":
            pos = end
            continue

        p = pos
        cur_tick = 0
        running_status = 0
        track_name = ""
        inst_name = ""
        programs: list[int] = []
        notes: list[tuple[int, int, int, int]] = []  # (start_tick, dur_tick, midi, channel)
        open_notes: dict[tuple[int, int], int] = {}

        while p < end:
            delta, p = read_vlq(data, p)
            cur_tick += delta
            if p >= end:
                break
            status = data[p]
            if status == 0xFF:
                p += 1
                if p >= end:
                    break
                mtype = data[p]
                p += 1
                mlen, p = read_vlq(data, p)
                mdata = data[p : p + mlen]
                p += mlen
                if mtype == 0x03:
                    track_name = mdata.decode("utf-8", errors="replace").strip()
                elif mtype == 0x04:
                    inst_name = mdata.decode("utf-8", errors="replace").strip()
                elif mtype == 0x05:
                    syl = mdata.decode("utf-8", errors="replace").strip()
                    if syl:
                        lyric_events.append((cur_tick, syl))
                elif mtype == 0x58 and len(mdata) >= 2 and cur_tick == 0:
                    ts_num = int(mdata[0]) or 4
                    ts_den = 1 << int(mdata[1])
                elif mtype == 0x51 and len(mdata) == 3 and cur_tick == 0:
                    mpqn = (mdata[0] << 16) | (mdata[1] << 8) | mdata[2]
                    if mpqn > 0:
                        tempo_bpm = max(40, min(220, round(60_000_000 / mpqn)))
            elif status in (0xF0, 0xF7):
                p += 1
                slen, p = read_vlq(data, p)
                p += slen
            else:
                if status & 0x80:
                    running_status = status
                    p += 1
                else:
                    status = running_status
                hi = status & 0xF0
                ch = status & 0x0F
                if hi in (0xC0, 0xD0):
                    if p < end:
                        val1 = data[p]
                        p += 1
                        if hi == 0xC0:
                            programs.append(val1)
                else:
                    if p + 1 >= end:
                        break
                    val1, val2 = data[p], data[p + 1]
                    p += 2
                    if hi == 0x90 and val2 > 0:
                        open_notes[(ch, val1)] = cur_tick
                    elif hi == 0x80 or (hi == 0x90 and val2 == 0):
                        st = open_notes.pop((ch, val1), None)
                        if st is not None and cur_tick > st:
                            notes.append((st, cur_tick - st, val1, ch))

        if notes:
            tracks_notes.append({
                "index": t_idx,
                "name": track_name,
                "instrument": inst_name,
                "programs": programs,
                "notes": sorted(notes, key=lambda x: (x[0], -x[2])),
            })
        pos = end

    if not tracks_notes:
        return None

    # Score tracks to pick the exact vocal/melody track
    lyric_tick_set = {tk for tk, _ in lyric_events}
    best_track = None
    best_score = float("-inf")

    for tr in tracks_notes:
        nlist = tr["notes"]
        if all(n[3] == 9 for n in nlist):
            continue  # Skip GM percussion
        name_l = tr["name"].lower()
        inst_l = tr["instrument"].lower()

        distinct_onsets = len({n[0] for n in nlist})
        mono_ratio = distinct_onsets / max(1, len(nlist))
        avg_midi = sum(n[2] for n in nlist) / len(nlist)

        lyric_matches = 0
        if lyric_tick_set:
            onset_set = {n[0] for n in nlist}
            lyric_matches = sum(
                1 for lt in lyric_tick_set if any(abs(lt - nt) <= 8 for nt in onset_set)
            )

        score = 0.0
        score += lyric_matches * 30.0
        score += mono_ratio * 200.0
        score += min(90.0, max(0.0, (avg_midi - 48.0) * 2.0))

        if any(k in name_l for k in ("lied", "song", "melod", "sopran", "voice", "gesang", "stimm")):
            score += 250.0
        if any(k in name_l for k in ("chord", "akkord", "begleit", "bass", "tab", "alt", "tenor")):
            score -= 220.0
        if "guitar" in inst_l and len(tracks_notes) > 1 and mono_ratio < 0.8:
            score -= 250.0

        if score > best_score:
            best_score = score
            best_track = tr

    if best_track is None:
        return None

    # Deduplicate any simultaneous chord tones on the melody track (keep highest pitch)
    raw_melody = best_track["notes"]
    dedup_melody: list[tuple[int, int, int]] = []
    i = 0
    while i < len(raw_melody):
        st = raw_melody[i][0]
        top = raw_melody[i]
        j = i + 1
        while j < len(raw_melody) and abs(raw_melody[j][0] - st) <= 6:
            if raw_melody[j][2] > top[2]:
                top = raw_melody[j]
            j += 1
        dedup_melody.append((top[0], top[1], top[2]))
        i = j

    return {
        "ppq": division,
        "beats": ts_num,
        "beat_type": ts_den,
        "tempo_bpm": tempo_bpm,
        "notes": dedup_melody,
        "lyrics": lyric_events,
    }


def extract_wikitext_metadata(wikitext: str) -> dict[str, Any]:
    """Extracts composer, partial pickup beats, key fifths, and hyphenated lyric tokens from LilyPond wikitext."""
    composer = ""
    m_mel = re.search(r"\|Melodie\s*=\s*([^\n|}]+)", wikitext)
    if m_mel:
        composer = re.sub(r"\[+|\]+", "", m_mel.group(1)).strip()
    if not composer:
        m_comp = re.search(r'composer\s*=\s*"([^"]+)"', wikitext)
        if m_comp:
            composer = m_comp.group(1).replace("M:", "").strip()

    # Check if composer contains a recent death year (> 1954 -> not yet EU 70-year PD!)
    death_years = [int(y) for y in re.findall(r"[†+-]\s*(19\d\d|20\d\d)", wikitext)]
    is_pd_safe = all(y <= 1954 for y in death_years)

    # Extract uncommented \partial duration from first <score> block
    score_blocks = re.findall(r"<score[^>]*>(.*?)</score>", wikitext, flags=re.DOTALL)
    score_src = score_blocks[0] if score_blocks else ""
    clean_lines = [
        re.sub(r"%.*$", "", line) for line in score_src.splitlines()
    ]
    clean_score = "\n".join(clean_lines)

    partial_quarters = 0.0
    m_part = re.search(r"\\partial\s+(16|8|4|2|1)(\.*)", clean_score)
    if m_part:
        denom = int(m_part.group(1))
        dots = len(m_part.group(2))
        val = 4.0 / denom
        if dots == 1:
            val *= 1.5
        elif dots == 2:
            val *= 1.75
        partial_quarters = val

    # Key signature fifths estimate for flat vs sharp spelling
    fifths = 0
    m_key = re.search(r"\\key\s+([a-g](?:is|es|s)?)\s*\\(major|minor)", clean_score)
    if m_key:
        tonic, mode = m_key.group(1), m_key.group(2)
        major_fifths = {
            "c": 0, "g": 1, "d": 2, "a": 3, "e": 4, "b": 5, "fis": 6,
            "f": -1, "bes": -2, "es": -3, "aes": -4, "as": -4, "des": -5,
        }
        minor_fifths = {
            "a": 0, "e": 1, "b": 2, "fis": 3, "cis": 4,
            "d": -1, "g": -2, "c": -3, "f": -4,
        }
        fifths = (major_fifths if mode == "major" else minor_fifths).get(tonic, 0)

    # Extract hyphenated tokens from first \lyricmode { ... }
    hyphen_flags: list[tuple[str, bool]] = []
    m_lyr = re.search(r"\\lyricmode\s*\{(.*?)\}", clean_score, flags=re.DOTALL)
    if m_lyr:
        lyr_body = re.sub(r"\\set\s+[^\n]+", " ", m_lyr.group(1))
        lyr_body = re.sub(r'\\[a-zA-Z]+', " ", lyr_body)
        lyr_body = lyr_body.replace("|", " ").replace("{", " ").replace("}", " ")
        tokens = lyr_body.split()
        idx = 0
        while idx < len(tokens):
            tok = tokens[idx].strip('"')
            if tok in ("--", "_", "__") or tok.endswith(".") and tok[:-1].isdigit():
                idx += 1
                continue
            has_hyph = idx + 1 < len(tokens) and tokens[idx + 1] == "--"
            hyphen_flags.append((tok, has_hyph))
            idx += 1

    return {
        "composer": composer,
        "is_pd_safe": is_pd_safe,
        "partial_quarters": partial_quarters,
        "fifths": fifths,
        "hyphen_flags": hyphen_flags,
    }


def quantize_quarters(q: float) -> float:
    """Quantize beat value to nearest 1/12 or 1/16 quarter-beat grid (12 divisions/quarter supports triplets & 16ths)."""
    # Use divisions = 12 -> 1/4 = 12, 1/8 = 6, dotted 1/8 = 9, 1/16 = 3, triplet 1/8 = 4
    divs = round(q * 12)
    return divs / 12.0


def divs_to_xml_type(divs_12: int) -> tuple[str, bool]:
    mapping = [
        (48, "whole", False),
        (36, "half", True),
        (24, "half", False),
        (18, "quarter", True),
        (12, "quarter", False),
        (9, "eighth", True),
        (6, "eighth", False),
        (4, "eighth", False),
        (3, "16th", False),
    ]
    best = min(mapping, key=lambda item: abs(item[0] - divs_12))
    return best[1], best[2]


def build_clean_mxl_from_midi_and_meta(
    title: str,
    composer: str,
    midi_info: dict[str, Any],
    meta: dict[str, Any],
    out_mxl_path: Path,
) -> tuple[int, bool, int] | None:
    """Converts parsed LilyPond MIDI melody + lyric events into a clean compressed MusicXML (.mxl) file."""
    ppq = midi_info["ppq"]
    beats = midi_info["beats"]
    beat_type = midi_info["beat_type"]
    tempo_bpm = midi_info["tempo_bpm"]
    fifths = meta["fifths"]
    raw_notes: list[tuple[int, int, int]] = midi_info["notes"]
    lyric_events: list[tuple[int, str]] = midi_info["lyrics"]
    hyphen_flags: list[tuple[str, bool]] = meta["hyphen_flags"]

    if len(raw_notes) < 6:
        return None

    # Restore hyphens on MIDI lyric events where matching wikitext syllable had '--'
    enriched_lyrics: list[tuple[int, str]] = []
    hf_idx = 0
    for tk, syl in lyric_events:
        text = syl
        for look in range(hf_idx, min(len(hyphen_flags), hf_idx + 4)):
            wt_syl, has_h = hyphen_flags[look]
            if wt_syl.rstrip(",.!?;:") == syl.rstrip(",.!?;:"):
                if has_h and not text.endswith("-"):
                    text = f"{text}-"
                hf_idx = look + 1
                break
        enriched_lyrics.append((tk, text))

    # Attach at most one verse-1 lyric per note (ignore verse 2+ duplicates at same tick)
    used_note_lyrics: dict[int, str] = {}
    for tk, text in enriched_lyrics:
        # Find closest melody note within 12 ticks
        best_n_idx = None
        best_dist = 13
        for idx, (nst, _ndur, _nmidi) in enumerate(raw_mel := raw_notes):
            d = abs(nst - tk)
            if d < best_dist:
                best_dist = d
                best_n_idx = idx
        if best_n_idx is not None and best_n_idx not in used_note_lyrics:
            used_note_lyrics[best_n_idx] = text

    divisions = 12  # 12 divisions per quarter note
    bar_quarters = beats * (4.0 / beat_type)
    # Normalize mensural / cadenza time signatures (e.g. 16/1 or 32/4) to readable 4/4 bars
    if bar_quarters > 6.0 or bar_quarters < 1.5:
        beats, beat_type = 4, 4
        bar_quarters = 4.0
    bar_divs = max(6, round(bar_quarters * divisions))

    first_onset_divs = round((raw_notes[0][0] / ppq) * divisions)
    # Trim full leading empty bars if Guitar intro played before melody started
    if first_onset_divs >= bar_divs:
        trim_bars = first_onset_divs // bar_divs
        trim_divs = trim_bars * bar_divs
    else:
        trim_divs = 0

    partial_q = meta["partial_quarters"]
    first_bar_divs = (
        max(3, round(partial_q * divisions))
        if 0 < partial_q < bar_quarters - 0.05
        else bar_divs
    )

    # Convert notes into division-quantized timeline events: (start_div, dur_div, midi, lyric)
    q_notes: list[list[Any]] = []
    for idx, (st_tick, dur_tick, midi) in enumerate(raw_notes):
        st_d = max(0, round((st_tick / ppq) * divisions) - trim_divs)
        dur_d = max(3, round((dur_tick / ppq) * divisions))
        q_notes.append([st_d, dur_d, midi, used_note_lyrics.get(idx)])

    # Ensure strictly monophonic non-overlapping durations
    for i in range(len(q_notes) - 1):
        if q_notes[i][0] + q_notes[i][1] > q_notes[i + 1][0]:
            q_notes[i][1] = max(1, q_notes[i + 1][0] - q_notes[i][0])

    total_end_div = q_notes[-1][0] + q_notes[-1][1]

    # Build measure boundaries
    measure_bounds: list[tuple[int, int, bool]] = []  # (start_div, end_div, is_implicit_pickup)
    cur = 0
    if first_bar_divs < bar_divs:
        measure_bounds.append((0, first_bar_divs, True))
        cur = first_bar_divs
    while cur < total_end_div:
        measure_bounds.append((cur, cur + bar_divs, False))
        cur += bar_divs

    # Cap overly long multi-verse MIDI renderings to max 32 bars so sheets stay readable
    if len(measure_bounds) > 32:
        measure_bounds = measure_bounds[:32]

    pitch_table = PITCH_FLAT if fifths < 0 else PITCH_SHARP

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">',
        '<score-partwise version="3.1">',
        "  <work>",
        f"    <work-title>{escape(title)}</work-title>",
        "  </work>",
        "  <identification>",
        f'    <creator type="composer">{escape(composer or "Traditionell")}</creator>',
        "    <rights>Public Domain / CC0 / Wikibooks Liederbuch</rights>",
        "  </identification>",
        "  <part-list>",
        '    <score-part id="P1">',
        "      <part-name>Melody</part-name>",
        "    </score-part>",
        "  </part-list>",
        '  <part id="P1">',
    ]

    note_ptr = 0
    ongoing_note: dict[str, Any] | None = None
    kept_midis: list[int] = []

    for m_num, (m_start, m_end, is_implicit) in enumerate(measure_bounds, start=1):
        imp_str = ' implicit="yes"' if is_implicit else ""
        lines.append(f'    <measure number="{m_num}"{imp_str}>')
        if m_num == 1:
            lines.extend([
                "      <attributes>",
                f"        <divisions>{divisions}</divisions>",
                f"        <key><fifths>{fifths}</fifths></key>",
                f"        <time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>",
                "        <clef><sign>G</sign><line>2</line></clef>",
                "      </attributes>",
                '      <direction placement="above">',
                "        <direction-type>",
                f"          <metronome><beat-unit>quarter</beat-unit><per-minute>{tempo_bpm}</per-minute></metronome>",
                "        </direction-type>",
                f'        <sound tempo="{tempo_bpm}"/>',
                "      </direction>",
            ])

        cursor = m_start

        def emit_rest(dur_d: int) -> None:
            if dur_d <= 0:
                return
            ntype, dotted = divs_to_xml_type(dur_d)
            lines.append("      <note>")
            lines.append("        <rest/>")
            lines.append(f"        <duration>{dur_d}</duration>")
            lines.append(f"        <type>{ntype}</type>")
            if dotted:
                lines.append("        <dot/>")
            lines.append("      </note>")

        def emit_pitched(
            midi_val: int,
            dur_d: int,
            lyric_val: str | None,
            tie_stop: bool,
            tie_start: bool,
        ) -> None:
            kept_midis.append(midi_val)
            octave = (midi_val // 12) - 1
            step, alter = pitch_table[midi_val % 12]
            ntype, dotted = divs_to_xml_type(dur_d)
            lines.append("      <note>")
            lines.append("        <pitch>")
            lines.append(f"          <step>{step}</step>")
            if alter != 0:
                lines.append(f"          <alter>{alter}</alter>")
            lines.append(f"          <octave>{octave}</octave>")
            lines.append("        </pitch>")
            lines.append(f"        <duration>{dur_d}</duration>")
            if tie_stop:
                lines.append('        <tie type="stop"/>')
            if tie_start:
                lines.append('        <tie type="start"/>')
            lines.append(f"        <type>{ntype}</type>")
            if dotted:
                lines.append("        <dot/>")
            if tie_stop or tie_start:
                lines.append("        <notations>")
                if tie_stop:
                    lines.append('          <tied type="stop"/>')
                if tie_start:
                    lines.append('          <tied type="start"/>')
                lines.append("        </notations>")
            if lyric_val:
                lines.extend([
                    '        <lyric number="1">',
                    "          <syllabic>single</syllabic>",
                    f"          <text>{escape(lyric_val)}</text>",
                    "        </lyric>",
                ])
            lines.append("      </note>")

        # 1. Finish any note tied over from previous measure
        if ongoing_note is not None:
            rem = ongoing_note["rem_divs"]
            take = min(rem, m_end - cursor)
            still_more = rem > take
            emit_pitched(ongoing_note["midi"], take, None, tie_stop=True, tie_start=still_more)
            cursor += take
            if still_more:
                ongoing_note["rem_divs"] = rem - take
            else:
                ongoing_note = None

        # 2. Emit notes starting inside [m_start, m_end)
        while note_ptr < len(q_notes) and q_notes[note_ptr][0] < m_end:
            n_st, n_dur, n_midi, n_lyr = q_notes[note_ptr]
            note_ptr += 1
            if n_st < cursor:
                n_dur -= cursor - n_st
                n_st = cursor
            if n_dur <= 0:
                continue
            if n_st > cursor:
                emit_rest(n_st - cursor)
                cursor = n_st
            avail = m_end - cursor
            if n_dur <= avail:
                emit_pitched(n_midi, n_dur, n_lyr, tie_stop=False, tie_start=False)
                cursor += n_dur
            else:
                emit_pitched(n_midi, avail, n_lyr, tie_stop=False, tie_start=True)
                ongoing_note = {"midi": n_midi, "rem_divs": n_dur - avail}
                cursor = m_end
                break

        if cursor < m_end:
            emit_rest(m_end - cursor)

        lines.append("    </measure>")

    lines.extend(["  </part>", "</score-partwise>"])
    xml_content = "\n".join(lines) + "\n"

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<container>\n"
        "  <rootfiles>\n"
        '    <rootfile full-path="score.musicxml" media-type="application/vnd.recordare.musicxml+xml"/>\n'
        "  </rootfiles>\n"
        "</container>\n"
    )
    out_mxl_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_mxl_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("score.musicxml", xml_content)

    if not kept_midis:
        return None
    semitone_span = max(kept_midis) - min(kept_midis)
    bars = len(measure_bounds)
    if bars < 4 or len(kept_midis) < 12:
        out_mxl_path.unlink(missing_ok=True)
        return None
    fits_18 = semitone_span <= 17 and bars <= MAX_SINGLE_PAGE_BARS
    return semitone_span, fits_18, bars


def process_github_mxl(
    raw_bytes: bytes,
    title: str,
    composer: str,
    max_bars: int,
    out_mxl_path: Path,
) -> tuple[int, bool, int] | None:
    """Reads a public-domain .mxl score from GitHub, trims to max_bars if needed, updates title/composer, and computes stats."""
    with zipfile.ZipFile(io_bytes := __import__("io").BytesIO(raw_bytes), "r") as zin:
        xml_name = None
        if "META-INF/container.xml" in zin.namelist():
            croot = ET.fromstring(zin.read("META-INF/container.xml"))
            rf = croot.find(".//rootfile")
            if rf is not None:
                xml_name = rf.attrib.get("full-path")
        if not xml_name:
            for nm in zin.namelist():
                if not nm.startswith("META-INF/") and nm.endswith((".xml", ".musicxml")):
                    xml_name = nm
                    break
        if not xml_name:
            return None
        xml_bytes = zin.read(xml_name)

    root = ET.fromstring(xml_bytes)

    # Ensure clean work-title & composer metadata
    work = root.find("work")
    if work is None:
        work = ET.Element("work")
        root.insert(0, work)
    wt = work.find("work-title")
    if wt is None:
        wt = ET.SubElement(work, "work-title")
    wt.text = title

    ident = root.find("identification")
    if ident is None:
        ident = ET.Element("identification")
        root.insert(1, ident)
    cr = ident.find("creator[@type='composer']")
    if cr is None:
        cr = ET.SubElement(ident, "creator", {"type": "composer"})
    cr.text = composer

    parts = root.findall("part")
    if not parts:
        return None

    # Trim each part to max_bars so classical excerpts fit cleanly on 1 underlay page
    for part in parts:
        measures = part.findall("measure")
        if len(measures) > max_bars:
            for extra_m in measures[max_bars:]:
                part.remove(extra_m)

    # Analyze primary melody (staff 1, voice 1 of Part 1)
    primary_part = parts[0]
    measures = primary_part.findall("measure")
    bars = len(measures)
    step_map = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

    midis: list[int] = []
    for m in measures:
        for note in m.findall("note"):
            if note.find("rest") is not None or note.find("grace") is not None:
                continue
            staff_el = note.find("staff")
            if staff_el is not None and (staff_el.text or "").strip() not in ("", "1"):
                continue
            voice_el = note.find("voice")
            if voice_el is not None and (voice_el.text or "").strip() not in ("", "1"):
                continue
            pitch_el = note.find("pitch")
            if pitch_el is None:
                continue
            step = (pitch_el.findtext("step") or "C").strip()
            alter = float((pitch_el.findtext("alter") or "0").strip())
            octave = int((pitch_el.findtext("octave") or "4").strip())
            midi = round((octave + 1) * 12 + step_map.get(step, 0) + alter)
            midis.append(midi)

    if len(midis) < 6:
        return None

    span = max(midis) - min(midis)
    fits_18 = span <= 17 and bars <= MAX_SINGLE_PAGE_BARS

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<container>\n"
        "  <rootfiles>\n"
        '    <rootfile full-path="score.musicxml" media-type="application/vnd.recordare.musicxml+xml"/>\n'
        "  </rootfiles>\n"
        "</container>\n"
    )
    out_xml_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    out_mxl_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_mxl_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("META-INF/container.xml", container_xml)
        zout.writestr("score.musicxml", out_xml_bytes)

    return span, fits_18, bars


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=Path("."), help="Catalog output root")
    args = ap.parse_args()

    out_root = args.output.resolve()
    songs_dir = out_root / "songs"
    songs_dir.mkdir(parents=True, exist_ok=True)

    catalog: dict[str, dict[str, Any]] = {}

    # Preserve any existing curated starter entries in songs/ if present
    existing_catalog_path = out_root / "catalog.json"
    if existing_catalog_path.exists():
        try:
            for item in json.loads(existing_catalog_path.read_text(encoding="utf-8")):
                if (out_root / item["file"]).exists():
                    catalog[item["id"]] = item
        except Exception:
            pass

    print(f"Fetching {len(CURATED_WIKIBOOKS_SONGS)} public-domain songs from Wikibooks Liederbuch...")
    # Batch fetch wikitext revisions in chunks of 25
    for chunk_start in range(0, len(CURATED_WIKIBOOKS_SONGS), 25):
        time.sleep(0.8)
        chunk = CURATED_WIKIBOOKS_SONGS[chunk_start : chunk_start + 25]
        titles_param = "|".join(item[0] for item in chunk)
        rev_data = http_get_json(
            "https://de.wikibooks.org/w/api.php?"
            + urllib.parse.urlencode({
                "action": "query",
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "redirects": "1",
                "titles": titles_param,
                "format": "json",
            })
        )

        # Map normalized/redirected titles back
        wikitext_by_title: dict[str, str] = {}
        pages_obj = rev_data.get("query", {}).get("pages", {})
        redirects = {
            r["from"]: r["to"]
            for r in rev_data.get("query", {}).get("redirects", [])
        }
        normalized = {
            n["from"]: n["to"]
            for n in rev_data.get("query", {}).get("normalized", [])
        }
        for pg in pages_obj.values():
            revs = pg.get("revisions", [])
            if revs:
                wikitext_by_title[pg["title"]] = revs[0]["slots"]["main"]["*"]

        for page_title, display_title, category, lang in chunk:
            resolved = normalized.get(page_title, page_title)
            resolved = redirects.get(resolved, resolved)
            wikitext = wikitext_by_title.get(resolved, "")
            if not wikitext or "<score" not in wikitext:
                print(f"  [SKIP] {display_title} (no <score> block)")
                continue

            meta = extract_wikitext_metadata(wikitext)
            if not meta["is_pd_safe"]:
                print(f"  [SKIP] {display_title} (post-1954 copyright check)")
                continue

            song_id = slugify(display_title)
            out_mxl = songs_dir / f"{song_id}.mxl"
            if (
                song_id in catalog
                and out_mxl.exists()
                and catalog[song_id].get("bars", 0) >= 4
            ):
                print(f"  [CACHED] {display_title}")
                continue

            # Polite pacing for Wikimedia API (<= 1 req/sec)
            time.sleep(1.05)

            # Fetch Wikimedia compiled MIDI URL via action=parse
            try:
                parsed = http_get_json(
                    "https://de.wikibooks.org/w/api.php?"
                    + urllib.parse.urlencode({
                        "action": "parse",
                        "page": resolved,
                        "prop": "text",
                        "format": "json",
                    })
                )
                html = parsed.get("parse", {}).get("text", {}).get("*", "")
                midi_matches = list(
                    dict.fromkeys(
                        re.findall(
                            r'(?:https?:)?(//upload\.wikimedia\.org/[^\s"\'<>]+\.midi?)',
                            html,
                        )
                    )
                )
                if not midi_matches:
                    print(f"  [SKIP] {display_title} (no compiled MIDI URL)")
                    continue

                # If a page has multiple <score> blocks (e.g. a 2-bar strumming pattern before the full song),
                # pick the compiled MIDI with the fullest melody (>= 14 notes).
                best_midi_info = None
                for cand_rel_url in midi_matches[:4]:
                    midi_url = "https:" + cand_rel_url
                    time.sleep(0.3)
                    midi_bytes = http_get_bytes(midi_url)
                    cand_info = parse_lilypond_midi(midi_bytes)
                    if cand_info and (
                        best_midi_info is None
                        or len(cand_info["notes"]) > len(best_midi_info["notes"])
                    ):
                        best_midi_info = cand_info
                    if best_midi_info and len(best_midi_info["notes"]) >= 18:
                        break

                if not best_midi_info or len(best_midi_info["notes"]) < 12:
                    catalog.pop(song_id, None)
                    out_mxl.unlink(missing_ok=True)
                    print(f"  [SKIP] {display_title} (only short snippet found)")
                    continue

                res = build_clean_mxl_from_midi_and_meta(
                    title=display_title,
                    composer=meta["composer"],
                    midi_info=best_midi_info,
                    meta=meta,
                    out_mxl_path=out_mxl,
                )
                if res is None:
                    catalog.pop(song_id, None)
                    continue
                span, fits_18, bars = res
                catalog[song_id] = {
                    "id": song_id,
                    "title": display_title,
                    "category": category,
                    "language": lang,
                    "semitoneSpan": span,
                    "fits18String": fits_18,
                    "bars": bars,
                    "file": f"songs/{song_id}.mxl",
                }
                print(
                    f"  [OK] {display_title} ({category}) -> span={span}st, bars={bars}, fits18={fits_18}"
                )
            except Exception as exc:
                print(f"  [WARN] {display_title}: {exc}")

    print(f"\nFetching {len(CURATED_GITHUB_MXL_SONGS)} public-domain Classical MusicXML scores...")
    for repo_path, song_id, display_title, composer, category, max_bars in CURATED_GITHUB_MXL_SONGS:
        url = "https://raw.githubusercontent.com/musetrainer/library/master/" + urllib.parse.quote(repo_path)
        try:
            raw_bytes = http_get_bytes(url)
            out_mxl = songs_dir / f"{song_id}.mxl"
            res = process_github_mxl(
                raw_bytes=raw_bytes,
                title=display_title,
                composer=composer,
                max_bars=max_bars,
                out_mxl_path=out_mxl,
            )
            if res is None:
                print(f"  [SKIP] {display_title}")
                continue
            span, fits_18, bars = res
            catalog[song_id] = {
                "id": song_id,
                "title": display_title,
                "category": category,
                "language": "instrumental",
                "semitoneSpan": span,
                "fits18String": fits_18,
                "bars": bars,
                "file": f"songs/{song_id}.mxl",
            }
            print(
                f"  [OK] {display_title} ({category}) -> span={span}st, bars={bars}, fits18={fits_18}"
            )
        except Exception as exc:
            print(f"  [WARN] {display_title}: {exc}")

    sorted_entries = sorted(
        catalog.values(),
        key=lambda x: (x["category"], x["title"].lower()),
    )
    (out_root / "catalog.json").write_text(
        json.dumps(sorted_entries, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"\nSuccessfully built catalog with {len(sorted_entries)} songs at {out_root / 'catalog.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
