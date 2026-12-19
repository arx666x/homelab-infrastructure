#!/usr/bin/env python3
"""
Altbestand (entsperrter Cryptomator-Tresor) nach paperless-ngx migrieren.

Statt die Dateien blind ins Consume-Verzeichnis zu kopieren, wertet das Skript
Ordner und Dateinamen aus und uebergibt Datum, Korrespondent, Titel und Tags
direkt beim Upload ueber die API. Ablauf in drei Schritten:

  1. plan    Ordner einlesen -> CSV (Semikolon, fuer Numbers/Excel) mit dem,
             was das Skript erkannt hat. CSV pruefen, bei Bedarf korrigieren
             (Spalte "aktion" auf "skip" setzen, Datum/Titel nachtragen ...).
  2. upload  CSV abarbeiten, in Etappen (--only / --limit). Wiederanlauffaehig:
             bereits hochgeladene Dateien stehen in der State-Datei.
  3. status  Ergebnis der paperless-Tasks einsammeln: Erfolge, Duplikate,
             Fehler, und Dokumente, deren erkanntes Jahr nicht zum Ordner passt.

Laufender Betrieb:
  inbox      Scan-Eingang (~/SnapScan) hochladen, gleiche Dateinamen-Erkennung,
             per launchd (install-scansnap-agent.sh) bei jeder Aenderung.

Erkannte Dateinamen (in dieser Reihenfolge):
  2026.05.17 - Vendor - Titel.pdf    Datum + Korrespondent + Titel  (manuell)
  2026.05.17 - Titel.pdf             Datum + Titel
  20260517_123456.pdf                ScanSnap-Standard (Datum, kein Titel)
  ... 17.05.2026 ... / ... 2026-05-17 ...   volles Datum irgendwo im Namen
  Brutto-Netto-Abrechnung 2026 05 Mai.pdf   Jahr + Monat -> 1. des Monats
  nur Jahresordner (.../2026/...)    kein Datum gesetzt, paperless liest es aus
                                     dem Inhalt; "status" prueft das Jahr nach

Tags: jeder Ordnername unterhalb der Quelle, ausser reinen Zahlen (Jahr/Monat),
plus ein Markierungs-Tag (Default "Altbestand") fuer die spaetere Durchsicht.

API-Token: in paperless unter "Mein Profil" erzeugen, dann einmalig
  security add-generic-password -s paperless-api -a "$USER" -w
(oder PAPERLESS_TOKEN setzen). Nur Python-Standardbibliothek.

Beispiele:
  ./paperless_import.py plan /Volumes/NB9rCeOrPE_T --out ~/paperless-plan.csv
  ./paperless_import.py upload ~/paperless-plan.csv --src /Volumes/NB9rCeOrPE_T \\
      --only "Abrechnungen/" --limit 50
  ./paperless_import.py status ~/paperless-plan.csv
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import subprocess
import unicodedata
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

DEFAULT_URL = os.environ.get("PAPERLESS_URL", "https://paperless.reckeweg.io")

# Ohne Tika/Gotenberg verarbeitbar. Alles andere landet als "skip" im Plan.
SUPPORTED = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".webp", ".txt"}
JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini", "icon\r"}

MONTHS = {
    "jan": 1, "januar": 1, "january": 1, "jänner": 1,
    "feb": 2, "februar": 2, "february": 2,
    "mär": 3, "mrz": 3, "maerz": 3, "märz": 3, "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "mai": 5, "may": 5,
    "jun": 6, "juni": 6, "june": 6,
    "jul": 7, "juli": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oktober": 10, "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dez": 12, "dezember": 12, "dec": 12, "december": 12,
}
MONTH_RE = "|".join(sorted((re.escape(m) for m in MONTHS), key=len, reverse=True))

SEP = r"[.\-_ ]"
RE_MANUAL3 = re.compile(rf"^(\d{{4}}){SEP}(\d{{1,2}}){SEP}(\d{{1,2}})\s+-\s+(.+?)\s+-\s+(.+)$")
RE_MANUAL2 = re.compile(rf"^(\d{{4}}){SEP}(\d{{1,2}}){SEP}(\d{{1,2}})\s+-\s+(.+)$")
RE_COMPACT = re.compile(r"^((?:19|20)\d{2})(\d{2})(\d{2})(?:\d{6})?(?:[_\- ]+(.*))?$")
RE_YMD = re.compile(rf"(?<!\d)((?:19|20)\d{{2}}){SEP}(\d{{1,2}}){SEP}(\d{{1,2}})(?!\d)")
RE_DMY = re.compile(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.((?:19|20)\d{2})(?!\d)")
RE_YM = re.compile(rf"(?<!\d)((?:19|20)\d{{2}}){SEP}(0?[1-9]|1[0-2])(?!\d)(?:{SEP}*(?:{MONTH_RE})\b)?", re.I)
RE_MY_NAME = re.compile(rf"\b({MONTH_RE})\.?{SEP}*((?:19|20)\d{{2}})(?!\d)", re.I)
RE_YM_NAME = re.compile(rf"(?<!\d)((?:19|20)\d{{2}}){SEP}*({MONTH_RE})\b", re.I)
RE_YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")

CSV_FIELDS = ["aktion", "grund", "pfad", "datum", "datum_quelle", "jahr_hinweis",
              "korrespondent", "titel", "tags", "sha256"]

# Steuer-Sammelordner: Steuer/Unterlagen/<Steuerjahr>/... enthaelt Kopien von
# Dokumenten, deren Original anderswo im Archiv liegt. Statt einer zweiten
# Ablage wird daraus der Tag "Steuer <Jahr>" am Original.
RE_TAX = re.compile(r"^Steuer/Unterlagen/((?:19|20)\d{2})(?:/|$)", re.I)
TAX_TAG = "Steuer {}"


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
def _date(y, m, d) -> dt.date | None:
    try:
        date = dt.date(int(y), int(m), int(d))
    except ValueError:
        return None
    return date if 1950 <= date.year <= dt.date.today().year + 1 else None


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text.replace("_", " "))
    return text.strip(" -.,")


def parse_name(stem: str) -> dict:
    """Datum, Korrespondent und Titel aus einem Dateinamen (ohne Endung)."""
    s = stem.strip()

    if m := RE_MANUAL3.match(s):
        if d := _date(*m.group(1, 2, 3)):
            return dict(datum=d, quelle="name:datum-vendor-titel",
                        korrespondent=_clean(m.group(4)), titel=_clean(m.group(5)))
    if m := RE_MANUAL2.match(s):
        if d := _date(*m.group(1, 2, 3)):
            return dict(datum=d, quelle="name:datum-titel", korrespondent="",
                        titel=_clean(m.group(4)))
    if m := RE_COMPACT.match(s):
        if d := _date(*m.group(1, 2, 3)):
            rest = _clean(m.group(4) or "")
            return dict(datum=d, quelle="name:scansnap", korrespondent="",
                        titel="" if rest.isdigit() else rest)

    for rx, order, src in ((RE_YMD, (1, 2, 3), "name:ymd"), (RE_DMY, (3, 2, 1), "name:dmy")):
        if m := rx.search(s):
            if d := _date(*(m.group(i) for i in order)):
                return dict(datum=d, quelle=src, korrespondent="",
                            titel=_clean(s[:m.start()] + " " + s[m.end():]) or s)

    # Nur Jahr + Monat -> 1. des Monats; Titel behaelt den Monat (lesbar).
    for rx, kind in ((RE_YM_NAME, "yname"), (RE_MY_NAME, "namey"), (RE_YM, "ym")):
        if m := rx.search(s):
            if kind == "yname":
                y, mo = m.group(1), MONTHS[m.group(2).lower()]
            elif kind == "namey":
                y, mo = m.group(2), MONTHS[m.group(1).lower()]
            else:
                y, mo = m.group(1), m.group(2)
            if d := _date(y, mo, 1):
                return dict(datum=d, quelle="name:monat", korrespondent="", titel=_clean(s))

    return dict(datum=None, quelle="", korrespondent="", titel=_clean(s))


def split_name(path: Path) -> tuple[str, str]:
    """(Endung, Name ohne Endung) - robust gegen Altlasten im Bestand:
    "x.pdf 2" / "x.pdf " / "x.pdf (… in Konflikt stehende Kopie …)" -> .pdf,
    "2015.03.07 - Amazon - Kabel" (ohne Endung) -> Endung per Dateikopf."""
    name = path.name
    if m := re.match(r"^(.*)\.(pdf)(?:\s.*)?$", name, re.I):
        return ".pdf", m.group(1)
    if re.fullmatch(r"\.[A-Za-z0-9]{1,5}", path.suffix):
        return path.suffix.lower(), path.stem
    try:
        with path.open("rb") as fh:
            head = fh.read(8)
    except OSError:
        head = b""
    if head.startswith(b"%PDF"):
        return ".pdf", name
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg", name
    if head.startswith(b"\x89PNG"):
        return ".png", name
    return "", name


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def plan_entry(src: Path, path: Path, import_tag: str) -> dict:
    rel = path.relative_to(src)
    folders = list(rel.parts[:-1])
    row = dict.fromkeys(CSV_FIELDS, "")
    row["pfad"] = str(rel)

    ext, stem = split_name(path)
    if ext not in SUPPORTED:
        row.update(aktion="skip", grund=f"Dateityp {ext or '(ohne)'}")
        return row
    if path.stat().st_size == 0:
        row.update(aktion="skip", grund="leere Datei")
        return row

    info = parse_name(stem)
    tax = RE_TAX.match(rel.as_posix())
    # Im Steuerordner ist der Jahresordner das Steuerjahr, nicht das Belegjahr
    hint_folders = folders[3:] if tax else folders
    year_hint = next((f for f in reversed(hint_folders) if re.fullmatch(r"(19|20)\d{2}", f)), "")
    if not year_hint and (m := RE_YEAR.search(stem)):
        year_hint = m.group(1)

    if tax:
        tags = [TAX_TAG.format(tax.group(1))] + [f for f in folders[3:] if not re.fullmatch(r"\d+", f.strip())]
    else:
        tags = [f for f in folders if not re.fullmatch(r"\d+", f.strip())]
    if import_tag:
        tags.append(import_tag)

    row.update(
        aktion="upload",
        datum=info["datum"].isoformat() if info["datum"] else "",
        datum_quelle=info["quelle"] or ("ordner:jahr" if year_hint else "inhalt"),
        jahr_hinweis=year_hint,
        korrespondent=info["korrespondent"],
        titel=info["titel"],
        tags=" | ".join(tags),
        sha256=file_sha256(path),
    )
    # Datum aus dem Namen widerspricht dem Jahresordner -> zur Durchsicht markieren
    if info["datum"] and year_hint and str(info["datum"].year) != year_hint:
        row["grund"] = f"Jahr im Namen {info['datum'].year} != Ordner {year_hint}"
    return row


def _corr_key(name: str) -> str:
    """Vergleichsschluessel: Gross/Klein, Leerzeichen, Bindestriche, &, Punkte egal."""
    return re.sub(r"[\s\-_&.+]+", "", name.casefold())


# Bevorzugte Schreibweise, wo die haeufigste Variante unschoen ist
# (Schluessel egal in welcher Schreibweise, wird per _corr_key verglichen).
PREFERRED_CORRESPONDENTS = [
    "Deutsche Familienversicherung", "NotebooksBilliger", "Cyberport", "Slewo", "BAFA",
]


def merge_duplicates(rows: list[dict]) -> dict[str, int]:
    """Inhaltsgleiche Dateien nur einmal hochladen.

    Behalten wird bevorzugt das Original ausserhalb des Steuer-Sammelordners,
    bei mehreren das mit den meisten Angaben (Korrespondent, Datum aus dem
    Namen). Es erhaelt die Tags ALLER Fundorte (also auch "Steuer 2024") und
    fehlende Angaben von den Kopien. Die Kopien bekommen aktion=duplikat.
    Steuer-Dateien ohne inhaltsgleiches Gegenstueck, aber mit gleichnamiger
    Datei anderswo, werden zur Durchsicht markiert (z.B. neu gescannt).
    """
    up = [r for r in rows if r["aktion"] == "upload"]
    groups: dict[str, list[dict]] = collections.defaultdict(list)
    for r in up:
        groups[r["sha256"]].append(r)

    def rank(r):
        return (RE_TAX.match(r["pfad"]) is None, bool(r["korrespondent"]),
                r["datum_quelle"].startswith("name:"), -len(r["pfad"]))

    stats = collections.Counter()
    for members in groups.values():
        if len(members) < 2:
            continue
        keep = max(members, key=rank)
        tags = [t for t in keep["tags"].split(" | ") if t]
        for r in members:
            if r is keep:
                continue
            for t in (t for t in r["tags"].split(" | ") if t):
                if t not in tags:
                    tags.append(t)
            for field in ("datum", "korrespondent"):
                if not keep[field] and r[field]:
                    keep[field] = r[field]
                    if field == "datum":
                        keep["datum_quelle"] = r["datum_quelle"]
            r["aktion"] = "duplikat"
            r["grund"] = f"identisch mit {keep['pfad']}"
            stats["steuer_kopien" if RE_TAX.match(r["pfad"]) else "sonstige_kopien"] += 1
        keep["tags"] = " | ".join(tags)
        stats["gruppen"] += 1

    # Steuer-Kopien, deren Original anders aussieht (gleicher Name, anderer Inhalt)
    by_name = collections.defaultdict(list)
    for r in rows:
        if r["aktion"] in ("upload", "duplikat") and not RE_TAX.match(r["pfad"]):
            by_name[r["pfad"].rsplit("/", 1)[-1].casefold()].append(r["pfad"])
    for r in up:
        if r["aktion"] == "upload" and RE_TAX.match(r["pfad"]):
            twins = by_name.get(r["pfad"].rsplit("/", 1)[-1].casefold())
            if twins:
                r["grund"] = f"gleichnamig, aber anderer Inhalt: {twins[0]}"
                stats["steuer_nur_namensgleich"] += 1
            else:
                stats["steuer_ohne_original"] += 1
    return stats


def unify_correspondents(rows: list[dict]) -> list[tuple[str, list[str]]]:
    """Schreibvarianten ("iC Consult" / "ic Consult" / "icConsult") auf die
    haeufigste Schreibweise vereinheitlichen. Aendert nur den Plan, nie die
    Dateien im Tresor. Gibt die Zusammenfuehrungen zur Anzeige zurueck."""
    groups: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["korrespondent"]:
            groups[_corr_key(r["korrespondent"])][r["korrespondent"]] += 1
    canon, merges = {}, []
    preferred = {_corr_key(n): n for n in PREFERRED_CORRESPONDENTS}
    for counter in groups.values():
        # haeufigste Schreibweise; bei Gleichstand die mit mehr Grossbuchstaben
        best = max(counter, key=lambda n: (counter[n], sum(c.isupper() for c in n), n))
        best = preferred.get(_corr_key(best), best)
        for variant in counter:
            canon[variant] = best
        if len(counter) > 1:
            merges.append((best, sorted(v for v in counter if v != best)))
    for r in rows:
        if r["korrespondent"]:
            r["korrespondent"] = canon[r["korrespondent"]]
    return sorted(merges, key=lambda m: m[0].casefold())


def cmd_plan(args) -> None:
    src = Path(args.src).expanduser().resolve()
    if not src.is_dir():
        sys.exit(f"Quelle {src} ist kein Verzeichnis (Tresor entsperrt?)")
    rows = []
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith(("._", "~$")) or name.lower() in JUNK_NAMES or name.startswith("."):
                continue
            rows.append(plan_entry(src, Path(root) / name, args.import_tag))
            if len(rows) % 1000 == 0:
                print(f"  ... {len(rows)} Dateien gelesen", end="\r", flush=True)

    dup_stats = merge_duplicates(rows)
    merges = unify_correspondents(rows)

    out = Path(args.out).expanduser()
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(rows)

    up = [r for r in rows if r["aktion"] == "upload"]
    print(f"{len(rows)} Dateien, davon {len(up)} zum Upload -> {out}\n")
    print("Uebersprungen:")
    for k, v in collections.Counter(r["grund"] for r in rows if r["aktion"] == "skip").most_common():
        print(f"  {v:6d}  {k}")
    print(f"\nInhaltsgleiche Dateien: {dup_stats['gruppen']} Gruppen, nur einmal hochgeladen "
          f"({dup_stats['steuer_kopien']} Steuer-Kopien, {dup_stats['sonstige_kopien']} sonstige)")
    print(f"Steuer-Ordner ohne identisches Original: {dup_stats['steuer_nur_namensgleich']} mit "
          f"gleichnamiger, aber abweichender Datei (Spalte 'grund'), "
          f"{dup_stats['steuer_ohne_original']} nur im Steuerordner")
    print("\nDatumsquelle:")
    for k, v in collections.Counter(r["datum_quelle"] for r in up).most_common():
        print(f"  {v:6d}  {k}")
    print(f"\n  {sum(1 for r in up if r['grund'].startswith('Jahr'))} mit Jahres-Widerspruch (Spalte 'grund')")
    corr = collections.Counter(r["korrespondent"] for r in up if r["korrespondent"])
    print(f"\nKorrespondenten: {len(corr)} verschiedene, haeufigste:")
    for k, v in corr.most_common(15):
        print(f"  {v:6d}  {k}")
    if merges:
        print(f"\nSchreibvarianten zusammengefuehrt ({len(merges)}):")
        for best, variants in merges:
            print(f"  {best}  <-  {', '.join(variants)}")
    tags = collections.Counter(t for r in up for t in r["tags"].split(" | ") if t)
    print(f"\nTags: {len(tags)} verschiedene, haeufigste:")
    for k, v in tags.most_common(20):
        print(f"  {v:6d}  {k}")
    print("\nReine Schreibvarianten sind oben bereits zusammengefuehrt. Was das Skript nicht wissen kann\n"
          "(z.B. 'Taxi' vs. 'Taxi 301000'), laesst sich optional in der CSV (Spalte 'korrespondent')\n"
          "oder spaeter in paperless angleichen.")


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------
# --------------------------------------------------------------------------
# Tag-Bereinigung
# --------------------------------------------------------------------------
MONTH_NAMES_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
                  "September", "Oktober", "November", "Dezember"]
# Personen-Namen werden aus zusammengesetzten Tags herausgeloest
# ("Gehaltsabrechnungen Achim" -> "Gehaltsabrechnungen" + "Achim").
PERSONS = ["Achim", "Susann", "Patrick", "Chris", "Lisa"]
TAGMAP_FIELDS = ["alt", "anzahl", "rest_import", "neu", "regel"]

RE_MONTH_TAG = re.compile(
    rf"^\s*(?:\d{{1,2}}\s*[-.]?\s*)?({MONTH_RE})\.?(?:\s*[-/]\s*({MONTH_RE})\.?)?\s*$", re.I)
RE_TAX_TAG = re.compile(r"^Steuer\s+((?:19|20)\d{2})$", re.I)
RE_YEAR_PREFIX = re.compile(r"^(?:19|20)\d{2}(?:\s*-\s*(?:19|20)\d{2})?(?:\s*-\s*|\s+)(.*[A-Za-zÄÖÜäöüß].*)$")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def suggest_tag(name: str) -> tuple[list[str], str]:
    """Vorschlag fuer einen alten Tag: (neue Tags, Regel). [] = Tag entfernen."""
    # macOS-Dateinamen liefern Umlaute zerlegt (NFD): "März" wuerde sonst nicht
    # als Monat erkannt und "Küche" doppelt neben "Küche" (NFC) existieren.
    n = nfc(name.strip())
    if m := RE_MONTH_TAG.match(n):
        a = MONTHS[m.group(1).lower()]
        b = MONTHS[m.group(2).lower()] if m.group(2) else a
        months = [MONTH_NAMES_DE[i - 1] for i in range(a, (b if b >= a else a) + 1)]
        return months, "monat"
    if m := RE_TAX_TAG.match(n):
        return ["Steuer", f"Steuerjahr {m.group(1)}"], "steuerjahr"
    if re.fullmatch(r"(?:19|20)\d{2}", n):
        return [n], ""  # Jahres-Tags (z. B. aus der eigenen Zuordnung) bleiben
    if re.fullmatch(r"[\d\s.\-]*", n):
        return [], "nur zahlen"
    found, rest = [], n
    for person in PERSONS:
        rx = re.compile(rf"(?:^|[\s\-_+&]+){person}(?=$|[\s\-_+&]+)", re.I)
        if rx.search(rest) and rest.casefold() != person.casefold():
            found.append(person)
            rest = rx.sub(" ", rest)
    if found:
        rest = _clean(re.sub(r"^[\s+&\-]+|[\s+&\-]+$", "", rest))
        return ([rest] if rest else []) + found, "person"
    if m := RE_YEAR_PREFIX.match(n):
        return [_clean(m.group(1))], "jahr-praefix"
    return [n], ("unicode" if n != name else "")


def unify_case(rows: list[dict]) -> None:
    """Vorschlaege, die sich nur in Gross/Klein unterscheiden, auf die
    haeufigste Schreibweise ziehen ("UNterlagen" -> "Unterlagen")."""
    weight = collections.Counter()
    for r in rows:
        for t in r["neu"].split(" | "):
            if t:
                weight[t] += int(r["anzahl"] or 0) + int(r["rest_import"] or 0)
    best = {}
    for t in weight:
        k = t.casefold()

        def score(x):  # Tippfehler wie "UNterlagen" nie bevorzugen
            return (not re.match(r"^[A-ZÄÖÜ]{2}[a-zäöüß]", x), weight[x], x)
        if k not in best or score(t) > score(best[k]):
            best[k] = t
    for r in rows:
        new = []
        for t in (x for x in r["neu"].split(" | ") if x):
            b = best[t.casefold()]
            if b not in new:
                new.append(b)
        if " | ".join(new) != r["neu"]:
            r["neu"] = " | ".join(new)
            r["regel"] = (r["regel"] + "+schreibweise").lstrip("+")


def load_tagmap(path: str | None) -> dict[str, list[str]]:
    if not path:
        return {}
    with Path(path).expanduser().open(encoding="utf-8-sig") as fh:
        return {r["alt"]: [nfc(t.strip()) for t in r["neu"].split("|") if t.strip()]
                for r in csv.DictReader(fh, delimiter=";")}


def map_tags(tags: list[str], tagmap: dict[str, list[str]]) -> list[str]:
    out = []
    for t in tags:
        for n in tagmap.get(t, [nfc(t)]):
            if n not in out:
                out.append(n)
    return out


def cmd_tags_export(args) -> None:
    api = Api(args.url, get_token())
    counts = {t["name"]: t.get("document_count", 0) for t in api.paged("/api/tags/")}
    rest = collections.Counter()
    if args.plan:
        done = load_state(state_path(Path(args.plan).expanduser(), None))
        with Path(args.plan).expanduser().open(encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh, delimiter=";"):
                if r["aktion"] == "upload" and r["pfad"] not in done:
                    rest.update(t for t in r["tags"].split(" | ") if t)
    rows = []
    for name in sorted(set(counts) | set(rest), key=str.casefold):
        new, rule = suggest_tag(name)
        rows.append(dict(alt=name, anzahl=counts.get(name, 0), rest_import=rest.get(name, 0),
                         neu=" | ".join(new), regel=rule))
    unify_case(rows)
    out = Path(args.out).expanduser()
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=TAGMAP_FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    changed = [r for r in rows if r["neu"] != r["alt"]]
    print(f"{len(rows)} Tags, {len(changed)} mit Aenderungsvorschlag -> {out}")
    for rule, n in collections.Counter(r["regel"] for r in changed).most_common():
        print(f"  {n:4d}  {rule}")
    print("\nSpalte 'neu': mehrere Tags mit | trennen, leer = Tag entfernen, "
          "unveraendert = bleibt. Danach: tags apply")


def cmd_tags_apply(args) -> None:
    tagmap = load_tagmap(args.map)
    api = Api(args.url, get_token())
    existing = {t["name"]: t for t in api.paged("/api/tags/")}
    changes = [(old, new) for old, new in tagmap.items() if new != [old] and old in existing]
    print(f"{len(changes)} Tags werden umgestellt.")
    for old, new in changes:
        tid = existing[old]["id"]
        docs = [d["id"] for d in api.paged("/api/documents/", tags__id__all=tid, fields="id")]
        print(f"  {old!r:45} -> {new or '(entfernen)'}  ({len(docs)} Dok.)")
        if args.dry_run:
            continue
        keep = old in new  # "Tanken -> Tanken | Auto": alter Tag bleibt dran
        add = [api.ensure("tags", n) for n in new if n != old]
        for i in range(0, len(docs), 500):
            api.post_json("/api/documents/bulk_edit/", {
                "documents": docs[i:i + 500], "method": "modify_tags",
                "parameters": {"add_tags": add, "remove_tags": [] if keep else [tid]}})
        if not keep:
            # Tag selbst loeschen (entfernt ihn auch von evtl. Nachzueglern)
            # Erst loeschen, wenn die eigenen Bulk-Edits durch sind (Tag haengt an
            # keinem Dokument mehr). NICHT auf "alle offenen Tasks" warten: Tasks,
            # die beim Neustart von Redis verloren gingen, bleiben fuer immer "pending".
            deadline = time.time() + 300
            while docs and time.time() < deadline:
                if api.get(f"/api/tags/{tid}/").get("document_count", 0) == 0:
                    break
                time.sleep(3)
            else:
                if docs:
                    print(f"    Hinweis: {old!r} haengt nach 5 min noch an Dokumenten - "
                          f"wird trotzdem geloescht (neue Tags sind gesetzt)")
            api.request("DELETE", f"/api/tags/{tid}/")
    if args.dry_run:
        print("\n(Probelauf - nichts geaendert)")


# --------------------------------------------------------------------------
# Korrespondenten-Bereinigung
# --------------------------------------------------------------------------
CORRMAP_FIELDS = ["alt", "anzahl", "neu", "regel"]
# Feste Zuordnungen (Schluessel per _corr_key verglichen)
CORR_ALIASES = {
    "Deutsche Bahn": ["Bahn", "DB", "Deutsche Bahn Hamburg"],
    "Telekom": ["Deutsche Telekom", "Telkom"],
    "Amazon": ["Amazon.de", "Amazaon", "Amayon"],
    "Ergo": ["Ergo KV214026398"],
    "Deutsche Rentenversicherung": ["DRV", "DRV Bund", "Rente", "Rente Achim", "Rentenauskunft"],
    "Familienkasse": ["Familienkasse NRW", "Familienkasse Nordrhein-Westfalen"],
    "Bundesagentur für Arbeit": ["Bundesagentur", "Arbeitsamt", "Arbeitsamt Neuss"],
    "Uber": ["Über"],
}
CORR_ALIAS_PREFIX = {"KV214026398": "Ergo"}   # Ergo-Vertragsnummer
CORR_KEEP = {"Design 3000", "Bike24", "Kab24"}  # Zahlen gehoeren zum Namen
# Woerter, die auf einen Titel statt einen Absender hindeuten -> Korrespondent entfernen
RE_CORR_NONSENSE = re.compile(
    r"^(?:\d[\d.\s-]*$|abschlagszahlung|agbs?$|angebot|anschreiben|antrag|antwort|archive?$|"
    r"arbeitsunfähig|bescheinigung|bestätigung|bestellübersicht|einschreiben$|email|fax$|"
    r"fachunternehmer|fahrzeugschein|gehaltsabrechnung|grundbuchauszug|leasingvertrag|lieferschein|"
    r"lohnsteuerbescheini|meldung|nachhaken|online anhörung|personalausweis|rechnung|rezept$|"
    r"rückmeldung|rücksendung|schadensmeldung|schluss-rechnung|strafzettel|übergabeprotokoll|"
    r"umbuchung|using the phish|voucher|mietvertrag|tanken$|parken$|garage$|mobilfunk$|hotel$|"
    r"macbook|solar ?panel|susann abstand|stappens? |kv\d{6,}|inv usa|lh webitr|"
    r"\d{3} leasing)", re.I)
RE_CORR_SUFFIX = re.compile(
    r"\s+(?:\(.*\)|(?:nr\.?\s*)?[\d.\s/-]{4,}|anschreiben|nachtrag|nachfrage|storno|rechnung|"
    r"januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    r"q[1-4]|versicherungsschein|ihre bestellung)$|(?:\\.de|\\.com|\\.ch|-24)$", re.I)


def suggest_correspondents(counts: dict[str, int], score=None) -> list[dict]:
    """score(name) -> Zahl der Dokumente, deren Text den Namen enthaelt; entscheidet
    bei gleich haeufigen Tippvarianten, welche Schreibweise richtig ist."""
    names = sorted(counts, key=lambda n: (-counts[n], n.casefold()))
    rank = {n: i for i, n in enumerate(names)}
    key = {_corr_key(n): n for n in reversed(names)}          # haeufigste Schreibweise je Schluessel
    alias = {_corr_key(a): t for t, al in CORR_ALIASES.items() for a in al}
    sane = [n for n in names if not RE_CORR_NONSENSE.match(n)]
    big = [n for n in sane if counts[n] >= 3]
    digits = lambda x: re.sub(r"\D", "", x)

    def target(base: str, orig: str) -> tuple[str, str]:
        k = _corr_key(base)
        if k in alias:
            return alias[k], "alias"
        if any(k.startswith(_corr_key(p)) for p in CORR_ALIAS_PREFIX):
            return next(t for p, t in CORR_ALIAS_PREFIX.items() if k.startswith(_corr_key(p))), "alias"
        if k in key and key[k] != orig:
            return key[k], "schreibweise" if base == orig else "zusatz"
        # "Taxi Flughafen Muc" -> "Taxi", "VHV Frau Fuhrmann" -> "VHV"
        pre = [b for b in big if b != orig and len(b) >= 3
               and base.casefold().startswith(b.casefold() + " ")]
        if pre and counts[orig] < counts[max(pre, key=len)]:
            return max(pre, key=len), "präfix"
        if base != orig:
            return base, "zusatz"
        # Tippfehler: nur gegen haeufigere (oder gleich haeufige, alphabetisch fruehere) Namen,
        # Ziffern muessen gleich sein (KR-AR1993 != KR-AR1995)
        cands = [c for c in sane if rank[c] < rank[orig] and digits(c) == digits(orig)]
        m = difflib.get_close_matches(orig, cands, n=1, cutoff=0.86)
        if m:
            return m[0], "ähnlich"
        return orig, ""

    rows = []
    for n in names:
        if any(_corr_key(n).startswith(_corr_key(p)) for p in CORR_ALIAS_PREFIX):
            new, rule = target(n, n)
        elif RE_CORR_NONSENSE.match(n):
            new, rule = "", "kein absender"
        else:
            base = n
            if n not in CORR_KEEP:
                while (m := RE_CORR_SUFFIX.search(base)) and m.start() > 0:
                    base = base[:m.start()]
            new, rule = target(base, n)
        if new and nfc(new) != new:
            new = nfc(new)
        if new == nfc(n) and new != n:
            rule = "unicode"   # zerlegte Umlaute aus macOS-Dateinamen
        rows.append(dict(alt=n, anzahl=counts[n], neu=new, regel=rule))
    if score:
        byname = {r["alt"]: r for r in rows}
        for r in rows:
            t = byname.get(r["neu"])
            if r["regel"] == "ähnlich" and t and t["anzahl"] == r["anzahl"] and t["neu"] == t["alt"] \
                    and score(r["alt"]) > score(t["alt"]):
                t["neu"], t["regel"] = r["alt"], "ähnlich"
                r["neu"], r["regel"] = r["alt"], ""
    return rows


def cmd_corr_export(args) -> None:
    api = Api(args.url, get_token())
    counts = {c["name"]: c.get("document_count", 0) for c in api.paged("/api/correspondents/")}
    def score(name: str) -> int:
        try:
            q = '"' + name.replace('"', "") + '"'
            return api.get("/api/documents/", query=q, page_size=1, fields="id").get("count", 0)
        except RuntimeError:
            return 0
    rows = suggest_correspondents(counts, score)
    out = Path(args.out).expanduser()
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CORRMAP_FIELDS, delimiter=";")
        w.writeheader()
        w.writerows(rows)
    changed = [r for r in rows if r["neu"] != r["alt"]]
    print(f"{len(rows)} Korrespondenten, {len(changed)} mit Aenderungsvorschlag -> {out}")
    for rule, n in collections.Counter(r["regel"] for r in changed).most_common():
        print(f"  {n:4d}  {rule}")
    print("\nSpalte 'neu': Zielname (wird bei Bedarf angelegt), leer = Korrespondent vom Dokument "
          "entfernen, unveraendert = bleibt. Danach: korr apply")


def cmd_corr_apply(args) -> None:
    with Path(args.map).expanduser().open(encoding="utf-8-sig") as fh:
        cmap = {r["alt"]: nfc(r["neu"].strip()) for r in csv.DictReader(fh, delimiter=";")}

    def resolve(n: str) -> str:  # Ketten aufloesen: A -> B, B -> C
        for _ in range(10):
            nxt = cmap.get(n, n)
            if nxt == n or not nxt:
                return nxt
            n = nxt
        return n

    api = Api(args.url, get_token())
    existing = {c["name"]: c for c in api.paged("/api/correspondents/")}
    changes = [(o, resolve(o)) for o in cmap if o in existing and resolve(o) != o]
    print(f"{len(changes)} Korrespondenten werden umgestellt.")
    for old, new in changes:
        cid = existing[old]["id"]
        docs = [d["id"] for d in api.paged("/api/documents/", correspondent__id=cid, fields="id")]
        print(f"  {old!r:45} -> {new or '(entfernen)'}  ({len(docs)} Dok.)")
        if args.dry_run:
            continue
        target = api.ensure("correspondents", new) if new else None
        for i in range(0, len(docs), 500):
            api.post_json("/api/documents/bulk_edit/", {
                "documents": docs[i:i + 500], "method": "set_correspondent",
                "parameters": {"correspondent": target}})
        deadline = time.time() + 300
        while docs and time.time() < deadline:
            if api.get(f"/api/correspondents/{cid}/").get("document_count", 0) == 0:
                break
            time.sleep(3)
        api.request("DELETE", f"/api/correspondents/{cid}/")
    if args.dry_run:
        print("\n(Probelauf - nichts geaendert)")


def get_token() -> str:
    if tok := os.environ.get("PAPERLESS_TOKEN"):
        return tok
    try:
        return subprocess.run(
            ["security", "find-generic-password", "-s", "paperless-api", "-w"],
            check=True, capture_output=True, text=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        sys.exit("Kein API-Token: PAPERLESS_TOKEN setzen oder\n"
                 '  security add-generic-password -s paperless-api -a "$USER" -w')


class Api:
    def __init__(self, url: str, token: str):
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Token {token}", "Accept": "application/json"}
        self.cache: dict[tuple[str, str], int] = {}

    def request(self, method: str, path: str, body: bytes | None = None,
                content_type: str | None = None, retries: int = 4):
        url = path if path.startswith("http") else f"{self.url}{path}"
        headers = dict(self.headers)
        if content_type:
            headers["Content-Type"] = content_type
        for attempt in range(retries):
            req = urllib.request.Request(url, data=body, method=method, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    raw = resp.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:500]
                if e.code < 500 or attempt == retries - 1:
                    raise RuntimeError(f"{method} {path}: HTTP {e.code} {detail}") from None
            except urllib.error.URLError as e:
                if attempt == retries - 1:
                    raise RuntimeError(f"{method} {path}: {e.reason} (VPN/WLAN?)") from None
            time.sleep(2 ** attempt * 3)

    def get(self, path: str, **params):
        q = f"?{urllib.parse.urlencode(params)}" if params else ""
        return self.request("GET", path + q)

    def ensure(self, kind: str, name: str) -> int:
        """ID von Korrespondent/Tag holen, bei Bedarf anlegen."""
        key = (kind, name.casefold())
        if key in self.cache:
            return self.cache[key]
        res = self.get(f"/api/{kind}/", name__iexact=name)
        items = res["results"] if isinstance(res, dict) else res
        if items:
            # "UNterlagen" und "Unterlagen" koennen nebeneinander existieren
            exact = [i for i in items if i["name"] == name]
            oid = (exact or items)[0]["id"]
        else:
            # owner=null: fuer alle Benutzer sichtbar. Sonst gehoert der Tag dem
            # Token-Besitzer und erscheint bei der Familie nur als "Private".
            oid = self.request("POST", f"/api/{kind}/",
                               json.dumps({"name": name, "owner": None}).encode(),
                               "application/json")["id"]
            print(f"    + {kind[:-1]} angelegt: {name}")
        self.cache[key] = oid
        return oid

    def paged(self, path: str, **params):
        params.setdefault("page_size", 250)
        res = self.get(path, **params)
        while True:
            items = res["results"] if isinstance(res, dict) else res
            yield from items
            nxt = res.get("next") if isinstance(res, dict) else None
            if not nxt:
                return
            res = self.request("GET", nxt)

    def post_json(self, path: str, payload) -> object:
        return self.request("POST", path, json.dumps(payload).encode(), "application/json")

    def open_tasks(self) -> int:
        # Nur Tasks der letzten 2 Stunden: verwaiste "pending"-Tasks (Redis-
        # Neustart verliert die Warteschlange) wuerden sonst ewig blockieren.
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).isoformat()
        res = self.get("/api/tasks/", is_complete="false", page_size=1, date_created_after=since)
        return res.get("count", 0) if isinstance(res, dict) else len(res)

    def upload(self, path: Path, fields: list[tuple[str, str]]) -> str:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in fields:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        ext, stem = split_name(path)
        # Saubere Endung mitschicken (Altlasten wie "x.pdf 2" / ohne Endung)
        fname = f"{stem}{ext}".replace('"', "'")
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{fname}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n".encode() + path.read_bytes() + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode())
        res = self.request("POST", "/api/documents/post_document/", b"".join(parts),
                           f"multipart/form-data; boundary={boundary}")
        # 3.x: {"result":"OK","task_id":...}; aeltere Versionen: nackte UUID
        return res.get("task_id", "") if isinstance(res, dict) else str(res)


def state_path(plan: Path, given: str | None) -> Path:
    return Path(given).expanduser() if given else plan.with_suffix(".state.jsonl")


def load_state(path: Path) -> dict[str, dict]:
    state = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                state[rec["pfad"]] = rec
    return state


def cmd_upload(args) -> None:
    plan = Path(args.plan).expanduser()
    src = Path(args.src).expanduser().resolve()
    st_path = state_path(plan, args.state)
    done = load_state(st_path)
    with plan.open(encoding="utf-8-sig") as fh:
        rows = [r for r in csv.DictReader(fh, delimiter=";") if r["aktion"].strip().lower() == "upload"]
    todo = [r for r in rows if r["pfad"] not in done and (not args.only or r["pfad"].startswith(args.only))]
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(rows)} im Plan, {len(done)} bereits hochgeladen, {len(todo)} in diesem Lauf.")
    if args.dry_run:
        for r in todo[:30]:
            print(f"  {r['datum'] or '----------'}  {r['korrespondent'][:20]:20}  {r['pfad']}")
        return

    tagmap = load_tagmap(args.tagmap)
    api = Api(args.url, get_token())
    with st_path.open("a", encoding="utf-8") as state:
        for i, r in enumerate(todo, 1):
            path = src / r["pfad"]
            if not path.is_file():
                print(f"[{i}/{len(todo)}] FEHLT: {r['pfad']}")
                continue
            while (n := api.open_tasks()) >= args.max_queue:
                print(f"    Warteschlange {n} >= {args.max_queue}, warte ...", end="\r")
                time.sleep(10)
            fields = []
            if r["titel"].strip():
                fields.append(("title", r["titel"].strip()))
            if r["datum"].strip():
                fields.append(("created", r["datum"].strip()))
            if r["korrespondent"].strip():
                fields.append(("correspondent", str(api.ensure("correspondents", r["korrespondent"].strip()))))
            for tag in map_tags([t.strip() for t in r["tags"].split("|") if t.strip()], tagmap):
                fields.append(("tags", str(api.ensure("tags", tag))))
            rec = {"pfad": r["pfad"], "jahr_hinweis": r["jahr_hinweis"], "datum": r["datum"],
                   "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for attempt in range(31):
                try:
                    rec["task_id"] = api.upload(path, fields)
                    break
                except RuntimeError as e:
                    msg = str(e)
                    # Datei selbst abgelehnt (z.B. falscher Dateityp hinter .pdf):
                    # protokollieren, ueberspringen, beim naechsten Lauf nicht erneut
                    if re.search(r"HTTP 4(?!01|03)\d\d", msg):
                        rec.update(task_id="", abgelehnt=msg.split(": ", 1)[-1][:300])
                        print(f"[{i}/{len(todo)}] ABGELEHNT: {r['pfad']}\n      {rec['abgelehnt']}")
                        break
                    # Netz/Server weg (Schlaf, VPN, Pod-Neustart): bis 30 min warten
                    if attempt == 30:
                        raise
                    print(f"    {msg} - neuer Versuch in 60 s ({attempt + 1}/30)")
                    time.sleep(60)
            rec["zeit"] = dt.datetime.now().isoformat(timespec="seconds")
            state.write(json.dumps(rec, ensure_ascii=False) + "\n")
            state.flush()
            if rec["task_id"]:
                print(f"[{i}/{len(todo)}] {r['pfad']}")
    print(f"\nFertig. Ergebnis pruefen mit: {Path(sys.argv[0]).name} status {plan}")


def cmd_status(args) -> None:
    plan = Path(args.plan).expanduser()
    state = load_state(state_path(plan, args.state))
    if not state:
        sys.exit("Noch nichts hochgeladen.")
    api = Api(args.url, get_token())
    counts = collections.Counter()
    problems, year_mismatch = [], []
    for i, rec in enumerate(state.values(), 1):
        if rec.get("abgelehnt"):
            counts["beim Upload abgelehnt"] += 1
            problems.append((rec["pfad"], rec["abgelehnt"]))
            continue
        res = api.get("/api/tasks/", task_id=rec["task_id"])
        items = res["results"] if isinstance(res, dict) else res
        if not items:
            counts["unbekannt"] += 1
            continue
        t = items[0]
        # 3.x: status klein ("success"/"failure"), Ergebnis in result_data,
        # Dokument-IDs in related_document_ids; 2.x: GROSS, result, related_document
        status = str(t.get("status", "?")).upper()
        counts[status] += 1
        doc_ids = t.get("related_document_ids") or ([t["related_document"]] if t.get("related_document") else [])
        if status == "FAILURE":
            rd = t.get("result_data") or {}
            msg = rd.get("error_message") if isinstance(rd, dict) else None
            problems.append((rec["pfad"], (msg or t.get("result") or "")[:200]))
        elif status == "SUCCESS" and rec.get("jahr_hinweis") and not rec.get("datum") and doc_ids:
            doc = api.get(f"/api/documents/{doc_ids[0]}/")
            created = str(doc.get("created", ""))[:4]
            if created and created != rec["jahr_hinweis"]:
                year_mismatch.append((rec["pfad"], doc["id"], doc.get("created")))
        if i % 200 == 0:
            print(f"  ... {i}/{len(state)}", end="\r")
    print("\nTask-Status:")
    for k, v in counts.most_common():
        print(f"  {v:6d}  {k}")
    if problems:
        print(f"\nFehlgeschlagen ({len(problems)}; 'duplicate' = schon vorhanden, unkritisch):")
        for p, msg in problems:
            print(f"  {p}\n      {msg}")
    if year_mismatch:
        print(f"\nDatum aus dem Inhalt passt nicht zum Jahresordner ({len(year_mismatch)}):")
        for p, did, created in year_mismatch:
            print(f"  {created}  {args.url.rstrip('/')}/documents/{did}/details  {p}")


def cmd_inbox(args) -> None:
    """Scan-Eingang (z.B. ~/SnapScan) abarbeiten - fuer launchd gedacht.

    Nur Dateien direkt im Ordner; erfolgreich hochgeladene wandern nach
    <inbox>/hochgeladen/, nicht unterstuetzte nach <inbox>/nicht-unterstuetzt/.
    Ist paperless nicht erreichbar (unterwegs ohne VPN), bleibt alles liegen
    und geht beim naechsten Lauf raus.
    """
    inbox = Path(args.inbox).expanduser()
    done_dir, bad_dir = inbox / "hochgeladen", inbox / "nicht-unterstuetzt"
    files = sorted(p for p in inbox.iterdir()
                   if p.is_file() and not p.name.startswith((".", "~$")))
    # Noch in Arbeit (ScanSnap schreibt gerade)? -> naechster Lauf
    now = time.time()
    files = [p for p in files if now - p.stat().st_mtime > args.settle]
    if not files:
        return
    api = Api(args.url, get_token())
    try:
        api.get("/api/tags/", page_size=1)
    except RuntimeError as e:
        print(f"{dt.datetime.now():%F %T} paperless nicht erreichbar, spaeter erneut: {e}")
        return
    for path in files:
        ext, stem = split_name(path)
        if ext not in SUPPORTED:
            bad_dir.mkdir(exist_ok=True)
            path.rename(bad_dir / path.name)
            print(f"{dt.datetime.now():%F %T} nicht unterstuetzt: {path.name}")
            continue
        info = parse_name(stem)
        fields = []
        if info["titel"]:
            fields.append(("title", info["titel"]))
        if info["datum"]:
            fields.append(("created", info["datum"].isoformat()))
        if info["korrespondent"]:
            fields.append(("correspondent", str(api.ensure("correspondents", info["korrespondent"]))))
        for tag in args.tag:
            fields.append(("tags", str(api.ensure("tags", tag))))
        try:
            task = api.upload(path, fields)
        except RuntimeError as e:
            print(f"{dt.datetime.now():%F %T} FEHLER {path.name}: {e}")
            continue
        done_dir.mkdir(exist_ok=True)
        target = done_dir / path.name
        if target.exists():
            target = done_dir / f"{path.stem} ({int(now)}){path.suffix}"
        path.rename(target)
        print(f"{dt.datetime.now():%F %T} hochgeladen: {path.name} (Task {task})")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default=DEFAULT_URL)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("plan", help="Quelle einlesen, CSV erzeugen")
    p.add_argument("src")
    p.add_argument("--out", default="paperless-plan.csv")
    p.add_argument("--import-tag", default="Altbestand", help="zusaetzlicher Tag ('' = keiner)")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("upload", help="CSV hochladen")
    p.add_argument("plan")
    p.add_argument("--src", required=True, help="dieselbe Quelle wie beim plan")
    p.add_argument("--only", help="nur Pfade mit diesem Praefix, z.B. 'Abrechnungen/'")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--max-queue", type=int, default=8, help="max. offene paperless-Tasks")
    p.add_argument("--state", help="State-Datei (Default: <plan>.state.jsonl)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--tagmap", help="Tag-Zuordnung aus 'tags export' (alt -> neu) anwenden")
    p.set_defaults(func=cmd_upload)

    p = sub.add_parser("status", help="Ergebnis der Uploads pruefen")
    p.add_argument("plan")
    p.add_argument("--state")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("tags", help="Tags bereinigen (export -> CSV pruefen -> apply)")
    tsub = p.add_subparsers(dest="tagcmd", required=True)
    t = tsub.add_parser("export", help="Tag-Zuordnung mit Vorschlaegen als CSV")
    t.add_argument("--out", default="paperless-tagmap.csv")
    t.add_argument("--plan", help="Import-Plan: Tags der noch offenen Uploads mit aufnehmen")
    t.set_defaults(func=cmd_tags_export)
    t = tsub.add_parser("apply", help="Zuordnung auf paperless anwenden")
    t.add_argument("map")
    t.add_argument("--dry-run", action="store_true")
    t.set_defaults(func=cmd_tags_apply)

    p = sub.add_parser("korr", help="Korrespondenten bereinigen (export -> CSV pruefen -> apply)")
    ksub = p.add_subparsers(dest="korrcmd", required=True)
    k = ksub.add_parser("export", help="Zuordnung mit Vorschlaegen als CSV")
    k.add_argument("--out", default="paperless-korrmap.csv")
    k.set_defaults(func=cmd_corr_export)
    k = ksub.add_parser("apply", help="Zuordnung auf paperless anwenden")
    k.add_argument("map")
    k.add_argument("--dry-run", action="store_true")
    k.set_defaults(func=cmd_corr_apply)

    p = sub.add_parser("inbox", help="Scan-Eingang hochladen (launchd)")
    p.add_argument("inbox")
    p.add_argument("--tag", action="append", default=[], help="Tag fuer alle Uploads (mehrfach)")
    p.add_argument("--settle", type=int, default=20, help="Sekunden ohne Aenderung, bevor hochgeladen wird")
    p.set_defaults(func=cmd_inbox)

    args = ap.parse_args()
    try:
        args.func(args)
    except RuntimeError as e:
        sys.exit(f"FEHLER: {e}")
    except KeyboardInterrupt:
        sys.exit("\nAbgebrochen - erneut starten setzt fort.")


if __name__ == "__main__":
    main()
