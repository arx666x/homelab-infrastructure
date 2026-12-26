# Upgrade Runbook: kube-prometheus-stack

## Metadaten
- **Namespace:** `monitoring`
- **Aktuelle Version:** 96.10.0 (Helm Chart; Prometheus-Operator v0.96.0)
- **Quelle:** Helm-Chart-Repo `https://prometheus-community.github.io/helm-charts` (Chart: `kube-prometheus-stack`); Prometheus-Operator CRD-Releases: `https://github.com/prometheus-operator/prometheus-operator/releases`; offizielles `UPGRADE.md`: `https://github.com/prometheus-community/helm-charts/blob/main/charts/kube-prometheus-stack/UPGRADE.md`
- **ArgoCD App-Name:** `kube-prometheus-stack`
- **Versions-Check-Quelle:** homelab-version-checker vergleicht `targetRevision` in `gitops/apps/monitoring.yaml` gegen die neueste Chart-Version im Helm-Repo-Index von `prometheus-community.github.io/helm-charts`
- **Major/Minor-Kriterium:** Standardregel mit Verschärfung — Minor-Bumps (x.**Y**.z) werden nur dann automatisch ausgeführt, wenn (a) keine CRD-Schema-Änderung am Prometheus-Operator vorliegt und (b) die Release Notes keinen Breaking Change nennen. Da dieser Chart praktisch jeden Minor-Sprung mit einem Operator-Bump (und damit potenziell CRD-Änderungen) koppelt, werden viele nominell "minor" Versionssprünge in der Praxis wie Major-Changes behandelt (CRDs vorab server-side applyen). Reine Patch-Releases ohne Operator-Bump (z.B. 86.2.0→86.2.3) gelten als unkritisch.

## Changelog

