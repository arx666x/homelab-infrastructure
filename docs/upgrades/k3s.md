# Upgrade Runbook: k3s (Cluster)

## Metadaten
- **Namespace:** n/a (Cluster-weite Komponente)
- **Aktuelle Version:** v1.37.4+k3s1
- **Quelle:** GitHub Releases (k3s-io/k3s) — https://github.com/k3s-io/k3s/releases
- **ArgoCD App-Name:** — (nicht ArgoCD-verwaltet, Ansible-Playbooks: update-master-nodes.yml / update-pi-nodes.yml)
- **Versions-Check-Quelle:** Manuell gegen GitHub Releases geprüft (kein automatisierter Checker; Cluster ist nicht GitOps/ArgoCD-verwaltet)
- **Major/Minor-Kriterium:** Sonderregel — k3s-Versionen sehen wie SemVer-Minor-Bumps aus (vX.Y.Z+k3sN), unterliegen aber der Kubernetes-Upgrade-Policy "keine Minor-Version überspringen". Ein Sprung über mehr als einen Minor-Hop erzwingt sequenzielle Zwischenschritte (inkl. ggf. Pflicht-Zwischenversionen wie v1.32.11 für den etcd-3.5→3.6-Übergang). Solche Minor-Hops werden daher **immer als Major (manueller Eingriff)** behandelt, nicht als automatisierbarer Minor-Bump. Reine Patch-Releases innerhalb derselben Minor-Version (z.B. v1.36.1→v1.36.2) gelten als unkritisch, werden aber mangels automatisiertem Checker ebenfalls manuell ausgeführt.

## Changelog

