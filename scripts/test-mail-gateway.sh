#!/usr/bin/env bash
# ==============================================================================
# test-mail-gateway.sh - End-to-End-Pruefung Mail/Kalender/Vaultwarden/OpenCloud
# ueber den Hetzner-VPS (docs/mail-cloud-gateway.md, Abschnitt "Abnahme").
#
# Prueft: oeffentliches DNS (A/AAAA/MX/SPF/DKIM/DMARC/MTA-STS/TLS-RPT/SRV),
# PTR, offene/geschlossene Ports, SNI-Allowlist (interne Hosts duerfen NICHT
# durch), TLS-Zertifikate, CalDAV/Autoconfig/MTA-STS, Vaultwarden, OpenCloud,
# gesperrte Admin-Pfade, SMTP-Banner/STARTTLS, optional echter Versand (swaks).
#
# Laeuft auf macOS (Bash 3.2 kompatibel) und Linux. Braucht: dig, curl,
# openssl, nc. swaks nur fuer den optionalen Versandtest.
#
# WICHTIG: Aus dem Heimnetz getestet laufen alle Verbindungen ueber die
# oeffentliche VPS-IP (--resolve bzw. direkte IP) - das prueft den echten
# externen Weg. Fuer einen Test "wie unterwegs" trotzdem einmal vom
# Mobilfunk-Hotspot ohne VPN laufen lassen.
#
#   ./scripts/test-mail-gateway.sh
#   SMTP_USER=achim@reckeweg.io ./scripts/test-mail-gateway.sh   # + Versandtest
# ==============================================================================
set -u

DOMAIN="${DOMAIN:-reckeweg.io}"
MAIL_HOST="mail.${DOMAIN}"
VPS_IPV4="${VPS_IPV4:-167.235.146.134}"
VPS_IPV6="${VPS_IPV6:-}"          # leer = IPv6-Pruefungen ueberspringen
DKIM_SELECTORS="${DKIM_SELECTORS:-}"   # z.B. "202612e 202612r" (aus Stalwart-UI)
EXTERNAL_HOSTS="mail autoconfig autodiscover mta-sts vault cloud"
# Muss am VPS abgewiesen werden (SNI nicht in der Allowlist):
BLOCKED_SNI="argocd.${DOMAIN} gitea.${DOMAIN} stalwart.${DOMAIN} grafana.${DOMAIN}"

SMTP_USER="${SMTP_USER:-}"        # gesetzt = Versandtest (Passwort wird abgefragt)
TEST_RECIPIENT="${TEST_RECIPIENT:-}"

DNS="@1.1.1.1"
G="\033[0;32m"; R="\033[0;31m"; Y="\033[0;33m"; B="\033[0;34m"; N="\033[0m"
PASS=0; FAIL=0; WARN=0
pass() { echo -e "${G}[OK]${N}      $1"; PASS=$((PASS+1)); }
fail() { echo -e "${R}[FEHLER]${N}  $1"; FAIL=$((FAIL+1)); }
warn() { echo -e "${Y}[WARNUNG]${N} $1"; WARN=$((WARN+1)); }
info() { echo -e "\n${B}=== $1 ===${N}"; }

for t in dig curl openssl nc; do
  command -v "$t" >/dev/null 2>&1 || { echo "Benoetigt: $t"; exit 2; }
done

https_code() { # host path [extra curl args]
  local h=$1 p=$2; shift 2
  local c
  c=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 \
    --resolve "${h}:443:${VPS_IPV4}" "$@" "https://${h}${p}" 2>/dev/null)
  echo "${c:-000}"
}

# ------------------------------------------------------------------------------
info "1. Oeffentliches DNS (gegen 1.1.1.1)"
A=$(dig +short $DNS A "$MAIL_HOST" | tail -n1)
[ "$A" = "$VPS_IPV4" ] && pass "A $MAIL_HOST -> $A" || fail "A $MAIL_HOST erwartet $VPS_IPV4, gefunden '${A:-leer}'"

if [ -n "$VPS_IPV6" ]; then
  AAAA=$(dig +short $DNS AAAA "$MAIL_HOST" | tail -n1)
  [ "$AAAA" = "$VPS_IPV6" ] && pass "AAAA $MAIL_HOST -> $AAAA" || fail "AAAA $MAIL_HOST erwartet $VPS_IPV6, gefunden '${AAAA:-leer}'"
fi

# Alle externen Namen muessen auf den VPS zeigen - NICHT ueber die
# *.reckeweg.io-Wildcard auf die FritzBox.
for h in $EXTERNAL_HOSTS; do
  r=$(dig +short $DNS A "${h}.${DOMAIN}" | tr '\n' ' ')
  if echo "$r" | grep -q "myfritz"; then
    fail "${h}.${DOMAIN} faellt auf die Wildcard (FritzBox) - expliziten Record anlegen"
  elif echo "$r" | grep -q "$VPS_IPV4"; then
    pass "${h}.${DOMAIN} -> VPS"
  else
    fail "${h}.${DOMAIN} -> '${r:-leer}' (erwartet VPS $VPS_IPV4)"
  fi
done

