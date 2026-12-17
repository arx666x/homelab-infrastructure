# Mail, Kalender, Vaultwarden & OpenCloud – extern über den Hetzner-VPS

**Homelab SERI – reckeweg.io** · Stand: 2026-12-10 · Status: **ausgerollt** (main `cf1d43b` + Fixes, 2026-12-09/10)
— Versand/Empfang geprüft (mail-tester 10/10), Restpunkte siehe Abschnitt 9

| Dienst | URL / Host | Namespace / ArgoCD-App | Version |
|---|---|---|---|
| Stalwart (Mail, CalDAV, CardDAV, JMAP) | `mail.reckeweg.io`, Admin intern `https://stalwart.reckeweg.io/admin` | `mail` / `mail` | `stalwartlabs/stalwart:v1.2.4` |
| OpenCloud (Dateien, Freigaben) | `cloud.reckeweg.io` | `opencloud` / `opencloud` | `opencloudeu/opencloud:9.1.1` (Production-Linie) |
| Vaultwarden (besteht schon) | `vault.reckeweg.io` | `vaultwarden` / `vaultwarden` | 1.37.5 |
| Edge-Gateway (WireGuard + HAProxy) | – | `edge` / `edge-gateway` | HAProxy 3.2, linuxserver/wireguard |
| Hetzner-VPS „mail-gw“ | `167.235.146.134` (PTR `mail.reckeweg.io`) | Ansible `playbooks/mail-gateway.yml` | Debian 13 |

Dieses Dokument ersetzt die Vorlagen `selfhosted-mail-cloud-setup.md`, `stalwart-vps-gateway-setup-v5.md`
und `test-stalwart-macos-v2.sh`. Was an den Vorlagen falsch oder veraltet war, steht in Abschnitt 2.
Der frühere Plan für Vaultwarden (Cloudflare-Tunnel, `docs/vaultwarden-deployment.md` Phase 3) ist
damit **verworfen**: Vaultwarden geht denselben Weg über den VPS.

---

## 1. Zugriffskonzept

`*.reckeweg.io` bleibt grundsätzlich VPN-only. Über den VPS werden **genau sechs Hostnamen** veröffentlicht,
alles andere (ArgoCD, Gitea, Grafana, Stalwart-Admin …) verwirft der VPS schon beim TLS-Handshake.

| Was | Im Heimnetz / VPN | Unterwegs ohne VPN | Wer kommt rein |
|---|---|---|---|
| Mail (IMAP 993, SMTP-Submission 465/587) | über VPS (kein Split-DNS) | über VPS | nur Konten in Stalwart = Familie |
| Mail-Empfang (SMTP 25) | – | weltweit (fremde Mailserver) | – |
| Kalender/Kontakte (CalDAV/CardDAV) | über VPS | über VPS, nur DAV-/JMAP-/Autoconfig-Pfade | Familie |
| Stalwart-Admin & Konto-Self-Service | `https://stalwart.reckeweg.io/admin` (LAN/VPN) | **gesperrt** | Admin |
| Vaultwarden | direkt (Pi-hole → Traefik) | über VPS, `/admin` gesperrt | Familie (nur per Einladung, 2FA Pflicht) |
| OpenCloud | direkt (Pi-hole → Traefik) | über VPS, komplette App | Familie **und** externe Gäste |

„Nur Familie“ heißt technisch: Es gibt nur Familienkonten, Registrierung ist überall aus, und davor liegen
mehrere Bremsen – HAProxy-Verbindungslimit pro IP, Stalwarts Auto-Ban (sieht dank PROXY-Protocol die echte
Client-IP), Vaultwarden-Login-Rate-Limit und 2FA. Optional schaltet ein Geo-Filter am VPS Vaultwarden und
die Mail-Client-Ports auf bestimmte Länder (Abschnitt 6.3). Ein echtes „nur bestimmte Geräte“ wäre nur mit
VPN oder Client-Zertifikaten machbar – beides können die nativen Mail-/Kalender-/Bitwarden-Apps nicht sauber.

Externe Personen bekommen **nur in OpenCloud** Zugang: entweder per Freigabe-Link (Passwort Pflicht, Ablaufdatum)
oder per eigenem Konto, das der Admin anlegt. Sie landen nie im Heimnetz – der VPS leitet für `cloud.reckeweg.io`
ausschließlich zu Traefik weiter, und Traefik liefert dort nur OpenCloud aus.

---

## 2. Validierung der Vorlagen – Befunde

### 2.1 Ist-Zustand (geprüft 2026-12-07)

| Prüfung | Ergebnis |
|---|---|
| VPS `167.235.146.134` | nur Port 22 offen (erwartet, noch nichts installiert) |
| `mail.reckeweg.io` A | ✅ → VPS; **kein AAAA** |
| PTR `167.235.146.134` | ✅ `mail.reckeweg.io` |
| MX, SPF, DKIM, DMARC, MTA-STS, TLS-RPT, SRV | ❌ **fehlen alle** in der Zone `reckeweg.io` |
| `autoconfig`, `autodiscover`, `mta-sts`, `cloud`, `vault`, `_dmarc`, `_mta-sts` … | ❌ werden von der Wildcard `*.reckeweg.io → achim.reckeweg.io → myfritz.net` erfasst, zeigen also auf die **FritzBox** |

Die in Cloudflare angelegten Einträge sind offenbar nicht (oder in einer anderen Zone) gespeichert – nur
der A-Record für `mail` ist öffentlich sichtbar. Jeder in Abschnitt 5.7 genannte Name braucht einen
**expliziten** Record, sonst greift die Wildcard. Die Wildcard selbst bleibt unangetastet.

### 2.2 `stalwart-vps-gateway-setup-v5.md`

| # | Vorlage | Problem | Jetzt |
|---|---|---|---|
| 1 | `stalwart.toml` mit `[server.listener.*]`, `[storage]`, `fallback-admin` | **Stalwart 1.0 (26.10.2026) hat das Konfigurationsmodell ersetzt**: `config.json` enthält nur noch den DataStore, alles andere liegt in der Datenbank (WebUI/`stalwart-cli`). Die TOML-Datei würde ignoriert bzw. Stalwart startet im Bootstrap-Modus. Das Klartext-Admin-Passwort in einer ConfigMap war zudem ein Leck. | Bootstrap per Setup-Assistent, Soll-Einstellungen dokumentiert (5.5) |
| 2 | UDM als WireGuard-Client + „Traffic Route: Quell-IP 192.168.1.50“ | Funktioniert nicht: ausgehende Verbindungen eines Pods tragen die **Node-IP** (SNAT durch flannel), nie die LoadBalancer-IP. Ausgehende Mails wären mit der Heim-IP rausgegangen (SPF-Fail, Spam). Zusätzlich manuelle UniFi-Firewall-/Routing-Konfiguration außerhalb von GitOps. | WireGuard **im Pod** (Sidecar), Policy-Routing nur für Quelle 10.200.0.2. Kein Eingriff an UDM/FritzBox |
| 3 | Dual-Stack-Service, `192.168.1.50`, `fd00:10::50` | Cluster ist **IPv4-only**; Netz ist VLAN 20 `192.168.20.0/24`; `192.168.20.50` belegt `windows-ad` | Kein LoadBalancer für Stalwart nötig; IPv6 endet am VPS |
| 4 | Port 443 komplett an Stalwart | Blockiert Vaultwarden/OpenCloud; keine Filterung, Admin-UI wäre extern offen | HAProxy-SNI-Allowlist → eigener Traefik-Entrypoint mit Pfad-Allowlist |
| 5 | Admin-Port 8080 am LoadBalancer | Ganzes LAN erreicht die Admin-UI; in 1.x ist 8080 der **ungeschützte** Setup-/Recovery-Port | 8080 nur Loopback (`kubectl port-forward`), Admin über `stalwart.reckeweg.io` (intern) |
| 6 | Port 80 weitergeleitet (Autoconfig) | unnötige Angriffsfläche; Thunderbird fragt zuerst HTTPS | Port 80 am VPS zu |
| 7 | Zertifikat per `%{file:…}%` | Stalwart lädt Dateien nicht automatisch neu → nach 60 Tagen abgelaufenes Zertifikat | `cert-reloader`-Sidecar schickt `SIGHUP` |
| 8 | nftables `flush ruleset`, `forward wan→wg accept` | löscht die fail2ban-Tabelle; erlaubt jedem Tunnel-Peer, den VPS als Router zu nutzen | eigene Tabelle `mailgw`; Forward **nur** Stalwart → tcp/25 |
| 9 | DMARC `p=reject` + BIMI ab Tag 1 | `p=reject` ohne Beobachtungsphase riskant; BIMI ohne VMC zeigt Gmail/Apple ohnehin kaum | DMARC `none → quarantine → reject`; BIMI weggelassen |
| 10 | `stalwartlabs/stalwart:latest` | nicht reproduzierbar, wöchentliche Releases mit Rechte-Migrationen | gepinnt `v1.2.4` |

### 2.3 `selfhosted-mail-cloud-setup.md`