| Datum | Von → Nach | Typ | Ausführung | Status | Begründung | Notiz |
|---|---|---|---|---|---|---|
| unbekannt | ... | ... | ... | ... | Historie vor Einführung des strukturierten Runbooks nicht vollständig rekonstruierbar | — |
| 2026-04-28 | v1.28.x → v1.32.3 | Major | Manuell | Abgeschlossen | 4 Minor-Hops in Folge; zusätzlich Traefik-Swap v2→v3 als Breaking Change | Details zu diesem Sprung nicht mehr im Repo dokumentiert (vor Runbook-Datei) |
| 2026-05-04 | v1.32.3 → v1.35.4 | Major | Manuell | Abgeschlossen | 4 Runden (v1.32.3→v1.32.11→v1.33.11→v1.34.7→v1.35.4); Pflicht-Zwischenschritt v1.32.11 wegen etcd 3.5→3.6-Migration (benötigt etcd v3.5.26 vor Sprung auf v1.34+) | Doku ursprünglich in `k3s-upgrade-1.32-to-1.35.md` (388 Zeilen), später in Runbook zusammengeführt |
| 2026-05-17/18 | v1.35.4 → v1.36.0 | Major | Manuell | Abgeschlossen | 1 Minor-Hop; zusätzlich RPi-Kernel 6.18 hat `ip_tables`-Modul entfernt → nftables-Umstellung in update-pi-nodes.yml erforderlich | Playbook `update-pi-nodes.yml` im selben Zug gefixt |
| 2026-05-18 | v1.36.0 → v1.36.1 | Minor | Manuell | Abgeschlossen | Patch-Release, nur Bugfixes, kein Sonderfall | — |
| 2026-05-29 | v1.36.1 → v1.36.2 | Minor | Manuell | Abgeschlossen | Patch-Release, nur Bugfixes, kein Sonderfall; nftables-Fix aus v1.36.0-Upgrade weiterhin wirksam (RPis liefen bereits auf Kernel 6.18.34) | Dokumentiert in Commit "docs: k3s v1.36.2 upgrade dokumentiert" (2026-06-29) |
| 2026-08-10 | v1.36.2 → v1.36.3 | Minor | Manuell (Ansible) | Abgeschlossen | Patch-Release, nur Bugfixes, kein Sonderfall; zusätzlich OS-Paket-Update auf allen 9 Nodes | Alle 3 Master + alle 6 Worker aktualisiert. Vier separate Longhorn-Eviction-Timeouts (30 min, `longhorn_wait_timeout`) beim Rebuild des 50 GB `pvc-73e5e5c2` (kube-prometheus-stack-Prometheus-Volume) auf gmkt-01x, gmkt-03x, k3s-01a und k3s-06a — jedes Mal lief der Rebuild tatsächlich weiter/schloss kurz nach dem Ansible-Timeout ab (dreimal reines Timing, einmal auf gmkt-01x echter Stall durch `unexpected EOF` beim Datei-Sync, behoben durch Löschen des hängenden WO-Replicas und Neustart des Rebuilds). Betroffene Node-Läufe danach jeweils mit `--limit <node>` erneut angestoßen, kein Datenverlust, Volume blieb durchgehend `healthy`. **Empfehlung:** `longhorn_wait_timeout` in `update-master-nodes.yml`/`update-pi-nodes.yml` für Volumes >20GB auf 3600s erhöhen, siehe Stolperfalle unten. Nebenbefund (nicht durch k3s-Upgrade verursacht, aber durch Node-Drain ausgelöst): `gitea-actions-runner-0` verlor durch Reschedule während master01-Drain seine Registrierung (`invalid character '/' looking for beginning of value`), behoben durch StatefulSet scale 0→1 (nach Pause von ArgoCD-selfHeal); dadurch blockierter ChromeIQ-CI-Backlog löste sich danach selbst auf |
| 2026-09-12/13 | v1.36.4 (unverändert) | OS-Paket-Update, kein k3s-Bump | Manuell (Ansible) | Abgeschlossen | Größere Anzahl ausstehender OS-Pakete auf allen Nodes; k3s_version=v1.36.4+k3s1 (=Ist-Stand) an update-master-nodes.yml übergeben, damit nur OS-Update+Reboot läuft, kein Binary-Swap. Reihenfolge: DNS (dns01/dns02) → Master → Worker | DNS-Nodes über `update-dns-nodes.yml` (neueres, kanonisches Playbook für den aktuellen Zwei-Resolver-Aufbau ohne Keepalived/VIP; `update-dns.yml` ist die veraltete Vorgängerversion für den alten Single-Node-VIP-Aufbau). Master01 traf erneut den bekannten Longhorn-Eviction-Timeout beim `pvc-73e5e5c2`-Rebuild (reines Timing, s.o.) — daraufhin **`full_eviction`-Fix eingeführt** (siehe Stolperfalle unten): Master02+03 liefen danach in ~20 Min. statt vorher 30+ Min. **pro Node** durch, Longhorn blieb durchgehend `healthy`. Worker liefen mit `serial: 2` (seit 2026-08-21) komplett fehlerfrei durch (0× `FAILED - RETRYING`). **k3s-06a-Incident** (unabhängig vom Update, ~9h nach Abschluss des Worker-Laufs): Node hing hart (SSH-Handshake sofort vom Remote-Host gekappt, `containerd` down, Ping ging weiterhin) — Root Cause und Watchdog-Befund siehe eigene Stolperfalle unten. Nebenbei erledigt: verwaiste `homeassistant-config`-PVC (HA lief seit 2026-09-01 stabil auf der Diskstation, Cluster-Deployment `replicas: 0`) inkl. blockierendem `ha-export`-Leftover-Pod entfernt |
| 2026-09-19/20 | v1.36.4 → v1.37.0 | Major (1 Minor-Hop) | Manuell (Ansible) | Abgeschlossen | 1 Minor-Hop, laut Regel als Major behandelt. Etcd-Sprung v3.6.14→v3.7.1 vorab geprüft: etcd verlangt mindestens v3.6.11 für den Rolling-Upgrade nach 3.7 (Ist-Stand 3.6.14, also unkritisch, kein Pflicht-Zwischenschritt nötig — anders als beim 3.5→3.6-Sprung 2026-05). K8s-1.37-Release-Notes geprüft: einziges "ACTION REQUIRED"-Item war `SELinuxMount`-Feature-Gate GA (kann SELinux-Workloads brechen) — betrifft uns nicht, kein Node hat SELinux aktiviert (Debian ohne SELinux-Tooling/-Filesystem bestätigt auf Master+Worker). Übrige Deprecations (kube-proxy-Mode-Warnung, `scheduling.k8s.io` v1alpha2-Drop für DRA) ohne Auswirkung, da wir bereits nftables nutzen bzw. kein DRA einsetzen | etcd-Snapshot vor Mastern (`pre-upgrade-masters-20260919`) und nach Abschluss (`post-upgrade-k3s137-20260920`) auf gmkt-01x. Reihenfolge: Master (serial 1, ~15 Min) → Worker (serial 2, ~20 Min, inkl. worker01-Einzeltest vorab) → ArgoCD-Self-Upgrade im selben Zug (siehe `argocd.md`). Alle 9 Nodes fehlerfrei durch, 0× `FAILED - RETRYING` bei den Mastern, kein k3s-06a-Rückfall diesmal. Post-Upgrade: alle Nodes Ready auf v1.37.0+k3s1, keine degraded Pods, Longhorn durchgehend healthy, alle 29 ArgoCD-Apps Synced/Healthy, Gitea/Grafana per curl erreichbar. **Vorlauf-Besonderheit:** kubectl/MCP-K8s-Zugriff läuft seit 2026-09-15 standardmäßig über ein stark eingeschränktes Service-Account (`mcp-operator`/`mcp-viewer`, `KUBECONFIG=~/.kube/claude-agent.config`) ohne Schreibrechte auf Nodes/Deployments/Secrets/ArgoCD-Namespace — für Cordon/Drain/Longhorn-Patches musste in dieser Session explizit auf den vollen Admin-Kubeconfig (`~/.kube/config`) gewechselt werden (Nutzer-Freigabe eingeholt, siehe Stolperfalle unten) |
| 2026-09-26 | v1.37.0 (unverändert) | OS-Paket-Update, kein k3s-Bump | Manuell (Ansible) | Abgeschlossen | Reihenfolge DNS (dns01/dns02) → Master → Worker, `k3s_version` jeweils auf Ist-Stand gesetzt. Alle 9 Nodes fehlerfrei durch | Im Zuge der Master/Worker-Reboots kurzzeitig 3 bzw. 2 Longhorn-Volumes `degraded` (aktive Replica-Rebuilds nach dem `full_eviction`-Fix, kein Full-Rebuild, self-healed jeweils binnen 1-3 Min.) und `metallb-speaker` auf einem Node kurz in `CrashLoopBackOff` (`storage is (re)initializing` — API-Server-Watch-Cache kurz nach Reboot noch nicht bereit; durch Pod-Delete sofort behoben, DaemonSet hat ihn neu geschedult). Im Zuge dieses Updates auch der `io-watchdog`-`O_TRUNC`-Bug entdeckt und gefixt (siehe eigene Stolperfalle) — Auslöser war eine Nutzer-Meldung über vermeintliche "Prometheus-Crashloops" |
| 2026-10-03 | v1.37.0 → v1.37.1 | Minor (Patch) | Manuell (Ansible) | Abgeschlossen | Patch-Release innerhalb 1.37, kein Pflicht-Zwischenschritt. Release Notes geprüft: Backports (Fix Restore aus komprimiertem etcd-Snapshot, `--flannel-cni-conf`-Fix, Deploy-Controller re-applied Manifeste bei epoch-mtime), etcd v3.7.1-k3s1 → v3.7.1-k3s3 (nur nonblocking-Logging, gleiche Minor), kine 0.17.1, CoreDNS/Traefik/containerd unverändert, Sicherheitshärtung: anonymer Zugriff auf den Supervisor-Router (spegel/pprof/metrics) wird abgelehnt und verbesserte CA-Hash-Validierung — betrifft unseren Betrieb nicht (kein Spegel, kein anonymer Zugriff genutzt) | Kombiniert mit OS-Paket-Update, Reihenfolge DNS (dns01/dns02, je 11 Pakete, Pi-hole bereits aktuell) → Master (`-e k3s_version=v1.37.1+k3s1`, serial 1, 1× harmloser Retry beim Ready-Warten) → Longhorn-Volumes erst wieder `healthy` abgewartet (9 Volumes kurz `degraded`, Delta-Resync nach dem letzten Master-Reboot, ~4 Min.) → worker01 als Einzeltest → alle 6 Worker (serial 2), 0× `FAILED`. etcd-Snapshots `pre-upgrade-masters-20261003` und `post-upgrade-k3s1371-20261003` auf gmkt-01x. Post-Upgrade: alle 9 Nodes Ready auf v1.37.1+k3s1, keine fehlerhaften Pods, alle ArgoCD-Apps Synced/Healthy, Longhorn healthy. **io-watchdog-Fix bestätigt:** seit dem `O_TRUNC`-Fix vom 2026-09-26 0 Mismatch-Meldungen und keine ungeplanten Reboots (k3s-04a: nur die geplanten Boots) in einer Woche. Im selben Zug: Longhorn 1.12.1 → 1.13.0 (`longhorn.md`), Traefik 41.6.1, kube-prometheus-stack 91.9.0 |
| 2026-10-17 | v1.37.1 (unverändert) | OS-Paket-Update, kein k3s-Bump | Manuell (Ansible) | Abgeschlossen | Reihenfolge DNS (dns01/dns02, je 14 Pakete, Pi-hole aktuell) → Master → Worker, `k3s_version` jeweils auf Ist-Stand. Ausstehend vor dem Lauf laut `node_os_updates_pending`: Master 8–11, dns01 14, Worker 05a 25, 06a 14 — aber **Worker 01a–04a je 87**, weil dort ein volles Pi-OS-Desktop-Image lief (siehe Stolperfalle „Desktop auf k3s-01a…04a entfernt“) | Alle 9 Nodes + beide DNS-Server fehlerfrei (Master 11 harmlose `FAILED - RETRYING` beim Ready-Warten, Worker 0×). etcd-Snapshot `pre-upgrade-masters-20261017` auf gmkt-01x. Longhorn nach dem letzten Master-Reboot ~4 Min. `degraded` (Delta-Resync), vor dem Worker-Lauf `healthy` abgewartet. Beim Drain von gmkt-01x wurde die nicht live-migrierbare Windows-DC-VM (`windows-ad-dc`, RWO-Disk) wie in den Vorrunden evakuiert und startet auf gmkt-02x neu (kurzer Ausfall des Domain Controllers; Playbooks haben dafür keine Sonderbehandlung, `terminationGracePeriodSeconds` der VM ist nicht gesetzt) — **Korrektur 2026-10-24:** Der DC war zu diesem Zeitpunkt bereits seit Ende Juli außer Betrieb (unbootbare Platte nach fsck), der Neustart betraf nur einen Firmware-Stillstand; siehe `windows-ad.md`. **Desktop-Rückbau** auf 01a–04a vor dem Worker-Lauf; Post-Update: alle Worker `multi-user.target`, 0 ausstehende Pakete, RAM-Verbrauch auf allen sechs Workern ~850–990 MB (01a–04a vorher 1400–1760 MB). io-watchdog weiterhin ohne Mismatches. Im selben Zug: ArgoCD v3.5.5 (Sicherheitsfixes), Traefik 42.0.0, KubeVirt v1.9.1, kube-prometheus-stack 92.10.1 |
| 2026-10-24 | v1.37.1 (unverändert) | OS-Paket-Update, kein k3s-Bump | Manuell (Ansible) | Abgeschlossen | Reihenfolge DNS (dns01/dns02, je 11 Pakete, kein Kernel-Update, kein Reboot; Pi-hole Core v6.4.3→v6.5, Web v6.6→v6.6.1, FTL v6.7.1→v6.8) → Master (`-e k3s_version=v1.37.1+k3s1`, serial 1, ~15 Min., 3 harmlose `FAILED - RETRYING` beim Ready-Warten) → Longhorn `healthy` abgewartet (9 Volumes kurz `degraded`, Delta-Resync) → worker01 als Einzeltest (0× Retry) → worker02–06 (`--limit 'worker:!worker01'`, serial 2, 0× Retry). `k3s_version` jeweils auf Ist-Stand | **etcd-Snapshot wurde vom Playbook übersprungen** — der Snapshot-Task war an `k3s_installed_ver != k3s_version` gekoppelt, lief also bei reinen OS-Runden nie (am 2026-10-17 manuell gemacht, diesmal erst nach dem Master-Lauf als `post-os-masters-20261024` nachgeholt). Playbook gefixt, siehe Stolperfalle „etcd-Snapshot bei OS-only-Runden“. Abschluss-Snapshot `post-upgrade-20261024` auf gmkt-01x. Nach den Worker-Reboots hing `metallb-speaker` auf k3s-02a im `CrashLoopBackOff` (58 Restarts, `timed out waiting for cache to be synced for Kind *v1.Node`) — gleiches Muster wie 2026-09-26, durch Pod-Delete behoben; alle Speaker haben 24–61 Restarts über 131 Tage, d.h. das passiert praktisch bei jeder Reboot-Runde. Post-Update: 9/9 Nodes Ready, Longhorn 10/10 healthy, alle 9 Longhorn-Nodes schedulable, 30/30 Apps Synced/Healthy. Im selben Zug: ArgoCD v3.5.6, Traefik 42.1.3, cert-manager v1.21.3, csi-driver-smb v1.20.4, kube-prometheus-stack 92.13.1. **Nachtrag:** Beim Drain von gmkt-01x startete die Windows-DC-VM neu und hing danach in der UEFI-Firmware — Ursache war aber nicht dieser Lauf, sondern eine seit 2026-08-03 zerstörte Systemplatte; Restore am 2026-10-25, siehe `windows-ad.md`. Ab sofort nach jedem Drain den DC per Screenshot/DNS-LDAP-Probe prüfen |
| 2026-11-06 | v1.37.1 → v1.37.2 | Minor (Patch) | Manuell (Ansible) | Abgeschlossen | Patch-Release innerhalb 1.37: Kubernetes v1.37.2, etcd unverändert v3.7.1-k3s3, containerd 2.3.7, flannel 0.28.10, k3s-root 0.15.3, gateway-api-CRD-Chart neu gebündelt (betrifft uns nicht, Gateway API ungenutzt; das gebündelte Traefik ist bei uns deaktiviert); Backports u.a. systemd-Restart-Loop ohne Default-Route, ServiceLB-Status bei Adressänderung, Proxy-Goroutine-Leak | Kombiniert mit OS-Updates. DNS (dns01/dns02 je 15 Pakete inkl. Kernel 6.18.60 → Reboot, Pi-hole aktuell) → Master (`-e k3s_version=v1.37.2+k3s1`, 0× Retry, Kernel 6.12.115; **automatischer etcd-Snapshot `pre-upgrade-v1.37.2+k3s1-2026-11-06` lief erstmals mit**, Fix vom 2026-10-24 bestätigt) → Longhorn healthy abgewartet (~5 Min., 9 Volumes Delta-Resync) → worker01 Einzeltest → worker02–06 (serial 2, 0× Retry, alle Kernel 6.18.60). Windows-DC beim Drain von gmkt-01x auf gmkt-02x neu gestartet und sofort wieder funktionsfähig (alle drei Blackbox-Probes = 1, kein Alert). **MetalLB-Speaker: 0 CrashLoops** nach allen Reboots (Fix vom 2026-10-24 bestätigt). Nebenbefund: `longhorn-manager` auf k3s-06a nach dessen Reboot 4× neu gestartet (`Operation cannot be fulfilled on settings.longhorn.io "default-replica-count": the object has been modified` — Optimistic-Locking-Konflikt beim Start), fing sich selbst, danach stabil. Post: 9/9 Nodes Ready v1.37.2, Longhorn 11/11 attached healthy (12. = abgehängte alte DC-Platte, `unknown` erwartet), 31/31 Apps Synced/Healthy, 52/52 Prometheus-Targets up |
| 2026-11-12 | v1.37.2 (unverändert) | OS-Paket-Update, kein k3s-Bump | Manuell (Ansible) | Abgeschlossen | Vor 3 Wochen Urlaub: Reihenfolge DNS → Master (`-e k3s_version=v1.37.2+k3s1`) → worker01 Einzeltest → worker02–06. DNS: **0 OS-Pakete offen** (Runde vom 06.11 war frisch), daher kein Reboot; Pi-hole Core v6.5 → v6.6, FTL v6.8 → v6.9 (Web unverändert v6.6.1) über `update-dns-nodes.yml`. Master: Kernel 6.12.115 → 6.12.116, automatischer etcd-Snapshot `pre-upgrade-v1.37.2+k3s1-2026-11-12`. Worker: Kernel 6.18.60 unverändert. | **Stolperstein:** Drain von `gmkt-03x` lief nach 300 s in den Timeout (`instance-manager`-PDB, `ALLOWED DISRUPTIONS 0`), weil nach dem Reboot von `gmkt-02x` noch 3 Volumes degraded waren (Replica-Rebuild) — das Playbook wartet zwischen den Master-Nodes offenbar nicht lange genug auf Longhorn-healthy. Abhilfe: warten bis 0 Volumes degraded (~3 Min.), dann `--limit master03` erneut (idempotent, Node war nur cordoned). Danach nach jedem Node-Reboot Longhorn-Rebuild abgewartet (~5–10 Min. je Stufe). Windows-DC lief nach dem Drain von gmkt-01x/02x sofort wieder, alle drei Blackbox-Probes = 1, keine Alerts. MetalLB-Speaker ohne CrashLoop-Eskalation (max. 1 Restart). Post: 9/9 Nodes Ready v1.37.2, Longhorn 11 healthy + 1 detached (unknown, erwartet), 0 Pods nicht Running. |
| 2026-12-07 | v1.37.2+k3s1 → v1.37.3+k3s1 | Minor (Patch) | Manuell (Ansible) | Abgeschlossen | Patch-Release (2026-12-02), OS- und k3s-Update im selben Lauf kombiniert | Update-Runde 2026-12-07: DNS → Master einzeln (`--limit master0X`, dazwischen per Skript auf 0 degraded Longhorn-Volumes gewartet; Wartezeit 6–11 min pro Master) → Worker einzeln, ebenso. Alle 9 Nodes `v1.37.3+k3s1`, Master-Kernel 6.12.121, Pi-Kernel 6.18.65. etcd-Snapshot `pre-upgrade-v1.37.3+k3s1-2026-12-07`. Windows-DC-VM beim Drain von gmkt-03x neu gestartet, danach auf gmkt-02x, alle Blackbox-Probes grün. **Neu:** Seit dieser Runde laufen [Auto-Updates](../os-auto-updates.md) (unattended-upgrades ohne Reboot); die Update-Playbooks pausieren die apt-Timer nur noch statt sie zu deaktivieren. **Falle:** Longhorn-Robustness `unknown` bei *detached* Volumes (hier ein neues `vaultwarden-pgdump`-PVC) ist normal, darf beim Warten nicht als degraded zählen |
| 2026-12-09 | v1.37.3 (unverändert) | Reboot-Runde (Security-Fix), kein k3s-Bump | Manuell (Ansible) | Abgeschlossen | unattended-upgrades hat am 09.12. 04:00–05:00 `dbus 1.16.6-0+deb13u1` (trixie-security, CVE-2026-143951, lokale Rechteausweitung via polkit) auf allen 11 Nodes eingespielt → `/var/run/reboot-required` überall gesetzt (einziges Paket: dbus; dbus-daemon nicht sauber restartbar). Reihenfolge DNS → Master (`-e k3s_version=v1.37.3+k3s1`) → worker01 → worker02–06, dazwischen per Skript auf 0 degraded Longhorn-Volumes gewartet (je 2–4 Min.) — damit kein Drain-Timeout wie am 12.11. | 13:56–14:39, 0× failed. Post: 11/11 Nodes ohne Flag, 9/9 Ready, Longhorn 13 healthy + 1 unknown (alte DC-Platte), 0 Pods nicht Running, alle Apps Synced/Healthy, Windows-DC-Blackbox-Probes 389/53/636 = 1, MetalLB ohne CrashLoop. Direkt danach Gitea-pack-Tuning deployt (siehe `gitea.md`). |
| 2026-12-18 | v1.37.3 → v1.37.4 | Minor (Patch) | Manuell (Ansible) | Abgeschlossen | Patch-Release: Kubernetes v1.37.4, etcd v3.7.1 → v3.7.4 (gleiche Minor), containerd 2.3.8, Backports 2026-12; gebündeltes Traefik (bei uns deaktiviert) v3.8.1 | Kombiniert mit OS-Updates. DNS: dns01 6 / dns02 5 Pakete, kein Kernel → kein Reboot, Pi-hole aktuell (Core 6.6/Web 6.6.1/FTL 6.9). **Master einzeln** (`--limit master01`, dann 02, 03) mit Longhorn-healthy-Gate davor — Lehre aus dem Drain-Timeout vom 2026-11-12; Resync dauerte je ~6–7 Min., danach 0× Retry, Kernel 6.12.122, etcd-Snapshot `pre-upgrade-v1.37.4+k3s1-2026-12-18` automatisch. Worker in Etappen worker01 → 02+03 → 04+05 → 06, jeweils nach Longhorn-Gate (3–5 Min.), 0× Retry, Kernel 6.18.65. Windows-DC beim Master-Drain auf gmkt-02x neu gestartet, alle DC-Probes = 1. MetalLB-Speaker: Restarts nur `Unknown/255` (Node-Reboots), kein Crash. Post: 9/9 Ready v1.37.4, 19/19 attached Volumes healthy, 36/36 Apps Synced/Healthy |

