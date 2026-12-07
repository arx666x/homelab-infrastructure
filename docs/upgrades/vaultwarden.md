# Upgrade Runbook: Vaultwarden

## Metadaten
- **Namespace:** `vaultwarden`
- **Aktuelle Version:** `vaultwarden/server:1.37.5` (siehe `gitops/config/vaultwarden/vaultwarden.yaml`); zugehörig `cloudflare/cloudflared:2026.10.7` (`gitops/config/vaultwarden/cloudflared.yaml`, Phase 3) und `docker.io/library/postgres:16-alpine` (`postgresql.yaml`, `pg-backup.yaml`, Init-Container in `vaultwarden.yaml`)
- **Quelle:** Docker-Hub-Images (kein Helm-Chart, plain Kubernetes-YAML via Kustomize). Upstream: `dani-garcia/vaultwarden` bzw. `cloudflare/cloudflared`
- **ArgoCD App-Name:** `vaultwarden` (Datenbank `vaultwarden-postgresql` und Tunnel-Connector gehören zur selben App und bekommen kein eigenes Runbook)
- **Versions-Check-Quelle:** **keine** – bewusst *nicht* in `IMAGE_SERVICES` von `scripts/upgrade-agent.py` registriert. Der Agent committet Patch-/Minor-Bumps autonom auf `main`; bei Vaultwarden brachten aber auch Patch-Releases Breaking Changes (1.37.4: `IP_HEADER`-Semantik, entfernte Endpunkte; 1.37.5: ungültige Config-Werte stoppen den Start). Neue Versionen daher manuell beobachten (GitHub Releases, ca. alle 4–6 Wochen) und hier eintragen.
- **Major/Minor-Kriterium:** Jede Vaultwarden-Version gilt als **manuell zu prüfen**. Es gibt keinen Downgrade-Pfad für DB-Migrationen: nach einem Upgrade ist ein Rollback nur mit Restore des Pre-Upgrade-Dumps sicher.

## Changelog

| Datum | Von → Nach | Typ | Ausführung | Status | Begründung | Notiz |
|---|---|---|---|---|---|---|
| 2026-12-03 | Ersteinführung: 1.37.5 | — | Manuell | Offen – manueller Eingriff nötig | Initiales Deployment vorbereitet (Branch `claude/vaultwarden-deployment`, `docs/vaultwarden-deployment.md`), noch nicht ausgerollt – Abschluss nach Phase 3 eintragen | Gepinnt auf 1.37.5 (Release 01.11.), cloudflared 2026.10.7 |
| 2026-12-07 | Ersteinführung: 1.37.5 | — | Manuell | Abgeschlossen | Phase 1 intern ausgerollt (Merge `9e95679`): Pods Running auf gmkt-03x, Zertifikat Ready, `/alive` 200, Postgres 16.15. Pi-hole-Eintrag per `add-dns-entry.yml` | Phase 3 (Cloudflare Tunnel) zurückgestellt – externer Zugriff kommt über Hetzner-VPS-Konzept |

### Reklassifizierungen (Minor → Major)

| Datum Erkennung | Ursprünglicher Changelog-Eintrag (Datum) | Grund der Reklassifizierung | Erneute Benachrichtigung gesendet am |
|---|---|---|---|

## Manuelle Vorgehensweise

Zwei Eintragsarten (siehe `docs/upgrades/README.md`):

1. **Manueller Eingriff** – *jedes* Vaultwarden-Upgrade (siehe Metadaten): Schritte unten.
2. **Automatisch ohne Eingriff** – gibt es für diese App nicht; einzige implizite Änderung ist, dass
   `postgres:16-alpine` ein schwebender Minor-Tag ist und beim Pull auf einem Node ohne Image-Cache die
   aktuelle 16.x zieht (kein Schema-/Major-Wechsel; Major-Upgrade 16 → 17 wäre ein eigener Eingriff mit `pg_dump`/`pg_restore`).

### Phase 1: Pre-Upgrade Checks

```bash
argocd app get vaultwarden
kubectl get pods,pvc -n vaultwarden
grep "image: vaultwarden/server" gitops/config/vaultwarden/vaultwarden.yaml
```

