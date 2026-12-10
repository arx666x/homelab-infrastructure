# Upgrade Runbook: Stalwart Mail Server

## Metadaten
- **Namespace:** `mail`
- **Aktuelle Version:** `docker.io/stalwartlabs/stalwart:v1.2.4` (`gitops/config/mail/stalwart.yaml`); Sidecars `lscr.io/linuxserver/wireguard:1.0.20260223-r0-ls132`, `busybox:1.37`
- **Quelle:** Docker Hub, plain Kubernetes-YAML via Kustomize. Upstream: `stalwartlabs/stalwart` (GitHub Releases)
- **ArgoCD App-Name:** `mail`
- **Versions-Check-Quelle:** keine – bewusst *nicht* im upgrade-agent registriert. Stalwart veröffentlicht fast wöchentlich; Minor-Releases (1.1, 1.2) fügen Rechte zu Default-Rollen hinzu (`STALWART_UPDATE_ROLE_PERMISSIONS`), 1.0 war ein Bruch ohne In-Place-Upgrade.
- **Major/Minor-Kriterium:** Patch (1.2.x) nach Lesen der Release Notes; Minor/Major immer manuell mit Backup.
- **Doku:** `docs/mail-cloud-gateway.md`

## Changelog

| Datum | Von → Nach | Typ | Ausführung | Status | Begründung | Notiz |
|---|---|---|---|---|---|---|
| 2026-12-07 | Ersteinführung: v1.2.4 | — | Manuell | Offen – manueller Eingriff nötig | Manifeste vorbereitet (Branch `mail-cloud-gateway`), noch nicht ausgerollt | Konfiguration liegt in der DB, nicht im Repo |
| 2026-12-09/10 | Rollout v1.2.4 | — | Manuell | Erfolgreich | Merge nach main (`cf1d43b`), Fixes `adf93aa` (WireGuard-Sidecar ohne s6), `9570d99` (fsGroup 2000), WebUI-Setup durch Achim | Abnahme 60 ok / 0 Fehler (`docs/mail-cloud-gateway.md` 7); ausgehend Port 25 bis zur Hetzner-Freischaltung gesperrt |

## Manuelle Vorgehensweise

1. Release Notes aller Versionen zwischen alt und neu lesen (Hinweise zu Rollen/Permissions, WebUI-Version, Schema).
2. Backup: `kubectl scale deploy/stalwart -n mail --replicas=0`, Longhorn-Snapshot von `stalwart-data` und `stalwart-etc`, wieder `--replicas=1`.
3. Image-Tag in `gitops/config/mail/stalwart.yaml` anheben, committen, pushen (Recreate, ~30 s ohne Mail – fremde Server stellen erneut zu).
4. Prüfen: `kubectl logs -n mail deploy/stalwart -c stalwart | head -50`, `./scripts/test-mail-gateway.sh`.
5. Rollback: alten Tag + Longhorn-Snapshot zurückspielen (DB-Schema kann vorwärts migriert sein).

## Admin-Zugang (WebUI) – wichtig

**https://stalwart.reckeweg.io/admin** (nur LAN/VPN: Pi-hole → Traefik `websecure` → Stalwart :8081).

Seit 1.x funktioniert der WebUI-Login **nur per HTTPS unter der Adresse aus `STALWART_PUBLIC_URL`**
(Discovery, OAuth-Client-ID und Callback werden daraus gebildet; jede andere Adresse → **„unknown client id“**).
Beim Rollout stand sie auf `https://mail.reckeweg.io` – das zeigt immer auf den VPS, wo Admin-Pfade gesperrt sind,
also ging es nur per `/etc/hosts` + Port-Forward. Seit 2026-12-10 (`c0bc622`) steht sie auf
`https://stalwart.reckeweg.io`. Betrifft nur OAuth: Mail/DAV extern nutzen Passwörter, `.well-known`-Weiterleitungen
und Autoconfig folgen dem Host-Header bzw. liefern weiter `mail.reckeweg.io` (Abnahme danach geprüft).
Nachteil: OAuth-basierte Clients (z. B. Thunderbird mit OAuth) funktionieren nur intern – Familie nutzt Passwörter.

Notfall/Ersteinrichtung (ohne Listener 8081): `/etc/hosts` `127.0.0.1 stalwart.reckeweg.io` +
`sudo KUBECONFIG=$HOME/.kube/config kubectl port-forward -n mail deploy/stalwart 443:443`, danach Eintrag entfernen.
Der Stalwart-Listener 443 bleibt dafür bestehen; von außen nicht erreichbar (VPS-443 geht an Traefik).
Nach Änderungen an Listenern verlangt Stalwart einen Neustart (`kubectl rollout restart deploy/stalwart -n mail`).

## Rollout-Erfahrungen 2026-12-09/10

| Problem | Ursache | Lösung |
|---|---|---|
| WireGuard-Sidecar CrashLoop `s6-overlay-suexec: fatal: can only run as pid 1` | `shareProcessNamespace: true` (für den cert-reloader) → s6-Init ist nicht PID 1 | `command:` überschrieben, `wg-quick up` direkt per bash (`adf93aa`) |
| Setup-Assistent: `Failed to create database directory /var/lib/stalwart/data: Permission denied` | Image läuft als UID/GID 2000, Longhorn-Volumes gehören root | Pod-`securityContext.fsGroup: 2000` (`9570d99`) |
| Nach dem Assistenten „restart required“ | Assistent schreibt nur `config.json` (DataStore) | `kubectl rollout restart deploy/stalwart -n mail` |
| Login „unknown client id“ | Login an `STALWART_PUBLIC_URL` gebunden, die anfangs `mail.reckeweg.io` war | erst `/etc/hosts` + Port-Forward 443, dann `STALWART_PUBLIC_URL=https://stalwart.reckeweg.io` (`c0bc622`) |
| Assistent legt Default-Listener an (443, 995, 4190, 8080, …) | Standardverhalten | 995/4190 gelöscht, `http-traefik` 0.0.0.0:8081 (ohne TLS) und `submission` 587 ergänzt, 443 als Admin-Zugang behalten |
| Pod 0/1 Ready, Alert „replicas mismatch“ bis zum Setup | Readiness-Probe auf 8081, Listener existiert erst nach dem Setup | erwartet, verschwindet nach dem Setup |

WebUI-Pfade (1.2.4, real): Konten unter *Management › Directory › Accounts* (Aliase = zusätzliche
E-Mail-Adressen im Konto), DKIM unter *Management › Domains › DKIM Signatures* (beim Anlegen der Domain
automatisch erzeugt, Ed25519 + RSA), Zone File über *Domains › Domains › ⋯ › View Zone File*, Proxy-Netze und
HTTP-Header unter *Settings › General › Network*, MTA-STS unter *Settings › MTA › Inbound › MTA-STS*,
Auto-Ban unter *Settings › Security › Settings*, Quell-IP unter *Settings › MTA › Outbound › Connection Strategies*.