### Reklassifizierungen (Minor → Major)

| Datum Erkennung | Ursprünglicher Changelog-Eintrag (Datum) | Grund der Reklassifizierung | Erneute Benachrichtigung gesendet am |
|---|---|---|---|

## Manuelle Vorgehensweise (bei Major/Breaking Change)

> Cluster: homelab (Master gmkt-01x/02x/03x + Worker k3s-01a..06a). Gilt für jeden
> Minor-Hop; bei Mehrfach-Hops (z.B. über mehrere Minor-Versionen) jede Runde einzeln
> durchlaufen.

### Allgemeine Regeln (immer einhalten)

1. **Master zuerst** — alle Master upgraden bevor Workers dran kommen
2. **Master einzeln (`serial: 1`)** — etcd-Quorum benötigt 2 von 3 Master zu jeder Zeit
3. **Workers zu zweit (`serial: 2`, seit 2026-08-10)** — keine etcd-Quorum-Bindung wie bei
   Mastern; Longhorn rebuilt ohnehin nur ein Replica pro Volume gleichzeitig, ein
   zufälliges Zusammentreffen zweier gleichzeitig evakuierter Nodes mit Replicas
   desselben Volumes serialisiert sich dadurch automatisch wieder
4. **Cluster-Verify nach den Masters** — nie zu den Workers ohne Gesundheitscheck
5. **Nur stable Releases** — keine RC/Pre-release Versionen
6. **Keine Minor-Version überspringen** — jeder Minor-Hop ist eine eigene Runde (Master → Verify → Worker → Verify), auch wenn das Ziel mehrere Minors entfernt liegt