| # | Vorlage | Problem | Jetzt |
|---|---|---|---|
| 1 | `stalwartlabs/mail-server:latest`, Pfade `/opt/stalwart-mail` | altes Image (vor 0.11) | siehe oben |
| 2 | iptables DNAT + **SNAT auf 10.200.0.1** | Stalwart sieht nur die VPS-IP → SPF-Prüfung eingehender Mails, Auto-Ban und Logs wertlos | HAProxy + PROXY-Protocol v2 |
| 3 | Webmail/DAV/OpenCloud über Cloudflare Tunnel | widerspricht dem VPS-Konzept, Cloudflare terminiert TLS | alles über den VPS, TLS-Passthrough |
| 4 | SnappyMail | nicht angefragt; Familie nutzt native Apps | weggelassen (später nachrüstbar, eigener Host) |
| 5 | `democratic-csi` gegen TrueNAS | nicht installiert; TrueNAS 25.x hat die API umgebaut; neues TrueNAS noch nicht fertig | statisches iSCSI-PV (in Kubernetes eingebaut), jetzt Synology, später TrueNAS (Abschnitt 8) |
| 6 | Community-Helm-Chart `opencloud-helm` (git clone) | offizielles Chart seit 11/2025 archiviert, Fork setzt Gateway API voraus, kein GitOps | eigenes Deployment wie `opencloud-compose` |
| 7 | Pi-hole: `mail` → MetalLB | Mail läuft nicht über Traefik; Split-DNS für Mail bringt hier nur Probleme | `mail` ohne Pi-hole-Eintrag (zeigt überall auf den VPS) |
| 8 | SPF `include:<relay>` | Relay unnötig, VPS hat sauberes PTR | Direktversand vom VPS; Relay nur als Fallback |

### 2.4 `test-stalwart-macos-v2.sh` → `scripts/test-mail-gateway.sh`

Fehler: `curl -w "%{http_code}" … || echo 000` liefert bei Fehlern `000000`; installiert ungefragt per
Homebrew; SMTP-Passwort im Klartext im Skript; prüft weder SNI-Filter noch Host-Header-Tricks noch die
Wildcard-Falle; interne Prüfungen gegen das falsche Netz. Das neue Skript behebt das (Abschnitt 7).

---

## 3. Architektur

```text
 Familie unterwegs / Gäste / fremde Mailserver
              │
              ▼
 ┌──────────────── Hetzner-VPS 167.235.146.134 (PTR mail.reckeweg.io) ───────────────┐
 │ nftables: offen 22, 25, 443, 465, 587, 993, 51820/udp                              │
 │ HAProxy (mode tcp, kein TLS-Aufbruch):                                              │
 │   25/465/587/993 ──PROXY v2──► 10.200.0.2 (Stalwart-Pod)                            │
 │   443: SNI ∈ {mail, autoconfig, autodiscover, mta-sts, vault, cloud}                │
 │        ──PROXY v2──► 10.200.0.3:8444 (edge-gateway-Pod), Rest: Verbindung verworfen │
 │ WireGuard-Server 10.200.0.1/24                                                     │
 └──────────────▲───────────────────────────────▲────────────────────────────────────┘
                │ WireGuard (vom Pod AUSGEHEND aufgebaut, durch UDM + FritzBox-NAT,
                │ keine Portfreigabe, keine UDM-Konfiguration)
 ┌──────────────┴──────── k3s (VLAN 20) ────────┴────────────────────────────────────┐
 │ mail/stalwart-Pod                    edge/edge-gateway-Pod                          │
 │  ├ wireguard   10.200.0.2             ├ wireguard 10.200.0.3                        │
 │  │  ip rule from 10.200.0.2 → wg0     └ haproxy :8444 accept-proxy                  │
 │  ├ stalwart  25/465/587/993/8081            └──PROXY v2──► traefik-ext:8444         │
 │  └ cert-reloader (SIGHUP)                                                           │
 │                                     Traefik (192.168.20.100)                        │
 │                                      ├ web/websecure  (asDefault, intern, LAN/VPN)  │
 │                                      └ websecure-ext  (nur IngressRoutes mit        │
 │                                         entryPoints [websecure-ext])                │
 │                                           ├ mail…  → stalwart:8081 (nur DAV/JMAP/   │
 │                                           │          .well-known/Autoconfig)        │
 │                                           ├ vault  → vaultwarden:80 (ohne /admin)   │
 │                                           └ cloud  → opencloud:9200                 │
 │ opencloud-Pod ── iSCSI ──► Synology DS (Übergang) → später neues TrueNAS            │
 └───────────────────────────────────────────────────────────────────────────────────┘
 Ausgehende Mails: Stalwart bindet an 10.200.0.2 → wg0 → VPS (nftables: nur tcp/25,
 masquerade) → Ziel-MX sieht 167.235.146.134 = PTR mail.reckeweg.io
```

Warum so:

- **Kein Eingriff ins Heimnetz.** Beide Tunnel baut der Cluster ausgehend auf (`PersistentKeepalive`).
  FritzBox, UDM und deren Firewall bleiben unverändert; alles liegt in Git.
- **VPS sieht keinen Klartext.** TLS endet im Cluster. Ein kompromittierter VPS kann Verbindungen
  stören, aber weder Passwörter noch Zertifikatsschlüssel abgreifen.
- **Zwei Filterstufen gegen „versehentlich öffentlich“.** HAProxy lässt nur sechs SNI-Namen durch;
  Traefik bindet am Entrypoint `websecure-ext` nur die drei expliziten IngressRoutes. Weil `web`/`websecure`
  jetzt `asDefault` sind, hängt kein bestehender oder künftiger Ingress ohne Annotation am externen Port.
  Das deckt auch den Host-Header-Trick ab (SNI `vault`, `Host: argocd` → 404).
- **Echte Client-IPs** dank PROXY v2 auf jeder Stufe: Stalwart-Auto-Ban, SPF-Prüfung eingehender
  Mails und Vaultwarden-Rate-Limit sehen den wirklichen Absender.
- **Mail ohne Split-DNS.** `mail.reckeweg.io` zeigt überall auf den VPS – ein Weg, ein Zertifikat,
  dieselbe Konfiguration auf iPhone/iPad/Mac zuhause und unterwegs. Preis: Fällt der VPS aus, ist
  Mail auch zuhause weg (Empfang wäre ohnehin weg; fremde Server stellen bis zu 5 Tage erneut zu).
  Vault und Cloud behalten ihren direkten internen Weg.

---

## 4. Dateien im Repo

| Pfad | Inhalt |
|---|---|
| `gitops/apps/{mail,edge-gateway,opencloud}.yaml` | ArgoCD-Applications (ohne Finalizer, Daten-PVCs `Prune=false`) |
| `gitops/apps/traefik.yaml` | `asDefault` für web/websecure, neuer Entrypoint `websecure-ext` (8444, PROXY v2, nicht am LB) |
| `gitops/config/mail/` | Stalwart-Deployment + WireGuard-/Reloader-Sidecar, Zertifikate, interner Ingress, externe IngressRoute, NetworkPolicy |
| `gitops/config/edge-gateway/` | WireGuard + HAProxy, NetworkPolicy, Service `traefik-ext` (im Namespace traefik) |
| `gitops/config/opencloud/` | Deployment, Config-PVC, iSCSI-PV/PVC Synology, Ingress/IngressRoute |
| `gitops/config/vaultwarden/ingressroute-external.yaml` | externer Weg für Vaultwarden |
| `gitops/sealed-secrets/seal-all-secrets.sh` | neue Modi `mail`, `edge`, `opencloud` |
| `ansible/inventory/mail-gateway.ini`, `group_vars/mail_gateway.yml` | VPS-Inventory (getrennt von `hosts.ini`) |
| `ansible/playbooks/mail-gateway.yml` + `templates/mail-gateway/` | VPS: WireGuard, HAProxy, nftables, fail2ban, Geo-Filter |
| `ansible/playbooks/load-kernel-modules.yml` | lädt jetzt zusätzlich `wireguard` auf allen Nodes |
| `scripts/test-mail-gateway.sh` | Abnahmetest |
| `docs/upgrades/{stalwart,opencloud}.md` | Upgrade-Runbooks |

---

## 5. Inbetriebnahme

Reihenfolge einhalten – jeder Schritt baut auf dem vorigen auf. Alle Befehle aus dem Repo-Root.

### 5.1 Hetzner (Console, einmalig)

1. **Port 25 ausgehend freischalten lassen:** Hetzner sperrt tcp/25 und tcp/465 ausgehend bei neuen
   Konten. Support-Ticket („Unblock outgoing SMTP for server mail-gw, own mail server with rDNS
   mail.reckeweg.io“). Bis dahin bleiben ausgehende Mails in Stalwarts Queue.
2. **IPv6:** IPv6-Adresse des Servers notieren (`ip -6 a` auf dem VPS), Reverse-DNS der IPv6
   ebenfalls auf `mail.reckeweg.io` setzen (IPv4-PTR ist bereits korrekt).
   *Stand 2026-12-09: der VPS hat **keine** IPv6 konfiguriert → AAAA und IPv6-PTR entfallen, Betrieb IPv4-only.*
3. Optional: Hetzner Cloud Firewall mit denselben Ports wie nftables (zweite Ebene).
4. IP vorab auf Blocklisten prüfen (z. B. multirbl.valli.org). Steht sie drauf: neue Primary IP holen,
   bevor DNS/PTR fest verdrahtet werden.

### 5.2 Schlüssel und Secrets erzeugen

```bash
git switch mail-cloud-gateway
./gitops/sealed-secrets/seal-all-secrets.sh mail        # Stalwart-WireGuard-Key -> gibt Public Key aus
./gitops/sealed-secrets/seal-all-secrets.sh edge        # Edge-WireGuard-Key     -> gibt Public Key aus
```

Die beiden **Public Keys** in `ansible/inventory/group_vars/mail_gateway.yml` eintragen
(`wg_peer_stalwart_pubkey`, `wg_peer_edge_pubkey`). Die Private Keys existieren nur im SealedSecret.
OpenCloud-Secrets kommen in 5.6 (braucht das Stalwart-Konto und die Synology-LUN).