| Datum | Von → Nach | Typ | Ausführung | Status | Begründung | Notiz |
|---|---|---|---|---|---|---|
| unbekannt | ... → 55.5.0 | ... | ... | ... | Historie vor Einführung des strukturierten Runbooks nicht vollständig rekonstruierbar | Ausgangszustand bei Runbook-Erstellung am 2026-05-02: Chart 55.5.0, Operator v0.70.0 |
| 2026-05-03 | 55.5.0 → 62.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.76.0); `*SelectorNilUsesHelmValues`-Felder deprecated | Station 1 der Stufenmigration |
| 2026-05-03 | 62.x → 67.x | Major | Manuell | Abgeschlossen | Prometheus 3.x wird Default (Operator v0.79.0) — größter Breaking-Change-Schritt der gesamten Migration | Station 2; Remote-Write-2.0-API, native Histogramme als Default in Teilen |
| 2026-05-03 | 67.x → 69.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.80.0) | Station 3 |
| 2026-05-03 | 69.x → 71.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.82.0); `podDisruptionBudget.enabled` jetzt explizit nötig | Station 4 |
| 2026-05-03 | 71.x → 73.x | Major | Manuell | Abgeschlossen | Kubernetes ≥1.25 erforderlich, PodSecurityPolicy entfernt | Station 5 |
| 2026-05-03 | 73.x → 75.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.83.0); Namenspräfix-Änderung bei `additionalPrometheusRules` | Station 6 |
| 2026-05-03 | 75.x → 76.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.84.1, CEL-Validierung erfordert K8s ≥1.25) | Station 7 |
| 2026-05-03 | 76.x → 77.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.85.0) | Station 8 |
| 2026-05-03 | 77.x → 78.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.86.0) | Station 9 |
| 2026-05-03 | 78.x → 79.x | Major | Manuell | Abgeschlossen | Grafana-Default-Passwort `prom-operator` entfernt, zufälliges Passwort ab jetzt | Station 10 |
| 2026-05-03 | 79.x → 80.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.87.0) | Station 11 |
| 2026-05-03 | 80.x → 81.x | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.88.0) | Station 12 |
| 2026-05-03 | 81.x → 84.5.0 | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.89.0) | Station 13; letzter Schritt der ursprünglichen 22-Stunden-Stufenmigration vom 2026-05-03 |
| 2026-05-18 | 84.5.0 → 85.1.3 | Minor | Manuell | Abgeschlossen | Distroless-Images werden Default für prometheus/prometheus-node-exporter; kein CRD-Update (Operator bleibt v0.90.1); Cluster betroffen nicht, da keine private Registry im Einsatz | Station 14 |
| 2026-05-26 | 85.1.3 → 85.3.3 | Minor | Manuell | Abgeschlossen | Reines Maintenance-Release, kein CRD-Update; Grafana v12.4.0→v12.4.1, ThanosRuler `extraEnv`-Support | Station 15 |
| 2026-06-14 | 85.3.3 → 86.2.0 | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.90.1→v0.91.0) + Prometheus 3.12; neue Validierungen in ScrapeConfig/AlertmanagerConfig/Prometheus/ThanosRuler | Station 16 |
| 2026-06-15 | 86.2.0 → 86.2.3 | Minor (Patch) | Manuell | Abgeschlossen | Reines Dependency-Patch via Renovate, kein CRD-Update (Operator bleibt v0.91.0); Grafana 12.4.2→12.4.5, kube-state-metrics 7.4.0→7.4.1 | Station 17 |
| 2026-06-29 | 86.2.3 → 87.3.0 | Major | Manuell | Abgeschlossen | CRD-Update (Operator v0.91.0→v0.92.0); alle 10 CRDs Schema-Änderungen; PrometheusTopologySharding/PrometheusShardRetentionPolicy Beta; Grafana 12.4.5→12.7.1, kube-state-metrics 7.4.1→7.5.1 | Station 18 (finale Station der ursprünglichen Stufenmigration) |
| 2026-07-06 | 87.3.0 → 87.10.1 | Minor | Automatisch | Abgeschlossen | Automatisches Minor-Update durch homelab-version-checker, kein Breaking-Change laut Release Notes | Teil von Commit `a7d6250` (gemeinsam mit sealed-secrets 2.19.0→2.19.1); ursprünglich fälschlich als PR (#3/#4) erzeugt, dann manuell direkt auf `main` committet; Operator-Patch-Bump v0.92.0→v0.92.1 in diesem Schritt enthalten, aber im ursprünglichen Commit nicht erwähnt (nachträglich per Chart.yaml-Diff verifiziert) |
| 2026-07-13 | 87.10.1 → 87.15.1 | Minor | Automatisch | Abgeschlossen | Nur Dependency-Image-Updates (kube-state-metrics 7.5.x→7.8.1, prometheus-node-exporter, Prometheus 3.13.1), kein Operator/CRD-Change, keine Breaking Changes laut Release Notes | Commit `af699f0` durch upgrade-agent; bislang nicht in diesem Changelog erfasst, jetzt nachgetragen |
| 2026-07-20 | 87.15.1 → 87.17.0 | Minor | Automatisch | Abgeschlossen | Scrape-Config-Ergänzung (kube-scheduler resource metrics, PR #7118), externalUrl-Fix (PR #7107), node-exporter-Dependency-Bump v4.56.1; kein Operator/CRD-Change | Commit `35e4ad9` durch upgrade-agent; bislang nicht in diesem Changelog erfasst, jetzt nachgetragen |
| 2026-07-27 | 87.17.0 → 87.19.2 | Minor | Manuell | Abgeschlossen | kube-state-metrics Dependency-Major-Bump 7.8.1→8.0.0 (Chart-Upgrade-Hinweis: nur Drop von `CiliumNetworkPolicy`-Support, hier nicht genutzt, kein Cilium im Cluster), Grafana 12.7.2→12.8.1; kein Operator/CRD-Change (Operator bleibt v0.92.1) | Auf Wunsch des Nutzers direkt ausgeführt (nicht über upgrade-agent); Release-Notes/Dependency-Diff vorab per GitHub-Compare-API geprüft |
| 2026-08-03 | 87.19.2 → 88.1.3 | Major (nominell Minor, aber Operator-Bump) | Manuell | Abgeschlossen | Prometheus-Operator v0.92.1 → v0.93.0, alle 10 CRDs vorab server-side --force-conflicts applyed; laut offiziellem UPGRADE.md keine weiteren Breaking Changes (kein Grafana-/kube-state-metrics-Major-Bump in dieser Linie); upgrade-agent hatte den Sprung bereits am selben Tag 04:02 UTC als PR-Branch vorbereitet und zurecht als "Manual review required" markiert (Operator-CRD-Änderung) | `origin/chore/upgrade-kube-prometheus-stack-88.1.3` Branch war Basis-veraltet (vor allen anderen Fixes des Tages) und wurde NICHT gemergt, nur die eine Zeile (`targetRevision`) manuell übernommen. Beim Pre-Check unabhängig entdeckt: `prometheus-kube-prometheus-stack-prometheus-0` hing seit ~92 Min in `Init:0/1` mit demselben `fsck`-Fehler wie beim gitea-postgresql-/windows-ad-Vorfall vom selben Tag (Volume `pvc-73e5e5c2-...` auf `k3s-02a`, einem Worker) — vor dem Versions-Hop mit derselben Helper-Pod/`fsck -y`-Technik repariert. Cluster-weiter Sweep aller Longhorn-Volumes danach durchgeführt: keine weiteren betroffenen Volumes gefunden. Beim manuellen Stop-Versuch (StatefulSet auf 0) zeigte sich: nicht ArgoCD-selfHeal, sondern der Prometheus-Operator selbst reconciled `spec.replicas` aus der `Prometheus`-CR zurück — schneller als jeder manuelle Scale-Versuch; da das Volume ohnehin schon attached war, war das Stoppen aber gar nicht nötig, `fsck -y` lief direkt auf dem laufenden (aber mount-fehlschlagenden) Pod-Node |
| 2026-08-10 | 88.1.3 → 88.2.0 | Minor | Automatisch | Abgeschlossen | Automatisches Minor-Update durch homelab-version-checker, kein Operator-/CRD-Change (Operator bleibt v0.93.0); kube-state-metrics 8.1.3→8.2.0, Grafana 12.10.1→12.10.4, kein Breaking Change | Commit `f151da4` ("chore: auto-upgrade kube-prometheus-stack 88.1.3 → 88.2.0"), bereits vor dieser Session vom upgrade-agent committet und von ArgoCD gesynct; im Rahmen des Cluster-Upgrades am selben Tag nur nachverifiziert (Grafana `/api/health` 200, alle Pods Running) |
| 2026-08-21 | 88.3.0 → 88.5.3 | Minor | Manuell | Abgeschlossen | Operator nur Patch-Bump v0.93.0→v0.93.1 (laut Release-Notes zwei reine Bugfixes, keine CRD-Schema-Änderung), kein Dependency-Major-Bump (kube-state-metrics 8.2.0→8.4.0, Grafana 12.10.4→12.11.1, beides Minor) — daher ohne CRD-Pre-Apply direkt via GitOps gefahren | Teil der Sammel-Update-Runde 2026-08-21; Chart.yaml-Diff der Ziel-/Ausgangsversion vorab per GitHub geprüft, kein Cluster-Zugriff aus dieser Session verfügbar — Post-Upgrade-Verifikation (Pods/ArgoCD-Sync/Grafana-Health) muss lokal nachgeholt werden |
| 2026-08-24 | 88.5.3 → 88.5.4 | Minor (Patch) | Automatisch | Abgeschlossen | Commit `29c4ba5`, bislang nicht in diesem Changelog erfasst, jetzt nachgetragen | — |
| 2026-08-30 | 88.5.4 → 88.6.1 | Minor | Manuell | Abgeschlossen | Kein Operator-Bump (bleibt v0.93.1), keine CRD-Änderungen laut Commit-Notiz `af0b86f` — nur additive, optionale Gateway-API-Route-Unterstützung in Chart-Templates/values.yaml (nicht genutzt, Traefik-Ingress statt Gateway API) | Bislang nicht in diesem Changelog erfasst, jetzt nachgetragen |
| 2026-09-13 | 88.6.1 → 90.2.0 | Major (nominell, Chart-Version) | Manuell | Abgeschlossen | Nominell ein großer Sprung (88→90, 89.x komplett übersprungen), aber Operator bleibt v0.93.1 **unverändert** auf beiden Seiten bestätigt (kein CRD-Update nötig) — der Chart-Versionssprung stammt fast ausschließlich aus Dependency-Bumps: kube-state-metrics → 8.4.2, prometheus-node-exporter → 4.57.0, Grafana → 13.2.4 (bei uns bereits seit 88.x auf v13.2.0, also nur ein Patch-Sprung, nicht der eigentliche v12→v13-Breaking-Change-Schritt aus dem 89.x-Release). Die in 90.x entfernten ServiceMonitor-Legacy-Keys (`<component>.serviceMonitor.bearerTokenFile`, `kubelet.serviceMonitor.insecureSkipVerify`, `kubeApiServer.tlsConfig.caSecret`) wurden vorab per `grep` gegen `gitops/apps/monitoring.yaml` geprüft — keiner davon bei uns gesetzt, daher nicht betroffen | Teil der Sammel-Update-Runde 2026-09-13 (zusammen mit cert-manager, sealed-secrets, traefik, CDI). Direkter `targetRevision`-Bump ohne CRD-Pre-Apply (da Operator-Version identisch) — bewusste Abweichung vom sonst für diesen Chart üblichen vorsichtigen Stationsverfahren, da die Datenlage (identischer Operator, keine betroffenen Legacy-Keys) das rechtfertigte. Post-Upgrade: alle Pods Running, Grafana `/api/health` 200, ArgoCD Synced/Healthy |
| 2026-09-14 | 90.2.0 → 91.2.1 | Major | Manuell | Abgeschlossen | Diesmal ein echter Operator-Bump v0.93.1→v0.94.0, laut Policy zwingend manuell mit CRD-Pre-Apply. Breaking Changes geprüft, keine betrifft uns: Alertmanager verwirft jetzt Zero-Duration-Felder (`retention`/`clusterGossipInterval`/`clusterPushpullInterval`/`clusterPeerTimeout`) statt sie als CLI-Flag durchzureichen (Startup-Crash-Risiko) — wir setzen nur `retention: 120h` (non-zero), die anderen drei bleiben unset, nicht `0`; Webhook-`matchConditions`-Rendering-Änderung (PR #7275) betrifft nur `prometheusOperator.admissionWebhooks`-Customization, die wir nicht nutzen; RBAC-Verschärfung (keine Wildcard-Verben mehr im Operator-ClusterRole) ist rein additiv-restriktiv. CRD-Schema-Änderungen laut Operator-Release-Notes nur additiv (neue Felder bei ScrapeConfig/Prometheus/Alertmanager-CRD), ServiceMonitor/PodMonitor/PrometheusRule unverändert | Standard-Stationsverfahren: Backup (PrometheusRules/Monitors/Dashboards/Alertmanager-Secret), alle 10 CRDs vorab `server-side --force-conflicts` applyed, dann `targetRevision`-Bump. Kurzer Anzeige-Lag direkt nach dem Sync: `kubectl get deployment` zeigte für ~10-20s noch das alte Operator-Image, `argocd app diff` zeigte kurz veraltete CRD-Annotationen im Cache — beides reine Propagations-/Cache-Verzögerung, kein echtes Problem, mit `argocd app get --hard-refresh` sofort korrekt bestätigt. Alertmanager lief seit diesem Upgrade auf v0.34.0 (neuer Chart-Default), Prometheus unverändert v3.14.0-distroless. Post-Upgrade: alle Pods Running, Prometheus/Alertmanager `RECONCILED=True`/`AVAILABLE=True`, keine Operator-Log-Fehler, 35 PrometheusRules + 13 ServiceMonitors weiterhin vorhanden, Longhorn durchgehend healthy (der historisch riskante Teil bei diesem Chart), Grafana `/api/health` 200 |
| 2026-09-20 | 91.2.1 → 91.4.1 | Minor | Manuell | Abgeschlossen | Operator-Version unverändert (v0.94.0), kein CRD-Update nötig. Subcharts kube-state-metrics 8.4.2→8.5.0 und grafana 13.2.4→13.2.5 gebumpt. kube-state-metrics-Pod-Labels lassen jetzt `helm.sh/chart` weg (verhindert unnötige Pod-Neustarts bei künftigen Chart-Bumps, die das Chart-Label sonst bei jedem Bump ändern würde) — dadurch in diesem Zug ein einmaliger kube-state-metrics-Pod-Neustart (erwartet, bestätigt). Neues optionales Grafana-Operator-Datasource-Feature (`grafana.operator.datasourcesEnabled`, Default `false`) von uns nicht genutzt | Teil der Update-Runde 2026-09-19/20 (zusammen mit traefik, k3s v1.37.0, ArgoCD v3.5.3). Auto-Sync via `selfHeal` lief ohne manuellen Eingriff durch (Push→Sync <1 Min). Post-Upgrade: alle Pods Running, Longhorn healthy, Grafana/Prometheus/Alertmanager unauffällig |
| 2026-09-26 | 91.4.1 → 91.6.0 | Minor | Manuell | Abgeschlossen | Operator v0.94.0→v0.94.1 (Patch), Prometheus v3.14.0→v3.15.0, Alertmanager v0.34.0→v0.34.1. Keine Breaking Changes (Prometheus 3.15 deprecatet nur `--log.level`, von uns nicht gesetzt). CRD-Diff rein additiv (alle 10 CRDs trotzdem vorab server-side applied, Standardprozedur), Operator-ClusterRole-Diff ist reine Umstrukturierung (finalizers-Regel in eigenen Block verschoben, gleiche effektiven Rechte) | Anlass: Nutzer erhielt zuvor Benachrichtigungen über vermeintliche "Prometheus-Crashloops" — Untersuchung ergab, der Prometheus-Pod selbst hatte 0 Restarts und keine CrashLoopBackOff-Alerts; tatsächliche Ursache war ein `io-watchdog`-Bug (fehlendes `O_TRUNC`, siehe `k3s.md`-Stolperfalle), der `k3s-04a` mehrfach grundlos neu startete und dadurch die Longhorn-Replica des Prometheus-Volumes (`pvc-73e5e5c2`) wiederholt in R/W-Timeout schickte → `PrometheusOutOfOrderTimestamps`-Alerts. Bug gefixt und ausgerollt, bevor dieses Chart-Update lief. Post-Upgrade: alle 3 Kern-Images (Operator/Prometheus/Alertmanager-Config-Reloader) korrekt auf neuen Versionen, kurzer bekannter ArgoCD-CRD-Sync-Cache-Lag (~1 Min, siehe Stolperfalle vom 91.2.1→91.2.1-Hop) selbst aufgelöst, keine neuen Prometheus-Log-Fehler, alle 36 PrometheusRules + 14 ServiceMonitors weiterhin vorhanden, Grafana erreichbar |
| 2026-09-28 | 91.6.0 → 91.8.0 | Minor | Automatisch (upgrade-agent, Commit `d39c148`) | Abgeschlossen | Nachträglich dokumentiert am 2026-10-03. Operator unverändert (v0.94.1), keine CRD-Änderung; Subcharts prometheus-node-exporter 4.57.0→4.59.0 (Service-Template bekommt optionale `prometheusScrape`-Annotation, Default aus) und grafana 13.2.5→13.2.6. Chart-`values.yaml` zwischen 91.6.0 und 91.8.0 identisch | Vom Upgrade-Agent direkt auf `main` committet (AUTO-Klasse), ArgoCD-Auto-Sync hat ausgerollt, App blieb Synced/Healthy. Kein manueller Eingriff |
| 2026-10-03 | 91.8.0 → 91.9.0 | Minor | Manuell | Abgeschlossen | Operator unverändert (v0.94.1), keine CRD-/Template-Änderung. grafana-Subchart 13.2.6→13.2.7 (Grafana 13.2.2→13.2.3, einmaliger Grafana-Pod-Neustart), node-exporter-Subchart bekommt expliziten Default `prometheusScrape: false` (wir scrapen per ServiceMonitor, keine Auswirkung) | Teil der Update-Runde 2026-10-03. Wie bei Traefik: Revision wird erst aktiv, nachdem `root-infrastructure` per hard-refresh die geänderte `targetRevision` übernommen hat. Post-Upgrade: App Synced/Healthy, keine fehlerhaften Pods |
| 2026-10-17 | 91.9.0 → 92.10.1 | Major (Chart) | Manuell | Abgeschlossen | Major-Bump (91→92, plus 10 Minor-Releases) kommt ausschließlich vom **Grafana-Subchart 13 → 14**, der jetzt ein striktes `values.schema.json` mitbringt (Helm validiert Typen bei install/upgrade/template, z. B. numerische `image.tag` oder gequotete Zahlen/Booleans werden abgelehnt). Prüfung per `helm template` beider Chart-Versionen mit **unseren echten Values** (`spec.source.helm.values` aus `gitops/apps/monitoring.yaml`): Schema-Validierung bestanden, 127 Ressourcen alt wie neu, nach Normalisierung des Chart-Versionslabels nur: `nodeSelector: kubernetes.io/os: linux` neu als Default bei Operator/Prometheus/Alertmanager/certgen-Jobs (wirkungslos, alle Nodes Linux), Grafana 13.2.3 → 13.2.4, k8s-sidecar 2.11.2 → 2.14.1, kube-webhook-certgen 1.8.9 → 1.11.0, node-exporter-Subchart 4.59 → 4.60 (kein gerenderter Diff). Operator unverändert v0.94.1, `charts/crds` **identisch** (kein CRD-Pre-Apply), PrometheusRule-Inhalte identisch (0 geänderte Alerts) | Teil der Update-Runde 2026-10-17 (OS-Updates DNS/Master/Worker, ArgoCD, Traefik, KubeVirt, kube-prometheus-stack). Backup von PrometheusRules/Monitoren vorab (36 Regeln, 14 Monitore). Erwartet und bestätigt: durch den neuen `nodeSelector` rollen Prometheus und Alertmanager einmal neu (Prometheus kurz `Degraded`, WAL-Replay ~1–2 Min.), zusätzlich Operator und Grafana. Post-Upgrade: App Synced/Healthy, 49 aktive Targets alle up, keine Prometheus-Log-Fehler, alle 36 Regeln + 14 Monitore vorhanden, Grafana `/api/health` 200 |

**Nicht produktiv gelandeter Zwischenschritt:** Commit `85b2150` ("chore: upgrade kube-prometheus-stack 86.2.3 → 86.3.2", Auto-Upgrade durch den upgrade-agent, 2026-06-22) existiert nur auf dem nie gemergten Branch `origin/chore/upgrade-kube-prometheus-stack-86.3.2`. Er wurde durch die manuelle Migration auf 87.3.0 (`ab63282`, 2026-06-29) überholt und ist nie in `main`/den Cluster gelangt — daher kein Eintrag in der Changelog-Tabelle oben.
| 2026-10-24 | 92.10.1 → 92.13.1 | Minor | Manuell | Abgeschlossen | Prometheus-Operator unverändert v0.94.1. Per `helm template` alt/neu mit unseren Values geprüft (137 Objekte, keine hinzugefügt/entfernt, kein CRD-Diff): (1) **Admission-Webhook-Secret** `kube-prometheus-stack-admission` wird von `Opaque` (`ca`/`cert`/`key`) auf `kubernetes.io/tls` (`ca.crt`/`tls.crt`/`tls.key`) umgestellt (92.13.0, PR #7373) — der certgen-Job bekommt `--secret-type=kubernetes.io/tls`, die Job-Role darf das Secret dafür löschen und neu anlegen, Operator-Args und Operator-ServiceMonitor zeigen auf die neuen Keys; (2) Operator-ClusterRole bekommt die `*/finalizers`-Rechte zurück (92.13.1); (3) kubelet-ServiceMonitor droppt `container_memory_swap` nicht mehr (etwas mehr Series); sonst nur neue optionale Values (Maps für additional Monitors, `serviceMonitor.scrapeClass`) | Teil der Update-Runde 2026-10-24, als Letztes. Migration lief automatisch: Secret neu erstellt mit Typ `kubernetes.io/tls`, Operator mit `--web.cert-file=/cert/tls.crt` neu gerollt, keine Operator-Fehler. Webhook per `kubectl apply --dry-run=server` getestet: gültige PrometheusRule akzeptiert, kaputte Expression abgelehnt. App Synced/Healthy |
| 2026-11-06 | 92.13.1 → 92.21.0 | Minor | Manuell | Abgeschlossen | Per `helm template` mit unseren Values geprüft (137 Objekte, keine hinzugefügt/entfernt): Operator/config-reloader 0.94.2 (CRDs nur Versionslabel, **kein Schema-Diff**), Alertmanager 0.34.2, Grafana 13.3.0 (Subchart 14.0.1 → 14.4.0, bleibt Major 14 — die vom upgrade-agent auf Branch `chore/upgrade-kube-prometheus-stack-92.17.0` gemeldete „Grafana-Major-Sprung auf 14“ war bereits seit 92.10.1 umgesetzt), k8s-sidecar 2.14.3, kube-state-metrics bekommt `nodeSelector kubernetes.io/os: linux`, Prometheus 3.15.1. **Bewusst nicht 92.21.2**: bringt Prometheus 3.16.0, erst am 2026-11-05 erschienen (dessen `[CHANGE]`-Punkte — Remote-Write-Metriken, Exemplar-Label-Prüfung, HTTPS-Default bei TLS-Webconfig — beträfen uns nicht) | Teil der Update-Runde 2026-11-06 (OS-Updates DNS/Master/Worker, k3s v1.37.2, ArgoCD v3.5.7, Traefik, gitea-actions, blackbox-exporter, MetalLB, sealed-secrets, kube-prometheus-stack). Rollout ok, ArgoCD-Sync Succeeded, 52/52 Targets up, 264 Regeln (nach erster Auswertung alle `ok`; Gruppe `updates` läuft stündlich und war direkt nach dem Neustart noch `unknown`), keine Alerts außer Watchdog, Windows-DC-Probes = 1, Grafana `/api/health` 200 |
| 2026-11-12 | 92.21.0 → 93.2.2 | **Major** (Chart-Major 93) | Manuell | Abgeschlossen | Per `helm template` alt/neu mit unseren Values (+ semantischer Diff nach (Kind, Namespace, Name)): keine Objekte hinzugefügt/entfernt. Operator/config-reloader v0.94.2 → v0.95.2, Prometheus v3.15.1 → **v3.16.0**, Alertmanager v0.34.2 → **v0.35.0**, Grafana 13.3.0 → 13.3.1, kube-webhook-certgen 1.11.0 → 1.11.1. node-exporter: Probe-Timeout 1 → 5 s, restriktiverer SecurityContext (`allowPrivilegeEscalation: false`, `drop: ALL`, `seccompProfile: RuntimeDefault`). Operator-ClusterRole: `+alertmanagerconfigs/status`, `delete` auf Pods entfällt (laut UPGRADE.md „From 92.x to 93.x“ die einzigen Änderungen, keine umbenannten/entfernten Values). **CRDs (10 Stück) vorab server-side angewendet** (`kubectl apply --server-side --force-conflicts`, Diff rein additiv: `labels` an Route, `alertmanagerConfigFileSystemMode`, CEL-Regel `httpConfig`-Pflicht) | Nach dem Bump meldete ArgoCD 3.6 `ComparisonError` (Server-Side-Diff, Dry-Run der `ValidatingWebhookConfiguration` ohne `clientConfig`/`sideEffects`/`admissionReviewVersions` abgelehnt) → App stand auf `Unknown`. Fix: Annotation `argocd.argoproj.io/compare-options: ServerSideDiff=false` in `gitops/apps/monitoring.yaml` (siehe argocd.md). Danach Synced/Healthy; Verifikation: alle neuen Images laufen, 0 Targets down (65 up), 3/3 Blackbox-Probes = 1, 0 Alerts (außer Watchdog), Grafana extern 302 (SSO). **Reihenfolge-Lehre:** KPS erst *nach* einem ArgoCD-3.6-Bump immer mit SSD-Opt-out prüfen |
| 2026-12-07 | 93.3.0 → 94.5.0 | **Major** (Chart-Major 94) | Manuell | Abgeschlossen | 93.2.2 → 93.3.0 hatte der upgrade-agent automatisch eingespielt (`b9426a1`). `helm template` 93.3.0/94.5.0 mit unseren Values: keine CRD-/Operator-Änderung; Grafana 13.3.2 (Liveness `/healthz`), Alertmanager v0.35.1 ohne SA-Token-Mount, node-exporter v1.13.1 mit neuen Filesystem-Excludes (`/var/lib/kubelet/...`, overlay), Admission-Job-RBAC enger | Update-Runde 2026-12-07, zuletzt. Mit im selben Zug: neue Alerts `OSAutoUpgradeStale`/`OSAutoUpgradeFailed`, `OSUpdatesPending` 3d → 7d, und **dns02 als Scrape-Ziel** nachgetragen (war seit 2026-08-26 aktiv, aber nie gescrapt) |
| 2026-12-18 | 94.5.0 → 96.8.1 | **Major** (zwei Chart-Majors) | Manuell | Abgeschlossen | `helm template` alt/neu mit unseren Values (137 → 138 Objekte, +ConfigMap `grafana-sidecar-reload`). **95.x:** Grafana-Subchart 14.7 → 15.x behebt **GHSA-w924-56xw-8jfv** — die Dashboard-Sidecars schickten die Grafana-Admin-Credentials (`REQ_USERNAME/REQ_PASSWORD`) bei jedem Request mit, auch beim Laden von `*.url`-Keys aus gelabelten ConfigMaps/Secrets beliebiger Namespaces; neuer Reload per Skript mit `GRAFANA_API_*`. Eigene `REQ_*`-Overrides gibt es bei uns nicht (Chart würde sonst nicht rendern). **96.x:** Alertmanager standardmäßig `-distroless` (keine Shell, kein `cat`; `amtool` vorhanden) → Befehl in `docs/monitoring-dokumentation.md` (Config-Validierung) auf `amtool config show` umgestellt. Operator 0.96.0 (CRDs nur additiv), Prometheus 3.16.0 → 3.17.0 (eine Woche alt, enthält Security-Fixes; `[CHANGE]`-Punkte OTLP/`info()`/`__type__`/LB-IP-SD betreffen uns nicht), Grafana 13.3.2 → 13.4.0, k8s-sidecar 2.18.0, kube-state-metrics 2.21.0; keine Alert-Regel entfernt oder umbenannt. `ServerSideDiff=false`-Annotation (Falle 2026-11-12) bleibt | Teil der Update-Runde 2026-12-18 (OS DNS/Master/Worker, k3s v1.37.4, ArgoCD 3.6.7, Traefik, blackbox-exporter, cert-manager, Longhorn, kube-prometheus-stack). Rollout ok, ArgoCD Succeeded, 66/66 Targets up, 281 Regeln ohne Fehler. Grafana: erster Sidecar-Reload beim Start scheiterte (Grafana noch nicht oben), Grafana hat die Dashboards aber beim eigenen Start eingelesen (`finished to provision dashboards`) — folgenlos. Offen danach nur selbstheilende `PodCrashLooping` (Longhorn-CSI vom Rollout) und ein `CPUThrottlingHigh` pending in `paperless` (unabhängig) |
| 2026-12-19 | 96.8.1 → 96.8.2 | Minor (Patch) | Automatisch (upgrade-agent, `86f734f`) | Abgeschlossen | Nachträglich dokumentiert am 2026-12-26, Inhalt nicht separat geprüft | Vom Agent direkt auf `main` committet |
| 2026-12-26 | 96.8.2 → 96.10.0 | Minor | Automatisch (upgrade-agent, `67f25f0`) | Abgeschlossen | Nachgeprüft per `helm template` mit unseren Values: keine CRD-Änderung, Operator unverändert v0.96.0; Images Grafana 13.4.0 → 13.4.1, k8s-sidecar 2.18.0 → 2.19.0, certgen 1.11.3 → 1.11.4 | Verifiziert: Synced/Healthy, keine Restarts, 66/66 Targets up, 36 Regeln, Grafana `/api/health` 200 |

### Reklassifizierungen (Minor → Major)

| Datum Erkennung | Ursprünglicher Changelog-Eintrag (Datum) | Grund der Reklassifizierung | Erneute Benachrichtigung gesendet am |
|---|---|---|---|

## Manuelle Vorgehensweise (bei Major/Breaking Change)

### Strategie: Stufenweises Upgrade über Breaking-Change-Stationen

Jeder Major-Bump kann CRD-Änderungen enthalten. Die Reihenfolge ist zwingend:

1. **CRDs manuell applyen** (server-side apply, vor dem ArgoCD-Sync)
2. **`targetRevision` in Git ändern** und pushen
3. **ArgoCD-Sync** abwarten und verifizieren
4. **Weiter zur nächsten Station**

> Zwischen den unten dokumentierten Breaking-Change-Versionen kann man innerhalb
> einer Major-Linie direkt springen, da dort keine dokumentierten Breaking
> Changes auftreten (siehe Changelog-Tabelle oben für die real durchgeführten Sprünge).

### Voraussetzungen

**Backup anlegen:**

```bash
kubectl get prometheusrules -n monitoring -o yaml > ~/monitoring-backup/prometheusrules-$(date +%Y%m%d).yaml
kubectl get servicemonitors,podmonitors -n monitoring -o yaml > ~/monitoring-backup/monitors-$(date +%Y%m%d).yaml
kubectl get configmap -n monitoring -l grafana_dashboard=1 -o yaml > ~/monitoring-backup/grafana-dashboards-$(date +%Y%m%d).yaml
kubectl get secret -n monitoring alertmanager-kube-prometheus-stack-alertmanager -o yaml > ~/monitoring-backup/alertmanager-secret-$(date +%Y%m%d).yaml
kubectl get pvc -n monitoring > ~/monitoring-backup/pvcs-$(date +%Y%m%d).txt
```

**ArgoCD vorbereiten:** Vor dem Upgrade Auto-Sync für die monitoring-App deaktivieren, damit CRDs zuerst manuell applyed werden können:

```bash
argocd app set kube-prometheus-stack --sync-policy none
# Alternativ in der ArgoCD-UI: App → Details → Sync Policy → None
```

**Grafana Deployment-Strategy auf `Recreate`:** Grafana verwendet ein RWO-Longhorn-PVC. Beim Rolling Update versucht der neue Pod das PVC zu mounten während der alte es noch hält — das führt zu `Multi-Attach`-Fehler, neuer Pod hängt in `Init:0/1`. Bereits dauerhaft in `gitops/apps/monitoring.yaml` gesetzt:

```yaml
grafana:
  persistence:
    enabled: true
    storageClassName: longhorn
    size: 10Gi
  deploymentStrategy:
    type: Recreate   # verhindert Multi-Attach bei jedem Upgrade
```

Kurze Grafana-Downtime (~30s) beim Upgrade, aber kein manuelles Eingreifen mehr nötig.

**Konflikt-Flag:** `--force-conflicts` ist in allen CRD-Befehlen dieses Runbooks gesetzt. Der `argocd-controller` ist Field Manager der CRDs — der Konflikt ist erwartet und mit diesem Flag sicher auflösbar.

### Generisches Vorgehen pro Station (CRD-Update nötig)

```bash
# 1. CRDs für die Ziel-Operator-Version applyen
BASE="https://raw.githubusercontent.com/prometheus-operator/prometheus-operator/vX.Y.Z/example/prometheus-operator-crd"
for crd in alertmanagerconfigs alertmanagers podmonitors probes prometheusagents prometheuses prometheusrules scrapeconfigs servicemonitors thanosrulers; do
  kubectl apply --server-side --force-conflicts -f "${BASE}/monitoring.coreos.com_${crd}.yaml"
done

# 2. targetRevision in gitops/apps/monitoring.yaml setzen, committen, pushen
git add gitops/apps/monitoring.yaml
git commit -m "chore(monitoring): upgrade kube-prometheus-stack <ALT> → <NEU>"
git push

# 3. Sync abwarten
argocd app sync kube-prometheus-stack --timeout 300
argocd app wait kube-prometheus-stack --health --timeout 300

# 4. Verifizieren
kubectl get pods -n monitoring
kubectl get prometheusrules -n monitoring
kubectl get servicemonitors -n monitoring
```

### Dokumentierte Breaking-Change-Stationen (aus der historischen Migration 55.5.0 → 87.3.0)

| Station | Chart-Version | Operator | Besonderheit |
|---------|--------------|---------------------|--------------|
| Start   | 55.5.0       | v0.70.0             | Ist-Zustand bei Runbook-Erstellung |
| 1       | 55.5.0 → 62.x  | v0.76.0             | `*SelectorNilUsesHelmValues` deprecated |
| 2       | 62.x → 67.x  | v0.79.0             | **Prometheus 3.x wird Default** |
| 3       | 67.x → 69.x  | v0.80.0             | CRD-Update |
| 4       | 69.x → 71.x  | v0.82.0             | `podDisruptionBudget.enabled` jetzt explizit nötig |
| 5       | 71.x → 73.x  | —                   | **K8s ≥1.25 erforderlich, PodSecurityPolicy entfernt** |
| 6       | 73.x → 75.x  | v0.83.0             | CRD-Update + Namenspräfix-Änderung `additionalPrometheusRules` |
| 7       | 75.x → 76.x  | v0.84.1             | CEL-Validierung in CRDs → K8s ≥1.25 |
| 8       | 76.x → 77.x  | v0.85.0             | CRD-Update |
| 9       | 77.x → 78.x  | v0.86.0             | CRD-Update |
| 10      | 78.x → 79.x  | —                   | **Grafana Default-Passwort entfernt** |
| 11      | 79.x → 80.x  | v0.87.0             | CRD-Update |
| 12      | 80.x → 81.x  | v0.88.0             | CRD-Update |
| 13      | 81.x → 84.5.0| v0.89.0             | CRD-Update |
| 14      | 84.5.0 → 85.1.3 | v0.90.1 (unverändert) | Distroless Images Default |
| 15      | 85.1.3 → 85.3.3 | v0.90.1 (unverändert) | Maintenance (Grafana 12.4.1) |
| 16      | 85.3.3 → 86.2.0 | **v0.91.0**           | CRD-Update + Prometheus 3.12 |
| 17      | 86.2.0 → 86.2.3 | v0.91.0 (unverändert) | Maintenance (Grafana 12.4.5, kube-state-metrics 7.4.1) |
| 18      | 86.2.3 → 87.3.0 | **v0.92.0**           | CRD-Update + Grafana 12.7.1 + kube-state-metrics 7.5.1 |
| 19      | 87.3.0 → 87.10.1 | v0.92.0 → v0.92.1 | Automatisches Minor-Update (Commit `a7d6250`); Operator-Patch-Bump ohne CRD-Schema-Änderung |
| 20      | 87.10.1 → 87.15.1 | v0.92.1 (unverändert) | Automatisches Minor-Update (Commit `af699f0`), reine Dependency-Image-Updates |
| 21      | 87.15.1 → 87.17.0 | v0.92.1 (unverändert) | Automatisches Minor-Update (Commit `35e4ad9`), Scrape-Config-Ergänzung kube-scheduler-Metriken |
| 22      | 87.17.0 → 87.19.2 | v0.92.1 (unverändert) | Manuelles Minor-Update, kube-state-metrics Dependency-Major-Bump 7.8.1→8.0.0 (CiliumNetworkPolicy-Drop, nicht genutzt), Grafana 12.8.1 |
| 23      | 87.19.2 → 88.1.3 | **v0.93.0** | CRD-Update (alle 10 CRDs), sonst keine Breaking Changes laut UPGRADE.md |

### Besondere Breaking Changes im Detail

**Prometheus 3.x Default (Station 2, Chart 67.x):** Kritischster Schritt der gesamten Migration.

```bash
# Aktuelle Prometheus-Version im Cluster
kubectl get prometheus -n monitoring kube-prometheus-stack-prometheus -o jsonpath='{.spec.version}'

kubectl exec -n monitoring \
  $(kubectl get pods -n monitoring -l app.kubernetes.io/name=prometheus -o jsonpath='{.items[0].metadata.name}') \
  -- /bin/prometheus --version 2>&1 | head -1
```

Bekannte Breaking Changes: `remote_write` API-Änderungen (Remote Write 2.0), einige deprecated Flags entfernt, native Histogramme als Default in manchen Metriken, `--query.lookback-delta` Default geändert. Falls explizit auf Prometheus 2.x verbleiben:

```yaml
prometheus:
  prometheusSpec:
    image:
      tag: v2.55.0
```

Chart 67.x/68.x droppt zudem standardmäßig mehrere High-Cardinality-Buckets — falls eigene Relabeling-Rules diese gezielt behalten, prüfen:

```bash
kubectl get prometheusrules -n monitoring -o yaml | grep -E "apiserver_request_sli|apiserver_request_slo|etcd_request_duration|csi_operations|storage_operation"
```

**PodSecurityPolicy entfernt (Station 5, Chart 73.x):** Voraussetzung K8s ≥1.25.

```bash
kubectl version --short | grep Server
grep -r pspEnabled gitops/
grep -r pspAnnotations gitops/
```

**Grafana Default-Passwort entfernt (Station 10, Chart 79.x):** Vorher aktuelles Passwort sichern oder explizit setzen (idealerweise via Sealed Secret):

```bash
kubectl get secret -n monitoring kube-prometheus-stack-grafana -o jsonpath='{.data.admin-password}' | base64 -d
```

**CRD-Update v0.91.0 (Station 16, Chart 86.2.0):** ScrapeConfig-Mutual-Exclusion für basicAuth/authorization/oauth2, neues `healthFilter`; AlertmanagerConfig-Validierungen für VictorOps/OpsGenie/Email; neue Feature-Gates `PrometheusShardRetentionPolicy`/`PrometheusTopologySharding`; SigV4-Feld `externalId`; ThanosRuler `cipherSuites`/`curves`.

**CRD-Update v0.92.0 (Station 18, Chart 87.3.0):** Alle 10 CRDs Schema-Änderungen (keine neuen CRD-Arten). `PrometheusTopologySharding`/`PrometheusShardRetentionPolicy` Beta (jetzt standardmäßig aktiv); URL-Validierung für OAuth2 `tokenUrl` und RemoteRead `url`; neues Feld `staleSeriesCompactionThreshold` in TSDBSpec; neues Feld `payload` im Webhook-Receiver.

### Abschluss-Verifikation

```bash
kubectl get deployment -n monitoring kube-prometheus-stack-operator \
  -o jsonpath='{.spec.template.spec.containers[0].image}'; echo

kubectl get pods -n monitoring
kubectl get crds | grep monitoring.coreos.com

kubectl exec -n monitoring \
  $(kubectl get pods -n monitoring -l app.kubernetes.io/name=prometheus -o name | head -1) \
  -- /bin/prometheus --version 2>&1 | head -1

curl -s -o /dev/null -w "%{http_code}" https://grafana.reckeweg.io/api/health
kubectl get alertmanager -n monitoring
argocd app get kube-prometheus-stack
```

**Erwartete Ergebnisse nach erfolgreichem Upgrade auf 87.3.0 (Referenzwerte der letzten Major-Station):**
- Prometheus-Operator: `v0.92.0`
- Prometheus: `3.x` (Distroless-Image)
- Alertmanager: `v0.32.2`
- Grafana: `12.7.1`, HTTP Status: `200`
- kube-state-metrics: `7.5.1`
- Alle 10 CRDs: `Healthy`
- ArgoCD: `Synced`, `Health Status: Healthy`

Auto-Sync danach wieder aktivieren:

```bash
argocd app set kube-prometheus-stack --sync-policy automated --self-heal --auto-prune
```

## Bekannte Stolperfallen / Lessons Learned

- **CRD-Konflikt beim apply:** `argocd-controller` ist Field Manager der CRDs — Konflikt ist erwartet und normal, immer `--server-side --force-conflicts` verwenden.
- **ArgoCD meldet OutOfSync nach CRD-Update:** Erwartet, da ArgoCD Ist-Zustand (neue CRDs) mit Soll-Zustand (alte Chart-Version) vergleicht. Deshalb immer CRDs applyen **und dann sofort** `targetRevision` ändern + sync. Bei bekanntem PrometheusRule-`/spec`-Problem in der ArgoCD-App-Definition:
  ```yaml
  ignoreDifferences:
    - group: monitoring.coreos.com
      kind: PrometheusRule
      jsonPointers:
        - /spec
  ```
- **ArgoCD-Sync hängt: "another operation is already in progress":** Tritt auf, wenn ein vorheriger Sync nicht sauber abgeschlossen wurde.
  ```bash
  argocd app terminate-op kube-prometheus-stack
  sleep 10 && argocd app sync kube-prometheus-stack --timeout 300
  # Falls weiterhin blockiert:
  kubectl patch application kube-prometheus-stack -n argocd --type merge -p='{"operation": null}'
  kubectl rollout restart statefulset -n argocd argocd-application-controller
  argocd app sync kube-prometheus-stack --timeout 300
  ```
- **Prometheus-Operator startet nicht nach CRD-Update:** Race Condition (Operator startet bevor CRD `Established` ist) — `kubectl rollout restart deployment -n monitoring kube-prometheus-stack-operator`.
- **Grafana CrashLoopBackOff: "Only one datasource per organization can be marked as default":** Tritt bei jedem Grafana-Versionssprung auf, solange `loki-stack` die Loki-Datasource mit `isDefault: true` deployed. **Dauerhaft gefixt am 2026-05-03** in `gitops/apps/loki.yaml` mit explizitem Datasource-Override (`isDefault: false`, `defaultDatasourceEnabled: false`). Notfall-Sofortfix falls ArgoCD den Fix noch nicht gesynct hat (erst anwenden, wenn Grafana bereits crasht, nicht vorher):
  ```bash
  kubectl get pods -n monitoring -l app.kubernetes.io/name=grafana -w
  kubectl patch configmap loki-stack -n monitoring --type merge \
    -p='{"data":{"loki-stack-datasource.yaml":"apiVersion: 1\ndatasources:\n- name: Loki\n  type: loki\n  access: proxy\n  url: \"http://loki-stack:3100\"\n  version: 1\n  isDefault: false\n  jsonData:\n    {}"}}'
  kubectl rollout restart deployment -n monitoring kube-prometheus-stack-grafana
  ```
- **Grafana sync-Fehler "spec.strategy.rollingUpdate Forbidden when type is Recreate":** Tritt auf, wenn das Deployment im Cluster noch `RollingUpdate` gesetzt hat, aber values.yaml bereits `Recreate` konfiguriert.
  ```bash
  kubectl patch deployment -n monitoring kube-prometheus-stack-grafana --type merge \
    -p='{"spec":{"strategy":{"type":"Recreate","rollingUpdate":null}}}'
  kubectl patch application kube-prometheus-stack -n argocd --type merge -p='{"operation": null}'
  argocd app sync kube-prometheus-stack --timeout 300
  ```
- **Grafana-Passwort nach 79.x unbekannt:** `kubectl get secret -n monitoring kube-prometheus-stack-grafana -o jsonpath='{.data.admin-password}' | base64 -d`
- **Auto-Upgrade-Vorsicht bei diesem Chart:** Anders als bei den meisten anderen Diensten koppelt kube-prometheus-stack Minor-Versionssprünge fast immer an Operator/CRD-Änderungen. Ein rein numerisch als "Minor" erkannter Sprung (z.B. 86.2.3→87.3.0 wäre nominell minor, enthielt aber ein CRD-Update auf v0.92.0) kann trotzdem manuelles Eingreifen erfordern — der Versions-Checker sollte für diesen Chart nicht blind auf SemVer-Minor vertrauen.
- **Sub-Dependency-Major-Bumps innerhalb eines Chart-Minor-Releases:** Der Chart bündelt kube-state-metrics, Grafana und weitere Sub-Charts als Dependencies mit eigenem SemVer. Ein chart-seitig "minor" Sprung (z.B. 87.17.0→87.19.2) kann intern einen Major-Bump einer Dependency enthalten (hier: kube-state-metrics 7.8.1→8.0.0). Vor jedem Auto-/Manuell-Upgrade lohnt ein Blick auf `dependencies:` im `Chart.yaml` der Ziel-Version (`curl -s https://raw.githubusercontent.com/prometheus-community/helm-charts/kube-prometheus-stack-<VERSION>/charts/kube-prometheus-stack/Chart.yaml`) sowie ggf. das `Upgrading to vX` im README der Dependency, bevor man sich nur auf die Chart-eigene Versionsnummer verlässt.
- **Nie gemergter Zwischenschritt 86.3.2:** Der upgrade-agent hatte am 2026-06-22 automatisch 86.2.3→86.3.2 als PR-Branch vorbereitet (`origin/chore/upgrade-kube-prometheus-stack-86.3.2`), der jedoch nie gemergt wurde, da die manuelle Migration auf 87.3.0 bereits am 2026-06-29 direkt ab dem gleichen Basisstand (86.2.3) durchgeführt wurde. Branch kann bei Aufräumarbeiten gelöscht werden, sofern nicht anderweitig benötigt.

## Rollback-Plan
- CRD-Rollback ist riskant (ältere CRD-Version kann neuere Felder nicht validieren) — im Zweifel CRDs auf der neueren Version belassen und nur `targetRevision` zurücksetzen.
- `targetRevision` in `gitops/apps/monitoring.yaml` auf die vorherige funktionierende Version setzen, committen, pushen:
  ```bash
  git add gitops/apps/monitoring.yaml
  git commit -m "revert: kube-prometheus-stack zurück auf <ALT>"
  git push
  argocd app sync kube-prometheus-stack --timeout 300
  argocd app wait kube-prometheus-stack --health --timeout 300
  ```
- Nach Rollback: Grafana-Dashboards, Alertmanager-Config und PrometheusRules aus dem Pre-Upgrade-Backup wiederherstellen, falls durch den fehlgeschlagenen Versuch verändert.
- Auto-Sync erst nach bestätigt stabilem Zustand wieder aktivieren (`argocd app set kube-prometheus-stack --sync-policy automated --self-heal --auto-prune`).

## Referenzen
- Offizielles UPGRADE.md: https://github.com/prometheus-community/helm-charts/blob/main/charts/kube-prometheus-stack/UPGRADE.md
- prometheus-operator CRD Releases: https://github.com/prometheus-operator/prometheus-operator/releases
- ArtifactHub: https://artifacthub.io/packages/helm/prometheus-community/kube-prometheus-stack
- Lokale ArgoCD App: `gitops/apps/monitoring.yaml`