### Vorbereitung (vor jedem Upgrade)

- [ ] **Longhorn-Status prüfen** — alle Volumes Healthy, kein `AllowScheduling=false`
  ```bash
  kubectl -n longhorn-system get nodes.longhorn.io
  kubectl -n longhorn-system get volumes | grep -v Healthy
  ```
- [ ] **Alle Pods laufend**
  ```bash
  kubectl get pods -A | grep -Ev 'Running|Completed|Succeeded'
  ```
- [ ] **ArgoCD — alle Apps Synced/Healthy** (k3s selbst ist nicht ArgoCD-verwaltet, aber Workloads im Cluster sind betroffen)
  ```bash
  kubectl -n argocd get applications
  ```
- [ ] **etcd-Baseline-Snapshot** (auf gmkt-01x)
  ```bash
  sudo k3s etcd-snapshot save --name pre-upgrade-$(date +%Y%m%d)
  sudo k3s etcd-snapshot ls
  ```
- [ ] **Longhorn SystemBackup**
  ```bash
  kubectl apply -f - <<EOF
  apiVersion: longhorn.io/v1beta2
  kind: SystemBackup
  metadata:
    name: pre-upgrade-$(date +%Y%m%d)
    namespace: longhorn-system
  spec:
    volumeBackupPolicy: if-not-present
  EOF
  kubectl -n longhorn-system get systembackup -w
  ```
- [ ] **Zielversion bestätigen:** https://github.com/k3s-io/k3s/releases (nur stable, keine RC)
- [ ] **Prüfen ob ein Pflicht-Zwischenschritt nötig ist** (z.B. etcd-Kompatibilität, Kubernetes-Deprecations) — siehe Release Notes der übersprungenen Minor-Versionen

### Standard-Ablauf pro Minor-Hop (gilt ab v1.34+, kein etcd-Sonderfall mehr)

**Master-Nodes**

- [ ] etcd-Snapshot vor dem Upgrade (auf gmkt-01x)
  ```bash
  sudo k3s etcd-snapshot save --name pre-upgrade-masters-$(date +%Y%m%d)
  ```
- [ ] Alle Master upgraden
  ```bash
  ansible-playbook playbooks/update-master-nodes.yml -e k3s_version=<VERSION>+k3s1
  ```
  Playbook-Ablauf pro Node: Cluster-Health/etcd-Quorum-Precheck → etcd-Snapshot
  (einmalig, nur master01) → `kubectl drain` → `apt upgrade` → k3s-Binary direkt von
  GitHub laden (Unit-File wird gesichert und danach wiederhergestellt, NICHT das
  Install-Script verwenden — das würde `--disable traefik`, `--flannel-iface`,
  `--node-ip` etc. aus der Unit-File verlieren) → Reboot → warten bis Node Ready und
  etcd wieder im Quorum → `kubectl uncordon`.
- [ ] Alle Master Ready? Pods OK? Longhorn Healthy?
  ```bash
  kubectl get nodes -o wide
  kubectl get pods -A | grep -Ev 'Running|Completed|Succeeded'
  kubectl -n longhorn-system get volumes | grep -v Healthy
  ```

**Worker-Nodes**

- [ ] Erst worker01 testen
  ```bash
  ansible-playbook playbooks/update-pi-nodes.yml -e k3s_version=<VERSION>+k3s1 --limit worker01
  ```
  Playbook-Ablauf pro Node: Longhorn-Scheduling deaktivieren (seit 2026-09-12 ohne
  volle Replica-Migration, siehe `full_eviction`-Stolperfalle unten) → `kubectl drain`
  → warten bis Volumes sauber detached → `apt upgrade` → optional EEPROM-Update →
  k3s-Agent-Binary-Update (Unit-File-Backup/Restore analog Master) → nftables-Fix
  einspielen → Reboot → warten bis Ready → `kubectl uncordon` → Longhorn-Scheduling
  reaktivieren → warten bis Replicas resynced sind (nur Delta, kein Full-Rebuild
  mehr im Normalfall).
- [ ] worker01 Ready? Longhorn Healthy?
  ```bash
  kubectl get node k3s-01a
  kubectl -n longhorn-system get volumes | grep -v Healthy
  ```
- [ ] Alle Workers upgraden
  ```bash
  ansible-playbook playbooks/update-pi-nodes.yml -e k3s_version=<VERSION>+k3s1
  ```

### Sonderfall: etcd-Pflichtschritt v1.32 → v1.34 (abgeschlossen, nur zur Referenz)

k3s v1.34+ enthält etcd v3.6. Der Upgrade-Pfad von etcd 3.5→3.6 erfordert zwingend
etcd v3.5.26 als Zwischenschritt — d.h. vor einem Sprung auf v1.33+ musste erst auf
**v1.32.11** (enthält etcd v3.5.26) upgegradet werden. Für alle zukünftigen Upgrades
ab v1.34+ nicht mehr relevant (etcd bleibt 3.6).

