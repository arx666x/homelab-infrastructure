# paperless-ngx – Dokumentenarchiv

Stand: 2026-12-17 · paperless-ngx **3.6.2** · Manifeste: `gitops/config/paperless/` · App: `gitops/apps/paperless.yaml`

## 1. Ziel und Entscheidungen

Ersetzt die Ablage „ScanSnap → Cryptomator-Tresor auf iCloud“, bei der Suchen und Finden nicht funktioniert und
der Zugriff für die Familie umständlich ist.

| Entscheidung | Begründung |
|---|---|
| **Eigene PostgreSQL-18-Instanz** (Muster Vaultwarden) statt SQLite | Webserver, Consumer und Worker schreiben parallel; beim Massenimport droht bei SQLite `database is locked`. Eigener Blast-Radius, eigener `pg_dump`. |
| **Nur intern** (`paperless.reckeweg.io`, LAN/WireGuard), **nicht** über den Hetzner-VPS | Seit 3.0 verschlüsselt paperless nichts mehr selbst. Vor dem Klartext-Archiv stünde nur ein Django-Login. |
| Bequemlichkeit über **WireGuard On-Demand** + **Mail-Eingang** | Lesen/Suchen: Der VPN-Tunnel startet automatisch außerhalb des Heim-WLANs. Einliefern: Foto per Mail an ein Beleg-Postfach in Stalwart, ganz ohne VPN. |
| Upload über die **API** statt Consume-Ordner | Datum, Korrespondent, Titel und Tags aus Ordner/Dateiname werden direkt mitgegeben. Kein Netz-Mount vom Mac nötig; ohne Netz bleibt die Datei einfach liegen. |
| Backup: **document_exporter** + **restic** → Hetzner Storage Box | Der Export ist versions- und DB-unabhängig wiederherstellbar. restic verschlüsselt clientseitig (AES-256). Dropbox Basic (2 GB) ist zu klein, und iCloud ist unter Linux nicht zuverlässig nutzbar. |

## 2. Architektur

```
Mac  ~/SnapScan ──launchd──> paperless_import.py inbox ──┐
Altbestand (Cryptomator) ──> paperless_import.py upload ─┤ HTTPS /api (LAN/WireGuard)
iPhone/iPad: Swift Paperless ────────────────────────────┤
                                                         v
Traefik (websecure, intern) ──> paperless (Deployment, amd64)
                                   ├─ paperless-postgresql (StatefulSet, PG 18)
                                   ├─ paperless-redis (Valkey, ohne Persistenz)
                                   └─ IMAP-Abruf belege@reckeweg.io (Stalwart) alle 10 min
Backups:
  01:30 paperless-backup   export -> PVC paperless-export  ->  restic -> Storage Box (offsite)
  02:20 paperless-pgdump   pg_dump -Fc, 14 Tage
  03:00 Longhorn           alle PVCs -> DiskStation (bestehende RecurringJobs)
```

| PVC | Größe | Inhalt |
|---|---|---|
| `paperless-media` | 30Gi | Originale + Archiv-PDFs (lesbar abgelegt: `Jahr/Korrespondent/Datum Titel.pdf`) |
| `paperless-data` | 5Gi | Suchindex, Klassifikator, Logs |
| `paperless-export` | 30Gi | nächtlicher Export (Quelle fürs Offsite-Backup) |
| `data-paperless-postgresql-0` | 5Gi | Datenbank |
| `paperless-pgdump` | 1Gi | DB-Dumps |

Optional: Wer die Daten auch im Cluster verschlüsselt haben will, legt die PVCs mit einer verschlüsselten
Longhorn-StorageClass an (LUKS, `encrypted: "true"`). Das geht nur bei der Neuanlage und ist derzeit nicht umgesetzt.

## 3. Ausrollen

1. **Pi-hole-Eintrag** (nur per Playbook):

   ```bash
   cd ansible
   ansible-playbook -i inventory/hosts.ini playbooks/add-dns-entry.yml \
     -e dns_host=paperless.reckeweg.io -e dns_ip=192.168.20.100
   cd ..
   ```

2. **Secret versiegeln.** DB-Passwort und SECRET_KEY werden generiert, Admin-Name und -Passwort fragt das Skript ab:

   ```bash
   ./gitops/sealed-secrets/seal-all-secrets.sh paperless
   ```

   Admin-Passwort in Vaultwarden ablegen.

