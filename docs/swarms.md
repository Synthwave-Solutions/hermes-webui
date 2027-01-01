# Swarms · implementatieplan

## Eerste oplevering
Gebruik de bestaande dispatch van Hermes voor een doel uit de actieve chat of een geplande taak. Voeg Swarms direct na Bots toe in beide navigaties. Gebruik het bestaande organigram en de bestaande sessie- en jobrechten. Behoud drafts, bevestiging van geplande taken en expliciete goedkeuring voor externe acties.

1. De skills swarm-start en swarm-schedule beschrijven de uitvoering en de levenscyclus. De hoofdagent selecteert relevante toegestane herinneringen en skills en geeft alleen benodigde context mee. Workers erven toegestane toolsets en MCP. De hoofdagent handelt eigen voorbehouden tools af. Een gepland doel draait in de bestaande croncontext van de eigenaar.
2. Verzamel alleen genormaliseerde status, tijd, telling en toolnaam. Groepeer chatdelegaties per bronbeurt. Laat oude registraties herkenbaar als sessiehistorie staan. Houd de laatste geplande uitvoering per job in de profielmap. Geen wijzigingen aan chatgeschiedenis of gedeeld geheugen.
3. GET /api/swarms toont zichtbare taken. Toon teamleads en afdelingsbeheerders zonder toegang tot de bron uitsluitend operationele metadata. Geen taaktekst, chatlink, toolnamen of gebruikersidentiteit delen via die route. Bepaal team uit de organisatiegegevens. Geef geen toegang op basis van een browserfilter.
4. Het dashboard ververst alleen als het open is. Stop na navigatie. Houd planning, verouderde signalen, actieve workers en eindstatus apart. Schrijf ontbrekende events nooit als succes weg.
5. Test privégegevens, lege en dubbele events, beëindiging, meerdere beurten, geheugen en cron. Schakel terug door de nieuwe navigatie, de route en de optionele progress callback te verwijderen. De normale chat- en jobgegevens blijven bruikbaar.

## Uitbreiding
Voeg afzonderlijke adapters toe voor DeerFlow, PlainBoard en zelfstandig OpenCode. Activeer alleen gekoppelde engines. Behoud hun eigen rechten en dedupliceer gekoppelde runs. Migreer de leesprojectie bij schaalproblemen naar een geïndexeerd eventlog. Zie het technische ontwerp in SynthPulse Platform voor de integratiecontracten.

## 3D Office
De Office opent binnen Swarms en ververst met het dashboard om de twaalf seconden. Alle, Actief en Aandacht tellen alleen agents waarvoor de kijker taakdetails mag zien. Aandacht omvat wachten op toestemming, blokkades, uitval en verouderde signalen. Een room toont in het overzicht maximaal vier agents. Kies de ruimte voor de volledige groep, met acht agents per pagina. Klik op een regel voor de taak en de link naar bronchat of missiebord indien beschikbaar. Zonder WebGL blijft de takenlijst beschikbaar.

Hermes-specialisten en overdrachten gebruiken de doelbot uit de opdrachtwachtrij. Dezelfde opdrachtbeurt groepeert op de server via origin_stream. De API controleert toegang tot elk bovenliggend gesprek voordat de taaktekst wordt geladen. Generieke subagents tonen met ‘via’ het profiel van de delegerende bot als dat bekend is. De profielcatalogus van de kijker levert de naam en de lokale avatar. Zonder koppeling blijven alleen team of engine zichtbaar. Statuslabels en taakregels komen uit bestaande gegevens. De Office genereert geen modelverzoeken of nieuwe herinneringen.
