#!/usr/bin/env python3
"""
build_catalog.py — Standalone Catalog Builder for Tabletop Harp Underlay Sheets

Batch-converts public-domain folk, holiday, children's, and classical scores
into compressed MusicXML (.mxl), evaluates chromatic tabletop harp range &
single-page fit, and generates catalog.json.

Requirements:
    pip install music21

Usage:
    # Scan an input folder of scores (.xml, .musicxml, .mxl, .mid, .abc, .krn):
    python3 scripts/build_catalog.py --input ./input_scores --output .

    # Also scan existing files in ./songs and optionally exclude songs >17 semitones or >24 bars:
    python3 scripts/build_catalog.py --input ./songs --output . --strict-filter

    # Pull sample public-domain folk tunes from music21's built-in corpus:
    python3 scripts/build_catalog.py --output . --include-corpus --corpus-limit 20
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS = {".xml", ".musicxml", ".mxl", ".mid", ".midi", ".abc", ".krn"}

# 18-String Compact harp range: B3 (MIDI 59) to E5 (MIDI 76) -> 18 strings (max span 17 semitones)
COMPACT_18_LOWEST_MIDI = 59
COMPACT_18_STRING_COUNT = 18
COMPACT_18_HIGHEST_MIDI = COMPACT_18_LOWEST_MIDI + COMPACT_18_STRING_COUNT - 1
MAX_SINGLE_PAGE_BARS = 24

VALID_CATEGORIES = ("Weihnachtslieder", "Volkslieder", "Kinderlieder", "Klassik")


def slugify(value: str) -> str:
    value = value.lower().strip()
    replacements = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}
    for src, dst in replacements.items():
        value = value.replace(src, dst)
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or "untitled-song"


def infer_category(title: str, path_hint: str) -> str:
    combined = f"{title} {path_hint}".lower()
    if any(k in combined for k in ("weihnacht", "tannenbaum", "stille nacht", "christmas", "carol", "noel", "advent")):
        return "Weihnachtslieder"
    if any(k in combined for k in ("kinder", "entchen", "schlaf", "lullaby", "nursery", "twinkle")):
        return "Kinderlieder"
    if any(k in combined for k in ("beethoven", "mozart", "bach", "brahms", "haydn", "klassik", "ode", "menuett")):
        return "Klassik"
    return "Volkslieder"


def infer_language(score: Any, title: str) -> str:
    # Check lyrics if present
    lyrics_sample = []
    for el in score.recurse().notes:
        if getattr(el, "lyric", None):
            lyrics_sample.append(str(el.lyric).lower())
        if len(lyrics_sample) >= 12:
            break
    if not lyrics_sample:
        return "instrumental"

    joined = " ".join(lyrics_sample) + " " + title.lower()
    if any(w in joined for w in ("und", "die", "der", "das", "nicht", "mein", "nacht", "freude")):
        return "de"
    if any(w in joined for w in ("the", "and", "thou", "night", "love", "sleep")):
        return "en"
    return "de"


def extract_melody_part(score: Any) -> Any:
    """Choose the primary vocal/melody part (preferring parts with lyrics or highest treble register)."""
    parts = list(getattr(score, "parts", []))
    if not parts:
        return score

    best_part = parts[0]
    best_score = float("-inf")
    for idx, part in enumerate(parts):
        notes = list(part.recurse().notes)
        if not notes:
            continue
        lyric_count = sum(1 for n in notes if getattr(n, "lyric", None))
        pitches = [
            max(p.midi for p in n.pitches) if n.isChord else n.pitch.midi
            for n in notes
            if n.isChord or hasattr(n, "pitch")
        ]
        avg_midi = (sum(pitches) / len(pitches)) if pitches else 60
        name = (getattr(part, "partName", "") or "").lower()

        sc = lyric_count * 25.0 + avg_midi * 1.5 - idx * 10.0
        if any(w in name for w in ("melod", "vocal", "voice", "sopran", "lead")):
            sc += 150.0
        if any(w in name for w in ("bass", "drum", "perc", "accompan", "left")):
            sc -= 200.0
        if sc > best_score:
            best_score = sc
            best_part = part

    return best_part


def can_fit_18_string_with_transposition(midi_pitches: list[int], bars: int) -> bool:
    """Test transpositions -24..+24 semitones to see if 100% of notes land inside B3..E5 and <= 24 bars."""
    if not midi_pitches:
        return True
    span = max(midi_pitches) - min(midi_pitches)
    if span > (COMPACT_18_STRING_COUNT - 1) or bars > MAX_SINGLE_PAGE_BARS:
        return False

    for shift in range(-24, 25):
        if all(COMPACT_18_LOWEST_MIDI <= (p + shift) <= COMPACT_18_HIGHEST_MIDI for p in midi_pitches):
            return True
    return False


def analyze_and_export_score(
    m21: Any,
    score: Any,
    source_name: str,
    path_hint: str,
    songs_dir: Path,
    keep_midi: bool = False,
    original_midi_path: Path | None = None,
) -> dict[str, Any] | None:
    # Expand repeats when possible so repeated sections are never dropped
    try:
        expanded_score = score.expandRepeats()
    except Exception:
        expanded_score = score

    melody_part = extract_melody_part(expanded_score)

    # Prefer voice 1 inside each measure when multiple voices exist (avoids alto/bass harmony bleed)
    midi_pitches: list[int] = []
    measures = list(melody_part.getElementsByClass(m21.stream.Measure))
    streams_to_scan = measures if measures else [melody_part]
    for m in streams_to_scan:
        voices = list(m.voices) if hasattr(m, "voices") and m.voices else [m]
        top_voice = voices[0]
        for element in top_voice.recurse().notes:
            if element.isChord:
                top_pitch = max(p.midi for p in element.pitches)
                midi_pitches.append(int(top_pitch))
            elif hasattr(element, "pitch"):
                midi_pitches.append(int(element.pitch.midi))

    if not midi_pitches:
        return None

    semitone_span = int(max(midi_pitches) - min(midi_pitches))
    measures = list(melody_part.getElementsByClass(m21.stream.Measure))
    bars = max(1, len(measures))

    raw_title = ""
    if score.metadata and score.metadata.title:
        raw_title = str(score.metadata.title).strip()
    if not raw_title or raw_title.lower().endswith(tuple(SUPPORTED_EXTENSIONS)):
        raw_title = source_name.replace("-", " ").replace("_", " ").title()

    song_id = slugify(source_name or raw_title)
    category = infer_category(raw_title, path_hint)
    language = infer_language(melody_part, raw_title)
    fits_18 = can_fit_18_string_with_transposition(midi_pitches, bars)

    songs_dir.mkdir(parents=True, exist_ok=True)
    if keep_midi and original_midi_path is not None:
        out_filename = f"{song_id}.mid"
        out_path = songs_dir / out_filename
        if original_midi_path.resolve() != out_path.resolve():
            shutil.copy2(original_midi_path, out_path)
    else:
        out_filename = f"{song_id}.mxl"
        out_path = songs_dir / out_filename
        # Export clean compressed MusicXML (.mxl) with repeats expanded
        expanded_score.write("mxl", fp=str(out_path))

    return {
        "id": song_id,
        "title": raw_title,
        "category": category,
        "language": language,
        "semitoneSpan": semitone_span,
        "fits18String": fits_18,
        "bars": bars,
        "file": f"songs/{out_filename}",
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert public-domain scores into .mxl and generate catalog.json for Tabletop Harp Underlay Sheets."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Input directory containing raw scores (.xml, .musicxml, .mxl, .mid, .abc, .krn).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("."),
        help="Catalog root directory where songs/ and catalog.json will be written.",
    )
    parser.add_argument(
        "--strict-filter",
        action="store_true",
        help="Exclude songs whose melody exceeds 17 semitones or 24 bars instead of tagging fits18String=false.",
    )
    parser.add_argument(
        "--keep-midi",
        action="store_true",
        help="Keep .mid files as .mid instead of converting them to .mxl.",
    )
    parser.add_argument(
        "--include-corpus",
        action="store_true",
        help="Also extract folk melodies from music21's built-in public-domain Essen/folk corpus.",
    )
    parser.add_argument(
        "--corpus-limit",
        type=int,
        default=15,
        help="Maximum number of corpus pieces to import when --include-corpus is enabled.",
    )
    args = parser.parse_args()

    try:
        import music21 as m21  # type: ignore
    except ImportError:
        print(
            "Error: music21 is required to run build_catalog.py.\n"
            "Install it with:\n"
            "    python3 -m pip install music21",
            file=sys.stderr,
        )
        return 1

    output_root: Path = args.output.resolve()
    songs_dir = output_root / "songs"
    songs_dir.mkdir(parents=True, exist_ok=True)

    source_dirs: list[Path] = []
    if args.input is not None and args.input.exists():
        source_dirs.append(args.input.resolve())
    elif songs_dir.exists():
        source_dirs.append(songs_dir)

    catalog_entries: dict[str, dict[str, Any]] = {}

    for src_dir in source_dirs:
        for file_path in sorted(src_dir.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            try:
                score = m21.converter.parse(str(file_path))
                is_midi = file_path.suffix.lower() in {".mid", ".midi"}
                entry = analyze_and_export_score(
                    m21=m21,
                    score=score,
                    source_name=file_path.stem,
                    path_hint=str(file_path.parent),
                    songs_dir=songs_dir,
                    keep_midi=bool(args.keep_midi and is_midi),
                    original_midi_path=file_path if is_midi else None,
                )
                if entry is None:
                    continue
                if args.strict_filter and (entry["semitoneSpan"] > 17 or entry["bars"] > MAX_SINGLE_PAGE_BARS):
                    print(f"Skipping {entry['title']} (span={entry['semitoneSpan']} st, bars={entry['bars']})")
                    out_file = output_root / entry["file"]
                    if out_file.exists() and out_file.resolve() != file_path.resolve():
                        out_file.unlink()
                    continue
                catalog_entries[entry["id"]] = entry
                print(
                    f"[OK] {entry['title']} -> {entry['file']} "
                    f"(span={entry['semitoneSpan']} st, bars={entry['bars']}, fits18String={entry['fits18String']})"
                )
            except Exception as exc:
                print(f"[WARN] Failed to process {file_path}: {exc}", file=sys.stderr)

    if args.include_corpus:
        imported = 0
        folk_paths = m21.corpus.getComposer("essenFolksong")
        for corpus_path in folk_paths:
            if imported >= args.corpus_limit:
                break
            try:
                bundle = m21.converter.parse(corpus_path)
                scores = list(bundle.scores) if hasattr(bundle, "scores") else [bundle]
                for idx, sub_score in enumerate(scores):
                    if imported >= args.corpus_limit:
                        break
                    stem = f"{Path(str(corpus_path)).stem}-{idx + 1}"
                    entry = analyze_and_export_score(
                        m21=m21,
                        score=sub_score,
                        source_name=stem,
                        path_hint="Volkslieder",
                        songs_dir=songs_dir,
                    )
                    if entry is None:
                        continue
                    if args.strict_filter and not entry["fits18String"]:
                        out_file = output_root / entry["file"]
                        if out_file.exists():
                            out_file.unlink()
                        continue
                    catalog_entries[entry["id"]] = entry
                    imported += 1
                    print(f"[CORPUS] {entry['title']} -> {entry['file']}")
            except Exception as exc:
                print(f"[WARN] Corpus item {corpus_path} skipped: {exc}", file=sys.stderr)

    sorted_catalog = sorted(catalog_entries.values(), key=lambda item: (item["category"], item["title"]))
    catalog_path = output_root / "catalog.json"
    catalog_path.write_text(json.dumps(sorted_catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nWrote {len(sorted_catalog)} song(s) to {catalog_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