Historischer Upgrade-Pfad v1.32.3 → v1.35.4 (4 Runden, je Standard-Ablauf
Master → Verify → Worker → Verify):

| Runde | Von | Nach | Grund |
|---|---|---|---|
| 0 | v1.32.3 | v1.32.11 | Pflicht — etcd v3.5.26 vor v1.34+ |
| 1 | v1.32.11 | v1.33.11 | Minor-Hop +1 |
| 2 | v1.33.11 | v1.34.7 | Minor-Hop +1, etcd 3.5 → 3.6 |
| 3 | v1.34.7 | v1.35.4 | Minor-Hop +1, Zielversion |

### Finaler Abschlusscheck

- [ ] Alle Nodes auf Zielversion, alle Ready
  ```bash
  kubectl get nodes -o wide
  ```
- [ ] Keine degraded Pods
  ```bash
  kubectl get pods -A | grep -Ev 'Running|Completed|Succeeded'
  ```
- [ ] Longhorn alle Volumes Healthy, alle Nodes Schedulable
  ```bash
  kubectl -n longhorn-system get volumes | grep -v Healthy
  kubectl -n longhorn-system get nodes.longhorn.io
  ```
- [ ] ArgoCD alle Apps Synced/Healthy
  ```bash
  kubectl -n argocd get applications
  ```
- [ ] Traefik IngressRoutes erreichbar
  ```bash
  curl -sk https://gitea.reckeweg.io | head -5
  curl -sk https://grafana.reckeweg.io | head -5
  ```
- [ ] Windows-DC wirklich gebootet (VMI `Running` reicht nicht, siehe `windows-ad.md`)
  ```bash
  virtctl vnc screenshot windows-ad-dc -n windows-ad --file=/tmp/dc.png   # Sperrbildschirm statt UEFI-Meldung?
  nc -z -G 3 192.168.20.50 3389 && echo RDP ok
  ```
- [ ] Abschluss-etcd-Snapshot
  ```bash
  sudo k3s etcd-snapshot save --name post-upgrade-$(date +%Y%m%d)
  sudo k3s etcd-snapshot ls
  ```

## Bekannte Stolperfallen / Lessons Learned

- **etcd-Snapshot bei OS-only-Runden** (entdeckt 2026-10-24) — In `update-master-nodes.yml` war der Task `[ ETCD ] Snapshot erstellen` zusätzlich an `k3s_installed_ver != k3s_version` gebunden. Bei reinen OS-Update-Läufen (`k3s_version` = Ist-Stand) wurde der Snapshot deshalb still übersprungen („Snapshot übersprungen“ im Log), obwohl alle drei Master gedraint und rebootet werden. Gleiches Fehlermuster wie der Drain-Bug vom 2026-08-03 (siehe `argocd.md`). Fix: Bedingung entfernt, der Snapshot (`pre-upgrade-<k3s_version>-<datum>`) läuft jetzt bei jedem Lauf auf master01 (abschaltbar mit `-e etcd_snapshot=false`). Bis zum nächsten Lauf mit gefixtem Playbook im Log auf „Snapshot: pre-upgrade-…“ achten.

- **Desktop auf k3s-01a…04a entfernt** (2026-10-17) — Die Worker 01a–04a liefen mit einem vollen Raspberry-Pi-OS-Desktop-Image (`graphical.target`, `lightdm`, Chromium, Firefox, VLC, VNC-Server, `rpi-connect`, `rpd-*`; ~1800 Pakete, ~450–850 MB RAM mehr, 87 statt ~15–25 ausstehende Updates pro Lauf), 05a/06a sind Lite. Rückbau in-place, ohne Neuinstallation und ohne Drain (der ohnehin folgende Update-Reboot beendet den Wechsel): `systemctl set-default multi-user.target`, Desktop-Pakete per `apt-get purge --auto-remove`. Ergebnis: 01a 1828 → 1283, 02a–04a ~1792 → ~1207 Pakete. Was man wissen muss:
  - **Zwei Ausgangslagen:** Auf 01a sind nur die Metapakete `rpd-wayland-all`/`rpd-x-all` manuell markiert → `apt-get purge --auto-remove rpd-wayland-all rpd-x-all` räumt 545 Pakete ab. Auf 02a–04a sind die Desktop-Komponenten **einzeln** als „manuell“ markiert (Chromium, Firefox, `lightdm`, `labwc`, …), dort entfernt der Metapaket-Weg nur 123 Pakete — daher explizite Liste (586 Pakete): `alacarte chromium cups debian-reference-en desktop-base dillo eom evince ffmpeg firefox fonts-droid-fallback fonts-liberation2 galculator geany gldriver-test gnome-icon-theme gnome-keyring gnome-themes-extra-data gstreamer1.0-alsa gstreamer1.0-libav gstreamer1.0-plugins-bad gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-x gtk2-engines gvfs gvfs-backends gvfs-fuse hunspell-en-gb hyphen-en-gb labwc lightdm lxappearance lxappearance-obconf lxde-icon-theme lxhotkey-gtk lxpolkit lxrandr lxsession-edit lxtask lxterminal menu-xdg mesa-vulkan-drivers meson mousepad notification-daemon obconf openbox-lxde-session openocd piclone piwiz pprompt raindrop rasputin rc-gui realvnc-vnc-server rpd-wayland-all rpd-x-all rpicam-apps rpi-chromium-mods rpi-connect rpi-firefox-mods rpi-imager rp-prefapps sense-hat squeekboard thonny vlc vulkan-tools xarchiver xcompmgr xinit xserver-xorg zenity`.
  - **Bewusst behalten** (auch wenn desktop-nah oder manuell): `network-manager` (alle Nodes inkl. Lite nutzen NetworkManager für das VLAN `eth0.20`), `open-iscsi` (auf 02a–04a manuell, auf Lite nur als Abhängigkeit — **nie entfernen**, Longhorn braucht es), `nfs-common`, `cryptsetup`, `nvme-cli`, `smartmontools`, `pi-bluetooth`, `pigpio`, `dphys-swapfile`, `rpi-eeprom`.
  - **Vorab immer simulieren:** `LC_ALL=C apt-get -s purge --auto-remove <Liste>` (ohne root möglich; ohne `LC_ALL=C` ist die Ausgabe deutsch und Filter auf `Remv` greifen ins Leere; die Paketliste steht unter „will be REMOVED“) und das Ergebnis gegen sensible Namen prüfen (open-iscsi, nfs, cryptsetup, network-manager, systemd, linux-*, k3s, containerd, iptables, openssh, sudo …). Treffer, die nur Desktop-Bibliotheken waren und akzeptiert wurden: `libnma0`, `libnfs14`, `libpam-gnome-keyring`, `sudopwd`.
  - **Nach dem Purge geprüft:** NetworkManager, `eth0.20`/`cni0`, k3s-agent, io-watchdog aktiv, iSCSI/NFS/cryptsetup installiert, Node Ready, frische SSH-Sitzung mit `sudo -n` (wegen der PAM-Änderung durch `libpam-gnome-keyring`). Vorher-Paketlisten (`dpkg-query`) wurden gesichert.
  - **Nachtrag 2026-12-07 (k3s-01a):** Der Metapaket-Weg auf 01a hat die Browser **nicht** mitgenommen - `chromium`, `chromium-common`, `chromium-l10n`, `firefox`, `rpi-chromium-mods`, `rpi-firefox-mods` (alle „auto“, ohne installierte Abhängige, ~790 MB) blieben liegen und tauchten bei jeder Update-Runde mit auf. Mit `apt-get purge <diese sechs>` ohne `--auto-remove` entfernt (mit `--auto-remove` wären 25 weitere Pakete samt Rückfall-Kernel mitgegangen; die Browser-Abhängigkeiten nimmt das `autoremove` der nächsten Update-Runde). Danach haben alle Worker 0 Browser-Pakete; Prüfung: `dpkg -l | awk '/^ii/ && /chromium|firefox/'`.
  - Entfernt wird dabei auch `rpi-connect`/`realvnc-vnc-server`/`wayvnc` (Remote-Desktop-Zugriff auf die Pis) — gewollt, Administration läuft per SSH.
  - Neue Worker per `add-worker.yml` sollten mit Raspberry Pi OS **Lite** aufgesetzt werden.

