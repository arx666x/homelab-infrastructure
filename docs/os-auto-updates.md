# Automatische OS-Updates (unattended-upgrades)

Seit 2026-12-07 spielen alle k3s-Nodes (Master + Pi-Worker) und die DNS-Nodes
einen Teil ihrer OS-Updates selbst ein - **ohne** automatischen Reboot. Die
kontrollierten Update-Runden aus [update-runbook.md](update-runbook.md) bleiben,
werden aber kleiner: dort landen nur noch Kernel, Firmware, das
Raspberry-Pi-Repo und die bewusst ausgeschlossenen Pakete, plus der Reboot.

Ausgerollt wird per Ansible:
[`ansible/playbooks/auto-updates.yml`](../ansible/playbooks/auto-updates.yml).

> Entstanden aus einem Entwurf („Automatische Updates auf Raspberry Pi OS mit
> k3s & Telegram-Benachrichtigung“), angepasst an dieses Homelab. Was gegenüber
> dem Entwurf geändert wurde und warum, steht [unten](#abweichungen-vom-ursprünglichen-entwurf).

---

## 1. Was automatisch kommt - und was nicht

| | Automatisch (täglich) | Nur über die Update-Playbooks |
|---|---|---|
| **Quellen** | Debian `trixie-security`, `trixie` (Point-Releases), `trixie-updates` | komplettes **Raspberry-Pi-Foundation-Repo** (Kernel `linux-image-rpi-*`, `raspi-firmware`, `rpi-eeprom`, `raspi-utils`, ...) |
| **Kernel / Boot** | - | `linux-image-*`, `linux-headers-*`, `grub-*`, `shim-*`, `intel-/amd64-microcode`, `firmware-*` |
| **Storage (Longhorn)** | - | `open-iscsi`, `nfs-common`, `cryptsetup*`, `multipath-tools`, `nvme-cli` |
| **Netzwerk** | - | `network-manager`, `keepalived` |
| **Container-Runtimes** | - | `docker*` (dns01), `containerd*`, `runc` |
| **k3s** | - | k3s ist eine eigene Binary (`/usr/local/bin/k3s`), kein apt-Paket - apt fasst sie nie an |

Grundregel: Alles, was einen Reboot braucht oder bei einem Dienst-Neustart
Storage/Netz kurz wegnimmt, bleibt in den Playbooks mit Drain,
Longhorn-Eviction und Quorum-Check.

### Weitere Einstellungen

- `Automatic-Reboot "false"` - nie selbst neu starten.
- `Remove-Unused-Dependencies "false"` - kein automatisches `autoremove`; das
  machen die Update-Playbooks unter Aufsicht (siehe Desktop-Rückbau 2026-10-17
  in `docs/upgrades/k3s.md`: falsch markierte Pakete).
- `--force-confdef --force-confold` - geänderte Conffiles nie interaktiv, lokale
  Version bleibt.
- **needrestart = `l`** (nur auflisten): Dienste wie k3s, pihole-FTL,
  keepalived, iscsid werden nach Library-Updates **nicht** automatisch neu
  gestartet. Neue Libraries greifen beim nächsten kontrollierten Reboot.
- Konfiguration liegt in `/etc/apt/apt.conf.d/52unattended-upgrades-homelab`
  (die Debian-Datei `50unattended-upgrades` bleibt unangetastet, `#clear`
  verwirft deren Listen) und `/etc/apt/apt.conf.d/20auto-upgrades`.

### Zeitplan (Europe/Berlin)

`apt-daily-upgrade.timer` bekommt pro Host eine feste Uhrzeit (Drop-in
`/etc/systemd/system/apt-daily-upgrade.timer.d/homelab-schedule.conf`,
`RandomizedDelaySec=0`), damit nie zwei DNS-Nodes oder zwei Master
gleichzeitig Pakete tauschen:

| Host | Zeit |
|---|---|
| dns01 / dns02 | 03:00 / 03:40 |
| master01 / 02 / 03 | 04:00 / 04:20 / 04:40 |
| worker01 … worker06 | 05:00 … 05:50 (alle 10 min) |

`Persistent=false` (bewusst, Debian-Default wäre `true`): mit `true` holt
systemd beim Starten des Timers einen „verpassten“ Lauf **sofort** nach - beim
ersten Rollout am 2026-12-07 starteten dns01 und dns02 deshalb zeitgleich
unattended-upgrades (folgenlos, nichts zu tun). Auf den k3s-Nodes wären es
alle 9 gleichzeitig gewesen, ebenso beim Timer-Resume der Update-Playbooks
oder nach einem Reboot. Ist ein Node zur geplanten Zeit aus, fällt der Lauf
für diesen Tag einfach aus.

---

## 2. Benachrichtigung: Alertmanager statt eigenem Telegram-Skript

Der Entwurf sah ein Cron-Skript vor, das bei `/var/run/reboot-required` direkt
die Telegram-Bot-API aufruft. Das ist hier **nicht nötig**, die Kette existiert
bereits:

```
os-update-check.timer (alle 6h, os-update-check.yml)
  -> node_exporter Textfile-Collector (os_updates.prom)
  -> Prometheus -> Alert -> Alertmanager -> Telegram + Mail
```

| Alert | Bedingung | Bedeutung |
|---|---|---|
| `OSRebootRequired` | `node_os_reboot_required == 1` für 1h | Reboot fällig -> Update-Runde fahren |
| `OSUpdatesPending` | `node_os_updates_pending > 0` für **7d** (vorher 3d) | Pakete liegen, die bewusst nicht automatisch kommen -> Update-Runde fällig |
| `OSAutoUpgradeStale` *(neu)* | Auto-Updates aktiv, letzter **erfolgreicher** Lauf > 3 Tage | unattended-upgrades scheitert oder hängt |
| `OSAutoUpgradeFailed` *(neu)* | `apt-daily-upgrade.service` endete mit Fehler, für 1h | Lauf fehlgeschlagen |

Neue Metriken aus `os-update-check.sh`:
`node_os_auto_upgrade_enabled`,
`node_os_auto_upgrade_last_success_timestamp_seconds` (mtime von
`/var/lib/apt/periodic/unattended-upgrades-stamp`, den `apt.systemd.daily`
nur nach einem erfolgreichen Lauf setzt) und `node_os_auto_upgrade_failed`.

Vorteile gegenüber dem Skript: kein Bot-Token im Klartext im Playbook/Git,
Entdoppelung/Silencing über Alertmanager, Meldung auch dann, wenn die
Auto-Updates selbst kaputt sind.

Hinweis: Da Kernel und Firmware ausgeschlossen sind, setzt ein normaler
Auto-Update-Lauf `/var/run/reboot-required` nur selten (z.B. bei libc6). Der
Reboot-Bedarf kommt in der Praxis meist mit der nächsten Update-Runde.

---

## 3. Einrichtung

```bash
cd ansible

# Ausrollen (alle k3s- und DNS-Nodes) - idempotent
ansible-playbook -i inventory/hosts.ini playbooks/auto-updates.yml

# Metriken sofort befüllen (sonst beim nächsten 6h-Lauf)
ansible-playbook -i inventory/hosts.ini playbooks/os-update-check.yml

# Nur prüfen, was jeder Node beim nächsten Lauf installieren würde
ansible-playbook -i inventory/hosts.ini playbooks/auto-updates.yml --tags check

# Wieder abschalten (Timer aus, Config weg; Paket bleibt installiert)
ansible-playbook -i inventory/hosts.ini playbooks/auto-updates.yml --tags remove
# und zusätzlich in inventory/group_vars/all.yml: auto_updates_enabled: false
```

### Zusammenspiel mit den Update-Playbooks

Früher haben `update-master-nodes.yml`, `update-pi-nodes.yml` und
`update-dns.yml` die Timer `apt-daily.timer`/`apt-daily-upgrade.timer`
**dauerhaft deaktiviert**. Das hätte die Auto-Updates bei jeder Runde
abgeschaltet. Jetzt binden alle vier Update-Playbooks (inkl.
`update-dns-nodes.yml`) zwei gemeinsame Task-Dateien ein:

- [`tasks/apt-auto-updates-pause.yml`](../ansible/playbooks/tasks/apt-auto-updates-pause.yml):
  Timer nur **anhalten** (nicht deaktivieren) und einen laufenden
  apt-daily/unattended-upgrade-Job abwarten (max. 30 min), damit kein
  dpkg-Lock-Konflikt entsteht und kein Lauf mittendrin abgewürgt wird.
- [`tasks/apt-auto-updates-resume.yml`](../ansible/playbooks/tasks/apt-auto-updates-resume.yml):
  Timer am Ende wieder starten (relevant, wenn kein Reboot nötig war).

Gesteuert über `auto_updates_enabled` in `inventory/group_vars/all.yml`
(`false` = altes Verhalten, Timer werden dauerhaft deaktiviert).

---

## 4. Prüfen & Fehlersuche

```bash
# Auf einem Node:
systemctl list-timers 'apt-daily*'                 # nächste Läufe
sudo unattended-upgrade --dry-run -v               # was würde jetzt passieren
less /var/log/unattended-upgrades/unattended-upgrades.log
journalctl -u apt-daily-upgrade.service
apt-config dump | grep -E 'Unattended-Upgrade::(Origins-Pattern|Package-Blacklist)' -A25

# Alle Nodes, vom Control-Node:
ansible -i inventory/hosts.ini k3s_cluster:dns -b -m shell \
  -a 'tail -3 /var/log/unattended-upgrades/unattended-upgrades.log'
```

Reboot-Bedarf testen (Alert-Kette):

```bash
sudo touch /var/run/reboot-required
sudo systemctl start os-update-check.service    # Metrik sofort neu schreiben
# -> OSRebootRequired feuert nach 1h; danach aufräumen:
sudo rm -f /var/run/reboot-required && sudo systemctl start os-update-check.service
```

### Wenn ein Reboot gemeldet wird

Kein manuelles `kubectl drain` + `reboot`, sondern die normalen Playbooks -
sie übernehmen Longhorn-Eviction, etcd-Quorum-Check, Snapshot und das
Warten auf healthy Volumes (siehe [update-runbook.md](update-runbook.md)).
Vorher Datenbanken mit Shutdown-Empfindlichkeit beachten (Gitea-Postgres-
Vorfall, `docs/upgrades/gitea.md`).

---

## Abweichungen vom ursprünglichen Entwurf

| Entwurf | Hier umgesetzt | Grund |
|---|---|---|
| Eigenes `check-reboot.sh` + Cron, ruft Telegram-API direkt auf, Token/Chat-ID als Playbook-Variablen | Entfällt; bestehende Alertmanager-Kette + zwei neue Alerts | Token wäre im Klartext in Git gelandet; Telegram-Anbindung existiert schon (`alertmanager-credentials`). Außerdem fehlerhaft: `curl -d` kodiert nichts -> `libstdc++6` würde zu `libstdc  6`, `_` in Paketnamen bricht `parse_mode=Markdown`; `tr '\n' ', '` erzeugt nur Kommas ohne Leerzeichen |
| `50unattended-upgrades` komplett überschreiben | Eigene `52unattended-upgrades-homelab` mit `#clear` | 50er ist dpkg-Conffile -> Konflikte bei Updates von unattended-upgrades |
| Origin `Raspberry Pi Foundation` automatisch | Ausgeschlossen | Liefert Kernel, Firmware, EEPROM - alles reboot-pflichtig |
| Blacklist nur `open-iscsi`, `nfs-common`, Kernel optional | Kernel, Bootloader, Microcode, Firmware, Storage, Netzwerk, Container-Runtimes fest | Kernel-Paketname auf Pi OS trixie ist `linux-image-rpi-*`, `raspberrypi-kernel` gibt es nicht mehr; Master sind x86-Debian (grub, microcode) |
| `Remove-Unused-Dependencies "true"` | `"false"` | autoremove nur unter Aufsicht (falsch markierte Pakete nach dem Desktop-Rückbau) |
| Timer-Zeit Debian-Default (06:00 ± 60 min zufällig) | feste, gestaffelte Zeiten pro Host | sonst können dns01+dns02 bzw. mehrere Master gleichzeitig Dienste neu starten |
| needrestart nicht betrachtet | `$nrconf{restart} = 'l'` | kein ungeplanter Neustart von pihole-FTL/keepalived/iscsid |
| `dpkg-reconfigure` als manuelle Alternative | nur Ansible | `apt-daily*.timer` würden von den Update-Playbooks sonst wieder abgeschaltet (jetzt gelöst über `auto_updates_enabled`) |
| Manueller Ablauf `kubectl drain` -> `reboot` -> `uncordon` | `update-*-nodes.yml` | Longhorn-Eviction, Quorum, Snapshot fehlen beim manuellen Weg |