3. **Committen, pushen** (Gitea + GitHub), danach `root-infrastructure` refreshen:

   ```bash
   git add gitops/config/paperless gitops/apps/paperless.yaml
   git commit -m "feat(paperless): sealed secret"
   git push origin main          # origin hat zwei Push-URLs: Gitea + GitHub
   ```

4. **Prüfen:**

   ```bash
   kubectl get pods,pvc,certificate -n paperless
   kubectl logs -n paperless deploy/paperless | tail -30
   curl -sI https://paperless.reckeweg.io/
   ```

5. **In der Weboberfläche:** Benutzer, Gruppe und Rechte einrichten (siehe 3a), dann unter
   *Mein Profil* einen API-Token für die Mac-Skripte erzeugen (siehe 5.).

### 3a. Berechtigungen

paperless kennt zwei Ebenen. **Globale Rechte** legen fest, welche Bereiche jemand benutzen darf. **Objektrechte**
legen fest, welche einzelnen Dokumente und Tags jemand sieht: Besitzer plus „Ansehen“/„Bearbeiten“ für
Benutzer oder Gruppen. Ein Objekt ohne Besitzer sehen alle.

| Konto | Einstellung |
|---|---|
| Admin (aus dem Secret) | Superuser, nur für Notfälle |
| Achim | Superuser (sieht alles, verwaltet Mail-Regeln und Workflows) **oder** normales Mitglied von `Familie` plus Mail/Workflow/Benutzer |
| Susann | nur Mitglied von `Familie`, kein Superuser, kein Admin |

Globale Rechte der Gruppe `Familie`:

| Bereich | Rechte |
|---|---|
| Document, Tag, Correspondent, DocumentType, StoragePath, CustomField, Note, SavedView | Ansehen, Hinzufügen, Ändern, Löschen |
| ShareLink | Ansehen, Hinzufügen, Löschen |
| UISettings | Ansehen, Hinzufügen, Ändern (**Pflicht**, ohne „Ansehen“ funktioniert die Weboberfläche nicht) |
| PaperlessTask | Ansehen, Ändern (sieht und quittiert den Status der eigenen Uploads) |
| GlobalStatistics | Ansehen (Zahlen auf dem Dashboard) |
| MailAccount, MailRule, Workflow, User, Group, AppConfig, SystemMonitoring | **nichts** (nur Achim) |

Damit Dokumente bei allen landen, egal über welchen Weg sie kommen (Weboberfläche, App, Mail, Mac-Skript),
gibt es **einen Workflow**:

- *Arbeitsabläufe → Hinzufügen*, Name „Familie darf alles“, Sortierreihenfolge `0`
- Auslöser: **Dokument hinzugefügt**, keine Filter. Bei diesem Auslöser gibt es keinen Quellen-Filter; den
  bietet nur „Verarbeitung gestartet“. Ohne Filter greift er für jedes neue Dokument, egal woher es kommt.
- Aktion: **Zuweisung** → *Bearbeitungsrechte erteilen: Gruppe `Familie`* (schließt Ansehen ein)
- Bereits vorhandene Dokumente: in der Dokumentliste alle auswählen → *Berechtigungen* → Gruppe `Familie`
  bearbeiten lassen.

Zusätzlich setzt jeder Benutzer unter *Einstellungen → Berechtigungen* als Standard „Bearbeiten: Gruppe Familie“.
Das gilt für Tags, Korrespondenten usw., die man in der Weboberfläche neu anlegt. Das Import-Skript legt Tags und
Korrespondenten **ohne Besitzer** an, die sehen also ohnehin alle.

## 4. Zugriff

### iPhone / iPad

- **Swift Paperless** (App Store, Open Source): Suche, Dokumentansicht, Scannen mit der Kamera, Teilen-Erweiterung.
  Server `https://paperless.reckeweg.io`, Anmeldung mit Benutzer/Passwort.
- **WireGuard On-Demand:** In der WireGuard-App im Tunnel *On-Demand aktivieren* einschalten:
  *WLAN → außer SSIDs: \<Heim-WLAN\>* und *Mobilfunk* aktivieren. AllowedIPs nur die internen Netze (Split-Tunnel).
  Damit muss niemand mehr an das VPN denken.

### Mail-Eingang (ohne VPN)

1. In Stalwart ein Konto `belege@reckeweg.io` anlegen (Passwort → Vaultwarden).
2. paperless → *E-Mail → Konto hinzufügen*: IMAP-Server `mail.reckeweg.io`, Port 993, SSL.
   Der Weg läuft über den VPS. Stalwart hat keinen internen IMAP-Service-Port, und das Zertifikat lautet auf `mail.reckeweg.io`.
