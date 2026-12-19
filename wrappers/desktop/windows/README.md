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

## Microsoft Store

De Store-build gebruikt het [AppX-doel van electron-builder](https://www.electron.build/docs/appx/) en maakt één ongetekend `.appx`-pakket per architectuur. De Store verzorgt de ondertekening tijdens de indiening. De gewone Setup- en Portable-builds blijven zelfstandig beschikbaar.

Neem de eerste vier waarden exact over uit **Partner Center → Product identity** en de naamreservering. Stel ze lokaal in als omgevingsvariabelen of in GitHub onder **Actions → Variables**. Dit zijn openbare pakketgegevens.

| Variabele | Waarde |
| --- | --- |
| `STORE_IDENTITY_NAME` | Package/Identity/Name |
| `STORE_PUBLISHER` | Package/Identity/Publisher, inclusief `CN=` |
| `STORE_PUBLISHER_DISPLAY_NAME` | Package/Properties/PublisherDisplayName |
| `STORE_DISPLAY_NAME` | Gereserveerde weergavenaam |
| `STORE_VERSION` | Drie getallen in de vorm `Major.Minor.Build`. Geef dit in GitHub op via het invoerveld `store_version`. |

De eerste versiecomponent moet groter dan nul zijn. Het maximum per component is 65535. De build vult het vierde deel met nul volgens de [versieregels van Microsoft](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/package-version-numbering?pivots=store-installer-msix). De Store-versie kan zo onafhankelijk van de desktop-testversie groeien. Gebruik dezelfde versie op beide architecturen en verhoog die bij elke update.

Voer na `npm ci` in `wrappers/desktop` op Windows deze opdrachten uit met de vijf variabelen ingesteld.

```powershell
node --test windows/store.test.cjs
npm exec -- electron-builder --config windows/store.cjs --win --x64 --publish never
npm exec -- electron-builder --config windows/store.cjs --win --arm64 --publish never
```

Of start de GitHub Actions-workflow handmatig en vul `store_version` in. Laat het veld leeg om de Store-build over te slaan. De workflow controleert de pakketidentiteit, versie en architectuur in elk gegenereerd manifest. De uitvoer is `dist/SynthPulse-<versie>-Windows-<architectuur>.appx`. Er vindt geen indiening bij Microsoft plaats.

Volg voor indiening [Microsofts controlelijst](https://learn.microsoft.com/en-us/windows/apps/publish/store-readiness-checklist). Test met de Windows App Certification Kit op een schoon systeem. Licht de beperkte bevoegdheid `runFullTrust` toe voor de Electron-desktopapp, documenteer de microfoon en camera en geef de beoordelaar toegang tot een geïsoleerde testserver via Tailscale. Houd productiegegevens en klantnetwerken buiten deze test.
