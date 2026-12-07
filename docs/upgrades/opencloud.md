# Upgrade Runbook: OpenCloud

## Metadaten
- **Namespace:** `opencloud`
- **Aktuelle Version:** `docker.io/opencloudeu/opencloud:9.1.1` (`gitops/config/opencloud/opencloud.yaml`)
- **Quelle:** Docker Hub, plain Kubernetes-YAML (Single-Container wie `opencloud-compose`). Upstream: `opencloud-eu/opencloud`
- **ArgoCD App-Name:** `opencloud`
- **Release-Kanäle:** Rolling (`opencloudeu/opencloud-rolling`, alle ~3 Wochen), Production (`opencloudeu/opencloud`, ~halbjährlich, z. B. 9.1.x), LTS (nur mit Support-Vertrag). **Production-Releases brauchen laut Release Notes 9.1.1 ab April 2027 eine Subscription** – dann auf Rolling wechseln.
- **Versions-Check-Quelle:** keine – manuell (GitHub Releases).
- **Major/Minor-Kriterium:** Jede neue Production-Linie (z. B. 7.2 → 9.1) hat manuelle Upgrade-Schritte („Upgrade 9.1.x guide“) – immer manuell.
- **Doku:** `docs/mail-cloud-gateway.md`

## Changelog

| Datum | Von → Nach | Typ | Ausführung | Status | Begründung | Notiz |
|---|---|---|---|---|---|---|
| 2026-12-07 | Ersteinführung: 9.1.1 | — | Manuell | Offen – manueller Eingriff nötig | Manifeste vorbereitet (Branch `mail-cloud-gateway`), noch nicht ausgerollt | Daten auf Synology-iSCSI (Übergang) |

## Manuelle Vorgehensweise

1. Release Notes + Upgrade-Guide der Zielversion lesen.
2. Backup: Deployment auf 0, Longhorn-Snapshot `opencloud-config`, Snapshot der iSCSI-LUN (Synology/TrueNAS).
3. Tag anheben, committen, pushen; ggf. dokumentierte Migrationsschritte (`kubectl exec … opencloud <cmd>`).
4. Prüfen: Login, Datei hoch-/runterladen, Freigabe-Link, `./scripts/test-mail-gateway.sh`.