3. *Regel hinzufügen*, **eine Regel pro Absender** (`achim@reckeweg.io`, `susann@reckeweg.io`):
   Ordner `INBOX`, Feld *Von* = Absenderadresse (nicht `belege@`!), maximales Alter 30 Tage,
   Anhänge verarbeiten, **inklusive Inline-Anhänge** (seit 2026-12-20). Apple Mail/iOS markiert PDFs in weitergeleiteten
   Mails oft als `inline`; mit „nur Anhänge“ ignoriert paperless sie ohne Log-Meldung.
   - Aktion „Als gelesen markieren“ sucht nur **ungelesene** Mails (`UNSEEN`). Wer das Postfach in einem
     Mail-Programm öffnet, macht Belege damit unsichtbar. Deshalb seit 2026-12-19 eingestellt: „Markieren“ (Flag, sucht `UNFLAGGED`).
   - „Verschieben nach `Verarbeitet`“ geht nur, wenn der Ordner im Stalwart-Postfach existiert.
     Fehlt er, bricht die Regel ab („Folder … does not exist“).
   - Stalwarts Spamfilter legt Belege von Gmail (Foto, kaum Text) teils in `Junk Mail` ab. Deshalb gibt es
     seit 2026-12-20 zusätzlich die Regel „Import Spam-Ordner (alle Absender)“: Ordner `Junk Mail`, *Von* = `reckeweg`
     (IMAP-`FROM` sucht Teilstrings, deckt also alle vier Adressen ab), An = `belege@reckeweg.io`, Aktion „Markieren“.
   - Im Log heißt „Processed 1 matching mail(s)“ ohne anschließenden Consume-Task: Die Mail wurde gefunden und markiert,
     hatte aber keinen verwertbaren Anhang (z. B. nur Inline-Bild bei „nur Anhänge“ oder ein nicht unterstütztes Format).
4. Unterwegs dann: Foto des Belegs → Teilen → Mail an `belege@…`, **von einer der Adressen aus der Regel**.

Diagnose ohne Pod-Zugriff: Das Mail-Log steht per API bereit (Debug-Level, zeigt die IMAP-Suchkriterien):

```bash
curl -s -H "Authorization: Token $(security find-generic-password -s paperless-api -w)" \
  https://paperless.reckeweg.io/api/logs/mail/ | python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)[-30:]))'
```

Anleitungen für die Familie (Suchen, Belege erfassen) stehen im Wiki MyHomeIsMyCastle unter *Dokumente*.

## 5. Mac: Scan-Eingang und Altbestand

Beide Wege nutzen `scripts/paperless/paperless_import.py` (nur Python-Standardbibliothek). Token einmalig in den
Schlüsselbund legen:

```bash
security add-generic-password -s paperless-api -a "$USER" -w
```

### Erkennung von Ordnern und Dateinamen

| Dateiname | Ergebnis |
|---|---|
| `2026.05.17 - Allianz - Beitragsrechnung KFZ.pdf` | Datum, Korrespondent `Allianz`, Titel |
| `2026.05.17 - Arztbrief.pdf` | Datum, Titel |
| `20231105_123456.pdf` | Datum (ScanSnap-Standard), Titel = Dateiname |
| `Rechnung 17.05.2024 Telekom.pdf`, `Kontoauszug 2023-11-30.pdf` | Datum, Rest als Titel |
| `Brutto-Netto-Abrechnung 2026 05 Mai.pdf` | 01.05.2026 (nur Monat bekannt), Titel unverändert |
| nur im Jahresordner `…/2026/…` | kein Datum; paperless liest es aus dem Inhalt, `status` prüft das Jahr |

Jeder Ordnername wird zum Tag, außer reinen Zahlen (Jahre, Monate). Dazu kommt `Altbestand`.
`…/Abrechnungen/Gehaltsabrechnungen Achim/2026/x.pdf` → Tags `Abrechnungen`, `Gehaltsabrechnungen Achim`, `Altbestand`.

### Tags bereinigen (nach dem Import)

Ordnernamen ergeben zunächst zusammengesetzte Tags (`Gehaltsabrechnungen Achim`, `Steuer 2019`, `01 - Januar` /
`01 Januar` / `07 - July` …). Bereinigung ohne Neuimport:

