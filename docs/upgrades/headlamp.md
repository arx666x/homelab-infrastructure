# Upgrade Runbook: Headlamp

## Metadaten
- **Namespace:** `headlamp`
- **Aktuelle Version:** `v0.47.0` (Image `ghcr.io/headlamp-k8s/headlamp:v0.47.0`)
- **Quelle:** Container-Image `ghcr.io/headlamp-k8s/headlamp` (kein Helm-Chart — direkte Kubernetes-Manifeste); Releases unter https://github.com/kubernetes-sigs/headlamp/releases
- **ArgoCD App-Name:** `headlamp` (Namespace `headlamp`, Pfad `gitops/config/headlamp`, kein sync-wave-Annotation gesetzt)
- **Versions-Check-Quelle:** Seit 2026-07-07 über den `homelab-version-checker` (`scripts/upgrade-agent.py`, `IMAGE_SERVICES`) abgedeckt — GitHub-Releases-Vergleich gegen `kubernetes-sigs/headlamp`, geprüft wird nur das Haupt-Image `ghcr.io/headlamp-k8s/headlamp` in `gitops/config/headlamp/headlamp.yaml`. Die beiden Plugin-Sidecar-Images (Longhorn, Cert-Manager) werden davon **nicht** erfasst und müssen bei einem Headlamp-Core-Upgrade weiterhin manuell auf Kompatibilität geprüft werden.
- **Major/Minor-Kriterium:** Kein Helm-Chart, daher keine Chart/App-Kopplung wie bei Gitea. Risiko liegt stattdessen bei den zwei Init-Container-Plugins (Longhorn, Cert-Manager), die unabhängig vom Headlamp-Core versioniert sind und bei Headlamp-Core-Upgrades auf Kompatibilität geprüft werden müssen (siehe Lessons Learned zum Longhorn-Plugin-Fork).

## Changelog

