# Bot Screens · samenwerken

Op het standaardprofiel kan een bestaande bediener bij een draaiende desktop
**Samenwerken** kiezen. Laat de andere deelnemers hetzelfde Bot Screen openen.
Alle bevoegde kijkers zien het beeld, namen en tijdelijke aanwijzers. Deelnemers
met bedienrecht kunnen **Bediening vragen**. De huidige bediener accepteert of
weigert één aanvraag tegelijk. Na 20 seconden vervalt een onbeantwoord verzoek.
Alleen de actieve bediener stuurt muis- en toetsenbordacties naar de desktop.

Kies vóór inloggen **Privé werken** en wacht op de privébevestiging. Sluit
gevoelige vensters alvorens **Opnieuw delen** of **Teruggeven** te kiezen.
**Terug naar bot** geeft de desktop vrij. Vraag de agent zo nodig in de chat
om verder te gaan. Alle acties op de desktop gebruiken de aanmeldingen die
daar openstaan. Geef uitsluitend vertrouwde deelnemers toegang tot een profiel.

## Beheer

De proef geldt voor de WebUI met één serverproces en een lokale RFB-socket.
De bestaande profielrechten bepalen wie mag kijken, bedienen en herstellen.
De optie `bot_screens.profiles.<profiel>.collaboration` is een boolean.
Het profiel `default` heeft de optie standaard aan, andere profielen uit.
Wijzig de optie buiten een lopende sessie. Sluit de samenwerking eerst af
met **Terug naar bot**. Zet de optie uit voor terugval. De bestaande
privéovername blijft beschikbaar. Andere native clients ondersteunen de
nieuwe functies niet en krijgen tijdens samenwerking geen teamverbinding.

De agent ziet tijdens samenwerking een duurzame menselijke blokkering.
De WebUI houdt de deelnemers, aanwijzers, tijdelijke verzoeken en eigenaar
in het geheugen. Een gedeelde verbinding vereist een exacte overeenkomst
met de opgeslagen blokkering, versie en generatie van de lokale socket.
Elke overdracht vernieuwt de versie. De nieuwe bediener maakt een nieuwe
beeldverbinding. Tekstframes op de WebSocket met team=1 bevatten uitsluitend
tijdelijke aanwijzers. De bestaande RFB-filter controleert de binaire invoer.
Het bestaande auditlog registreert acties zonder schermbeeld of invoertekst.

## Herstel

Na uitval van de gedeelde bediener blijft de bediening 30 seconden
gereserveerd. Daarna kan een bevoegde collega **Bediening nemen**. De
agent blijft wachten. Bij privégebruik blijft het beeld afgeschermd.
Probeer eerst opnieuw te verbinden vanuit het oorspronkelijke tabblad.
Bij verlies van servergeheugen blijft een teamsessie eveneens afgeschermd.
Na vijf minuten waargenomen afwezigheid kan de beheerder een verlaten
teamsessie sluiten. Dit stopt de betreffende desktop, waardoor onopgeslagen
werk verloren kan gaan. Het oude beeld wordt niet aan de beheerder getoond.
Controleer vóór een volgende samenwerking of de browser tabbladen herstelt.

## Verificatie

Gebruik een geïsoleerd profiel en voer de tests in tests/test_bot_screens.py,
tests/test_screen_team.py en tests/test_bot_screens_controls.cjs uit.
Test vervolgens op een lege desktop met twee bedieners en één kijker.
Controleer aanwijzen zonder focuswijziging, aanvragen, weigeren, accepteren,
privé werken, opnieuw delen, verlies van verbinding en teruggave. Controleer
op de desktop zelf dat alleen de actieve bediener de muis beweegt. Controleer
dat beide andere browsers hun canvas verwijderen bij privégebruik.
