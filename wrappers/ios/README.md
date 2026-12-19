# SynthPulse voor iPhone

De app laadt de bestaande PWA in WKWebView. Gebruik een iPhone met iOS 17
of nieuwer, de officiële Tailscale-app en Tailscale Serve op de Pi of VPS.
Je hebt een geldig HTTPS-certificaat nodig. Houd de WebUI privé
en gebruik voor dit adres uitsluitend Serve. Schakel Funnel hier uit.

## Lokale demo

Tik op **Lokale demo** op de verbindingspagina of bij een onbereikbare
server. De demo opent Studio Noordlicht met fictieve gegevens. Probeer
de Scouts, bekijk de agenda, bewerk een concept of loop een Playbook door.
De voorleesfunctie gebruikt alleen een beschikbare lokale stem. Hiervoor zijn
geen account, Tailscale of server nodig. De app stopt eventuele nieuwe
verbindingspogingen, ook wanneer je de demo na een schermwissel hervat.
**Sluit demo** brengt je terug naar de instellingen met het eerder ingevulde
adres. De demo slaat geen wijzigingen op en verandert het bestaande profiel
in de sleutelhanger niet.

De demo draait in een aparte, tijdelijke WebView zonder sessie of native
scriptkoppelingen. WebKit mag alleen de map met de vier gebundelde bestanden
lezen. De app blokkeert netwerkbronnen, andere navigaties en toegang tot
camera en microfoon. De demo biedt een rondleiding met voorbeelden.
Voor beoordeling van livefuncties blijft een werkende testomgeving nodig.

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

Controleer de bronbestanden met `python3 Tools/check_demo.py ../demo/site`.
Dezelfde controle draait op de gegenereerde simulator-app en het archief.
Open het gegenereerde project in Xcode en voer **Product → Test** uit op
een nieuwe iPhone-simulator zonder opgeslagen profiel. De UI-test opent
de demo, controleert of Studio Noordlicht verschijnt, hervat de app en
verifieert het ingevulde adres na het sluiten. Dezelfde test is optioneel
bij een push naar de iPhone-branch of handmatig met de optie `test_demo`.

Controleer op een fysieke iPhone vóór distributie het volgende.

- Open de demo vanuit een verbindingsfout. Controleer in vliegtuigmodus de
  bediening en laat de app langer open dan de automatische herhaalperiode.
  Controleer ook met een bereikbaar netwerk dat de app tijdens de demo geen
  serververbinding opzet, zelfs na terugkeer uit de achtergrond.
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

## Serveradres scannen

Op ondersteunde iPhones kan **Scan een QR-code** het serveradres invullen.
Laat de QR-code alleen de volledige HTTPS-URL bevatten. De scanner verwerkt
het beeld op de iPhone. Tik de code aan en controleer het ingevulde adres,
inclusief de poort, vóór je **Bewaar en verbind** kiest. De scanner opent
geen links en blijft dezelfde URL- en netwerkcontroles gebruiken.
Controleer ook ongeldige codes, geweigerde cameratoegang en het sluiten van
de scanner. Handmatig invullen moet steeds mogelijk blijven.

## Lokale distributie voor App Store Connect

Gebruik een Mac met [Xcode 26 of hoger en de iOS 26 SDK of hoger](https://developer.apple.com/support/upcoming-requirements/).
Registreer de definitieve bundle identifier uit `project.yml` bij het juiste
Apple Developer-team. Configureer automatische ondertekening in Xcode met
de benodigde certificaten en profielen. Maak het bijbehorende apprecord in
App Store Connect aan. Het script wijzigt geen developerportal-instellingen.

Voer vanuit `wrappers/ios` de controles uit. Gebruik je eigen Team ID, versie
en een nieuw positief geheel buildnummer per distributie.

```sh
python3 Tests/test_distribution.py
./export.sh "$TEAM_ID" 1.0.0 1 --plan
./export.sh "$TEAM_ID" 1.0.0 1
```

Met `--plan` valideert het script alleen de argumenten. Bij de daadwerkelijke
export maakt het een nieuwe map in `Releases/` met het Xcode-archief en
`export/SynthPulse.ipa`. Het script controleert de handtekening van het
archief, de versie, het buildnummer en de aanwezigheid van het privacymanifest.
De [export](https://developer.apple.com/documentation/xcode/distributing-your-app-for-beta-testing-and-releases/)
blijft lokaal. Bewaar het archief voor symbolen en eventuele diagnose. De
GitHub-workflow bouwt uitsluitend een ongetekende simulatorversie.

### Nog te controleren vóór een App Store-inzending

- Test alle functies op een iPhone en valideer het ondertekende archief
  in Xcode Organizer. Controleer het uiteindelijke appicoon, de screenshots,
  de leeftijdsclassificatie, de support-URL en de exportcompliance.
- De [App Review-richtlijnen](https://developer.apple.com/app-store/review/guidelines/)
  vereisen bruikbare reviewtoegang en voldoende eigen functionaliteit.
  Regel een aparte werkende testomgeving, toegang tot het bijbehorende
  Tailscale-netwerk en een testaccount. Beschrijf in Review Notes hoe de
  reviewer de server instelt, een QR-code scant en functies test.
  Gebruik uitsluitend synthetische gegevens en houd de productieomgeving
  afgeschermd. De lokale demo is voor iedereen beschikbaar. Bespreek de
  vereisten van Apple als je deze ter vervanging van testtoegang wilt inzetten.
- `App/PrivacyInfo.xcprivacy` beschrijft als uitgangspunt de accountgebonden
  functies voor inloggen, berichten, bestanden, camera en spraak.
  De native code gebruikt de sleutelhanger, verwerkt QR-codes lokaal en
  bevat geen advertentie-SDK. Er zijn geen directe aanroepen gevonden van
  de [API-categorieën waarvoor een reden vereist is](https://developer.apple.com/documentation/bundleresources/describing-use-of-required-reason-api).
- Genereer een [privacyrapport](https://developer.apple.com/documentation/bundleresources/privacy-manifest-files)
  uit het archief en controleer dat tegen de daadwerkelijke server,
  bewaartermijnen, AI-providers en ingeschakelde integraties. Controleer
  ook welke audio, beelden, transcripties en gebruiksgegevens buiten het
  apparaat worden bewaard. Pas de declaraties zo nodig aan.
  Voor de [App Store-privacyvragen](https://developer.apple.com/app-store/app-privacy-details/)
  telt ook het verkeer vanuit de WebView mee. Publiceer een privacyverklaring
  die de daadwerkelijke gegevensverwerking, aanbieders, rechten, toestemming
  en verwijdermogelijkheden beschrijft.
