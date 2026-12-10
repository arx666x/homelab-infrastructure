# Vaultwarden auf k3s – Deployment & Betrieb

**Homelab SERI – reckeweg.io** · Stand: 2026-12-03
**URL:** `https://vault.reckeweg.io` · **Namespace:** `vaultwarden` · **ArgoCD-App:** `vaultwarden`
**Version:** Vaultwarden 1.37.5 · PostgreSQL 16 (dediziert) · cloudflared 2026.10.7
**Manifeste:** `gitops/config/vaultwarden/` · **App:** `gitops/apps/vaultwarden.yaml`
**Upgrades:** `docs/upgrades/vaultwarden.md`

Selbstgehosteter Passwort-Tresor für die Familie (Ablösung von 1Password und SplashID).
Intern per Traefik + cert-manager (Split-DNS), extern per Cloudflare Tunnel + WAF – ohne offene Router-Ports.

> Dieses Dokument ersetzt die Vorlage `vaultwarden-k3s-setup-v4.md`. Was gegenüber der Vorlage
> geändert wurde und warum, steht in Abschnitt 1.

---

## 1. Änderungen gegenüber der Vorlage (v4)

| # | Vorlage | Jetzt | Grund |
|---|---|---|---|
| 1 | „bestehender PostgreSQL-Server" | **Dedizierte PostgreSQL-StatefulSet** im Namespace `vaultwarden` | Es gibt keinen externen Server; `gitea-postgresql` ist die GitOps-Quelle (Henne-Ei) und braucht einen manuellen SQL-Schritt. Eigene Instanz = eigener Blast-Radius, DB/User entstehen automatisch. *Alternative:* `gitea-postgresql` wie bei authentik/guacamole nutzen (dann `postgres-setup.sql` + `DATABASE_URL` anpassen). |
| 2 | `vaultwarden/server:latest`, `cloudflared:latest` | Gepinnt: `1.37.5` / `2026.10.7` | Reproduzierbar; Vaultwarden-Patch-Releases hatten Breaking Changes (1.37.4, 1.37.5). |
| 3 | `WEBSOCKET_ENABLED=true` | nicht gesetzt | Variable ist veraltet. Seit 1.29 läuft WebSocket auf dem Hauptport; die Variable heißt `ENABLE_WEBSOCKET` und ist per Default `true`. |
| 4 | `RollingUpdate`, „hochverfügbar" | `Recreate`, Single-Instance | RWO-Volume + 1 Replica: RollingUpdate kann in „Multi-Attach error" laufen; Vaultwarden ist nicht für mehrere Instanzen ausgelegt. Verfügbarkeit = schneller Neustart + Backups. |
| 5 | `ADMIN_TOKEN` im Klartext | **Admin-Panel aus** (kein Token) | Klartext-Token ist veraltet (Argon2-Hash empfohlen); Panel-Änderungen landen in `/data/config.json` und übersteuern GitOps-Env. |
| 6 | `SIGNUPS_ALLOWED` widersprüchlich (Kap. 1 „false", Manifest „true") | **Phasenmodell**: Signups nur in Phase 1 und nur intern; Tunnel erst nach Phase 2 | Kein öffentliches Zeitfenster mit offener Registrierung. |
| 7 | Secrets als Klartext-`Secret` im Stack-YAML | **SealedSecrets** via `seal-all-secrets.sh vaultwarden` | Repo-Konvention; nichts Geheimes im Git. DB-Passwort als *hex* (URL-sicher, steht unkodiert in `DATABASE_URL`). |
| 8 | `IngressRoute` + separates `Certificate` | `Ingress` + cert-manager-Annotation | Repo-Muster (guacamole, authentik). Domain: `vault.reckeweg.io`. |
| 9 | root im Container, Port 80 | non-root (uid 1000), `ROCKET_PORT=8080`, Service weiter auf Port 80 | Vaultwarden Hardening Guide. |
| 10 | – | Zusätzlich: `pg_dump`-CronJob, `Prune=false` auf PVCs, kein ArgoCD-Finalizer | Konsistenter Restore-Dump; Löschen der App/Manifeste darf den Tresor nicht mitlöschen. |
| 11 | SplashID-Skript | Überarbeitet: `scripts/splashid-to-bitwarden.py` | Kodierung (Umlaute!), Positionsfelder nur bei Logins, `--dry-run`, Ausgabe 0600. **Formatannahme prüfen**, siehe 5.2. |

