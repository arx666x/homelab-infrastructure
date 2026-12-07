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

## Manuelle Vorgehensweise

1. Release Notes aller Versionen zwischen alt und neu lesen (Hinweise zu Rollen/Permissions, WebUI-Version, Schema).
2. Backup: `kubectl scale deploy/stalwart -n mail --replicas=0`, Longhorn-Snapshot von `stalwart-data` und `stalwart-etc`, wieder `--replicas=1`.
3. Image-Tag in `gitops/config/mail/stalwart.yaml` anheben, committen, pushen (Recreate, ~30 s ohne Mail – fremde Server stellen erneut zu).
4. Prüfen: `kubectl logs -n mail deploy/stalwart -c stalwart | head -50`, `./scripts/test-mail-gateway.sh`.
5. Rollback: alten Tag + Longhorn-Snapshot zurückspielen (DB-Schema kann vorwärts migriert sein).