```bash
./scripts/paperless/paperless_import.py tags export --plan ~/paperless-plan.csv --out ~/paperless-tagmap.csv
# CSV in Numbers prüfen: Spalte "neu" (mehrere mit |, leer = Tag entfernen)
./scripts/paperless/paperless_import.py tags apply ~/paperless-tagmap.csv --dry-run
./scripts/paperless/paperless_import.py tags apply ~/paperless-tagmap.csv
```

Vorschlagsregeln (Entscheidungen vom 18.12.):
- Personen werden herausgelöst: `Gehaltsabrechnungen Achim` → `Gehaltsabrechnungen` + `Achim`
  (Liste `PERSONS` im Skript).
- Steuer: `Steuer 2019` → `Steuer` + `Steuerjahr 2019`. Das Steuerjahr kann vom Belegdatum abweichen.
- Monate: alle Schreibweisen → `Januar` … `Dezember`; Bereiche (`01 Jan-Feb`) → beide Monate.
- Jahres-Präfixe von Projekten fallen weg (`2022 - Bad` → `Bad`). Das Jahr steckt im Dokumentdatum.
- Groß-/Kleinschreibungsvarianten werden vereinheitlicht (`UNterlagen` → `Unterlagen`).
- `Altbestand` bleibt.

Suche nach Zeitraum über das Dokumentdatum, z. B. `tag:rechnungen created:2026-01` (alle Rechnungen
Januar 2026), oder mit Monats-Tag `tag:rechnungen,januar created:2026`.
Für spätere Importe dieselbe Zuordnung direkt anwenden: `upload … --tagmap ~/paperless-tagmap.csv`.

Der Zyklus lässt sich beliebig oft wiederholen: `tags export` liest immer den aktuellen Stand. Behält eine Zeile
den alten Tag (`Tanken` → `Tanken | Auto`), bleibt er am Dokument und es werden nur Tags ergänzt. Tags mit
zerlegten Umlauten aus macOS-Dateinamen (NFD, z. B. `03 - März`, doppeltes `Küche`) schlägt `export`
mit Regel `unicode` zur Zusammenführung vor.

### Korrespondenten bereinigen

Aus Dateinamen (`Datum - Vendor - Titel`) entstehen viele Schein-Korrespondenten: Titelteile
(`Abschlagszahlung 03`), Zusätze (`Telekom November`, `Taxi Flughafen Muc`) und Tippfehler (`Amazaon`).
Gleicher Ablauf wie bei den Tags:

```bash
./scripts/paperless/paperless_import.py korr export --out ~/paperless-korrmap.csv
# CSV prüfen: Spalte "neu" = Zielname, leer = Korrespondent entfernen
./scripts/paperless/paperless_import.py korr apply ~/paperless-korrmap.csv --dry-run
./scripts/paperless/paperless_import.py korr apply ~/paperless-korrmap.csv
```

Regeln: `alias` (feste Liste `CORR_ALIASES`, z. B. Bahn/DB → Deutsche Bahn), `zusatz` (Nummern, Monate,
„Anschreiben“ … abschneiden), `präfix` (→ häufiger Korrespondent, mit dem der Name beginnt), `ähnlich`
(Tippfehler; bei Gleichstand entscheidet, welche Schreibweise öfter im Dokumenttext steht), `unicode`
(macOS-Umlaute), `kein absender` (Titel statt Absender). Ketten (A → B → C) löst `apply` auf.

### Steuerunterlagen

`Steuer/Unterlagen/<Jahr>/…` enthält im Tresor Kopien von Dokumenten, deren Original anderswo liegt. In paperless
gibt es dafür keine zweite Ablage. Die Steuerzuordnung wird zum Tag **`Steuer <Jahr>`** am Original:

- `plan` bildet über jede Datei eine SHA-256-Prüfsumme. Inhaltsgleiche Dateien werden nur einmal hochgeladen,
  bevorzugt das Original außerhalb von `Steuer/`. Es erhält die Tags aller Fundorte, also z. B. `Steuer 2024`.
  Die Kopien stehen mit `aktion=duplikat` in der CSV.
- Maßgeblich ist das Steuerjahr aus dem Ordner, nicht das Belegdatum: Eine Rechnung von 2023 in
  `Steuer/Unterlagen/2024` bekommt `Steuer 2024`.
- Steuer-Dateien mit gleichnamigem, aber inhaltlich anderem Gegenstück (z. B. neu gescannt) werden hochgeladen und
  in `grund` markiert. Nach dem Import kurz durchsehen und das schlechtere Exemplar löschen.
