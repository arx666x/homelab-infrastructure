#!/usr/bin/env python3
"""SplashID-CSV-Export -> Bitwarden/Vaultwarden-CSV-Import.

Gedacht fuer den einmaligen Umzug (docs/vaultwarden-deployment.md, Abschnitt
"Migration SplashID"). Laeuft lokal, schreibt nichts ins Netz.

WICHTIG - Formatannahme: Das Skript erwartet einen CSV-Export MIT
Spaltenueberschriften wie "Type", "Description"/"Name", "User Name",
"Password", "URL", "Category", "Notes" (+ weitere Spalten, die als
benutzerdefinierte Felder erhalten bleiben). Ein SplashID-Pro-9-Export mit
je drei Spalten pro Feld (Wert, Label, Typ) hat ein anderes Layout - dafuer
ist SplashWarden (https://github.com/ckran/SplashWarden, getestet mit
SplashID Pro 9.3.20) gedacht. Erst mit --dry-run pruefen, welche Spalten
erkannt werden.

Sicherheit: Ein- und Ausgabedatei enthalten alle Passwoerter im Klartext.
Die Ausgabe wird mit Modus 0600 angelegt; beide Dateien nach dem Import
endgueltig loeschen. Das Skript gibt nie Feldwerte aus, nur Zaehler und
Spaltennamen.

Beispiele:
  python3 -I scripts/splashid-to-bitwarden.py splashid_export.csv --dry-run
  python3 -I scripts/splashid-to-bitwarden.py splashid_export.csv -o bitwarden_import.csv
"""
import argparse
import csv
import os
import sys

BW_HEADERS = [
    "folder", "favorite", "type", "name", "notes", "fields",
    "reprompt", "login_uri", "login_username", "login_password", "login_totp",
]

# Explizite Spaltenlabels (kleingeschrieben). Positionsfelder ("field 1..3")
# werden nur bei Web-/Login-Eintraegen als Benutzername/Passwort/URL gelesen -
# bei Kreditkarten & Co. waeren das sonst Kartennummer/Ablaufdatum.
LBL_TYPE = ["type", "record type", "typ"]
LBL_NAME = ["description", "name", "title", "beschreibung", "titel"]
LBL_USER = ["user name", "username", "login", "benutzername", "user id", "userid"]
LBL_PASS = ["password", "passwort", "pin"]
LBL_URL = ["url", "website", "web site", "address"]
LBL_CAT = ["category", "folder", "kategorie", "ordner"]
LBL_NOTE = ["notes", "note", "notizen", "notiz"]


def read_text(path, forced):
    """Datei dekodieren: UTF-8 (mit/ohne BOM), sonst cp1252, sonst MacRoman."""
    raw = open(path, "rb").read()
    candidates = [forced] if forced else ["utf-8-sig", "cp1252", "mac_roman"]
    for enc in candidates:
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    sys.exit("Fehler: Datei laesst sich mit keiner Kodierung lesen (--encoding angeben).")


def pick(row, names):
    for n in names:
        for k in row:
            if k and k.strip().lower() == n:
                return k
    return None


def convert(text):
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(text.splitlines(), dialect=dialect)
    if not reader.fieldnames:
        sys.exit("Fehler: keine Spaltenueberschriften gefunden.")

    out, stats = [], {"login": 0, "note": 0, "ohne_name": 0, "ohne_passwort": 0}
    mapped_cols = set()
    for row in reader:
        k_type = pick(row, LBL_TYPE)
        rec_type = (row.get(k_type) or "").strip() if k_type else ""
        loginish = any(w in rec_type.lower() for w in ("web", "login", "anmeld"))

        k_name = pick(row, LBL_NAME)
        k_user = pick(row, LBL_USER) or (pick(row, ["field 1"]) if loginish else None)
        k_pass = pick(row, LBL_PASS) or (pick(row, ["field 2"]) if loginish else None)
        k_url = pick(row, LBL_URL) or (pick(row, ["field 3"]) if loginish else None)
        k_cat = pick(row, LBL_CAT)
        k_note = pick(row, LBL_NOTE)
        keys = {k for k in (k_type, k_name, k_user, k_pass, k_url, k_cat, k_note) if k}
        mapped_cols |= keys

        def val(k):
            return (row.get(k) or "").strip() if k else ""

        name, user, pw, url = val(k_name), val(k_user), val(k_pass), val(k_url)
        extra = [f"{k.strip()}: {v.strip()}" for k, v in row.items()
                 if k and k not in keys and isinstance(v, str) and v.strip()]

        kind = "login" if (user or pw or url) else "note"
        if not name:
            stats["ohne_name"] += 1
            name = url or user or rec_type or "Importierter SplashID-Eintrag"
        if kind == "login" and not pw:
            stats["ohne_passwort"] += 1
        stats[kind] += 1

        out.append({
            "folder": val(k_cat) or rec_type,
            "favorite": "",
            "type": kind,
            "name": name,
            "notes": val(k_note),
            "fields": "\n".join(extra),
            "reprompt": "0",
            "login_uri": url,
            "login_username": user,
            "login_password": pw,
            "login_totp": "",
        })
    return out, stats, reader.fieldnames, mapped_cols


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input", help="SplashID-CSV-Export")
    ap.add_argument("-o", "--output", default="bitwarden_import.csv")
    ap.add_argument("--encoding", help="Kodierung erzwingen (z. B. utf-8-sig, cp1252, mac_roman)")
    ap.add_argument("--dry-run", action="store_true", help="nur pruefen, nichts schreiben")
    args = ap.parse_args()

    text, enc = read_text(args.input, args.encoding)
    rows, stats, cols, mapped = convert(text)

    # Nur Zeichen, keine Werte: hilft, falsche Kodierung (Umlaute!) zu erkennen.
    odd = "".join(sorted({c for c in text if ord(c) > 127}))
    print(f"Kodierung:        {enc}")
    print(f"Nicht-ASCII:      {odd or '(keine)'}  <- Umlaute korrekt? Sonst --encoding setzen")
    print(f"Spalten:          {', '.join(c for c in cols if c)}")
    print(f"Erkannt/gemappt:  {', '.join(c for c in cols if c in mapped) or '(keine!)'}")
    print(f"Eintraege:        {len(rows)} (login: {stats['login']}, notiz: {stats['note']})")
    print(f"Ohne Namen:       {stats['ohne_name']}   Logins ohne Passwort: {stats['ohne_passwort']}")
    if not mapped:
        print("WARNUNG: keine bekannte Spalte erkannt - anderes Exportformat? (SplashWarden pruefen)")

    if args.dry_run:
        print("Dry-Run: nichts geschrieben.")
        return
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=BW_HEADERS)
        w.writeheader()
        w.writerows(rows)
    print(f"Geschrieben:      {args.output} (Modus 0600) - nach dem Import endgueltig loeschen!")


if __name__ == "__main__":
    main()