### 5.3 VPS provisionieren

Benutzer/SSH-Key in `ansible/inventory/mail-gateway.ini` prüfen (`root` + eigener Key `~/.ssh/hetzner_mail_gw`,
erzeugt mit `ssh-keygen -t ed25519 -a 100 -f ~/.ssh/hetzner_mail_gw`, verteilt mit `ssh-copy-id`).
`--check` bricht auf einem frischen VPS bei „WireGuard-Keys einlesen“ ab (Key wird im Check-Modus nicht erzeugt) –
erwartet; der echte Lauf prüft HAProxy/nftables selbst.

```bash
cd ansible
ansible-playbook -i inventory/mail-gateway.ini playbooks/mail-gateway.yml --check --diff
ansible-playbook -i inventory/mail-gateway.ini playbooks/mail-gateway.yml
cd ..
```

Das Playbook prüft HAProxy- und nftables-Konfiguration vor dem Schreiben (`haproxy -c`, `nft -c`) und gibt
am Ende den **VPS-Public-Key** aus. Diesen in **beide** ConfigMaps eintragen (`PublicKey = …`):
`gitops/config/mail/wireguard-configmap.yaml` und `gitops/config/edge-gateway/configmap.yaml`.

> SSH bleibt offen (Port 22, fail2ban). Wer SSH auf bestimmte Quellen begrenzen will: Hetzner Cloud
> Firewall – nicht nftables, sonst sperrt man sich bei wechselnder iPad-IP aus.

### 5.4 Cluster vorbereiten und ausrollen

1. **WireGuard-Kernelmodul** auf allen Nodes (Pods können Module nicht laden):

   ```bash
   cd ansible && ansible-playbook -i inventory/hosts.ini playbooks/load-kernel-modules.yml && cd ..
   ```

2. **Pi-hole-Einträge** (nur per Playbook, wegen AAAA-NODATA):

   ```bash
   cd ansible
   ansible-playbook -i inventory/hosts.ini playbooks/add-dns-entry.yml -e dns_host=cloud.reckeweg.io    -e dns_ip=192.168.20.100
   ansible-playbook -i inventory/hosts.ini playbooks/add-dns-entry.yml -e dns_host=stalwart.reckeweg.io -e dns_ip=192.168.20.100
   cd ..
   ```

   `vault.reckeweg.io` existiert schon. **Kein** Eintrag für `mail`, `autoconfig`, `autodiscover`, `mta-sts`.

3. **Synology-LUN** anlegen (Abschnitt 5.6, Schritte 1–3) und dann
   `./gitops/sealed-secrets/seal-all-secrets.sh opencloud` – sonst rendert die App `opencloud` nicht.
   Wer OpenCloud später machen will: `gitops/apps/opencloud.yaml` vorerst aus dem Branch nehmen.
4. **Merge nach main**:

   ```bash
   git add -A gitops ansible scripts docs
   git commit -m "feat(mail-cloud-gateway): Stalwart, OpenCloud, Edge-Gateway, VPS-Playbook"
   git switch main && git merge --no-ff mail-cloud-gateway && git push
   ```

   Danach in ArgoCD `root-infrastructure` refreshen, damit die drei neuen Applications sofort angelegt werden.
   (2026-12-09: ohne Hard-Refresh hat ArgoCD den neuen Stand auch nach 10 min nicht übernommen:
   `kubectl annotate application root-infrastructure -n argocd argocd.argoproj.io/refresh=hard --overwrite`.)
   Traefik startet einmal neu (neuer Entrypoint, < 10 s Unterbrechung intern).
5. **Prüfen:**

   ```bash
   kubectl get pods -n mail; kubectl get pods -n edge; kubectl get certificate -A | grep -E 'stalwart|opencloud'
   kubectl logs -n edge deploy/edge-gateway -c wireguard | tail
   ssh <vps> wg show          # beide Peers mit "latest handshake" < 2 min
   ```

### 5.5 Stalwart einrichten (WebUI, einmalig)

Seit 1.0 liegt die Konfiguration in Stalwarts Datenbank. Feldnamen unten nach der offiziellen Doku
(stalw.art/docs); die Beschriftung im WebUI kann leicht abweichen.

> **Rollout-Erfahrung (2026-12-10):** Der Assistent fragt nur DataStore, Hostname, DNS-Modus (*manuell*
> lassen) und legt `admin@reckeweg.io` an. Listener, Domain und Konten kommen danach im normalen WebUI.
> Nach dem Assistenten verlangt Stalwart einen Neustart (`kubectl rollout restart deploy/stalwart -n mail`),
> ebenso nach Listener-Änderungen. **Der WebUI-Login ist an `STALWART_PUBLIC_URL` gebunden** – unter jeder
> anderen Adresse kommt „unknown client id“. Seit 2026-12-10 steht sie auf der internen Adresse
> `https://stalwart.reckeweg.io` → Admin einfach unter **https://stalwart.reckeweg.io/admin** (LAN/VPN).
> Das betrifft nur OAuth; Mail/CalDAV/CardDAV extern nutzen Passwörter, die `.well-known`-Weiterleitungen
> folgen dem Host-Header (geprüft, Abnahme danach erneut grün).
>
> Bei der **Ersteinrichtung** (bevor der Listener 8081 existiert) bleibt nur der Umweg über
> `/etc/hosts` + Port-Forward auf den Stalwart-Listener 443:
>
> ```bash
> echo "127.0.0.1 stalwart.reckeweg.io" | sudo tee -a /etc/hosts
> sudo KUBECONFIG=$HOME/.kube/config kubectl port-forward -n mail deploy/stalwart 443:443
> # privates Browserfenster: https://stalwart.reckeweg.io/admin
> sudo sed -i '' '/127.0.0.1 stalwart.reckeweg.io/d' /etc/hosts   # danach wieder entfernen
> ```
>
> (Beim Rollout 2026-12-10 lief das noch mit `mail.reckeweg.io`, weil `STALWART_PUBLIC_URL` damals darauf stand.)
>
> Echte WebUI-Pfade (1.2.4): siehe `docs/upgrades/stalwart.md`.

1. **Bootstrap:** `kubectl logs -n mail deploy/stalwart -c stalwart | grep -i password` → temporäres
   Admin-Passwort. Dann `kubectl port-forward -n mail deploy/stalwart 8080:8080` und
   `http://127.0.0.1:8080` öffnen. Im Assistenten: DataStore **RocksDB**, Pfad `/var/lib/stalwart/data`,
   Hostname `mail.reckeweg.io`, Admin-Konto mit starkem Passwort anlegen. Die `config.json` landet auf
   dem PVC `stalwart-etc`.
2. **Listener** (Settings → Network → Listeners), Bind jeweils auf `0.0.0.0` (Pod ist IPv4-only):
   | Name | Protokoll | Bind | TLS |
   |---|---|---|---|
   | smtp | smtp | `0.0.0.0:25` | STARTTLS |
   | submissions | smtp | `0.0.0.0:465` | `implicitTls: true` |
   | submission | smtp | `0.0.0.0:587` | STARTTLS |
   | imaps | imap | `0.0.0.0:993` | `implicitTls: true` |
   | http-traefik | http | `0.0.0.0:8081` | **kein** TLS (Traefik terminiert) |
   | (Default) | http | `:443` | TLS – behalten als Notfall-Admin-Zugang per Port-Forward, extern nicht erreichbar |
   | (Default) | http | `:8080` | Recovery-Port, bleibt |
   Kein Listener auf 80, 110/995, 143, 4190 (Default-Listener 995/4190 gelöscht).
3. **Proxy-Netze** (Settings → Network → General, `proxyTrustedNetworks`): `10.200.0.1/32`.
   Verbindungen von dort *müssen* einen PROXY-Header tragen – das ist der VPS. Cluster-Apps (OpenCloud)
   verbinden sich ohne Header aus dem Pod-Netz und sind davon nicht betroffen.
4. **HTTP** (`Http`): `clientIpSource = xForwardedFor`, `forwardedHops = 1` (Traefik setzt genau einen
   Eintrag). Optional zusätzlich `allowedEndpoints`, z. B. `/api` nur aus dem Pod-Netz – die Pfad-Sperre
   macht bereits Traefik.
5. **Zertifikat** (Settings → TLS → Certificates): Typ *File*, `certificate` =
   `/etc/stalwart-certs/tls.crt`, `privateKey` = `/etc/stalwart-certs/tls.key`. „Als Default markieren“ gibt es
   in 1.2.4 nicht – nicht nötig, Stalwart wählt per SNI (Zertifikat deckt mail/autoconfig/autodiscover/mta-sts).
   TLS-Protokolle/Ciphers auf Default lassen (rustls: nur TLS 1.2/1.3).
   Erneuerungen lädt der `cert-reloader`-Sidecar per `SIGHUP` (Log: `kubectl logs -n mail deploy/stalwart -c cert-reloader`).
6. **Domain** `reckeweg.io` anlegen; **DKIM** erzeugt Stalwart dabei automatisch (Ed25519 **und** RSA,
   Selektoren `v1-ed25519-20261210`, `v1-rsa-20261210`; *Management › Domains › DKIM Signatures*). Records über
   *Domains › Domains › ⋯ › View Zone File* – **nicht 1:1 übernehmen**, siehe 5.7. Die DNS-Verwaltung der Domain
   bleibt *manuell* (kein Cloudflare-Token in Stalwart).