- Andere Steuerordner (Bescheide, Lohnsteuerbescheinigungen …) behalten ihre normalen Ordner-Tags.

**Künftig:** Nichts mehr kopieren, sondern dem Dokument in paperless den Tag `Steuer 2026` geben (geht auch in der
App). Zur Steuererklärung nach dem Tag filtern → alle auswählen → *Herunterladen* (ZIP). Pro Jahr lohnt sich eine
gespeicherte Ansicht auf der Startseite.

### Laufender Betrieb: ~/SnapScan

ScanSnap Home speichert weiter nach `~/SnapScan`. Der launchd-Agent lädt neue Dateien hoch und verschiebt sie
nach `~/SnapScan/hochgeladen/`. Ohne Verbindung (unterwegs, kein VPN) bleiben sie liegen und gehen beim nächsten Lauf raus.

```bash
./scripts/paperless/install-scansnap-agent.sh            # Default ~/SnapScan
tail -f ~/Library/Logs/paperless-scansnap.log
./scripts/paperless/install-scansnap-agent.sh --uninstall
```

Achtung: Die Dateien, die bereits in `~/SnapScan` liegen, werden beim ersten Lauf hochgeladen. Dokumente,
die schon im Tresor stehen, lehnt paperless als Duplikat ab (gleiche Prüfsumme).

### Migration des Altbestands

1. **Lokal kopieren, nicht nach `~/SnapScan`.** Tresor entsperren und den Inhalt in einen eigenen Ordner
   kopieren, Struktur inklusive (z. B. `~/Dokumentenarchiv-Import`). Das spart Zeit: Allein das Auflisten über
   Cryptomator/iCloud dauert ca. 16 Minuten, beim Upload werden die vollen 4 GB gelesen. `~/SnapScan` ist
   ungeeignet, weil `inbox` nur die oberste Ebene liest, keine Ordner-Tags vergibt und ohne Durchsicht der
   CSV sofort hochlädt.

   ```bash
   rsync -a --exclude='.DS_Store' /Volumes/NB9rCeOrPE_T/ ~/Dokumentenarchiv-Import/
   ```

   Die Kopie liegt unverschlüsselt auf der Mac-Platte (FileVault). Nach Abschluss der Migration wieder löschen.
2. **Plan erzeugen** und durchsehen (CSV mit Semikolon, öffnet sich direkt in Numbers/Excel):

   ```bash
   ./scripts/paperless/paperless_import.py plan ~/Dokumentenarchiv-Import --out ~/paperless-plan.csv
   ```

   Die Zusammenfassung zeigt übersprungene Dateitypen, Datumsquellen, Korrespondenten und Tags.
   Schreibvarianten von Korrespondenten (`iC Consult`/`icConsult`, `VMWare`/`VMware`) führt das Skript selbst
   zusammen (häufigste Schreibweise, Ausnahmen in `PREFERRED_CORRESPONDENTS`). Die Dateien im Tresor bleiben
   unverändert. In der CSV kannst du weitere Namen anpassen, `aktion` auf `skip` setzen und Daten nachtragen.
   Die Spalte `grund` markiert Widersprüche zwischen Jahr im Dateinamen und Jahresordner.
3. **Testlauf mit 50 Dokumenten**, dann in der Weboberfläche Dokumenttypen, Korrespondenten und automatische
   Zuordnung einrichten:

   ```bash
   ./scripts/paperless/paperless_import.py upload ~/paperless-plan.csv --src ~/Dokumentenarchiv-Import --limit 50
   ./scripts/paperless/paperless_import.py status ~/paperless-plan.csv
   ```

4. **Etappenweise weiter**, z. B. Ordner für Ordner (`--only "Abrechnungen/"`). Der Upload lässt sich unterbrechen und
   neu starten (State-Datei `~/paperless-plan.state.jsonl`) und wartet, solange mehr als 8 paperless-Tasks offen sind.
5. **Abschluss:** `status` muss nur noch `SUCCESS` und erklärbare Duplikate zeigen. Danach den Tresor unverändert als
   Archiv behalten und nicht mehr beschreiben. Den Tag `Altbestand` nach der Durchsicht nach Belieben entfernen.

## 6. Backup und Restore