| Datum | Von → Nach | Typ | Ausführung | Status | Begründung | Notiz |
|---|---|---|---|---|---|---|
| 2026-02-25 | – → initial | Major (Ersteinrichtung) | Manuell | Abgeschlossen | Initiales Deployment, kein Helm-Chart, direkte Kubernetes-Manifeste | Commits `cffbda0`, `59b9473`, `3602cba`; DNS von `headlamp.homelab.reckeweg.io` auf `headlamp.reckeweg.io` umgestellt |
| unbekannt | initial → vor v0.40.1 | unbekannt | Manuell | Abgeschlossen | Historie vor Einführung des strukturierten Runbooks nicht vollständig rekonstruierbar (mehrere Debugging-Commits zu Dashboard-Absturz zwischen 2026-03-10 und 2026-03-11) | Commits `5f4d5df`, `7d43cf8`, `b784a51`, `0bd5d2a`, `ea58069`: Wechsel zwischen `-kubeconfig` und `-in-cluster`, Plugin-Ausschluss zur Fehlereingrenzung |
| 2026-03-11 | offizielles Longhorn-Plugin → eigener Fork (`gitea.reckeweg.io/achim/headlamp-longhorn`) | Minor (Plugin-Austausch, kein Core-Upgrade) | Manuell | Abgeschlossen | Offizielles Giant-Swarm-Plugin verursachte unter Headlamp v0.40.1 einen Dashboard-Absturz bei Detail-Routes mit `:namespace` ([kubernetes-sigs/headlamp#4863](https://github.com/kubernetes-sigs/headlamp/issues/4863)); Fork entfernt `:namespace` aus den Routen als Workaround | Commit `de2ae71`; Fork-Image über eigene Gitea-Registry ausgeliefert |
| 2026-04-30 | (Konfiguration, kein Versions-Bump) | — | Manuell | Abgeschlossen | ArgoCD zeigte permanentes Drift auf `resources: {}` in Init-/Hauptcontainern | Commit `8e17041`: `ignoreDifferences` für `.spec.template.spec.containers[].resources` und `initContainers[].resources` ergänzt |
| 2026-07-05 | `v0.40.1` → `v0.43.0`, Longhorn-Plugin: eigener Fork → offizielles Giant-Swarm-Plugin `0.1.1` | Minor (Core-Version) / **funktional bedeutsam** (Plugin-Quelle) | Manuell | Abgeschlossen | Der `:namespace`-Route-Absturz, der ursprünglich den Fork nötig gemacht hatte, wurde upstream in Headlamp selbst behoben ([kubernetes-sigs/headlamp#5679](https://github.com/kubernetes-sigs/headlamp/issues/5679), ausgeliefert mit v0.43.0) — der Fork ist damit obsolet und wurde durch das offizielle Plugin (`gsoci.azurecr.io/giantswarm/headlamp-longhorn:0.1.1`) ersetzt. Zusätzlich `-session-ttl=31536000` gesetzt (verfügbar seit v0.41.0), damit die Browser-Session zur 1-Jahres-Token-Laufzeit aus `headlamp-token.sh` passt, statt alle 24h erneut nach dem Token zu fragen | Commit `be0cae3`; betrifft `gitops/config/headlamp/headlamp.yaml` und `docs/DEPLOY-HEADLAMP.md` |
| 2026-08-03 | `v0.43.0` → `v0.44.0` | Minor | Manuell | Abgeschlossen | Keine Breaking Changes laut Release Notes — Plugin-API nur additiv erweitert (neuer `entryType: 'subheader'` für `registerSidebarEntry`, neue `registerHomeSidebarEntryFilter`-API), keine CLI-Flag-Entfernungen (`-in-cluster`/`-session-ttl` unberührt); Performance-/Skalierungs-Verbesserungen (Pod-Pagination, Brotli-Precompression) ohne Auswirkung auf unsere Konfiguration | `upgrade-agent` hatte den Sprung bereits als PR-Branch vorbereitet (`chore/upgrade-headlamp-0.44.0`), Branch war aber auf veraltetem Basisstand — nicht gemergt, nur die zwei Image-Tag-Zeilen (Hauptcontainer + `fix-static-plugins`) manuell übernommen. Beide Plugins (Longhorn, Cert-Manager) nach dem Upgrade erfolgreich installiert (Init-Container-Logs geprüft), HTTP 200, keine neuen Fehler im Hauptcontainer-Log |
| 2026-08-30 | `v0.44.0` → `v0.45.0` | Minor | Manuell (Branch von `upgrade-agent` übernommen) | Abgeschlossen | `upgrade-agent` hatte den Branch `chore/upgrade-headlamp-0.45.0` als "manuelle Prüfung nötig" markiert wegen der neuen Security-Funktion "verify external plugin archives". Release-Notes-Detailprüfung ergab: Die Verifikation greift nur für `HEADLAMP_BUILD_MANIFEST`-basierte **Produkt-Builds** (Build-Zeit, White-Label-Distributionen), nicht für Laufzeit-Laden über `-plugins-dir` — betrifft unser Init-Container-Setup also nicht. Keine weiteren Breaking Changes laut Release Notes | Branch gemergt (cherry-pick, da main inzwischen weitergelaufen war) und Remote-Branch gelöscht. Nach Rollout: Plugin-Dateien im Pod vorhanden (`/headlamp/plugins/{headlamp-longhorn,cert-manager}/main.js`), beide über `https://headlamp.reckeweg.io/plugins/.../main.js` mit HTTP 200 und validem JS-Inhalt ausgeliefert (curl-verifiziert), Init-Container-Logs fehlerfrei, Hauptcontainer-Log ohne Plugin-Fehler. Visuelle Browser-Prüfung der Longhorn-/Cert-Manager-Ansicht in dieser Session **nicht möglich** — die Browser-Sandbox blockierte die JS-Assets clientseitig (`ERR_BLOCKED_BY_CLIENT`), obwohl dieselben URLs per `curl` sauber HTTP 200 liefern. Empfehlung: bei Gelegenheit einmal manuell im echten Browser gegenchecken |
| 2026-10-26 | `v0.45.0` → `v0.46.0` | Minor | Manuell (Branch `chore/upgrade-headlamp-0.46.0` von `upgrade-agent` übernommen) | Abgeschlossen | `upgrade-agent` verlangte manuelle Prüfung wegen „plugin credential isolation and release signing“. Release-Notes-Prüfung: beides betrifft nur die **Desktop-App** (Electron-`pluginSecureStorage`, Cluster-Registrierung für Desktop-Plugins, MCP-Desktop) bzw. den Build-/Release-Prozess, nicht In-Cluster-Deployments. Security-relevant für uns nur die Härtung der Service-Proxy-Pfade (relative URIs/encoded Traversal) — reine Verbesserung. Am Image verglichen (`headlamp-server -h` v0.45.0 vs. v0.46.0): alle genutzten Flags (`-in-cluster`, `-plugins-dir`, `-oidc-client-id`, `-oidc-idp-issuer-url`, `-oidc-scopes`, `-oidc-callback-url`, `-session-ttl`) unverändert vorhanden, neu `-oidc-auto-login`, `-oidc-skip-logout`, `-oidc-use-token-broadcast`; `/headlamp/static-plugins` (Inhalt `prometheus`) unverändert, `fix-static-plugins` funktioniert weiter. **Verhaltensänderung:** RP-initiated OIDC-Logout für server-seitige Kontexte — ein Headlamp-Logout beendet jetzt auch die Authentik-SSO-Sitzung. Bewusst so belassen (kein `-oidc-skip-logout`) | Commit `ace7d0b`. Rollout ok: alle drei Init-Container `Completed`, 0 Restarts, App Synced/Healthy, `https://headlamp.reckeweg.io/` 200, `/plugins` liefert `prometheus` (shipped), `cert-manager`, `headlamp-longhorn`. Plugin-UI (Longhorn, Cert-Manager) vom Nutzer im Browser bestätigt: beide Ansichten werden unter v0.46.0 sauber angezeigt. Agent-Branch `chore/upgrade-headlamp-0.46.0` war inhaltlich in `main` enthalten und wurde danach gelöscht |
| 2026-12-26 | `v0.46.0` → `v0.47.0` | Minor | Manuell | Abgeschlossen | Upgrade-Agent verlangte Review wegen „read-only root filesystem by default“. Geprüft: PR [#9221](https://github.com/kubernetes-sigs/headlamp/pull/9221) ändert nur das Helm-Chart, `kubernetes-headlamp.yaml` und Doku, nicht das Image — wir nutzen eigene Manifeste ohne `readOnlyRootFilesystem`, also kein Effekt. Legacy-Cluster-Inventory-Entfernung und Helm-Request-Limits nicht genutzt | Teil der Update-Runde 2026-12-26 (cert-manager, Traefik, Headlamp; kube-prometheus-stack kam vom Upgrade-Agent). Beide Image-Stellen (Init-Container `fix-static-plugins` und Hauptcontainer). Post-Upgrade: Pod 1/1 ohne Restarts, `/plugins` liefert prometheus, cert-manager und headlamp-longhorn, deren `main.js` je HTTP 200, OIDC-Redirect zu Authentik ok. Kurz `CPUThrottlingHigh` (pending, Limit 200m) direkt nach dem Start |

### Reklassifizierungen (Minor → Major)

| Datum Erkennung | Ursprünglicher Changelog-Eintrag (Datum) | Grund der Reklassifizierung | Erneute Benachrichtigung gesendet am |
|---|---|---|---|

## Manuelle Vorgehensweise (bei Major/Breaking Change)

Headlamp wird nicht über Helm, sondern über direkte Kubernetes-Manifeste plus ArgoCD betrieben.
Es gibt kein automatisiertes Chart-Upgrade — jeder Versions-Bump ist ein manueller Edit der
Image-Tags in `gitops/config/headlamp/headlamp.yaml`.

### Schritt 1: Pre-Flight-Checks

```bash
kubectl get pods -n headlamp
kubectl get deploy headlamp -n headlamp -o jsonpath='{.spec.template.spec.containers[0].image}'
argocd app get headlamp
```

### Schritt 2: Release-Notes prüfen

Releases: https://github.com/kubernetes-sigs/headlamp/releases

Insbesondere prüfen:
- Änderungen an Plugin-API/Plugin-Loading (betrifft Longhorn- und Cert-Manager-Plugin)
- Änderungen an CLI-Flags (`-in-cluster`, `-plugins-dir`, `-session-ttl`, etc.)
- Bekannte Dashboard-/Routing-Bugs, die eigene Workarounds nötig machen könnten

### Schritt 3: Image-Tag an zwei Stellen anheben

In `gitops/config/headlamp/headlamp.yaml` müssen **Hauptcontainer** (`headlamp`) und
Init-Container **`fix-static-plugins`** auf derselben Version bleiben:

```yaml
# Init-Container fix-static-plugins
image: ghcr.io/headlamp-k8s/headlamp:v<neu>

# Hauptcontainer
image: ghcr.io/headlamp-k8s/headlamp:v<neu>
```

```bash
git add gitops/config/headlamp/headlamp.yaml
git commit -m "feat(headlamp): upgrade v<alt> → v<neu>"
git push
```

ArgoCD synct automatisch (`prune: true`, `selfHeal: true`).

### Schritt 4: Upgrade beobachten

```bash
kubectl rollout status deployment/headlamp -n headlamp --timeout=180s
kubectl get pods -n headlamp -w
```

### Schritt 5: Plugin-Kompatibilität prüfen

Nach jedem Core-Upgrade beide Plugins im Browser testen:
- Longhorn-Plugin: Volumes-Ansicht, Detail-Routes mit Namespace-Parameter aufrufen
- Cert-Manager-Plugin: Certificates-Ansicht

Bei Absturz/Fehlverhalten: Browser-Konsole prüfen, ggf. Plugin-Init-Container-Logs:

```bash
kubectl logs -n headlamp -l app.kubernetes.io/name=headlamp -c install-longhorn-plugin
kubectl logs -n headlamp -l app.kubernetes.io/name=headlamp -c install-cert-manager-plugin
```

### Schritt 6: Post-Upgrade-Verifikation

```bash
curl -s -o /dev/null -w "%{http_code}" https://headlamp.reckeweg.io
# → 200

kubectl -n headlamp get deploy headlamp -o jsonpath='{.spec.template.spec.containers[0].image}'
```

Neuen Token bei Bedarf erzeugen: `bash scripts/headlamp-token.sh`

## Bekannte Stolperfallen / Lessons Learned

- **Longhorn-Plugin: Fork → offizielles Plugin (wichtigste Lektion).** Zwischen 2026-03-11 und
  2026-07-05 lief ein **eigener Fork** des Longhorn-Plugins
  (`gitea.reckeweg.io/achim/headlamp-longhorn`), weil das offizielle Giant-Swarm-Plugin unter
  Headlamp v0.40.1 beim Aufruf von Detail-Routes mit `:namespace`-Parameter zum Dashboard-Absturz
  führte ([kubernetes-sigs/headlamp#4863](https://github.com/kubernetes-sigs/headlamp/issues/4863)).
  Der Fork entfernte `:namespace` manuell aus den betroffenen Routen. Mit Headlamp **v0.43.0**
  wurde der zugrundeliegende Bug upstream im Headlamp-Core selbst behoben
  ([kubernetes-sigs/headlamp#5679](https://github.com/kubernetes-sigs/headlamp/issues/5679),
  Commit `be0cae3`, 2026-07-05) — seitdem läuft wieder das offizielle Plugin
  (`gsoci.azurecr.io/giantswarm/headlamp-longhorn:0.1.1`).
  **Handlungsanweisung für künftige Neuinstallationen/Wiederherstellungen:** Den alten Fork
  **nicht** erneut einsetzen, solange Headlamp auf v0.43.0 oder neuer bleibt — das offizielle
  Plugin ist der bevorzugte, wartungsfreie Weg. Der Fork sollte nur reaktiviert werden, falls ein
  zukünftiges Headlamp-Upgrade den `:namespace`-Bug erneut einführt (unwahrscheinlich, aber bei
  Downgrades unter v0.43.0 zu beachten).
- **Automatisierte Versionsprüfung war zwischenzeitlich deaktiviert.** In `scripts/upgrade-agent.py`
  wurde der Headlamp-Eintrag in `IMAGE_SERVICES` mit Commit `2f3145f` (2026-06-18) auskommentiert,
  mit der Begründung "wir nutzen einen eigenen Fork, Re-add erst nach Bestätigung des
  Upstream-Fixes". Der Upstream-Fix ist seit `be0cae3` (2026-07-05) bestätigt und der Fork bereits
  abgelöst — Headlamp wurde daher am 2026-07-07 wieder in `IMAGE_SERVICES` aufgenommen (nur das
  Haupt-Image, keine Plugin-Sidecars).
- **Zwei Stellen für den Image-Tag:** Sowohl der Hauptcontainer `headlamp` als auch der
  Init-Container `fix-static-plugins` referenzieren dasselbe Headlamp-Image und müssen bei jedem
  Upgrade synchron gehalten werden — `fix-static-plugins` kopiert Static-Plugin-Assets aus dem
  Image, ein Versions-Mismatch führt zu fehlenden/falschen Sidebar-Einträgen.
  Der Workaround selbst (Bug in v0.40.1, dass Static Plugins sonst nicht in der Sidebar erscheinen)
  wurde nicht erneut gegen v0.43.0 verifiziert, ob er noch nötig ist.
- **`-in-cluster` vs. `-kubeconfig`:** Es gab eine Testphase (Commits `5f4d5df`, `7d43cf8`,
  im März 2026), in der auf `-kubeconfig=/headlamp/kubeconfig/config` umgestellt wurde, um
  Token-Eingabe im Browser zu vermeiden. Wurde wieder auf `-in-cluster` zurückgedreht, da
  Dashboard-Probleme weiter bestanden — die Ursache war letztlich das Longhorn-Plugin, nicht der
  Auth-Modus. Bare-Test ohne jedes Plugin (Commit `b784a51`) bestätigte das.
- **`resources: {}`-Drift in ArgoCD:** Da Resources direkt im Manifest gepflegt und teils per
  `kubectl`/lokalem Patch verändert wurden, zeigte ArgoCD dauerhaftes Drift. Fix seit Commit
  `8e17041` (2026-04-30): `ignoreDifferences` auf `.spec.template.spec.containers[].resources`
  und `initContainers[].resources` in `gitops/apps/headlamp.yaml`.
- **Kein Helm-Chart, direkte Manifeste:** Anders als bei den meisten anderen Services in diesem
  Repo gibt es für Headlamp keine Chart-Versionierung — Upgrades bedeuten reines Image-Tag-Bump
  in `gitops/config/headlamp/headlamp.yaml`. `scripts/deploy-headlamp.sh` und
  `scripts/cleanup-headlamp.sh` decken Ersteinrichtung bzw. vollständigen Rückbau ab, sind aber
  nicht für inkrementelle Upgrades gedacht.

## Rollback-Plan

Kein Helm-Rollback verfügbar (keine Chart-Historie). Rollback erfolgt über Git-Revert des
Image-Tags:

```bash
# 1. Image-Tag in gitops/config/headlamp/headlamp.yaml zurücksetzen
#    (Hauptcontainer UND fix-static-plugins Init-Container)
git revert <upgrade-commit>
# oder manuell:
#   image: ghcr.io/headlamp-k8s/headlamp:v<alte-version>
git add gitops/config/headlamp/headlamp.yaml
git commit -m "revert: headlamp rollback v<neu> → v<alt>"
git push

# 2. ArgoCD synct automatisch, oder manuell anstoßen
argocd app sync headlamp

# 3. Rollout prüfen
kubectl rollout status deployment/headlamp -n headlamp --timeout=180s
```

Bei komplett zerstörtem Deployment (z.B. nach fehlgeschlagenem Experiment):

```bash
bash scripts/cleanup-headlamp.sh   # entfernt ArgoCD-App, Namespace, ClusterRoleBinding
bash scripts/deploy-headlamp.sh    # deployt neu inkl. RBAC, Manifeste, ArgoCD-Registrierung, Token
```

> Wichtig: Beim Neuaufbau **nicht** versehentlich den alten Longhorn-Plugin-Fork
> (`gitea.reckeweg.io/achim/headlamp-longhorn`) wieder einsetzen — siehe Lessons Learned.
> Aktuelles `headlamp.yaml` referenziert bereits korrekt das offizielle Plugin.

## Referenzen

- GitHub Releases: https://github.com/kubernetes-sigs/headlamp/releases
- Bug-Historie Longhorn-Plugin-Fork: [kubernetes-sigs/headlamp#4863](https://github.com/kubernetes-sigs/headlamp/issues/4863) (Ursache), [kubernetes-sigs/headlamp#5679](https://github.com/kubernetes-sigs/headlamp/issues/5679) (Fix in v0.43.0)
- Session-TTL-Feature: [kubernetes-sigs/headlamp#4538](https://github.com/kubernetes-sigs/headlamp/issues/4538)
- Offizielles Longhorn-Plugin: https://github.com/giantswarm/headlamp-longhorn
- Interne Doku: `docs/DEPLOY-HEADLAMP.md`
- Deployment-/Cleanup-Skripte: `scripts/deploy-headlamp.sh`, `scripts/cleanup-headlamp.sh`, `scripts/headlamp-token.sh`