7. **Ausgehend:**
   - `MtaConnectionStrategy` „default“ (*Settings › MTA › Outbound › Connection Strategies › default*):
     `ehloHostname = mail.reckeweg.io`, unter *Local IPs* einen Eintrag hinzufügen –
     `localIps = { "0": { "localIp": "10.200.0.2", "ehloHostname": "mail.reckeweg.io" } }`
     → nur so nimmt die Mail den Tunnel. **Fehlt das, gehen Mails mit der Heim-IP raus.**
   - `MtaRoute` (Typ Mx): `ipLookupStrategy = v4Only` (es gibt im Pod kein IPv6).
   - Kein externer Relay nötig. Fallback, falls ein großer Provider die Hetzner-IP ablehnt: Relay-Route
     (z. B. SMTP2GO/Brevo) und SPF um dessen `include:` ergänzen.
8. **MTA-STS** (`MtaSts`, *Settings › MTA › Inbound › MTA-STS*): „MX Patterns (override)“ leer, Max Lifetime 7 Tage; erst `mode = testing`, nach 2 Wochen ohne TLS-RPT-Fehler `enforce`
   (dann `_mta-sts`-ID hochzählen). Policy unter `https://mta-sts.reckeweg.io/.well-known/mta-sts.txt`.
9. **Auto-Ban** (*Settings › Security › Settings*): Defaults lassen, aber `authBanPeriod` (und die übrigen Ban-Perioden) z. B. `1d` setzen – sonst sperrt ein
   Familienmitglied mit altem Passwort im Handy seine Mobilfunk-IP **dauerhaft**. Entsperren: Objekt
   `BlockedIp` löschen.
10. **Konten** (*Management › Directory › Accounts*; Hauptadresse = Name + Domain, weitere Adressen = Aliase;
    nur Passwort, kein OTP; `cloud@` mit *Allowed IPs* `10.42.0.0/16`): je Familienmitglied ein Konto (`vorname@reckeweg.io`), Aliase nach Bedarf, Postmaster-,
    `dmarc@`- und `tls-reports@`-Alias auf den Admin. Zusätzlich ein Konto `cloud@reckeweg.io`
    (nur zum Senden, für OpenCloud). App-Passwörter pro Gerät statt Hauptpasswort verwenden.
11. Admin-Zugang: `https://stalwart.reckeweg.io/admin` (intern, Pi-hole → Traefik → Stalwart :8081). Notfall-Zugang:
    Env `STALWART_RECOVERY_ADMIN=admin:<pw>` temporär setzen (nie dauerhaft).

### 5.6 OpenCloud einrichten

**Synology (DiskStation, DSM 7.1.1), Übergangsspeicher – Schritt für Schritt**

Die DiskStation läuft auf DSM 7.1.1-42962 und kann nicht auf 7.2 aktualisiert werden (zu alt). Die
Anleitung ist genau so am 2026-12-09 durchgeführt worden. Reihenfolge einhalten: **erst das Seal-Skript,
dann das DSM**, weil das Skript das CHAP-Passwort erzeugt.

| Wert | Ist-Stand 2026-12-09 |
|---|---|
| Portal | `192.168.11.55:3260` (`diskstation.reckeweg.io`) |
| Target | `Target-1` (Name von DSM vergeben) |
| IQN | `iqn.2000-01.com.synology:diskstation.Target-1.9e9cc077025` |
| LUN | `opencloud`, 500 GB, Thin Provisioning, LUN-Nummer `1` |
| CHAP | Benutzer `opencloud`, Passwort nur im SealedSecret `opencloud-iscsi-chap` und im DSM |

**Schritt 1 – Secrets versiegeln (Terminal, Repo-Root):**

```bash
bash gitops/sealed-secrets/seal-all-secrets.sh opencloud
```

| Abfrage | Eingabe |
|---|---|
| `opencloud-secret / admin-password` (verdeckt) | Passwort für den OpenCloud-Benutzer `admin` → in Vaultwarden ablegen |
| `opencloud-smtp-secret / username` | `cloud@reckeweg.io` (nur die Adresse, kein `username=` davor) |
| `opencloud-smtp-secret / password` (verdeckt) | neues Passwort; **dasselbe** später beim Anlegen des Stalwart-Kontos `cloud@reckeweg.io` vergeben → Vaultwarden |
| `opencloud-smtp-secret / from-address` | `Familien-Cloud <cloud@reckeweg.io>` (mit spitzen Klammern, ohne Anführungszeichen) |
| CHAP-Benutzername | `opencloud` (**kein Bindestrich** – DSM 7.1 lehnt `-` ab) |

Am Ende zeigt das Skript **einmalig** ein 16-stelliges CHAP-Passwort → Fenster offen lassen.

**Schritt 2 – Target und LUN im DSM:**

1. DSM-Hauptmenü → **SAN Manager** → links **iSCSI** → oben **Erstellen**.
2. Target: Name lässt DSM 7.1 nur ohne Sonderzeichen zu; der Vorschlag `Target-1` ist in Ordnung.
   **IQN abschreiben.**
3. **CHAP aktivieren** anhaken: Benutzername `opencloud`, Passwort aus Schritt 1. **Kein** Mutual CHAP.
4. „Neue LUN erstellen und zuordnen“: Name `opencloud`, Speicherort = Volume, Kapazität `500` GB,
   Speicherplatzzuweisung **Thin Provisioning** (gibt es nur Thick: auch ok, dann ist der Platz sofort
   belegt). Fertigstellen.
5. Das Target muss **aktiviert** sein. Solange es das nicht ist, lehnt die DiskStation Port 3260 mit
   `Connection refused` ab.
6. Kontrolle: Target markieren → **Bearbeiten**. DSM 7.1 zeigt dort nur den Reiter **„Zuordnen“** mit der
   LUN `opencloud` – **ohne Nummer**. Die erste zugeordnete LUN eines Synology-Targets ist `1`.
   Einen Schalter „mehrere Sitzungen“ gibt es in diesem Dialog nicht; der Default (aus) ist richtig.

> Passwort vergessen/falsch? Im DSM unter Target → **Bearbeiten** ein neues CHAP-Passwort (12–16 Zeichen,
> Buchstaben/Ziffern) setzen und nur das CHAP-Secret neu versiegeln:
>
> ```bash
> read -rp "CHAP-User: " u; read -rsp "CHAP-Passwort: " p; echo
> kubectl create secret generic opencloud-iscsi-chap -n opencloud --type=kubernetes.io/iscsi-chap \
>   --from-literal=node.session.auth.username="$u" --from-literal=node.session.auth.password="$p" \
>   --dry-run=client -o json | kubeseal --cert gitops/sealed-secrets/pub-cert.pem --format yaml \
>   > gitops/config/opencloud/sealed-iscsi-chap-secret.yaml; unset p
> ```
>
> Danach committen/pushen; läuft der Pod schon, `kubectl rollout restart deploy/opencloud -n opencloud`.

**Schritt 3 – Werte ins Repo und prüfen:**

1. IQN und LUN-Nummer in `gitops/config/opencloud/storage-synology.yaml` (`iscsi.iqn`, `iscsi.lun`) eintragen,
   bei abweichender Größe auch `spec.capacity`.
2. Erreichbarkeit aus VLAN 20 von einem Node (ohne Login, nur Discovery):

   ```bash
   cd ansible
   ansible master01 -i inventory/hosts.ini -b -m command -a "iscsiadm -m discovery -t st -p 192.168.11.55"
   # erwartet: 192.168.11.55:3260,1 iqn.2000-01.com.synology:diskstation.Target-1.…
   ansible master01 -i inventory/hosts.ini -b -m command -a "iscsiadm -m node -T <iqn> -o delete"
   cd ..
   ```

   Den Discovery-Eintrag wieder löschen, sonst versucht der Node beim Booten einen Login ohne CHAP.
3. Die LUN-Nummer bestätigt sich erst beim ersten Start des OpenCloud-Pods: falsche Nummer →
   Pod hängt in `ContainerCreating`, Event `could not find disk` (siehe 6.5).

**In OpenCloud** (`https://cloud.reckeweg.io`, Benutzer `admin`):