- **Laufendes `brew upgrade` auf dem Control-Node und Ansible-Läufe** (beobachtet 2026-10-03) — Der Mac ist ein Intel-Rechner (x86_64, macOS 26); Homebrew kompiliert dort Pakete inzwischen aus dem Quellcode (`python@3.14`, `llvm`, …), ein `brew upgrade` über alles kann Stunden laufen. Ansible (Brew-Formel, Venv hängt am Cellar-Pfad `python@3.14`) sowie `kubectl` und `helm` werden dabei ausgetauscht. Ein Node-Lauf (Cordon/Drain/Reboot, ~1,5 h) darf nicht gleichzeitig mit dem Austausch von Ansible/Python laufen — sonst können Nodes cordoned bzw. Longhorn-Scheduling deaktiviert zurückbleiben. Vor dem Start prüfen: `pgrep -fl brew` und `ls /usr/local/Cellar/ansible`. Am 2026-10-03 haben wir bewusst trotzdem gestartet (brew baute gerade `llvm`, Ansible blieb unverändert; ein Watcher auf das Cellar-Verzeichnis war als Frühwarnung aktiv) — das ging gut, ist aber ein Risiko, das man nicht eingehen muss. Entschärfung: nur gezielt upgraden (`brew upgrade ansible kubernetes-cli helm`), ungenutzte schwere Pakete deinstallieren oder pinnen, oder `kubectl`/`helm`/`argocd` als statische Binaries und Ansible per `uv tool install` von Brew entkoppeln.

- **io-watchdog.py: fehlendes `O_TRUNC` erzeugte massenhafte Fehlalarme + mind.
  einen echten Fehl-Reboot** (entdeckt 2026-09-26, Fix noch am selben Tag
  ausgerollt) — Der Heartbeat-Write in `io-watchdog.py` (`ansible/files/`)
  öffnete die Datei mit `O_WRONLY | O_CREAT | O_SYNC`, **ohne** `O_TRUNC`.
  `str(time.time())` variiert in der Länge (kürzeste round-trip-fähige
  Float-Darstellung) — ist der neue Payload kürzer als der vorherige, bleiben
  alte Bytes am Dateiende stehen, und das Readback (`f.read() != payload`)
  schlägt fehl, **obwohl die Disk völlig gesund ist**. Ergebnis: alle 9 Nodes
  loggten ~4000 "heartbeat readback mismatch"-Warnungen pro Tag im
  Normalbetrieb (roughly jeder 2.-4. Check), rein durch Zufall in der
  Zeichenketten-Länge, nicht durch echte I/O-Probleme. Auf `k3s-04a` liefen
  durch Pech mehrfach genug aufeinanderfolgende "Mismatch"-Checks zusammen,
  um die `STALE_THRESHOLD_SEC=30` zu überschreiten → der Node wurde **6× in 6
  Tagen (20.-25.09.) grundlos per Hardware-Watchdog neu gestartet**, was
  wiederum die Longhorn-Replica des großen Prometheus-Volumes
  (`pvc-73e5e5c2`, eine Replica sitzt auf k3s-04a) wiederholt in
  R/W-Timeout/ERR schickte und die `PrometheusOutOfOrderTimestamps`-Alerts
  auslöste — vom Nutzer fälschlich als "Prometheus crashed" gedeutet, siehe
  `kube-prometheus-stack.md`. SMART/Kernel-Logs auf k3s-04a zeigten dabei
  **keine** echten Hardware-Fehler (0 media_errors, kein `blk_update_request`)
  — der Alarm war durchgängig ein reiner Software-Bug, kein Storage-Problem.
  **Fix:** `os.O_TRUNC` zu den `os.open()`-Flags ergänzt, cluster-weit über
  `io-watchdog.yml` ausgerollt, danach 0 Mismatches auf allen 9 Nodes bestätigt.
  **Lesson:** Bei Readback-Verifikation mit variabler Payload-Länge immer
  `O_TRUNC` setzen (oder fixe Breite/`ftruncate`) — sonst verifiziert man
  gegen Datei-Reste, nicht gegen den eigenen Write.

- **Eingeschränkter kubectl/MCP-Zugriff seit 2026-09-15** (entdeckt 2026-09-19) —
  Der Standard-`KUBECONFIG` in dieser Umgebung (`~/.kube/claude-agent.config`,
  Service-Accounts `mcp-operator`/`mcp-viewer`) hat seit 2026-09-15 nur noch
  eingeschränkte Rechte: `get/list/watch` auf den meisten Core-Resources,
  `delete/get/list/watch` auf Pods/Jobs — aber **kein** Schreibzugriff auf Nodes
  (kein cordon/drain/uncordon), keine Pod-Eviction, kein Zugriff auf Secrets oder
  den `argocd`-Namespace (auch nicht lesend), kein `applications.argoproj.io`
  überhaupt (weder kubectl noch der `k8s-homelab`-MCP-Server). Wirkt wie eine
  bewusste, dauerhafte Absicherung gegen versehentliche destruktive Aktionen aus
  Claude-Sessions heraus. Für node-verändernde Ansible-Läufe (Cordon/Drain,
  Longhorn-Patches) und das ArgoCD-Self-Upgrade-Script reicht das nicht — dafür
  `export KUBECONFIG=~/.kube/config` (voller Admin-Kontext, `system:masters`)
  nötig. **Nicht eigenmächtig wechseln** — das ist eine Rechte-Eskalation und
  wurde in dieser Session explizit beim Nutzer erfragt und freigegeben, bevor
  k3s/ArgoCD-Upgrade fortgesetzt wurden. Lesende Cluster-Abfragen (Pods,
  Deployments, Longhorn-Volumes über `mcp__k8s-homelab__resources_list/get`)
  funktionieren weiterhin ohne Rechte-Wechsel und sollten dafür bevorzugt werden.

- **RPi-Kernel 6.18+: `ip_tables`-Modul entfernt** (entdeckt 2026-05-17) — Der
  Raspberry-Pi-Kernel 6.18.x (rpt-rpi-2712) enthält kein `ip_tables`-Kernelmodul
  mehr. Flannel und kube-proxy brauchen aber iptables — ohne Fix stürzt `k3s-agent`
  beim Start ab. Gelöst im Playbook `update-pi-nodes.yml`: `apt install iptables`
  stellt das Paket sicher, `update-alternatives` schaltet `/usr/sbin/iptables` auf
  `iptables-nft` um, und `--kube-proxy-arg=proxy-mode=nftables` wird in die
  k3s-agent-Unit-File eingetragen. Bestätigt weiterhin wirksam beim Upgrade
  v1.36.1→v1.36.2 (2026-05-29, Kernel bereits 6.18.34, Fix griff ohne Nacharbeit).
  Manuelle Notfallbehebung falls das Playbook mid-run abbricht:
  ```bash
  sudo apt install -y iptables
  sudo update-alternatives --set iptables /usr/sbin/iptables-nft
  sudo update-alternatives --set ip6tables /usr/sbin/ip6tables-nft
  sudo sed -i "s|'--flannel-iface=eth0.XX' \\\\|'--flannel-iface=eth0.XX' \\\\\n    '--kube-proxy-arg=proxy-mode=nftables' \\\\|" \
    /etc/systemd/system/k3s-agent.service
  sudo systemctl daemon-reload && sudo systemctl start k3s-agent
  # Danach vom Master:
  kubectl uncordon <node-name>
  ```