---

## 2. Architektur

```text
              [ Mac / iPhone / iPad ]
                        |
      +-----------------+-----------------+
      | unterwegs (ohne VPN)              | LAN / WireGuard
      v                                   v
[ Cloudflare Edge + WAF ]        [ Pi-hole Split-DNS -> 192.168.20.100 ]
      |  (Tunnel, ausgehend)              |  (HTTPS, cert-manager)
      v                                   v
[ cloudflared (2x) ]              [ Traefik Ingress ]
      |                                   |
      +-----------------+-----------------+
                        v
              [ Service vaultwarden:80 ]
                        v
        [ Pod vaultwarden :8080 (Recreate) ]
              /                      \
   [ vaultwarden-postgresql ]    [ PVC vaultwarden-data /data ]
     (StatefulSet, 2Gi)            (RSA-Key, Anhänge, Icons; 2Gi)
              |
   [ CronJob pg_dump 02:15 -> PVC vaultwarden-pgdump, 14 Tage ]

   Alle 3 Longhorn-Volumes -> RecurringJobs (Gruppe default) -> Backup-Ziel
```

---

## 3. Voraussetzungen

- Zugriff von zu Hause/VPN: Gitea-Clone, `kubectl`-Kontext, `kubeseal`, `ansible`, `argocd`-CLI
- Vorhanden: cert-manager (`letsencrypt-prod`), Traefik (192.168.20.100), Longhorn, Sealed Secrets
- SMTP: wird aus `chromeiq-smtp-secret` übernommen (gleicher Relay), sonst interaktive Eingabe
- Für Phase 3: Cloudflare-Zugang (Zero Trust Dashboard + Zone `reckeweg.io`)

> **Achtung Mirror:** `.gitea/workflows/mirror-to-github.yml` pusht bei **jedem** Push nach Gitea mit
> `--prune` nach GitHub. Branches, die nur auf GitHub existieren, werden dabei gelöscht (auch durch die
> autonomen upgrade-agent-Commits). Den Branch daher **zeitnah nach Gitea holen** (Phase 0). Als
> Rückfallebene liegt der Stand zusätzlich als Patch-Datei vor (`git am`).

---

## 4. Deployment-Ablauf

### Phase 0 – Branch nach Gitea holen

```bash
cd ~/git/homelab-infrastructure          # Clone mit origin = git.reckeweg.io
git remote add github git@github.com:arx666x/homelab-infrastructure.git   # falls noch nicht vorhanden
git fetch github claude/vaultwarden-deployment
git switch -c vaultwarden github/claude/vaultwarden-deployment
git push -u origin vaultwarden           # sichert den Branch in Gitea (Quelle der Wahrheit)
```

Alternativ aus der Patch-Datei: `git switch -c vaultwarden && git am vaultwarden-deployment.patch`.

### Phase 1 – Secrets erzeugen, intern ausrollen

1. **Pi-hole-Eintrag** (nur so, nicht über die Pi-hole-UI – sonst fehlt der AAAA-NODATA-Block):

   ```bash
   cd ansible
   ansible-playbook -i inventory/hosts.ini playbooks/add-dns-entry.yml \
     -e dns_host=vault.reckeweg.io -e dns_ip=192.168.20.100
   cd ..
   ```

2. **SealedSecrets erzeugen** (nur Vaultwarden, andere Secrets bleiben unberührt):

   ```bash
   ./gitops/sealed-secrets/seal-all-secrets.sh vaultwarden
   ```

   Erzeugt `sealed-vaultwarden-secret.yaml` (DB-Passwort, generiert) und `sealed-smtp-secret.yaml`
   (aus `chromeiq-smtp-secret`). Die Frage nach dem Tunnel-Token mit **N** beantworten (Phase 3).

3. **Committen und nach main bringen:**

   ```bash
   git add gitops/config/vaultwarden/sealed-*.yaml
   git commit -m "feat(vaultwarden): sealed secrets"
   git switch main && git merge --no-ff vaultwarden && git push
   ```

   Die Root-App legt `vaultwarden` automatisch an (`gitops/apps/` wird rekursiv gelesen).