- Familienkonten unter *App-Raster (oben rechts) → Admin-Einstellungen → Benutzer* mit dem großen
  **„Neu“-Button in der linken Seitenleiste** anlegen (seit 6.x gibt es keinen „Neuer Benutzer“-Button
  über der Liste mehr, [opencloud#2728](https://github.com/opencloud-eu/opencloud/issues/2728)).
  Admin-Konto nur zur Verwaltung nutzen.
- **Externe Gäste:**
  - *Freigabe-Link* (kein Konto): Passwort ist erzwungen (auch für beschreibbare Links), immer ein
    Ablaufdatum setzen. Für „schick mir mal die Fotos“ der Standardweg.
  - *Gastkonto*: Admin legt ein Konto an und gibt dem Gast nur die geteilten Ordner frei. Ob die
    eingeschränkte Rolle „User Light“ mit dem eingebauten IDM zur Verfügung steht, im Admin-UI prüfen.
  - Die neue Funktion „Guest access: share with anyone by email“ (ab 9.1.1, Einmal-Links per Mail) ist
    noch nicht verifiziert – ob sie ohne Keycloak geht, beim ersten Test klären.
- Der eingebaute IDM kennt **kein MFA**. Für Familienkonten lange Passwörter; wenn MFA gebraucht wird,
  später auf Authentik als OIDC-Provider umstellen (Authentik müsste dafür ebenfalls extern erreichbar werden).
- Thumbnails laufen im selben Prozess (im Compose-Setup separater Container) – für 2–5 Nutzer unkritisch.

### 5.7 Cloudflare-DNS (Zone `reckeweg.io`, **alle Einträge „DNS only“ / graue Wolke**)

| Typ | Name | Inhalt | Hinweis |
|---|---|---|---|
| A | `mail` | `167.235.146.134` | ✅ vorhanden |
| AAAA | `mail` | `<VPS-IPv6>` | **entfällt** (VPS ohne IPv6, Stand 2026-12-09) |
| CNAME | `autoconfig` | `mail.reckeweg.io` | überschreibt Wildcard |
| CNAME | `autodiscover` | `mail.reckeweg.io` | überschreibt Wildcard |
| CNAME | `mta-sts` | `mail.reckeweg.io` | überschreibt Wildcard |
| CNAME | `vault` | `mail.reckeweg.io` | überschreibt Wildcard; intern gewinnt Pi-hole |
| CNAME | `cloud` | `mail.reckeweg.io` | überschreibt Wildcard; intern gewinnt Pi-hole |
| MX | `@` | `mail.reckeweg.io`, Prio 10 | |
| TXT | `@` | `v=spf1 mx -all` | siehe Hinweis unten |
| TXT | `mail` | `v=spf1 a -all` | SPF für den HELO-Namen (aus Stalwart) |
| TXT | `v1-ed25519-20261210._domainkey` | `v=DKIM1; k=ed25519; h=sha256; p=…` | aus Stalwart |
| TXT | `v1-rsa-20261210._domainkey` | `v=DKIM1; k=rsa; h=sha256; p=…` | aus Stalwart, in Cloudflare als **eine** Zeile |
| TXT | `_dmarc` | `v=DMARC1; p=none; rua=mailto:postmaster@reckeweg.io` | Stalwart schlägt `p=reject` vor – bewusst `none`; nach 2–4 Wochen `quarantine`, dann `reject` |
| TXT | `_mta-sts` | `v=STSv1; id=11300978418041756795` | ID aus Stalwart; bei Policy-Änderung neue ID aus dem Zone File |
| TXT | `_smtp._tls` | `v=TLSRPTv1; rua=mailto:postmaster@reckeweg.io` | |
| SRV | `_imaps._tcp` | `0 1 993 mail.reckeweg.io` | |
| SRV | `_submissions._tcp` | `0 1 465 mail.reckeweg.io` | |
| SRV | `_submission._tcp` | `0 1 587 mail.reckeweg.io` | |
| SRV | `_caldavs._tcp` | `0 1 443 mail.reckeweg.io` | |
| SRV | `_carddavs._tcp` | `0 1 443 mail.reckeweg.io` | |
| SRV | `_jmap._tcp` | `0 1 443 mail.reckeweg.io` | aus Stalwart |
| SRV | `_autodiscover._tcp` | `0 1 443 mail.reckeweg.io` | optional (Outlook) |
| CAA | `@` | – | **bewusst keiner**, siehe unten |

Angelegt und öffentlich geprüft am 2026-12-10. Der Wildcard `*.reckeweg.io → achim.reckeweg.io` bleibt.

**Vom Stalwart-Zone-File bewusst abgewichen:** `CAA … issue "letsencrypt.org;accounturi=…"` **nicht** anlegen –
CAA gilt für die ganze Domain, cert-manager (anderes ACME-Konto) bekäme für keinen `*.reckeweg.io`-Host mehr
Zertifikate. `_pop3s` weggelassen (POP3 aus), `ua-auto-config` (CNAME + TXT) weggelassen (nicht in der
SNI-Allowlist), `_submission._tcp` ergänzt.

**Kein** öffentlicher Eintrag für `stalwart`. **SPF `-all`:** Prüfen, mit welcher Absenderadresse
Vaultwarden und ChromeIQ heute über den Gmail-/Fremd-Relay senden (`from-address` in
`vaultwarden-smtp-secret`/`chromeiq-smtp-secret`). Steht dort `…@reckeweg.io`, würden diese Mails nach
Aktivierung von SPF/DMARC abgelehnt → auf Stalwart (`stalwart.mail.svc:587`, eigenes Konto) umstellen
oder eine Nicht-`reckeweg.io`-Adresse verwenden. *Geprüft 2026-12-10: beide senden als `achim.reckeweg@gmail.com` → unkritisch.*

### 5.8 Vaultwarden

Nichts zu deployen – die IngressRoute kommt mit dem Merge. Vor der Freigabe:

- Organisation „Familie“ → *Richtlinien* → **Zweistufige Anmeldung erforderlich** aktivieren und bei
  allen Mitgliedern 2FA einrichten (TOTP oder Passkey).
- `SIGNUPS_ALLOWED=false` ist bereits aktiv (Phase 2).
- Prüfen, dass Login-Versuche im Log mit der echten Client-IP erscheinen
  (`kubectl logs -n vaultwarden deploy/vaultwarden | grep -i "username or password"`). Traefik setzt
  `X-Real-IP` aus dem PROXY-Header – Vaultwardens Default-`IP_HEADER`. Falls dort die Traefik-Pod-IP
  steht: `IP_HEADER`/`IP_HEADER_TRUSTED_PROXIES` bewusst setzen (Semantik seit 1.37.4 geändert, siehe
  `docs/vaultwarden-deployment.md`).

### 5.9 Clients

- **iPhone/iPad/Mac (Mail):** *Accounts → Anderer Account → Mail*: `mail.reckeweg.io`, IMAP 993 SSL,
  SMTP 465 SSL (oder 587 STARTTLS), Benutzername = volle Mailadresse, App-Passwort.
- **Kalender/Kontakte:** *CalDAV-/CardDAV-Account*, Server `mail.reckeweg.io`, gleiche Zugangsdaten –
  Apple findet den Pfad über `/.well-known/caldav` bzw. SRV.
- **Thunderbird:** nur Mailadresse + Passwort, der Rest kommt per Autoconfig.
- **Bitwarden-Apps:** unverändert `https://vault.reckeweg.io` – funktioniert jetzt auch ohne VPN.
- **OpenCloud:** Web, Desktop-Client oder iOS-App mit `https://cloud.reckeweg.io`.

### 5.10 Häufige Fragen beim Rollout (Rückfragen 2026-12-09/10)

Fragen, die beim ersten Rollout aufkamen – mit der Antwort, die sich als richtig herausgestellt hat.

**VPS / Secrets / Synology**

| Frage | Antwort |
|---|---|
| Ansible kommt nicht auf den VPS (`Permission denied (publickey,password)`) | Auf dem Laptop gab es noch keinen Key. `ssh-keygen -t ed25519 -a 100 -f ~/.ssh/hetzner_mail_gw`, dann `ssh-copy-id -i ~/.ssh/hetzner_mail_gw.pub root@167.235.146.134` (root-Passwort ggf. in der Hetzner Console unter *Rescue* zurücksetzen). Nicht über die noVNC-Konsole einfügen – das deutsche Layout verfälscht `+ / =`. Hetzner-Projekt-SSH-Keys wirken nur bei Neuanlage/Rebuild. |
| Seal-Skript: Was gehört bei `opencloud-smtp-secret / username` hinein? | Nur `cloud@reckeweg.io` – kein `username=`, nicht `achim`. Das Passwort legst du hier fest und vergibst es später identisch beim Stalwart-Konto. Absender: `Familien-Cloud <cloud@reckeweg.io>`. |
| DSM 7.1.1 lehnt Namen mit `-` ab | CHAP-Benutzer `opencloud` statt `k3s-opencloud`; nur das CHAP-Secret neu versiegeln (Kasten in 5.6), Admin-/SMTP-Secret bleiben. |
| Wo stellt man „mehrere Sitzungen“ ab? | Gibt es im Target-Dialog von DSM 7.1.1 nicht (nur Reiter „Zuordnen“); Default ist aus – überspringen. |
| Wo steht die LUN-Nummer? | DSM 7.1.1 zeigt keine an; erste zugeordnete LUN = `1` (bestätigt: `…-lun-1` auf dem Node). |
| „Eine Target-Liste gibt es nicht“ / Port 3260 `Connection refused` | Das Target war noch nicht aktiviert. Nach dem Aktivieren war 3260 offen. |
| OpenCloud hängt lange in `ContainerCreating`, App „Degraded“ | Erster Start formatiert die 500-GB-LUN inkl. TRIM (~20 min auf der alten DS). Abwarten. |

**Stalwart-Ersteinrichtung**

| Frage | Antwort |
|---|---|
| Alertmanager meldet CrashLoop und „replicas not in sync“ | CrashLoop war der alte Pod (WireGuard/s6, behoben). „Not in sync“ ist die Readiness-Probe auf 8081 – verschwindet, sobald der Listener `http-traefik` existiert. |
| `Failed to create database directory … Permission denied` | fsGroup fehlte (behoben, `docs/upgrades/stalwart.md`). |
| Nach dem Setup verlangt Stalwart einen Restart | `kubectl rollout restart deploy/stalwart -n mail` (ggf. Port-Forward neu starten). Gilt auch nach Listener-Änderungen. |
| Assistent: Listener, Domain, DKIM werden nicht abgefragt | Richtig – der Assistent legt nur DataStore, Hostname und `admin@reckeweg.io` an; alles andere im normalen WebUI. |
| DNS im Assistenten auf „manuell“ lassen? | Ja. Stalwart bekommt keinen Cloudflare-Zugang; Records trägst du selbst ein. |
| Login: „unknown client id“ | Login nur unter der Adresse in `STALWART_PUBLIC_URL`. Anfangs `mail.reckeweg.io` (nur per `/etc/hosts` + Port-Forward erreichbar, weil `mail` immer auf den VPS zeigt und dort Admin-Pfade gesperrt sind). Seit 2026-12-10 auf `https://stalwart.reckeweg.io` umgestellt → Admin direkt intern. |
| Welche Listener-ID für 8081? | Frei wählbar, eindeutig: `http-traefik` (HTTP, `0.0.0.0:8081`, TLS aus). |
| Zertifikat lässt sich nicht als Default markieren | Nicht nötig, Auswahl per SNI. |
| TLS-Ciphers/Protokolle abschalten? | Nein. rustls kann nur TLS 1.2/1.3; TLS 1.2 wird für fremde MTAs auf Port 25 gebraucht. |
| Wo erzeugt man DKIM? Domain steht auf „Manuell“ – auf Automatic stellen? | Es gibt keinen DKIM-Schalter: Stalwart erzeugt beim Anlegen der Domain automatisch zwei Schlüssel (*Management › Domains › DKIM Signatures*). „Manuell“ betrifft nur die **DNS**-Verwaltung und bleibt so. Status „published and used for signing“ heißt nicht, dass die Records schon in Cloudflare stehen – das musst du selbst tun. |
| Zone File 1:1 nach Cloudflare übernehmen? | Nein: CAA mit `accounturi` würde cert-manager aussperren; DMARC mit `p=none` starten; `_pop3s`, `ua-auto-config` weglassen (5.7). |
| Bleibt der Wildcard `*.reckeweg.io → achim.reckeweg.io`? | Ja. Explizite Records gewinnen; alle anderen Hosts bleiben bei der FritzBox. |
| „Max Lifetime“ in MTA-STS = Auto-Ban? | Nein, das ist die Cache-Dauer der MTA-STS-Policy → **7 Tage** lassen. Auto-Ban: *Settings › Security › Settings*, alle Ban-Perioden `1d`. |
| „MX Patterns (override)“ – gehört `cloud@reckeweg.io` hinein? | Nein, leer lassen (dann gilt `mail.reckeweg.io`). |
| Wo ist `localIps`? | *Settings › MTA › Outbound › Connection Strategies › default › Local IPs* (5.5 Schritt 7). |
| Wo sind die Konten? | *Management › Directory › Accounts* (nicht unter Settings/Setup). |
| Muss ich beim Konto eine E-Mail-Adresse eintragen? | Nein: Name + Domain ergeben die Hauptadresse. Das Adressfeld ist für **Aliase** (`postmaster@`, `dmarc@`, `tls-reports@` auf das eigene Konto). |
| Was außer dem Passwort angeben? | Nichts: kein OTP (Mail-Apps können das nicht), kein Ablaufdatum, *Allowed IPs* leer (das graue `192.168.1.0/24` ist nur ein Platzhalter). Ausnahme `cloud@`: `10.42.0.0/16`. Später pro Gerät App-Passwörter. |
| *Blocked IPs* ist leer – was löschen? | Nichts; dort erscheint nur etwas, wenn jemand gesperrt wurde. |

**Clients (Mac/iPhone)**

| Frage | Antwort |
|---|---|
| Mail.app richtet nur IMAP/SMTP ein (Mail + Notizen) – wo ist der Kalender? | Kalender und Kontakte sind getrennte Accounts (CalDAV/CardDAV). macOS: *Systemeinstellungen › Internetaccounts › Account hinzufügen › Anderen Account hinzufügen › CalDAV-Account* bzw. *CardDAV-Account*, Typ **Manuell**, Benutzer `achim@reckeweg.io`, Stalwart-Passwort, Server `mail.reckeweg.io`. Die Erkennung läuft über `_caldavs._tcp`/`_carddavs._tcp` (SRV → `mail.reckeweg.io:443`) und `/.well-known/caldav` → `/dav/cal` bzw. `/.well-known/carddav` → `/dav/card`. Fallback Typ **Erweitert**: Pfad `/dav/cal/` bzw. `/dav/card/`, Port 443, SSL an. iOS: *Einstellungen › Kalender › Accounts › Andere › CalDAV-Account*. Getestet 2026-12-10 (Mail, CalDAV, CardDAV auf Mac und iPhone; iPhone-Versand intern und über Mobilfunk). Intern und extern identisch, da `mail` immer über den VPS läuft. |

**OpenCloud**

| Frage | Antwort |
|---|---|
| Login als `admin` scheitert, Log: `idm … bind_dn uid=admin … invalid credentials` | Beim Versiegeln wurde das Passwort vertippt (verdeckt, nur einmal abgefragt – seit 2026-12-10 fragt das Skript doppelt). OpenCloud übernimmt `IDM_ADMIN_PASSWORD` beim ersten Start, also gilt der Wert im Secret: `KUBECONFIG=~/.kube/config kubectl get secret opencloud-secret -n opencloud -o jsonpath='{.data.admin-password}' \| base64 -d \| pbcopy`, damit anmelden, im UI sofort ändern, neues Passwort nach Vaultwarden. Das Secret danach **nicht** neu versiegeln – es wirkt nur beim allerersten Start. Vergleich Secret ↔ Vaultwarden in zsh: `read -rs "pw?…"` (nicht `read -p`, das heißt in zsh „Coprozess“). |
| Bitwarden schlägt den Eintrag nicht vor | Im Eintrag fehlt die URI: `https://cloud.reckeweg.io` eintragen (Login liegt unter `/signin/…` auf demselben Host). |
| Wie legt man Konten an? Als Admin gibt es keinen Menüeintrag | Als `admin`: App-Raster (oben rechts) › *Admin-Einstellungen › Benutzer*, dann der große **„Neu“**-Button **links in der Seitenleiste** (über der Liste gibt es seit 6.x keinen Button mehr, opencloud#2728) (Benutzername = Login, E-Mail für Benachrichtigungen, langes Passwort – kein MFA). Rolle „Benutzer“ prüfen. Keine Selbstregistrierung. |
| Müssen die Daten auf dem iSCSI-Share liegen? | Sie liegen automatisch dort: `/var/lib/opencloud` ist die 500-GB-LUN (`opencloud-data`), die Konfiguration `/etc/opencloud` liegt auf Longhorn (`opencloud-config`, nie löschen). Die LUN ist ein Blockgerät mit ext4 und OpenCloud-eigener Ablage (Blobs nach ID) – **kein** Ordner, den man in DSM durchsuchen oder befüllen kann. Daten nur über Web, Desktop- oder Mobil-App hochladen. Backup: LUN-Snapshot/Hyper Backup in DSM plus Longhorn-Backup von `opencloud-config`; beides zusammen nötig. |

### 5.11 Benutzung im Alltag (Kurzanleitung)

Für alle Familienmitglieder. Intern und unterwegs gelten dieselben Adressen, ein VPN ist nicht nötig.

| Dienst | Adresse | Anmeldung | Apps |
|---|---|---|---|
| Mail | `mail.reckeweg.io` – IMAP 993 (SSL), SMTP 465 (SSL) oder 587 (STARTTLS) | volle Adresse `vorname@reckeweg.io` + Stalwart-Passwort | Apple Mail, Thunderbird (Autoconfig), jede IMAP-App. **Kein Webmail.** |
| Kalender / Kontakte | `mail.reckeweg.io` (CalDAV/CardDAV, findet den Pfad selbst) | wie Mail | Apple Kalender/Kontakte, Thunderbird, DAVx⁵ (Android) |
| Passwörter | `https://vault.reckeweg.io` | E-Mail + Master-Passwort + **2FA (Pflicht)** | Bitwarden-App, Browser-Erweiterung (Server: *selbst gehostet*) |
| Dateien | `https://cloud.reckeweg.io` | OpenCloud-Benutzername + Passwort (kein MFA) | Browser, OpenCloud Desktop (Mac/Windows), OpenCloud-App (iOS/Android) |

**Einrichten**

- **Mail auf Mac/iPhone:** *Internetaccounts* bzw. *Einstellungen › Mail › Accounts › Anderer Account*,
  Servername `mail.reckeweg.io`, Benutzername = volle Adresse.
- **Kalender/Kontakte:** zusätzlich je einen *CalDAV*- und *CardDAV*-Account anlegen (Mail.app bringt sie
  nicht mit), Typ *Manuell*, Server `mail.reckeweg.io` – Details in 5.10 *Clients*.
- **Bitwarden:** in App/Erweiterung vor dem Login *Selbst gehostet* wählen, Server-URL
  `https://vault.reckeweg.io`. Damit Autofill einen Eintrag vorschlägt, muss im Eintrag die **URI** stehen.
- **OpenCloud-Apps:** nur `https://cloud.reckeweg.io` eingeben, die Anmeldung läuft im Browser.
  Desktop-App: einen Ordner zum Synchronisieren wählen; große Bestände so statt per Browser hochladen.

**Teilen in OpenCloud**

- Mit Familienmitgliedern: Datei/Ordner › *Teilen* › Name eingeben, Rolle *Kann ansehen* oder *Kann bearbeiten*.
- Mit Externen ohne Konto: *Link erstellen* – Passwort ist Pflicht, **immer ein Ablaufdatum setzen**,
  Passwort auf anderem Weg (Messenger, Anruf) als den Link weitergeben.
- Freigabe-Benachrichtigungen kommen per Mail von `cloud@reckeweg.io`.

**Neues Familienmitglied (Admin)**

1. Stalwart (`https://stalwart.reckeweg.io/admin`, nur intern): *Management › Directory › Accounts* –
   Name `vorname`, Domain `reckeweg.io`, Passwort.
2. OpenCloud (`admin`): *Admin-Einstellungen › Benutzer › „Neu“ (linke Seitenleiste)*, E-Mail
   `vorname@reckeweg.io`, Rolle *Benutzer*.
3. Vaultwarden: in der Organisation „Familie“ einladen. Die Person muss **vor** dem Beitritt 2FA
   einrichten (Richtlinie).
4. Zugangsdaten persönlich übergeben, nicht per Mail.

**Admin-Oberflächen** (bewusst nur intern / per VPN): Stalwart `https://stalwart.reckeweg.io/admin`,
Vaultwarden `https://vault.reckeweg.io/admin`. OpenCloud-Verwaltung läuft über das normale Web-UI
mit dem Konto `admin`.

**Wenn etwas nicht geht:** Passwort mehrfach falsch → Stalwart sperrt die IP für einen Tag
(*Blocked IPs*, 5.5). Unterwegs nichts erreichbar → erst im WLAN/VPN prüfen; geht es dort, liegt es
am VPS oder Tunnel (Abschnitt 6).

---

## 6. Betrieb

### 6.1 Backups

| Was | Wie |
|---|---|
| `stalwart-data`, `stalwart-etc`, `opencloud-config` | Longhorn-RecurringJobs Gruppe `default` – Zuordnung prüfen wie in `docs/vaultwarden-deployment.md` 4, Schritt 5 |
| OpenCloud-Daten (iSCSI-LUN) | **nicht** in Longhorn. Synology: Snapshot-Replication/Hyper Backup auf die LUN; später TrueNAS: ZFS-Snapshots + Replikation |
| `opencloud-config` | enthält die Schlüssel zu den Daten – ohne sie ist das Daten-Volume wertlos |
| VPS | wegwerfbar: Playbook erneut ausführen. Nur der WireGuard-Key ist Zustand – geht er verloren, neuen Public Key in beide ConfigMaps eintragen |

RocksDB-Snapshots aus Longhorn sind absturzkonsistent. Vor Stalwart-Upgrades zusätzlich kurz
`kubectl scale deploy/stalwart -n mail --replicas=0`, Longhorn-Snapshot, wieder hochskalieren.

### 6.2 Monitoring

Seit 2026-12-17 (Commit `f257c09`). Alarme gehen wie alle anderen über Alertmanager nach Telegram,
`critical` zusätzlich per Mail.

**1. Ende-zu-Ende-Probes** (`gitops/apps/blackbox-exporter.yaml`, Label `target="ext-*"`): Der
Blackbox-Exporter prüft aus dem Cluster über das Internet und den VPS – denselben Weg wie ein Nutzer
unterwegs. `vault`, `cloud` und `mta-sts` zeigen intern per Pi-hole direkt auf Traefik, deshalb gehen diese
Probes an die VPS-IP mit Host-Header und SNI.

| Target | Prüft |
|---|---|
| `ext-vault` | `https://vault…/alive` → 200 |
| `ext-cloud` | `https://cloud…/status.php` → 200 und `"maintenance": false` |
| `ext-mta-sts` | MTA-STS-Policy erreichbar |
| `ext-mail-dav` | `/.well-known/caldav` → 307 (Stalwart-HTTP über Traefik `websecure-ext`) |
| `ext-imaps`, `ext-smtps` | TLS auf 993/465, Banner `* OK` bzw. `220` |
| `ext-submission`, `ext-smtp` | 587 bzw. 25: EHLO → STARTTLS → EHLO (25 alle 2 min) |
| `ext-sni-blocked` | **Negativtest:** SNI/Host `argocd` muss am VPS scheitern (`probe_success == 1` = Alarm) |

Alle TLS-Probes liefern auch `probe_ssl_earliest_cert_expiry`.

**2. VPS-Metriken durch den Tunnel** (`mail-gateway.yml`, `gitops/config/edge-gateway/`):

```text
Prometheus --> Service edge/vps-node-exporter:9100 --> edge-gateway-Pod (HAProxy ft_vps_metrics)
           --> wg0 --> 10.200.0.1:9100 (node_exporter auf dem VPS)
```

- node_exporter aus dem Debian-Paket (kommt mit den Auto-Updates), lauscht **nur** auf `10.200.0.1`;
  VPS-nftables erlaubt 9100 nur von `10.200.0.3`; NetworkPolicy `allow-prometheus-vps-metrics` lässt im
  Cluster nur Prometheus an Port 9100 des edge-Pods (8444 bleibt für alle Pods zu).
- Textfile-Metriken: `os_updates.prom` (dasselbe `os-update-check.yml`, per `import_playbook`) → die
  Alerts `OSRebootRequired`, `OSUpdatesPending`, `OSAutoUpgradeStale/-Failed` gelten auch für den VPS
  (`instance="mail-gateway"`); `wireguard.prom` (Timer jede Minute) mit `wireguard_latest_handshake_seconds{peer="stalwart|edge"}`.
- systemd-Collector für haproxy, wg-quick@wg0, nftables, fail2ban, ssh.

**3. Alerts** (Gruppe `external-access` in `gitops/apps/monitoring.yaml`):

| Alert | Bedingung | Schwere |
|---|---|---|
| `ExternalAccessProbeFailed` | eine Probe 5 min rot | critical |
| `ExternalAccessProbeMissing` | weniger als 8 Probes liefern Daten, 15 min | warning |
| `ExternalAccessSniFilterOpen` | argocd über den VPS erreichbar, 10 min | critical |
| `ExternalAccessCertExpiring` | Zertifikat < 14 Tage | warning |
| `VPSNodeExporterDown` | Scrape scheitert 5 min | warning |
| `VPSWireGuardHandshakeStale` | Handshake eines Peers > 5 min alt | critical |
| `VPSServiceDown` | haproxy/wg-quick/nftables/fail2ban nicht aktiv | critical |
| `VPSDiskSpaceLow` / `VPSMemoryLow` | < 15 % Disk / < 10 % RAM frei | warning |

Lesart: alle `ext-*` rot **und** `VPSNodeExporterDown` → VPS oder edge-Tunnel weg. Nur Mail-Probes rot +
Handshake `stalwart` alt → Stalwart-Tunnel. Einzelne Probe rot → Dienst im Cluster.

**4. Dead-Man's-Switch** (seit 2026-12-17, Commit `bd975d7`): Fällt das Heim-Internet, der Cluster,
Prometheus oder der Alertmanager aus, kann keiner der Alarme oben rausgehen. Deshalb pingt der
Alertmanager mit dem immer feuernden Alert `Watchdog` einen Check bei **healthchecks.io**
(„Homelab Alertmanager“, Period 5 min, Grace 5 min). Bleibt der Ping ~10 min aus, meldet healthchecks.io
per Mail (Konto von Achim).

- Route `alertname = Watchdog` → Receiver `healthchecks-heartbeat` (`webhook_configs`, `url_file`,
  `send_resolved: false`), `group_interval`/`repeat_interval` 1m → in der Praxis ein Ping alle ~2 min.
  `Watchdog` geht dadurch nicht mehr an Telegram.
- Ping-URL nur als SealedSecret `alertmanager-heartbeat` (`gitops/config/monitoring/sealed-alertmanager-heartbeat.yaml`,
  Key `url`), gemountet über `alertmanagerSpec.secrets`. Neu versiegeln:

  ```bash
  read -rs "u?Ping-URL (verdeckt): " && echo && printf '%s' "$u" | kubectl create secret generic alertmanager-heartbeat -n monitoring --from-file=url=/dev/stdin --dry-run=client -o json | kubeseal --cert gitops/sealed-secrets/pub-cert.pem --format yaml > gitops/config/monitoring/sealed-alertmanager-heartbeat.yaml && unset u
  ```

- Prüfen: Alertmanager-Metrik `alertmanager_notifications_total{integration="webhook"}` steigt,
  `alertmanager_notifications_failed_total{integration="webhook"}` bleibt 0; in healthchecks.io „Last ping“.
- Rollout-Erfahrung: Secret (App `monitoring-secrets`, Wave 3) und Alertmanager (Wave 4) synchronisieren als
  getrennte Apps nicht zwingend in dieser Reihenfolge – der Pod hing ~1 min in `Init`, bis das Secret da war,
  und lief dann von selbst an. Ein **neues** Alertmanager-Secret deshalb lieber zuerst allein pushen.
- Wartungsfenster (Cluster bewusst aus): Check in healthchecks.io vorher pausieren.

**Weitere Optionen (nicht umgesetzt):** externer Uptime-Check (Uptime Kuma, UptimeRobot) für die Sicht aus
dem echten Internet; Hetzner-Console-Graphen (ohne Benachrichtigung).

### 6.3 Geo-Filter einschalten (optional)

In `ansible/inventory/group_vars/mail_gateway.yml` z. B. `geo_allow_countries: ["de", "at", "ch"]`
setzen und das Playbook erneut laufen lassen. Wirkt nur auf `vault.reckeweg.io` und die Ports
465/587/993; Port 25, MTA-STS und OpenCloud bleiben weltweit erreichbar. Vor Auslandsreisen Land ergänzen.

### 6.4 Upgrades

`docs/upgrades/stalwart.md`, `docs/upgrades/opencloud.md`, `docs/upgrades/vaultwarden.md`.

**VPS-Betriebssystem** (seit 2026-12-17, `mail-gateway.yml`, Variablen in `group_vars/mail_gateway.yml`):
`unattended-upgrades` täglich um **04:00 Europe/Berlin** (Timer-Drop-in, `Persistent=false`), Quellen
`trixie-security`, `trixie`, `trixie-updates` – wie auf den Nodes (`docs/os-auto-updates.md`), aber
**ohne Blacklist** (Kernel kommt mit) und mit `vps_auto_reboot: true`: verlangt ein Paket einen Neustart
(`/var/run/reboot-required`), startet der VPS direkt nach dem Lauf neu (~1 min Ausfall extern; fremde
Mailserver stellen erneut zu). Grund: der VPS ist zustandslos und (noch) kein Prometheus-Ziel – ohne
Auto-Reboot blieben Kernel-Updates unbemerkt inaktiv (Stand 2026-12-17: Kernel 6.12.122 installiert,
6.12.118 aktiv, `reboot-required` seit Wochen). `vps_auto_reboot: false` = altes Verhalten.

```bash
ssh -i ~/.ssh/hetzner_mail_gw root@167.235.146.134 'systemctl list-timers apt-daily-upgrade.timer; tail -5 /var/log/unattended-upgrades/unattended-upgrades.log; ls /var/run/reboot-required 2>/dev/null'
```

### 6.5 Troubleshooting

| Symptom | Ursache / Maßnahme |
|---|---|
| `wg show` auf dem VPS ohne Handshake | Public Keys über Kreuz prüfen (ConfigMap ↔ group_vars); `kubectl logs … -c wireguard`; Modul fehlt → `load-kernel-modules.yml` |
| SMTP-Verbindung bricht sofort ab, Log `network.proxy-error` | `proxyTrustedNetworks` passt nicht (muss `10.200.0.1/32` sein) |
| Alle Clients erscheinen mit IP 10.200.0.1 bzw. Traefik-IP | PROXY-Protocol oder `clientIpSource` nicht gesetzt (5.5 Schritte 3–4) |
| CalDAV extern 400 | `forwardedHops` ≠ 1 |
| Ausgehende Mails hängen in der Queue | Hetzner-Port-25-Sperre (5.1) oder `localIps` fehlt (5.5 Schritt 7); Test im Pod: `kubectl exec -n mail deploy/stalwart -c wireguard -- ip rule` |
| Empfänger sieht Heim-IP / SPF-Fail | `localIps` fehlt → Mails gehen über die Pod-Route |
| Extern 404 für vault/cloud | IngressRoute nicht gebunden: `websecure-ext` in Traefik vorhanden? `kubectl get ingressroute -A` |
| Extern Verbindung sofort zu | SNI nicht in `https_allowed_sni` oder Geo-Filter |
| Zertifikat abgelaufen auf 993 | `cert-reloader`-Log; notfalls `kubectl rollout restart deploy/stalwart -n mail` |
| OpenCloud-Pod `ContainerCreating`, iSCSI-Fehler | CHAP falsch, IQN/LUN falsch, Synology-Target nicht erreichbar aus VLAN 20 (`iscsiadm -m discovery …` vom Node) |

---

## 7. Abnahme

```bash
./scripts/test-mail-gateway.sh                         # DNS, Ports, SNI-Filter, Zertifikate, Endpunkte
VPS_IPV6=<ipv6> DKIM_SELECTORS="<sel-ed> <sel-rsa>" ./scripts/test-mail-gateway.sh
SMTP_USER=achim@reckeweg.io TEST_RECIPIENT=<extern> ./scripts/test-mail-gateway.sh   # + echter Versand
```

Zusätzlich einmal vom **Mobilfunk-Hotspot ohne VPN**, und eine Mail an
`check-auth@verifier.port25.com` bzw. an mail-tester.com schicken (SPF/DKIM/DMARC/PTR = pass).
Stand 2026-12-07 (vor dem Rollout): 11 ok / 45 Fehler – erwartet, siehe 2.1.

**Abnahme 2026-12-10** (`DKIM_SELECTORS="v1-ed25519-20261210 v1-rsa-20261210"`, aus dem Heimnetz über die
VPS-IP): erster Lauf 58 ok / 2 Fehler / 1 Warnung. Die Fehler waren der Test selbst: Stalwart leitet
`/.well-known/caldav|carddav` mit **307** auf `/dav/cal|card` weiter (dort 401 = korrekt); das Skript akzeptiert
jetzt 307/308. Zweiter Lauf: **60 ok / 0 Fehler / 1 Warnung** – bestanden. Warnung: Versandtest übersprungen (braucht `SMTP_USER` und die
Hetzner-Port-25-Freischaltung). Ergänzend manuell geprüft: Vault `/alive` 200, `/admin` 404, Host-Header-Trick
(SNI vault, Host argocd) 404, argocd/gitea/stalwart-SNI am VPS verworfen, `cloud` 200, beide WireGuard-Handshakes aktiv.

---

## 8. Speicher-Umzug Synology → neues TrueNAS

Das OpenCloud-Datenvolume ist bewusst ein **statisches iSCSI-PV** – der Umzug ist ein reiner
Speichertausch ohne neuen Treiber:

1. TrueNAS: ZVOL (z. B. `tank/opencloud`, `volblocksize` 16K, Größe ≥ Synology-LUN), iSCSI-Share mit
   Target + Extent, CHAP (gleiche oder neue Zugangsdaten – bei neuen `seal-all-secrets.sh opencloud`
   nach Löschen des Secrets erneut ausführen).
2. `gitops/config/opencloud/storage-truenas.yaml` als Kopie von `storage-synology.yaml` anlegen:
   PV `opencloud-data-truenas` (neues Portal/IQN), PVC `opencloud-data-truenas`. In die Kustomization
   aufnehmen, pushen – das Deployment nutzt noch die Synology.
3. Wartungsfenster: `kubectl scale deploy/opencloud -n opencloud --replicas=0` (vorher ArgoCD-Auto-Sync
   für `opencloud` und `root-infrastructure` aus, sonst skaliert selfHeal zurück).
4. Kopier-Pod mit beiden PVCs, `rsync -aHAX --numeric-ids /src/ /dst/` (Erweiterte Attribute sind Pflicht).
5. In `opencloud.yaml` `claimName: opencloud-data-truenas` setzen, `storage-synology.yaml` aus der
   Kustomization nehmen (PV bleibt dank `Retain`/`Prune=false` erhalten), pushen, Auto-Sync wieder an.
6. Nach einigen Wochen: PV `opencloud-data-synology` manuell löschen, LUN auf der Synology entfernen.

Gleiches Muster gilt, falls später auch Longhorn-Daten (Stalwart) auf das TrueNAS sollen.

---

## 9. Offene Punkte / vor dem Rollout zu verifizieren

- [x] Hetzner: Port 25 ausgehend offen (geprüft 2026-12-10: Gmail, IONOS, iCloud antworten mit 220 – vom VPS und durch den Tunnel mit Quelle 10.200.0.2); IPv6 entfällt (5.1)
- [x] Versandtest 2026-12-10 (Mail.app, 465): mail-tester.com **10/10** (einziger Hinweis `List-Unsubscribe` – nur für Massenmails relevant); port25-Verifier: SPF pass, iprev pass, DKIM-RSA pass, DKIM-Ed25519 `permerror (unsupported signature algorithm)` – erwartet, der Verifier kennt Ed25519 (RFC 8463) nicht, Empfänger ignorieren unbekannte Algorithmen. Antwort kam per Port 25 rein → Empfang von außen funktioniert. `localIps` wirkt (iprev/PTR pass).
- [x] Test vom Mobilfunk ohne VPN (7), 2026-12-10: iPhone mit Mail + CalDAV + CardDAV eingerichtet, Mail im WLAN (intern) und über Mobilfunk (extern) versendet – beide angekommen. Noch nicht mobil geprüft: Vault und Cloud im Browser bzw. in den Apps.
- [x] Interner Admin-Zugang: `STALWART_PUBLIC_URL=https://stalwart.reckeweg.io` (2026-12-10) – kein `/etc/hosts` mehr nötig, Login von Achim bestätigt
- [ ] DMARC `p=none` → `quarantine` (ca. 2026-12-31) → `reject`; MTA-STS `testing` → `enforce` nach 2 Wochen ohne TLS-RPT-Fehler
- [x] Vaultwarden (5.8, 2026-12-10): Org-Richtlinie „Zweistufige Anmeldung erforderlich“ aktiv (Achim + Susann TOTP eingerichtet, Wiederherstellungscodes gesichert); `SIGNUPS_ALLOWED=false` im Pod und extern bestätigt (`/identity/accounts/register/send-verification-email` → „Registration not allowed“); Fehl-Login über den VPS erscheint im Log mit echter öffentlicher Client-IP – Default-`IP_HEADER` (`X-Real-IP`) reicht, kein `IP_HEADER_TRUSTED_PROXIES` nötig. Neue Mitglieder (Patrick, Lisa) erst nach eigener 2FA-Einrichtung beitrittsfähig.
- [x] Cloudflare: alle Records aus 5.7 (2026-12-10)
- [x] Synology: LUN/Target/IQN/LUN-Nummer (5.6, 2026-12-09)
- [x] Stalwart-1.x-Feldnamen gegen das WebUI abgeglichen (5.5, `docs/upgrades/stalwart.md`)
- [x] `linuxserver/wireguard` mit `Table = off`: Edge ok; im Stalwart-Pod ohne s6 gestartet (`adf93aa`), `ip rule` 100 → Tabelle 200 geprüft
- [ ] OpenCloud: Rolle „User Light“ / E-Mail-Gastzugang mit eingebautem IDM
- [x] Absenderadressen von Vaultwarden/ChromeIQ vs. SPF `-all` (5.7) – beide Gmail, unkritisch
- [x] Monitoring-Probes + VPS-Metriken + Dead-Man's-Switch (6.2, 2026-12-17)
- [ ] OpenCloud Production-Releases ab April 2027 kostenpflichtig → Wechsel auf `opencloud-rolling` planen