- **Longhorn Eviction-Timeout bei großen Volumes** — Bei Volumes > 20 GB kann die
  Longhorn-Eviction (Replica-Migration vor dem Drain) länger als 10 Minuten dauern.
  Das Playbook ist auf 30 Minuten konfiguriert. Falls das Playbook mid-run abbricht
  und Longhorn-Scheduling deaktiviert bleibt:
  ```bash
  kubectl -n longhorn-system get nodes.longhorn.io
  # AllowScheduling=false → manuell re-enablen:
  kubectl -n longhorn-system patch node.longhorn.io/<node-name> \
    --type=merge \
    -p '{"spec":{"allowScheduling":true,"disks":{"<disk-id>":{"allowScheduling":true,"evictionRequested":false}}}}'
  ```
  Disk-ID findet man in der Ansible-Ausgabe (`[ LONGHORN ] Disk-ID anzeigen`) oder via:
  ```bash
  kubectl -n longhorn-system get node.longhorn.io/<node-name> \
    -o jsonpath='{.spec.disks}' | python3 -c \
    "import sys,json; d=json.load(sys.stdin); print(list(d.keys())[0])"
  ```
  **Update 2026-08-10:** Beim v1.36.3-Upgrade trat dieser Timeout viermal auf (gmkt-01x,
  gmkt-03x, k3s-01a, k3s-06a) — jedes Mal wegen des 50 GB `pvc-73e5e5c2`-Volumes
  (kube-prometheus-stack-Prometheus). Zwei Fehlerbilder, unterscheidbar über
  `kubectl -n longhorn-system get engines.longhorn.io -l longhornvolume=<vol> -o jsonpath='{.items[0].status.rebuildStatus}'`:
  - **Reines Timing** (3×): `progress` steigt kontinuierlich, liegt beim Timeout nur
    knapp unter 100 % → einfach ein bis zwei Minuten abwarten, Eviction schließt von
    selbst ab, danach Playbook mit `--limit <node>` erneut anstoßen.
  - **Echter Stall** (1×, gmkt-01x): `progress` bleibt über mehrere Minuten exakt
    gleich, `appliedRebuildingMBps: 0`. Ursache im Instance-Manager-Log des
    Zielnodes (`kubectl -n longhorn-system logs instance-manager-<id>`): Dateitransfer
    brach mit `unexpected EOF` ab, der Ssync-Server terminierte danach nach 5 Minuten
    Idle — kein automatischer Retry. Fix: das hängende (noch nicht synchronisierte,
    Mode `WO`) Replica identifizieren und löschen —
    `kubectl -n longhorn-system delete replica <name>` — Longhorn startet den Rebuild
    automatisch neu. Die 2 verbleibenden gesunden Replicas halten das Volume während
    der gesamten Prozedur `healthy` (nicht `degraded`), kein Datenrisiko.
  **Update 2026-09-12, endgültig behoben (`full_eviction`-Fix):** Statt den Timeout
  nur zu erhöhen, wurde die Ursache selbst entschärft — beide Playbooks haben jetzt
  eine neue Variable `full_eviction` (Default `false`). Bei `false` (normaler
  Reboot) wird nur `allowScheduling:false` gesetzt, **kein** `evictionRequested:true`
  mehr — das Replica bleibt auf dem Node liegen statt komplett auf einen anderen
  Node migriert zu werden, und der "Warten bis alle Replicas evakuiert sind"-Schritt
  entfällt komplett. Beim Wiederkommen synct Longhorn nur das Delta seit dem
  kurzen Offline-Fenster, kein Full-Rebuild mehr nötig. `kubectl drain` +
  "Warten bis keine Volumes mehr attached sind" bleiben unverändert als
  Sicherheitsnetz gegen unclean Shutdowns (siehe Incident 2026-08-03 oben) — nur
  die zusätzliche Longhorn-Replica-Migration, die dafür nie nötig war, fällt weg.
  `full_eviction=true` bleibt für den seltenen Fall einer **dauerhaften**
  Node-Entfernung verfügbar (`-e full_eviction=true`), dort ist die volle Migration
  weiterhin richtig. Praxistest 2026-09-12: master02+master03 liefen mit dem Fix in
  ~20 Min. **zusammen** durch (vorher 30+ Min. **pro Node** allein für die
  Eviction-Wartezeit), Longhorn blieb durchgehend `healthy` — kein Kompromiss bei
  der Datensicherheit, siehe auch Incident 2026-08-03 (dort war fehlendes `drain`
  die Ursache der Korruption, nicht fehlende Longhorn-Migration).
