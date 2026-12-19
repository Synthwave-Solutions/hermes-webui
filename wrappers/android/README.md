# SynthPulse voor Android

Deze zelfstandige Android-app laadt de bestaande PWA vanaf je eigen Pi of VPS.
Je hebt Android 10 of hoger, een recente Android System WebView met proxyondersteuning
en de officiële Tailscale-app nodig. De server moet via Tailscale Serve op het
hoofddomein bereikbaar zijn met HTTPS en een geldig certificaat. Laat Funnel
voor deze dienst uitgeschakeld. Beperk toegang in je tailnet en behoud de
normale SynthPulse-aanmelding.

## Eerste gebruik

1. Open Tailscale, meld je aan en verbind met het netwerk van je server.
   Laat SynthPulse via de VPN lopen en schakel MagicDNS in.
2. Open SynthPulse. Vul de volledige Tailscale Serve-URL in, bijvoorbeeld
   `https://mijn-pi.voorbeeld.ts.net:8788`, en tik op **Verbinden**.
3. Meld je in de PWA aan. Android vraagt afzonderlijk om microfoon- en
   camerarechten wanneer je die functies gebruikt.
4. Via **Instellingen** bovenin kun je de server wijzigen of vergeten.
   Hierdoor sluit de actieve pagina, inclusief een eventueel spraakgesprek.
   Bij een verbindingsfout kun je opnieuw verbinden. Na herstel van de VPN
   probeert de app de bewaarde server opnieuw te openen.

Alleen een HTTPS-origin van de vorm `machine.tailnet.ts.net` met eventueel een
poort is toegestaan. De app bewaart het adres pas na een geslaagde HTTPS-controle
op `/health`. Het adres staat in app-private voorkeuren. **Server vergeten**
verwijdert ook de cookies en WebStorage via de Android WebView-API. Gebruik
de Android-optie **Opslag wissen** om alle overige appgegevens te verwijderen.

## Verbindingsgrenzen

De app controleert op de geïnstalleerde Tailscale-app, een actieve VPN met een
Tailscale-interfaceadres en uitsluitend Tailscale-adressen in het DNS-antwoord.
Dit controleert netwerkkenmerken, geen cryptografische identiteit van de VPN-app.
WebView gebruikt een lokale CONNECT-proxy zonder directe terugval. Die accepteert
één host en poort en opent de verbinding op de gecontroleerde VPN naar het
vastgelegde adres. TLS en de certificaatcontrole blijven bij WebView. De app
controleert de bereikbaarheid elke 30 seconden en sluit de verbinding bij
VPN-verlies. Er is geen JavaScript-brug naar native code.

Externe sites, externe OIDC-aanmelding en externe webinhoud kunnen hierdoor
onbereikbaar zijn. Deze wrapper ondersteunt de bestandenkiezer en de camera en
microfoon van WebView. Native schermdeling en achtergrondgesprekken ontbreken.
WebRTC-media van de bestaande PWA kunnen direct met een externe provider
verbinden. De CONNECT-proxy regelt uitsluitend het webverkeer naar SynthPulse.

## Bouwen en testen

Gebruik Android Studio of JDK 17, Gradle 8.10.2 en Android SDK 35. Voer in
`wrappers/android` uit

```sh
gradle testDebugUnitTest assembleDebug
```

De APK staat in `build/outputs/apk/debug/`. De CI-workflow **SynthPulse Android**
maakt een debug-APK voor intern testen. Gebruik een eigen beheerde sleutel en
releaseconfiguratie voor distributie. Het project staat los van de Wear OS-app
en de webserver. Verwijderen van de app heeft geen effect op beide.

Controleer op een telefoon zowel staand als liggend het verbinden, het bewaren
van de server na herstart, aanmelden, spraak, camera, bestanden selecteren,
rechten weigeren, externe links, het wisselen van server en VPN-verlies tijdens
gebruik. Controleer ook een fout certificaat, een foutieve poort, een URL met
een pad en het opnieuw verbinden na herstel van Tailscale.
