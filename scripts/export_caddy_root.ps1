# Export Caddy's local root certificate to certs\caddy-root.crt (phase 11).
#
# Caddy signs https://localhost:8443 with its own local certificate authority (tls
# internal). Python tools and tests check HTTPS against this file. To make the browser
# trust it as well, import it once into your Windows user store (see docs/runbook.md,
# "Trust the local certificate").
#
# Usage (project root, stack running):  powershell -File scripts\export_caddy_root.ps1

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force certs | Out-Null
docker compose cp web:/data/caddy/pki/authorities/local/root.crt certs/caddy-root.crt
if ($LASTEXITCODE -ne 0) { throw "export failed: is the web container running?" }
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2 (Resolve-Path certs\caddy-root.crt)
Write-Host "certs\caddy-root.crt: $($cert.Subject), valid until $($cert.NotAfter.ToString('yyyy-MM-dd'))"
Write-Host "SHA-256 fingerprint: $($cert.GetCertHashString('SHA256'))"