- **k3s-06a Hard-Hang trotz aktivem SSH-Watchdog (2026-09-13)** — ~9h nach einem
  regulären, erfolgreichen OS-Update-Lauf fiel k3s-06a in einen Hard-Hang:
  `containerd` down, SSH-Handshake wird sofort vom Remote-Host gekappt
  (`kex_exchange_identification: Connection closed by remote host` — nicht Timeout,
  der TCP-Handshake klappt, sshd kommt aber nicht mehr zum Session-Aufbau), Ping
  funktioniert weiterhin (Kernel-Netzwerkstack lebt, Userspace nicht). Node-Condition:
  `Ready=False, Reason: KubeletNotReady, Message: container runtime is down`.
  Deckt sich mit dem iSCSI-Hang-Incident vom Juli (docs/upgrades — siehe
  `ssh-watchdog.yml`).

  **Watchdog-Befund (via `journalctl -u ssh-watchdog.service`):** Der SSH-Watchdog
  (`ssh-watchdog.timer`, alle 120s, Reboot nach 3 Fehlschlägen) lief bis kurz vor
  dem Hang sauber durch — und dann **komplett gar nicht mehr**, über eine Stunde
  lang keine einzige Log-Zeile, bis der Nutzer den Pi manuell power-gecycelt hat.
  `journalctl -k` zeigt für den ganzen Tag nur **ein** `Booting Linux`-Ereignis
  (Zeitstempel vor NTP-Sync unzuverlässig auf Raspberry Pi ohne Hardware-RTC,
  daher nicht wörtlich zu nehmen) — der Hang war so tief, dass systemd selbst
  keinen neuen Prozess mehr forken konnte, nicht mal das simple
  Watchdog-Check-Skript. Ein Software-Watchdog, der selbst `fork()`/`exec()`
  braucht, kann diese Klasse von Hang strukturell nicht erkennen.

  **Hardware-Watchdog lief durch, hat aber trotzdem nicht ausgelöst — Korrektur
  einer ersten Fehleinschätzung:** `journalctl --list-boots` zeigt für die
  komplette Hang-Phase **keinen einzigen Zwischen-Boot** — der Hardware-Watchdog
  (`bcm2835-wdt`, per Kernel-Log bestätigt mit 1 Minute Hardware-Timeout aktiv,
  `RuntimeWatchdogSec=15` in `/etc/systemd/system.conf`) hat nie ausgelöst, obwohl
  der Node über eine Stunde tot war. **Das liegt NICHT an einem fehlenden/nicht
  scharf gestellten `RebootWatchdogSec`** (das wurde zunächst vermutet und cluster-
  weit auf 5min gesetzt — schadet nicht, behebt aber nicht dieses Problem, da
  `RebootWatchdogSec` nur einen bereits laufenden Reboot-*Vorgang* vor dem
  Hängenbleiben schützt, hier aber nie ein Reboot ausgelöst wurde). Die tatsächliche
  Erklärung stand bereits im Incident vom 2026-07-28: systemds
  Watchdog-Fütterungs-Schleife in PID1 ist ein interner Timer-Callback **ohne**
  Festplatten-I/O — sie läuft weiter, auch wenn ein D-State-Storage-Pile-up (hängender
  iSCSI-/Longhorn-Mount) alles blockiert, was forken oder auf Storage zugreifen muss
  (SSH-Sessions, containerd, auch das SSH-Watchdog-Skript selbst). Ein
  "Lebt-PID1-noch"-Watchdog ist für diese Hang-Klasse strukturell blind.
  `watchdog.service` ist korrekt deaktiviert (bewusst, wegen Konflikt mit
  `RuntimeWatchdogSec` — siehe `ssh-watchdog.yml` Kommentarkopf).

  **Update 2026-09-13, echter Fix umgesetzt (`io-watchdog.yml`):** Ein neuer
  Daemon (`ansible/files/io-watchdog.py`) übernimmt `/dev/watchdog` komplett von
  systemd. Ein einmalig beim Start erzeugter Hintergrund-Thread macht alle 5s
  einen echten Disk-I/O-Roundtrip (Datei schreiben+fsync+lesen+verifizieren) auf
  der lokalen NVMe-Partition; der Haupt-Thread füttert den Hardware-Watchdog nur,
  wenn dieser I/O-Heartbeat jünger als 30s ist (Pythons GIL wird bei blockierenden
  Syscalls freigegeben, der Haupt-Thread läuft also weiter, auch wenn der
  I/O-Thread in D-State hängt). Entscheidend: der I/O-Thread wird **einmalig**
  erzeugt, nicht wie beim SSH-Watchdog-Skript bei jedem Check neu geforkt — ein
  D-State-Hang blockiert also nur diesen einen bereits laufenden Thread, es muss
  während des Hangs nichts Neues gestartet werden, damit die Fütterung aufhört
  und der Hardware-Timeout greift.

  **Stolperfalle beim Rollout — Vendor-Drop-in überschreibt System.conf:**
  Raspberry Pi OS liefert `/usr/lib/systemd/system.conf.d/40-rpi-enable-
  watchdog.conf` (`RuntimeWatchdogSec=1m`, `RebootWatchdogSec=2m`) mit aus. Da
  Drop-ins in `conf.d/`-Verzeichnissen **nach** der Haupt-`system.conf` geladen
  werden und gewinnen, wurde sowohl der ursprüngliche `RebootWatchdogSec`-Fix
  (s.o.) als auch der erste `RuntimeWatchdogSec=off`-Versuch für `io-watchdog.yml`
  von diesem Vendor-Drop-in **kommentarlos überschrieben** — `systemctl show -p
  RuntimeWatchdogUSec` zeigte weiterhin `1min`, `/dev/watchdog` blieb für
  `io-watchdog.service` mit `Errno 16 Device or resource busy` unerreichbar.
  Fix: eigenes Drop-in `/etc/systemd/system.conf.d/50-io-watchdog-override.conf`
  (Dateiname sortiert nach `40-`, gewinnt also) statt direktem Edit von
  `/etc/systemd/system.conf`.

  **Reboot-Verhalten uneinheitlich:** Auf k3s-06a (frisch gehangen + manuell
  power-gecycelt + einmal per Ansible neu gestartet) musste der Node nach dem
  Deploy des Drop-ins **noch einmal** neu gestartet werden, bevor `io-watchdog`
  `/dev/watchdog` öffnen konnte — ein `daemon-reexec` reicht nicht, PID1 hält ein
  bereits geöffnetes Watchdog-Fd über den Reexec hinweg (vermutlich bewusst, wegen
  `nowayout`). Auf den anderen 5 Workern (letzter reine Reboot vom selben Morgen,
  vor Deploy des Drop-ins) hat derselbe Ansible-Lauf dagegen **ohne** weiteren
  Reboot sofort funktioniert — Ursache nicht abschließend geklärt, evtl. Timing
  zwischen den beiden `ssh-watchdog.yml`/`io-watchdog.yml`-Läufen desselben
  Vormittags. Praktische Konsequenz: `io-watchdog.yml` einfach laufen lassen und
  das Playbook selbst (`Check service is active`) melden lassen, ob ein Node
  einen zusätzlichen Reboot braucht, statt das vorab anzunehmen.

  Verifiziert 2026-09-13: alle 6 Worker `io-watchdog.service active`, 0 Restarts,
  `RuntimeWatchdogUSec=0` (systemd-eigenes Petting bestätigt deaktiviert), unser
  Daemon-Prozess hält laut `/proc/<pid>/fd`-Scan exklusiv das Watchdog-Fd. Bewusst
  **nicht** per echtem Hang getestet — nur Normalbetrieb über mehrere Minuten
  beobachtet (stabil, keine Stale-I/O-Warnungen).

  **Update 2026-09-13, auf Master ausgeweitet:** Auf Nutzerwunsch ("Knoten
  möglichst identisch halten") auch auf die 3 Master (GMKTec) ausgerollt —
  `/dev/watchdog` ist dort vorhanden (vorher nur ungenutzt, `RuntimeWatchdogUSec`
  zeigte `0`, weil nie ein `RuntimeWatchdogSec` gesetzt war). `io-watchdog.yml`
  läuft jetzt identisch auf allen 9 Nodes (`hosts: k3s_cluster`); der separate
  Master-only-`RebootWatchdogSec`-Task in `ssh-watchdog.yml` wurde entfernt, da
  redundant. Interessanter Unterschied zu k3s-06a: alle 3 Master **und** die 5
  bereits vorher migrierten Worker öffneten `/dev/watchdog` beim ersten Versuch
  ohne zusätzlichen Reboot — nur k3s-06a brauchte einen (siehe "Reboot-Verhalten
  uneinheitlich" oben). Verifiziert: alle 9 Nodes `io-watchdog.service active`,
  0 Restarts, `RuntimeWatchdogUSec=0`.

  **Recovery war folgenlos:** Nach dem manuellen Power-Cycle wurde der Node
  automatisch wieder Ready, die 2 dadurch `degraded` gewordenen Longhorn-Volumes
  (`pvc-8131dc95`, `pvc-fc6489fd` — je ein Replica auf k3s-06a) haben sich
  innerhalb von ~2 Minuten selbstständig wieder auf `healthy` resynced, kein
  manueller Eingriff nötig, kein Datenverlust.
- **Install-Script überschreibt Unit-File-Flags** — Das offizielle k3s-Install-Script
  (`get.k3s.io`) überschreibt die systemd-Unit-File und würde dabei alle Flags
  verlieren (`--disable traefik`, `--flannel-iface`, `--node-ip`, `--cluster-init`
  usw.). Deshalb laden beide Playbooks das Binary direkt von GitHub und
  sichern/restaurieren die Unit-File separat, statt das Install-Script zu nutzen.
- **k3s-Versionsstring in URLs** — Das `+` in `vX.Y.Z+k3sN` muss beim Download von
  GitHub Releases URL-encoded werden (`+` → `%2B`).

## Rollback-Plan

> Rollback innerhalb derselben Minor-Version ist immer sicher. Cross-Minor-Rollback
> ist nur über etcd-Snapshot-Restore möglich (destruktiv!).

Binary auf Vorgängerversion zurücksetzen (Beispiel Master):
```bash
sudo systemctl stop k3s
VERSION_URL="v1.36.1%2Bk3s1"   # + muss URL-encoded werden
sudo curl -sfL \
  "https://github.com/k3s-io/k3s/releases/download/${VERSION_URL}/k3s" \
  -o /usr/local/bin/k3s
sudo chmod 755 /usr/local/bin/k3s
# Unit-File aus Backup wiederherstellen:
sudo cp /etc/systemd/system/k3s.service.bak-v1.36.2+k3s1 \
        /etc/systemd/system/k3s.service
sudo systemctl daemon-reload && sudo systemctl start k3s
```

etcd-Snapshot-Restore (Notfall, nur auf gmkt-01x, alle anderen Master gestoppt):
```bash
sudo systemctl stop k3s
sudo k3s server \
  --cluster-reset \
  --cluster-reset-restore-path=/var/lib/rancher/k3s/server/db/snapshots/<name>
# Danach alle anderen Master neu joinen!
```

## Referenzen

- GitHub Releases: https://github.com/k3s-io/k3s/releases
- k3s Upgrade Guide: https://docs.k3s.io/upgrades/manual
- Longhorn Kompatibilität: https://longhorn.io/docs/latest/deploy/install/#installation-requirements
- etcd 3.5→3.6 Hinweis: https://docs.k3s.io/release-notes/v1.32.X
- Ansible-Playbooks: `ansible/playbooks/update-master-nodes.yml`, `ansible/playbooks/update-pi-nodes.yml`, `ansible/playbooks/install-k3s-direct.yml`
- Inventory: `ansible/inventory/hosts.ini`, `ansible/inventory/group_vars/{all,master,worker}.yml`