MX=$(dig +short $DNS MX "$DOMAIN")
echo "$MX" | grep -q "$MAIL_HOST" && pass "MX $DOMAIN -> $MX" || fail "MX fehlt/falsch: '${MX:-leer}'"

txt_check() { # name pattern label [optional]
  local v; v=$(dig +short $DNS TXT "$1" | grep -- "$2")
  if [ -n "$v" ]; then pass "$3: $v"; elif [ "${4:-}" = "optional" ]; then warn "$3 fehlt (optional)"; else fail "$3 fehlt ($1)"; fi
}
txt_check "$DOMAIN"               "v=spf1"     "SPF"
txt_check "_dmarc.${DOMAIN}"      "v=DMARC1"   "DMARC"
txt_check "_mta-sts.${DOMAIN}"    "v=STSv1"    "MTA-STS TXT"
txt_check "_smtp._tls.${DOMAIN}"  "v=TLSRPTv1" "TLS-RPT"
if [ -n "$DKIM_SELECTORS" ]; then
  for s in $DKIM_SELECTORS; do txt_check "${s}._domainkey.${DOMAIN}" "v=DKIM1" "DKIM ($s)"; done
else
  warn "DKIM_SELECTORS nicht gesetzt - DKIM-Pruefung uebersprungen"
fi

for srv in _imaps._tcp _submissions._tcp _caldavs._tcp _carddavs._tcp; do
  v=$(dig +short $DNS SRV "${srv}.${DOMAIN}")
  echo "$v" | grep -q "$MAIL_HOST" && pass "SRV ${srv} -> $v" || fail "SRV ${srv}.${DOMAIN} fehlt"
done

# ------------------------------------------------------------------------------
info "2. Reverse DNS (PTR)"
P4=$(dig +short $DNS -x "$VPS_IPV4" | sed 's/\.$//')
[ "$P4" = "$MAIL_HOST" ] && pass "PTR $VPS_IPV4 -> $P4" || fail "PTR $VPS_IPV4 erwartet $MAIL_HOST, gefunden '${P4:-leer}'"
if [ -n "$VPS_IPV6" ]; then
  P6=$(dig +short $DNS -x "$VPS_IPV6" | sed 's/\.$//')
  [ "$P6" = "$MAIL_HOST" ] && pass "PTR $VPS_IPV6 -> $P6" || fail "PTR IPv6 erwartet $MAIL_HOST, gefunden '${P6:-leer}'"
fi

# ------------------------------------------------------------------------------
info "3. Ports am VPS"
for p in 25 443 465 587 993; do
  nc -z -w 4 "$VPS_IPV4" "$p" >/dev/null 2>&1 && pass "Port $p offen" || fail "Port $p nicht erreichbar"
done
for p in 80 8080 8081 8444 4190 3260; do
  nc -z -w 3 "$VPS_IPV4" "$p" >/dev/null 2>&1 && fail "SICHERHEIT: Port $p ist offen" || pass "Port $p geschlossen"
done

# ------------------------------------------------------------------------------
info "4. SNI-Allowlist (interne Dienste duerfen NICHT durch)"
for h in $BLOCKED_SNI; do
  c=$(https_code "$h" "/")
  [ "$c" = "000" ] && pass "$h am VPS abgewiesen" || fail "SICHERHEIT: $h ueber VPS erreichbar (HTTP $c)"
done
# Domain-Fronting: erlaubter SNI, aber fremder Host-Header -> darf nichts liefern
c=$(curl -s -o /dev/null -w "%{http_code}" --max-time 10 --resolve "vault.${DOMAIN}:443:${VPS_IPV4}" \
    -H "Host: argocd.${DOMAIN}" "https://vault.${DOMAIN}/" 2>/dev/null)
c="${c:-000}"
[ "$c" = "404" ] || [ "$c" = "421" ] || [ "$c" = "000" ] \
  && pass "Host-Header-Trick (SNI vault, Host argocd) -> $c" \
  || fail "SICHERHEIT: SNI vault + Host argocd liefert HTTP $c"

# ------------------------------------------------------------------------------
info "5. TLS-Zertifikate"
cert_check() { # host port [starttls-proto]
  local extra=""; [ -n "${3:-}" ] && extra="-starttls $3"
  local out; out=$(echo | openssl s_client -servername "$1" -connect "${VPS_IPV4}:$2" $extra 2>/dev/null \
    | openssl x509 -noout -subject -enddate -ext subjectAltName 2>/dev/null)
  if echo "$out" | grep -q "DNS:$1"; then
    pass "$1:$2 ${3:+($3) }$(echo "$out" | grep notAfter)"
  else
    fail "$1:$2 kein passendes Zertifikat"
  fi
}
cert_check "$MAIL_HOST" 993
cert_check "$MAIL_HOST" 465
cert_check "$MAIL_HOST" 587 smtp
cert_check "$MAIL_HOST" 25 smtp
for h in mail mta-sts vault cloud; do cert_check "${h}.${DOMAIN}" 443; done

