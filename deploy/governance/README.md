# Governance in SynthPulse

Implementatie voor een gecontroleerde proef. De werkversie van de WebUI bevat de aanpassingen al. In het losse pakket staat dezelfde wijziging in SynthPulse-governance-webui.patch. Pas deze één keer toe op een passende basis. WebUI is gebouwd vanaf 8b8930ae0 en Hermes vanaf 0957c88be2. De twee overige patches horen bij de bestaande lokale broker en het lokale synchronisatiescript. Dit pakket bevat geen gebruikersbeleid of profielen.

## Onderdelen en volgorde

1. Controleer alle vier patches met `git apply --check` vanuit hun eigen bronmap. Test op een afgeschermde kopie. Bewaar vóór ingebruikname de oorspronkelijke software, het beleid, de database met voorstellen en de betrokken profielen in een afgeschermde back-up.
2. Werk Hermes, het synchronisatiescript, de WebUI en de broker als één release bij terwijl er geen beleidswijzigingen of actieve runs plaatsvinden. Controleer met `cmp` of beide kopieën van action_rules.py identiek zijn. De broker verwacht de WebUI in ~/hermes-webui en controleert het beleidspad. De profielsynchronisatie verifieert de herkomst van de Hermes-modules. Controleer deze paden per installatie. Houd dezelfde gebruikersidentiteit en privéopslag aan voor beide processen.
3. De nieuwe tab werkt voor bevoegde beheerders. Alleen in enforce kunnen voorstellen worden toegepast. Voer de browserproef uit en controleer met een testpersoon een toegestane actie, een weigering en een verplichte bevestiging. Controleer ook een gedeeld project met twee verschillende bots en toegang na afloop van de termijn. Gebruik testaccounts zonder verzending. Verifieer de profielsynchronisatie apart. Een geslaagde synchronisatie geeft de exitstatus van het script en de gecontroleerde beleidsversie weer.
4. Houd oude Blacklist-profielen ongewijzigd tot de beheerder per persoon de verschillen heeft beoordeeld. Een persoonlijke regel geldt per combinatie van persoon, connector en actie. Een projecttoekenning geldt voor één gedeeld project en één projectbot. Tijdelijke of projectgebonden rechten vereisen een reeds beschikbare connector. De beleidscontrole in het scherm toont de gebruikerslaag. Beschikbaarheid van accounts en aanvullende botregels vergen aparte controle.
5. Bij herstel bij voorkeur een nieuwe gecontroleerde wijziging voorstellen. Bij terugkeer naar oude software eerst de schrijfroutes stoppen, beleid en profielen in een compatibele toestand terugbrengen en daarna alle componenten samen terugzetten. Houd rekening met intrekkingen en wijzigingen sinds de back-up. Openstaande voorstellen opnieuw beoordelen. Uitgevoerde externe acties blijven uitgevoerd.

## Lokale controle

Voer deze opdrachten uit in de WebUI-bronmap met voorbereide testomgevingen. De browserproef gebruikt Playwright, Chromium, .venv/bin/python en een lokale handler met fictieve gegevens. De proef schrijft screenshots in de bovenliggende map. De integratieproef verwacht drie bronmappen als argument, voor respectievelijk Hermes, de broker en het synchronisatiescript. De test past in het geheugen uitsluitend de locatie van Hermes voor dat script aan.

```sh
./scripts/test.sh tests/test_governance*.py tests/test_post_governance_dispatch.py tests/test_grant*.py -q --timeout=45
node deploy/governance/verify-browser.cjs
python deploy/governance/verify_bridge.py ../governance-engine ../governance-broker ../governance-broker
```

Voer in de Hermes-bronmap de volgende selectie uit met de daarvoor ingerichte Python-omgeving.

```sh
scripts/run_tests.sh tests/test_governance_management.py tests/test_governance_mcp_names.py tests/test_governance_per_user_actions.py tests/test_governance_cli_approval_commands.py tests/test_governance_approval_scope.py tests/test_governance_blacklist_default_allow.py tests/test_governance_schema_projection.py tests/test_governance_tool_runtime.py
```

## Beheer en grenzen

De bijgevoegde gebruiksinstructies zijn opgenomen in de twee lokale skills. De beheerchat kent Nederlandse opdrachten. De broker kan een voorstel maken. De UI verzorgt bevestiging en eventuele tweede beoordeling. Een voorstel is tien minuten geldig. Het lokale bestand .governance-changes/changes.sqlite3 naast het beleid bevat ook de eerdere en voorgestelde gebruikersinstellingen, inclusief beoordelingsprompts. De opruiming bij gebruik hanteert 180 dagen. Beperk leesrechten en neem geen geheimen op in prompts.

Oudere beheer- en importpaden blijven beschikbaar. Ze volgen nog niet allemaal de bevestigingsroute. Oude automatische profielen zonder toegestane skilllijst kunnen nog CLI- en routeaanvragen beoordelen. Het nieuwe scherm stelt de toegestane skills expliciet in. Controleer deze profielen afzonderlijk. De eerste versie richt zich op MCP-connectoracties. Voor gelijk beleid over alle API-, CLI- en browserroutes is verdere integratie per actie en account nodig. De testset gebruikt geen productieaccounts of werkelijke externe connectors.

## Google Chat vanuit het eigen account

Pas op een schone Hermes-basis na `hermes-agent.patch` ook `gchat-self.patch` toe met `git apply --check` en daarna `git apply`. Voer vanuit de Hermes-bronmap met de Hermes-interpreter `python /pad/naar/deploy/governance/verify_gchat_self.py` uit. Deze controle gebruikt een tijdelijk profiel en verstuurt niets.

Installeer de bijgewerkte Synthwave-policyplugin ook in profielkopieën. Neem uit de voorbeeldconfiguratie alleen de gewijzigde expressie onder `gchat-send` over in het actieve beleid. Behoud de lokale modus en de overige regels. Pas `gchat-skills.patch` toe vanuit iedere profielmap met de betreffende skills. Controleer met `git apply --reverse --check` of een gedeelde kopie al bijgewerkt is. Herstart de WebUI zodra de actieve gesprekken zijn afgerond.

De uitzondering geldt bij automatische verwerking voor een ingelogde medewerker die met het eigen geverifieerde Synthwave-adres een tekstbericht of antwoord stuurt. Een tweede goedkeuringsregel, handmatige controle, geplande taken, massavermeldingen en andere afzenders behouden de bestaande controles.
