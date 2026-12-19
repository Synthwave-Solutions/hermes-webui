# SynthPulse voor iPhone

De app laadt de bestaande PWA in WKWebView. Gebruik een iPhone met iOS 17
of nieuwer, de officiële Tailscale-app en Tailscale Serve op de Pi of VPS.
Je hebt een geldig HTTPS-certificaat nodig. Houd de WebUI privé
en gebruik voor dit adres uitsluitend Serve. Schakel Funnel hier uit.

## Installatie

1. Open op een Mac met Xcode 16 of hoger de map `wrappers/ios`.
2. Installeer XcodeGen met `brew install xcodegen`. Voer `./generate.sh` uit.
3. Open `SynthPulse.xcodeproj`, kies je ontwikkelteam onder Signing & Capabilities,
   selecteer je eigen iPhone en bouw met Run. Pas zo nodig de bundle identifier
   in `project.yml` aan en genereer het project opnieuw.
4. Verbind de iPhone en de server met hetzelfde Tailscale-netwerk. Gebruik de DNS
   van Tailscale. Open SynthPulse en vul het HTTPS-adres van de server in,
   bijvoorbeeld `https://mijn-pi.voorbeeld.ts.net:8788`. Zonder opgegeven poort
   gebruikt de app 443. Kies **Bewaar en verbind** en meld je aan bij de WebUI.
5. Via het tandwiel bovenin wijzig of vergeet je de server. Deze actie sluit de
   huidige weergave en een eventueel lopend gesprek.

De workflow `wrapper-ios.yml` genereert het project en bouwt een ongetekende
simulator-app. Installatie op een echte iPhone vereist een ondertekende build.
De simulator deelt de netwerkconfiguratie van de Mac en is alleen geschikt
voor controles van de interface. Test de verbinding op een fysieke iPhone.

## Netwerk en opslag

- Alleen de root van een HTTPS-server met twee labels vóór `.ts.net` is geldig.
  De app weigert adressen met wachtwoorden, paden, query's of fragmenten.
- De resolver accepteert alleen antwoorden binnen `100.64.0.0/10` of
  `fd7a:115c:a1e0::/48`. De iPhone moet een actief utun-adres in hetzelfde
  adresbereik hebben. Dit controleert de beschikbare route. Toegang tot de
  server blijft afhankelijk van je Tailscale-beleid en SynthPulse-login.
- WKWebView en de controle op `/health` gebruiken dezelfde lokale HTTP CONNECT-proxy.
  Deze luistert op een willekeurige loopbackpoort en accepteert uitsluitend de
  ingestelde server en poort. De uitgaande socket bindt aan het lokale tunneladres
  en gebruikt het gecontroleerde numerieke doeladres. WebKit en URLSession
  controleren zelf het TLS-certificaat. Directe proxyfallback is uitgeschakeld.
- De app slaat het adres en een profiel-ID na een succesvolle controle op in de
  lokale iOS-sleutelhanger. Elk profiel gebruikt zijn eigen WebKit-gegevensopslag.
  Bij wisselen of vergeten vraagt de app iOS om de oude opslag te verwijderen.
- Bij een mislukte controle sluit de app de PWA en probeert na tien seconden
  opnieuw verbinding te maken. Op de achtergrond stopt de verbinding. Bij
  terugkeer voert de app een nieuwe controle uit. Bewaar werk voor je wisselt.
- Inloggen via externe sites en externe webinhoud zijn beperkt. Gebruik de
  ingebouwde WebUI-login. Microfoon en camera vragen toestemming via iOS.
  Bestanden toevoegen verloopt via de gewone bestandskiezer van WebKit.
- De proxy beperkt HTTP(S)-verkeer. Rechtstreeks WebRTC-mediaverkeer van de PWA
  valt hier buiten. Voor spraak en beeld die verplicht via de Pi of VPS lopen,
  is een aparte mediagateway nodig. Delen van het volledige iPhone-scherm en
  gesprekken op de achtergrond vallen buiten deze wrapper.

## Controles

Voer de netwerkbeleidstests uit op macOS of Linux.

```sh
cc -std=gnu17 -Wall -Wextra -Werror -I App Tests/route.c App/Route.c -o /tmp/sp-route
/tmp/sp-route
```

Controleer op een fysieke iPhone vóór distributie het volgende.

- Zonder VPN blijft de PWA gesloten. Probeer ook publieke DNS-antwoorden
  en een onjuist certificaat. Een ongeldig adres mag het opgeslagen adres
  niet overschrijven.
- Controleer de verbindingspagina in portret en landschap en met grote tekst.
  Test inloggen, een spraakgesprek, cameratoegang en het toevoegen van een bestand.
- Schakel Tailscale uit tijdens een sessie. Controleer het uitvalscherm,
  automatisch herstel en de overgang van wifi naar mobiel internet.
- Test herstarten en wisselen tussen twee verschillende servers. Controleer
  dat de tweede server geen sessiegegevens van de eerste krijgt.

Verwijder de app om terug te keren naar de PWA in Safari. Gebruik eerst
**Server vergeten** om ook het profiel uit de sleutelhanger te wissen.