# ------------------------------------------------------------------------------
info "6. Web-Endpunkte extern"
c=$(https_code "$MAIL_HOST" "/.well-known/caldav")
echo "$c" | grep -qE '^(200|207|301|302|307|308|401)$' && pass "CalDAV well-known (HTTP $c)" || fail "CalDAV well-known HTTP $c"
c=$(https_code "$MAIL_HOST" "/.well-known/carddav")
echo "$c" | grep -qE '^(200|207|301|302|307|308|401)$' && pass "CardDAV well-known (HTTP $c)" || fail "CardDAV well-known HTTP $c"
c=$(https_code "autoconfig.${DOMAIN}" "/mail/config-v1.1.xml?emailaddress=test@${DOMAIN}")
[ "$c" = "200" ] && pass "Thunderbird-Autoconfig (HTTPS) 200" || fail "Autoconfig HTTP $c"
pol=$(curl -s --max-time 10 --resolve "mta-sts.${DOMAIN}:443:${VPS_IPV4}" "https://mta-sts.${DOMAIN}/.well-known/mta-sts.txt")
echo "$pol" | grep -q "version: STSv1" && pass "MTA-STS-Policy: $(echo "$pol" | grep mode)" || fail "MTA-STS-Policy nicht abrufbar"
c=$(https_code "vault.${DOMAIN}" "/alive")
[ "$c" = "200" ] && pass "Vaultwarden /alive 200" || fail "Vaultwarden /alive HTTP $c"
c=$(https_code "cloud.${DOMAIN}" "/")
echo "$c" | grep -qE '^(200|302)$' && pass "OpenCloud erreichbar (HTTP $c)" || fail "OpenCloud HTTP $c"

info "7. Admin-Pfade extern gesperrt"
for p in /admin /api /login /account /manage; do
  c=$(https_code "$MAIL_HOST" "$p")
  if [ "$c" = "404" ]; then pass "Stalwart $p -> 404"
  elif [ "$c" = "000" ]; then warn "Stalwart $p: keine Verbindung"
  else fail "SICHERHEIT: Stalwart $p extern HTTP $c"; fi
done
c=$(https_code "vault.${DOMAIN}" "/admin")
if [ "$c" = "000" ]; then warn "Vaultwarden /admin: keine Verbindung"; else [ "$c" = "404" ] && pass "Vaultwarden /admin -> 404" || fail "SICHERHEIT: Vaultwarden /admin extern HTTP $c"; fi

# ------------------------------------------------------------------------------
info "8. SMTP"
banner=$( (sleep 3; echo QUIT) | nc -w 6 "$VPS_IPV4" 25 2>/dev/null | head -1)
echo "$banner" | grep -q "^220 .*${MAIL_HOST}" && pass "SMTP-Banner: $banner" || fail "SMTP-Banner unerwartet: '${banner:-leer}'"

if [ -n "$SMTP_USER" ]; then
  command -v swaks >/dev/null 2>&1 || { fail "swaks fehlt (brew install swaks)"; SMTP_USER=""; }
fi
if [ -n "$SMTP_USER" ]; then
  [ -n "$TEST_RECIPIENT" ] || { printf "Empfaenger (extern, z.B. Gmail): "; read -r TEST_RECIPIENT; }
  printf "SMTP-Passwort fuer %s: " "$SMTP_USER"; read -rs SMTP_PW; echo
  if swaks --to "$TEST_RECIPIENT" --from "$SMTP_USER" --server "$MAIL_HOST" --port 465 \
       --tls-on-connect --auth-user "$SMTP_USER" --auth-password "$SMTP_PW" \
       --header "Subject: Gateway-E2E-Test $(date +%F_%T)" \
       --body "Testmail ueber Hetzner-VPS -> WireGuard -> Stalwart (k3s)." >/dev/null 2>&1; then
    pass "Versand via 465 angenommen - beim Empfaenger SPF/DKIM/DMARC = pass pruefen (Original anzeigen)"
  else
    fail "Versand via 465 fehlgeschlagen"
  fi
  unset SMTP_PW
else
  warn "Versandtest uebersprungen (SMTP_USER=... setzen)"
fi

# ------------------------------------------------------------------------------
info "9. Intern (nur im Heimnetz/VPN sinnvoll)"
for h in vault cloud stalwart; do
  r=$(dig +short "${h}.${DOMAIN}" | tail -n1)
  [ "$r" = "192.168.20.100" ] && pass "Pi-hole ${h}.${DOMAIN} -> $r" || warn "Pi-hole ${h}.${DOMAIN} -> '${r:-leer}' (erwartet 192.168.20.100)"
done
r=$(dig +short "$MAIL_HOST" | tail -n1)
[ "$r" = "$VPS_IPV4" ] && pass "mail.${DOMAIN} intern -> VPS (gewollt, kein Split-DNS)" || warn "mail.${DOMAIN} intern -> '$r' (erwartet VPS-IP, kein Pi-hole-Override!)"

echo -e "\n${B}==================================================================${N}"
echo -e "Ergebnis: ${G}${PASS} ok${N} | ${R}${FAIL} Fehler${N} | ${Y}${WARN} Warnungen${N}"
echo -e "${B}==================================================================${N}"
[ "$FAIL" -eq 0 ]