Release Notes **aller** Versionen zwischen alt und neu lesen (https://github.com/dani-garcia/vaultwarden/releases),
besonders auf: geänderte/entfernte Env-Variablen, strengere Config-Validierung, Client-Kompatibilität,
DB-Migrationen. Client-Mindestversionen beachten (Server 1.37.2 war Pflicht für Clients ≥ 2026.8.0).

### Phase 2: Backup (immer, vor dem Bump)

```bash
JOB=pgdump-pre-upgrade-$(date +%Y%m%d%H%M)
kubectl create job -n vaultwarden --from=cronjob/vaultwarden-pgdump "$JOB"
kubectl wait -n vaultwarden --for=condition=complete "job/$JOB" --timeout=120s
kubectl logs -n vaultwarden "job/$JOB"
```

Zusätzlich optional einen Longhorn-Snapshot/-Backup von `vaultwarden-data` in der Longhorn-UI auslösen.

### Phase 3: Upgrade

```bash
# Image-Tag in gitops/config/vaultwarden/vaultwarden.yaml anheben (vaultwarden/server:<neu>)
git add gitops/config/vaultwarden/vaultwarden.yaml
git commit -m "chore(vaultwarden): upgrade <alt> → <neu>"
git push
argocd app get vaultwarden          # Sync abwarten (Recreate-Strategy: ~30 s Downtime)
kubectl rollout status deploy/vaultwarden -n vaultwarden
kubectl logs -n vaultwarden deploy/vaultwarden | head -40    # Config-Validierung / Migrationen
curl -sI https://vault.reckeweg.io/alive
```

Anschließend: Login im Web-Tresor, Sync auf Mac/iPhone/iPad, ein Test-Eintrag anlegen/löschen.

### Phase 4: Post-Upgrade
- Changelog-Zeile eintragen (Status exakt `Abgeschlossen` oder `Offen – manueller Eingriff nötig`).
- Die Image-Tags in diesem Runbook (Metadaten) aktualisieren.

## cloudflared-Upgrade

Tag in `cloudflared.yaml` anheben, committen, pushen. Zwei Replicas: Rolling Update ohne Unterbrechung des
externen Zugriffs. Prüfen: `kubectl get pods -n vaultwarden -l app=cloudflared` (2/2 Ready) und Tunnel-Status
im Zero-Trust-Dashboard.

## Bekannte Stolperfallen / Lessons Learned

- **1.37.2:** nötig für Clients ≥ 2026.8.0.
- **1.37.4:** `IP_HEADER=X-Forwarded-For` nimmt jetzt die rechteste Adresse, die nicht in
  `IP_HEADER_TRUSTED_PROXIES` steht; mehrere Feature-Flags, `DUO_USE_IFRAME` und alte Register-/Prelogin-Endpunkte entfernt.
- **1.37.5:** Ungültige Konfigurationswerte stoppen den Start (statt Warnung) – bei Startfehlern zuerst die Logs lesen;
  neue Web-Vault-Version (2026.10.1).
- **Admin-Panel/`config.json`:** Wird jemals das Admin-Panel genutzt, überschreibt `/data/config.json` die GitOps-Env-Variablen.
  Bei „unerklärlichem" Verhalten dort nachsehen.
- **Recreate-Strategy:** kurze Downtime pro Upgrade ist gewollt (RWO-Volume, Single-Instance).
- **Stiller SQLite-Fallback:** Läuft Vaultwarden ohne gültige `DATABASE_URL`, kann ein `db.sqlite3` in `/data` entstehen –
  nach jedem Upgrade/Secret-Wechsel prüfen: `kubectl exec -n vaultwarden deploy/vaultwarden -- ls /data`.

## Rollback-Plan

> Vaultwarden-DB-Migrationen sind nicht umkehrbar. Ein reiner Image-Revert ist nur sicher, wenn die neue Version
> noch nicht gestartet bzw. nicht migriert hat. Sonst: Dump aus Phase 2 einspielen
> (Restore-Verfahren: `docs/vaultwarden-deployment.md`, Abschnitt „Restore aus einem Dump").

```bash
# 1. Auto-Syncs deaktivieren (root-infrastructure ZUERST, siehe docs/upgrades/gitea.md)
kubectl patch application root-infrastructure -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":null}}}'
kubectl patch application vaultwarden -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":null}}}'

# 2. Image-Tag in vaultwarden.yaml zurücksetzen, committen, pushen
git revert <upgrade-commit> && git push
argocd app sync root-infrastructure

# 3. Falls die DB bereits migriert wurde: Dump aus Phase 2 einspielen (Restore-Doku), dann Image-Revert

# 4. Auto-Syncs reaktivieren
kubectl patch application root-infrastructure -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
kubectl patch application vaultwarden -n argocd --type merge \
  -p '{"spec":{"syncPolicy":{"automated":{"prune":true,"selfHeal":true}}}}'
```

## Referenzen

- Vaultwarden Releases: https://github.com/dani-garcia/vaultwarden/releases
- cloudflared Releases: https://github.com/cloudflare/cloudflared/releases
- Deployment-Doku: `docs/vaultwarden-deployment.md`
- Sealed Secrets: `gitops/sealed-secrets/sealed-secrets-doku.md`