| Ebene | Was | Wo | Verschlüsselt |
|---|---|---|---|
| Export | Originale, Archiv-PDFs, `manifest.json` | PVC `paperless-export` | nein (im Cluster) |
| Longhorn | alle PVCs | DiskStation | wie die bestehenden Longhorn-Backups |
| pg_dump | DB | PVC `paperless-pgdump` (→ Longhorn) | nein |
| **Offsite** | Export, versioniert (7 Tage / 5 Wochen / 24 Monate) | Hetzner Storage Box | **ja, restic AES-256** |

**Stand 2026-12-18:** Der nächtliche Export läuft (Testlauf 3,9 GB in ~3,5 Min.), der Offsite-Schritt wird
noch übersprungen, weil `paperless-offsite-secret` fehlt (siehe unten).

> **Media-Volume muss im Backup-Job beschreibbar sein.** Der erste Lauf (2026-12-18 01:30) scheiterte, weil
> `paperless-media` read-only eingehängt war: (1) paperless' Django-Pfadcheck legt vor jedem `manage.py`-Aufruf eine
> Testdatei in `MEDIA_ROOT` an und fängt nur `PermissionError` ab, nicht `OSError` (EROFS); (2) der
> `document_exporter` läuft komplett unter `media_lock()` (`MEDIA_ROOT/media.lock`) und koordiniert sich darüber
> mit dem laufenden Consumer — ein Export ohne diesen Lock könnte einen halbfertigen Stand sichern. Seit Commit
> `bf4b63c` ist Media im Job deshalb rw eingehängt; `--skip-checks` ist nicht nötig.
>
> Hinweis aus dem Log: „No passphrase was given, sensitive fields will be in plaintext" — der Export auf dem PVC
> enthält sensible Felder (z.B. Mail-Konto-Passwörter) im Klartext. Offsite verschlüsselt restic ohnehin; wer das
> auch im Cluster will, ergänzt `--passphrase` (Passwort dann zwingend mit dem restic-Passwort zusammen aufbewahren).

### Offsite einrichten (einmalig)

1. Hetzner Storage Box bestellen (BX11, 1 TB). SSH-Support und externe Erreichbarkeit aktivieren. Empfohlen ist ein
   Sub-Account nur für paperless.
2. `./gitops/sealed-secrets/seal-all-secrets.sh paperless-offsite` erzeugt den SSH-Schlüssel und das restic-Passwort.
   Den **öffentlichen Schlüssel** in der Storage Box hinterlegen. Das **restic-Passwort in Vaultwarden UND auf Papier**
   ablegen: Ohne das Passwort ist das Backup wertlos.
3. In `gitops/config/paperless/kustomization.yaml` die Zeile `sealed-offsite-secret.yaml` aktivieren, committen, pushen.
4. Job einmal sofort laufen lassen:

   ```bash
   kubectl create job -n paperless --from=cronjob/paperless-backup backup-test
   kubectl logs -n paperless job/backup-test -c export -f
   kubectl logs -n paperless job/backup-test -c offsite -f
   ```

### Restore

- **Bevorzugt: aus dem Export.** Frische Instanz ausrollen (leere DB), Export-Inhalt nach `/usr/src/paperless/export`
  bringen (aus dem PVC, oder per `restic restore latest --target …` von der Storage Box), dann:

  ```bash
  kubectl exec -n paperless deploy/paperless -- document_importer /usr/src/paperless/export
  ```

  Die Thumbnails fehlen im Export (`--no-thumbnail`) und werden danach mit `document_thumbnails` neu erzeugt.
- **Notfall ohne paperless:** Der Export ist dank `--use-filename-format` als Ordnerbaum `Jahr/Korrespondent/…`
  direkt lesbar. Es genügt `restic restore` auf einen beliebigen Rechner.
- **DB-Dump:** Restore wie bei Vaultwarden (`pg_restore` in die leere DB), dazu die Longhorn-Backups von media/data.

## 7. Betrieb

- **Upgrades:** Das Image ist an zwei Stellen gepinnt (`paperless.yaml`, `backup.yaml`), beide immer zusammen anheben.
  Vor einem Major-Upgrade den Changelog lesen (3.0 hat z. B. die Variablen für OCR/Archiv und die DB-Engine
  geändert) und einen frischen Export ziehen.
- **Massenimport:** 2 Worker × 2 Threads, Pod nur auf amd64-Nodes. Mit `--max-queue` im Import-Skript steuerst du die
  Last.
- **Suchindex neu aufbauen:** `kubectl exec -n paperless deploy/paperless -- document_index reindex`
- **Plausibilitätsprüfung:** `kubectl exec -n paperless deploy/paperless -- document_sanity_checker`