4. **Beobachten und prüfen:**

   ```bash
   argocd app get vaultwarden
   kubectl get pods,pvc,certificate -n vaultwarden
   kubectl logs -n vaultwarden deploy/vaultwarden | head -30
   kubectl exec -n vaultwarden deploy/vaultwarden -- ls /data      # db.sqlite3 darf NICHT existieren
   curl -sI https://vault.reckeweg.io/alive
   ```

   Erwartet: Pods `Running`, Zertifikat `READY=True` (DNS-01 kann 1–2 Minuten dauern), `/alive` → 200.
   Ein `db.sqlite3` in `/data` würde bedeuten, dass `DATABASE_URL` nicht greift (Tresor wäre in SQLite!).

5. **Longhorn-Backup-Zuordnung prüfen** (3 neue Volumes: `vaultwarden-data`, `data-vaultwarden-postgresql-0`, `vaultwarden-pgdump`):

   ```bash
   kubectl get volumes -n longhorn-system \
     -o custom-columns='NAME:.metadata.name,PVC:.status.kubernetesStatus.pvcName,GROUP:.metadata.labels.recurring-job-group\.longhorn\.io/default'
   # falls GROUP leer: ./scripts/longhorn-assign-volumes-to-group.sh <pvc-xxxx>
   ```

