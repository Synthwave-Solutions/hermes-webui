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

## Lokale demo

Tik op **Lokale demo** op het startscherm, bij een verbindingsfout of via
**Instellingen**. Voor de demo heb je geen Tailscale, server of account nodig.
Deze afzonderlijke WebView gebruikt alleen vier meegeleverde bestanden met
voorbeeldgegevens van Noordlicht. Wissel tussen Nederlands en Engels, test een
Scout, maak een e-mailconcept of doorloop een Playbook. Voorlezen werkt bij
beschikbaarheid van een lokale systeemstem. De demo kan geen berichten verzenden.
Netwerkverkeer, toegang tot je bestanden, camera, microfoon en lokale webopslag
zijn in deze weergave uitgeschakeld. **Sluit demo** en de terugknop brengen
je terug naar de instellingen. De bewaarde
server blijft ongewijzigd. Tik op **Verbinden** om die opnieuw te openen.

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

Gebruik Android Studio of JDK 17, Gradle 8.13 en Android SDK 36. Voer in
`wrappers/android` uit

```sh
gradle testDebugUnitTest assembleDebug bundleRelease
```

De APK staat in `build/outputs/apk/debug/`. De CI-workflow **SynthPulse Android**
maakt ook een ongetekende App Bundle voor Google Play en controleert het manifest
en de vier demobestanden tegen `wrappers/demo/site`. Bouw vanuit de repository
zodat deze gedeelde map beschikbaar is.
Het project staat los van de Wear OS-app en de webserver. Verwijderen van de app heeft geen effect op beide.

Controleer op een telefoon zowel staand als liggend het verbinden, het bewaren
van de server na herstart, aanmelden, spraak, camera, bestanden selecteren,
rechten weigeren, externe links, het wisselen van server en VPN-verlies tijdens
gebruik. Test de lokale demo in vliegtuigstand, zonder Tailscale en met een
eerder bewaarde server. Controleer of rotatie, heropenen vanuit de achtergrond
en het terugkeren van de VPN de demo actief laten. Controleer ook een fout
certificaat, een foutieve poort, een URL met een pad en het opnieuw verbinden
na herstel van Tailscale.

## Google Play

Vanaf 31 augustus 2026 vereist Google Play [API 36 voor nieuwe telefoonapps
en updates](https://developer.android.com/google/play/requirements/target-sdk).
Deze app richt zich op Android 16 en ondersteunt Android 10 en hoger. De
applicatie-ID is `solutions.synthwave.synthpulse`. Controleer vóór de eerste
publicatie of deze ID beschikbaar is in de juiste Play Console. Verhoog
`versionCode` in `build.gradle` voor iedere volgende upload.

Gebruik voor een release de Gradle-uitvoer uit `build/outputs/bundle/release/`.
Een AAB is een distributiebestand voor Google Play. Gebruik voor lokale
installatie de debug-APK. Voer de controles uit met Python 3, JDK 17 en
[Google bundletool 1.18.3](https://github.com/google/bundletool/releases/tag/1.18.3)
op een vertrouwde computer. De CI-workflow bevat de SHA-256 van het jar-bestand.

```sh
python3 -m unittest discover -s scripts
python3 scripts/release.py --bundletool /pad/naar/bundletool.jar build/outputs/bundle/release/*.aab
```

### Optionele ondertekening

De workflow ondertekent de releasebundel niet en heeft geen Play Console-toegang.
Gebruik voor ondertekening de beheerde uploadsleutel die bij de app hoort.
Laat de lokale geheimenbeheerder de volgende omgevingsvariabelen instellen.

| Variabele | Inhoud |
| --- | --- |
| `SP_ANDROID_STORE` | Absoluut pad naar de bestaande keystore buiten de repository |
| `SP_ANDROID_ALIAS` | Alias van de uploadsleutel |
| `SP_ANDROID_STORE_PASSWORD` | Wachtwoord van de keystore |
| `SP_ANDROID_KEY_PASSWORD` | Wachtwoord van de sleutel |

Geef een enkel gecontroleerd AAB-bestand op. Vul het werkelijke pad in op de
plaats van `/pad/naar/unsigned.aab`.

```sh
SP_ANDROID_SIGN_RELEASE=1 python3 scripts/release.py --sign \
  --bundletool /pad/naar/bundletool.jar /pad/naar/unsigned.aab
```

Het script controleert de ongetekende bundel, ondertekent een kopie via
`jarsigner` en controleert de handtekening. Het schrijft
`SynthPulse-Android-upload.aab` naast de invoer. Controleer het certificaat
tegen dat van de geregistreerde uploadsleutel in Play Console. De scriptstap
uploadt niets. Test de release vervolgens via het interne Play-testkanaal,
met aandacht voor Android 16-terugnavigatie, insets en de Tailscale-verbinding.
