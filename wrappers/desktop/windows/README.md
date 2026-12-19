# SynthPulse voor Windows

De Windows-app opent de bestaande SynthPulse-interface van je Pi of VPS. Installeer Tailscale op Windows, meld je aan bij het juiste netwerk en gebruik een privéserver met Tailscale Serve en werkende HTTPS. De app installeert zelf geen VPN of AI-server.

1. Kies de build voor x64 of ARM64. De Setup-versie installeert voor de huidige gebruiker. De Portable-versie start zonder installatie en kan ook lokale instellingen achterlaten.
2. Start SynthPulse. Vul de volledige server-URL in, bijvoorbeeld `https://mijn-pi.voorbeeld.ts.net:8788`. Gebruik de juiste poort voor jouw server en laat een pad of inloggegevens weg.
3. Meld je aan bij je eigen SynthPulse-server. Wijzig later de server via **SynthPulse → Serverinstellingen** of druk op `Ctrl+,`. Met `Ctrl+R` maak je opnieuw verbinding.

Deze testbuilds zijn ongetekend. Voor brede distributie is een ondertekende en op Windows geteste release nodig.

## Lokaal bouwen op Windows

Gebruik Node.js 24 en PowerShell vanuit de hoofdmap van de repository.

```powershell
Set-Location wrappers/desktop
npm ci
npm test
npm exec -- electron-builder --config windows/builder.cjs --win --x64 --publish never
```

Vervang `--x64` door `--arm64` voor ARM64. Elke build levert in `dist` de bestanden `SynthPulse-<versie>-Windows-<architectuur>-Setup.exe` en `SynthPulse-<versie>-Windows-<architectuur>-Portable.exe`. Voor alleen de Portable-versie gebruik je `--win portable` in plaats van `--win`.

De GitHub Actions-workflow **SynthPulse Windows wrapper** bouwt en controleert beide varianten per architectuur bij wijzigingen op `feat/wrapper-windows`. De workflow controleert op x64 ook of de verpakte app het instellingenvenster opent. Er wordt geen release gepubliceerd. De tijdelijke artifacts blijven zeven dagen beschikbaar.

## Controle op een Windows-apparaat

- Controleer de SHA256-hash met `Get-FileHash` tegen de uitvoer van de vertrouwde build.
- Start met Tailscale uitgeschakeld. Een onbereikbare server mag geen bestaande sessie zichtbaar maken.
- Verbind met Tailscale, open je eigen server en controleer of de app na herstart dezelfde server gebruikt.
- Controleer of een publiek adres en een ongeldig certificaat geweigerd worden. Test ook het verbreken en herstellen van de verbinding.
- Controleer of de installatie via **Instellingen → Apps** te verwijderen is.