6. **Eigenen Account anlegen:** `https://vault.reckeweg.io` → *Konto erstellen*. Master-Passwort: lange,
   einmalige Passphrase; Emergency Kit/Wiederherstellungsinfos **offline** ablegen (siehe Abschnitt 7, „Henne-Ei").

### Phase 2 – Registrierung schließen, Familie einladen

1. In `gitops/config/vaultwarden/vaultwarden.yaml` bei `SIGNUPS_ALLOWED` den Wert von `"true"` auf
   `"false"` ändern, `git diff` prüfen, committen, pushen. ArgoCD rollt neu (Recreate, ~30 s Downtime).
2. Web-Tresor → **Neue Organisation** („Familie", kostenloser Tarif) → *Mitglieder → Einladen*.
   Eingeladene können sich trotz `SIGNUPS_ALLOWED=false` registrieren (`INVITATIONS_ALLOWED=true`).
3. Einladungen bestätigen, Sammlungen anlegen (z. B. „Streaming", „WLAN & Smart Home", „Versicherungen & Bank").
4. Optional: Notfallzugriff (Emergency Access) gegenseitig einrichten (braucht funktionierendes SMTP).

### Phase 3 – Externer Zugriff (Cloudflare Tunnel + WAF)

> **Stand 2026-12-07: verworfen.** Externer Zugriff läuft über den Hetzner-VPS und das
> edge-gateway (`gitops/config/vaultwarden/ingressroute-external.yaml`), siehe
> **`docs/mail-cloud-gateway.md`**. Die folgenden Cloudflare-Schritte bleiben nur als Notfall-Alternative
> dokumentiert und dürfen nicht parallel zum VPS-Weg aktiviert werden.

Erst **nach** Phase 2.

1. **Tunnel:** Zero Trust Dashboard (`one.dash.cloudflare.com`) → *Networks → Tunnels → Create a tunnel*
   (Typ *Cloudflared*), Name `k3s-vaultwarden`, **Token kopieren**.
2. **Public Hostname:** Subdomain `vault`, Domain `reckeweg.io`, Typ `HTTP`,
   URL `vaultwarden.vaultwarden.svc.cluster.local:80`. Cloudflare legt dafür einen proxied CNAME an, der die
   `*.reckeweg.io`-Wildcard für diesen Host übersteuert; im LAN gewinnt weiter der Pi-hole-Eintrag.
3. **WAF** (Zone `reckeweg.io` → *Security → WAF → Custom rules*): Regel `Vaultwarden Geo-Block`:
   `Hostname equals vault.reckeweg.io` **AND** `Country is not in <deine Länder>` → *Block*.
   (Eine zusätzliche `/admin`-Regel ist unnötig – das Admin-Panel ist deaktiviert.)
4. **Token versiegeln:** `./gitops/sealed-secrets/seal-all-secrets.sh vaultwarden` → bei der Token-Frage **j**.
5. **Aktivieren:** in `gitops/config/vaultwarden/kustomization.yaml` die beiden Zeilen
   `sealed-cloudflared-secret.yaml` und `cloudflared.yaml` einkommentieren, committen, pushen.
6. **Testen:** vom Mobilfunknetz ohne VPN `https://vault.reckeweg.io` öffnen;
   `kubectl get pods -n vaultwarden -l app=cloudflared` → 2/2 Ready; Tunnel im Dashboard „Healthy".

> Datenschutz-Hinweis: Cloudflare terminiert TLS und sieht damit Metadaten (IP, Zeitpunkte, Hostnamen).
> Tresorinhalte sind Ende-zu-Ende verschlüsselt und für Cloudflare nicht lesbar.

---

## 5. Migration

### 5.1 1Password → Vaultwarden (Achim)

1. 1Password-Desktop-App → *Ablage → Exportieren* → Tresor wählen → Format **1Password Unencrypted Export (.1pux)**.
2. Vaultwarden-Web-Tresor → *Werkzeuge → Daten importieren* → Format **1Password (.1pux)** → Datei hochladen.
3. Stichproben: Logins, Notizen, Karten, TOTP-Codes. Passkeys und Dateianhänge werden nicht zuverlässig
   übernommen – prüfen, bei Bedarf manuell nachziehen.
4. `.1pux` sofort endgültig löschen (inkl. Papierkorb): `rm -f ~/Downloads/*.1pux`.
5. 1Password erst nach mehreren Wochen Parallelbetrieb kündigen.

### 5.2 SplashID → Vaultwarden (Frau)

SplashID hat keinen nativen Import. Das Skript `scripts/splashid-to-bitwarden.py` wandelt den CSV-Export um.
**Formatannahme:** Spaltenüberschriften wie `Type`, `Description`/`Name`, `User Name`, `Password`, `URL`,
`Category`, `Notes`. Ein SplashID-Pro-9-Export (je drei Spalten pro Feld: Wert, Label, Typ) hat ein anderes
Layout – dafür ist [SplashWarden](https://github.com/ckran/SplashWarden) gedacht (nur mit Pro 9.3.20 getestet,
nur Logins). Welches Layout vorliegt, zeigt der Dry-Run – bitte vor dem echten Lauf **mit einem echten Export
prüfen**, das Skript wurde nur mit synthetischen Daten getestet.

```bash
# 1. In SplashID: Ablage > Exportieren > CSV  ->  splashid_export.csv
# 2. Prüfen (gibt nur Zähler/Spaltennamen aus, nie Werte):
python3 -I scripts/splashid-to-bitwarden.py splashid_export.csv --dry-run
#    Umlaute in "Nicht-ASCII" korrekt? Sonst: --encoding cp1252 bzw. mac_roman
# 3. Konvertieren (Ausgabe mit Modus 0600):
python3 -I scripts/splashid-to-bitwarden.py splashid_export.csv -o bitwarden_import.csv
```

4. Im Account der Frau: *Werkzeuge → Daten importieren* → **Bitwarden (csv)** → `bitwarden_import.csv`.
5. Stichproben (Ordner, Logins, Notizen, Umlaute). Karten/Identitäten kommen als Login/Notiz an
   (der CSV-Import kennt nur `login` und `note`); zusätzliche SplashID-Felder stehen als benutzerdefinierte Felder.
6. **Beide CSVs sofort endgültig löschen** (Klartext-Passwörter): `rm -f splashid_export.csv bitwarden_import.csv`,
   Papierkorb leeren; FileVault sollte aktiv sein.

---

## 6. Client-Einrichtung

**Vor dem ersten Login auf jedem Gerät:** in der Bitwarden-App/Extension das **Zahnrad** (bzw. „Selbstgehostet")
wählen und als Server-URL exakt `https://vault.reckeweg.io` eintragen.
Clients ab Version 2026.8.0 brauchen Server ≥ 1.37.2 (erfüllt).

- **macOS:** Bitwarden Desktop aus dem Mac App Store (nur diese Version enthält die Safari-Erweiterung);
  Touch ID + Browser-Integration aktivieren; Safari-Erweiterung unter *Safari → Einstellungen → Erweiterungen*;
  Chrome-Extension aus dem Web Store. Passkeys: *Systemeinstellungen → Allgemein → Automatisch ausfüllen &
  Passwörter* → Bitwarden aktivieren.
- **iOS/iPadOS:** Bitwarden aus dem App Store, Face ID/Touch ID aktivieren, *Einstellungen → Allgemein →
  Automatisch ausfüllen & Passwörter* → Bitwarden einschalten (Apple Passwörter optional abschalten).

---

## 7. Betrieb

### Backups

| Was | Wie | Wann |
|---|---|---|
| Alle 3 Longhorn-Volumes | RecurringJobs Gruppe `default` (`docs/longhorn-backup-doku.md`) | täglich 03:00 / wöchentlich So 02:00 |
| PostgreSQL (logisch) | CronJob `vaultwarden-pgdump` → PVC `vaultwarden-pgdump`, 14 Tage | täglich 02:15 |

Sofort-Dump (z. B. vor einem Upgrade):

```bash
JOB=pgdump-manual-$(date +%Y%m%d%H%M)
kubectl create job -n vaultwarden --from=cronjob/vaultwarden-pgdump "$JOB"
kubectl wait -n vaultwarden --for=condition=complete "job/$JOB" --timeout=120s
kubectl logs -n vaultwarden "job/$JOB"          # listet die vorhandenen Dumps
```

### Restore aus einem Dump

```bash
# 1. Auto-Sync stoppen (root-infrastructure ZUERST, sonst stellt es die App sofort zurueck,
#    siehe docs/upgrades/gitea.md), dann Vaultwarden anhalten
kubectl patch application root-infrastructure -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl patch application vaultwarden -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl scale deploy/vaultwarden -n vaultwarden --replicas=0

# 2. Hilfs-Pod mit dem Dump-Volume
kubectl apply -n vaultwarden -f - <<'EOF'
apiVersion: v1
kind: Pod
metadata:
  name: pgrestore
spec:
  restartPolicy: Never
  securityContext: {runAsNonRoot: true, runAsUser: 999, fsGroup: 999}
  containers:
    - name: pg
      image: docker.io/library/postgres:16-alpine
      command: ["sleep", "3600"]
      env:
        - name: PGPASSWORD
          valueFrom: {secretKeyRef: {name: vaultwarden-secret, key: POSTGRES_PASSWORD}}
      volumeMounts: [{name: dump, mountPath: /dump}]
  volumes:
    - name: dump
      persistentVolumeClaim: {claimName: vaultwarden-pgdump}
EOF
kubectl wait -n vaultwarden --for=condition=Ready pod/pgrestore
kubectl exec -n vaultwarden pgrestore -- ls -lh /dump

# 3. Einspielen (Dateinamen anpassen)
kubectl exec -n vaultwarden pgrestore -- pg_restore -h vaultwarden-postgresql -U vaultwarden \
  -d vaultwarden --clean --if-exists --no-owner /dump/vaultwarden-<DATUM>.dump

# 4. Aufräumen, Auto-Sync wieder an (stellt Vaultwarden auf 1 Replica zurueck)
kubectl delete pod pgrestore -n vaultwarden
kubectl patch application root-infrastructure -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
kubectl patch application vaultwarden -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

Bei Verlust von `/data`: `rsa_key.pem` wird neu erzeugt (alle Clients müssen sich neu anmelden); Dateianhänge
und Sends kommen aus dem Longhorn-Backup von `vaultwarden-data`.

### Henne-Ei: Tresor hängt am Cluster

Fällt der Cluster komplett aus, ist auch der Tresor weg – und damit Passwörter, die du zum Wiederaufbau
brauchst (z. B. der **Sealed-Secrets-Master-Key**, laut `sealed-secrets-doku.md` bisher im Passwort-Manager).
Deshalb: Master-Key, Vaultwarden-Master-Passwort und Emergency Kit **zusätzlich offline** ablegen und
regelmäßig einen verschlüsselten Export (*Tresor → Export, .json (verschlüsselt)*) auf das NAS legen.
1Password bis dahin nicht abschalten.

### Admin-Panel (bewusst aus)

Nur temporär bei Bedarf aktivieren: `ADMIN_TOKEN` als **Argon2-PHC-Hash** setzen
(`kubectl exec -n vaultwarden deploy/vaultwarden -- /vaultwarden hash`), danach wieder entfernen. Wichtig:
Das Entfernen der Variable reicht nicht, wenn der Token in `/data/config.json` gespeichert wurde – Datei prüfen.

### Rate-Limits / Client-IP (optional)

Ohne `IP_HEADER` sieht Vaultwarden die Proxy-IP; Login-Rate-Limits gelten dann pro Proxy. `IP_HEADER`/
`IP_HEADER_TRUSTED_PROXIES` ändern ab 1.37.4 ihre Semantik, und seit 1.37.5 stoppt eine ungültige
Konfiguration den Start – nur bewusst und mit Test setzen.

**Stand 2026-12-10:** nicht nötig. Traefik setzt `X-Real-IP` aus dem PROXY-v2-Header (intern und über den Hetzner-VPS), das ist Vaultwardens Default-`IP_HEADER`. Geprüft per Fehl-Login über den VPS: Log zeigt `Username or password is incorrect. … IP: <öffentliche Client-IP>`, interne Logins die LAN-IP.

### Updates

Manuell, siehe `docs/upgrades/vaultwarden.md` (bewusst nicht im upgrade-agent registriert).

---

## 8. Troubleshooting

| Symptom | Ursache / Maßnahme |
|---|---|
| Pods `CreateContainerConfigError` | SealedSecret fehlt oder passt nicht (Name/Namespace sind strict gebunden): `kubectl get sealedsecret,secret -n vaultwarden`, Controller-Logs in `kube-system` |
| App in ArgoCD `ComparisonError` | `sealed-*.yaml` fehlen im Branch (Phase 1, Schritt 2) |
| `/data/db.sqlite3` existiert | `DATABASE_URL` greift nicht → Secret prüfen, Pod neu starten, Tresor-Daten ggf. neu aufsetzen |
| Zertifikat bleibt `False` | `kubectl describe certificate,challenge -n vaultwarden`; Cloudflare-API-Token für cert-manager |
| Browser hängt intern, `dig` ok | AAAA/IPv6-Problem → Pi-hole-Eintrag **nur** per `add-dns-entry.yml` (beide Nodes, inkl. AAAA-Block) |
| Extern 522/1033 | `cloudflared`-Pods nicht Ready oder Token falsch; Tunnel-Status im Dashboard |
| Passkeys/WebAuthn schlagen fehl | `DOMAIN` muss exakt `https://vault.reckeweg.io` sein |
| Einladungs-Mails kommen nicht an | `kubectl logs -n vaultwarden deploy/vaultwarden`; Port/Security passend (587 = `starttls`, 465 = `force_tls`) |
| Pod startet nach Update nicht | Release-Notes prüfen (ab 1.37.5 stoppen ungültige Config-Werte den Start); Rollback siehe Upgrade-Runbook |

---

## 9. Referenzen

- Repo: `docs/longhorn-backup-doku.md`, `gitops/sealed-secrets/sealed-secrets-doku.md`, `ansible/playbooks/add-dns-entry.yml`
- [Vaultwarden Wiki – PostgreSQL-Backend](https://github.com/dani-garcia/vaultwarden/wiki/Using-the-PostgreSQL-Backend) (Sonderzeichen im Passwort prozentkodieren)
- [Vaultwarden Wiki – Hardening Guide](https://github.com/dani-garcia/vaultwarden/wiki/Hardening-Guide), [non-root](https://github.com/dani-garcia/vaultwarden/wiki/Running-docker-container-with-non-root-user)
- [Vaultwarden Wiki – Admin-Seite](https://github.com/dani-garcia/vaultwarden/wiki/Enabling-admin-page)
- [Vaultwarden Releases](https://github.com/dani-garcia/vaultwarden/releases) · [cloudflared Releases](https://github.com/cloudflare/cloudflared/releases)
- [Bitwarden Import](https://bitwarden.com/help/import-data/) · [CSV-Format](https://bitwarden.com/help/condition-bitwarden-import/) · [Passkeys](https://bitwarden.com/help/storing-passkeys/)
- [Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/) · [SplashWarden](https://github.com/ckran/SplashWarden)
