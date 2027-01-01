---
name: swarm-start
description: Start a SynthPulse swarm from a normal chat or scheduled job to accomplish one goal with parallel workers. Trigger on “start een swarm”, “zet een agentteam op dit doel”, “werk met subagents”, “run a swarm”, or /swarm-start.
---
# Een swarm uitvoeren

Neem de opdracht na de aanroep als doel. Bij een gewone vraag over swarms alleen uitleg geven. Start geen nieuwe groep als de gebruiker om status of bijsturing van een bestaande groep vraagt.

Bij een achtergrondmissie, geneste teams, live bijsturing, een goedkeuringsstand, een limiet, OpenCode of DeerFlow laad je eerst de skill `swarm-mission` en volg je dat pad. Bewaar alle ingestelde limieten en de goedkeuringsstand. Start geen tweede groep agents naast die missie.

1. Bepaal het eindresultaat, de controle op kwaliteit en de grenzen van de opdracht. Gebruik de huidige identiteit, projectruimte en beschikbare persoonlijke of projectherinneringen. Zoek zo nodig via de toegestane geheugentools. Deel per taak alleen relevante, toegestane feiten en bronverwijzingen.
2. Bekijk de beschikbare skills en tools, inclusief toegestane MCP-koppelingen. Lees toepasselijke skills met skill_view. Splits het doel in twee of drie onafhankelijke deeltaken met een concrete vraag en bewijs van voltooiing. Gebruik één schrijver per bestand of externe actie. Laat bij een ondeelbare taak een tweede agent onafhankelijk toetsen.
3. Roep daadwerkelijk delegate_task aan met één tasks-lijst. Geef elke worker een korte herkenbare goal van minimaal tien tekens zonder geheimen en afzonderlijke context met benodigde feiten, skills, rechten en verwacht resultaat. Laat workers hun toepasselijke skills laden. Vraag geen bredere rechten. Als de omgeving een andere native subagentfunctie heeft gebruik die met dezelfde grenzen. Als delegatie ontbreekt meld dat expliciet.
4. Houd hoofdagenttaken bij de hoofdagent. Gebruik daar beschikbare geheugen-, planning-, communicatie- en andere niet-delegeerbare tools voor toegestane stappen. Geef nooit sleutels door. Een opdracht om te onderzoeken geeft geen toestemming om extern te versturen. Als een tool ontbreekt, vermeld welke controle of actie geblokkeerd is.
5. Meld echte taaknamen en de ontvangen status. In interactieve Hermes-chat komen achtergrondresultaten later binnen. Start geen duplicaten. Een geplande uitvoering wacht op alle vereiste resultaten en rapporteert ontbrekende rechten in de jobuitvoer. Maak geen herhalende taak vanuit een job.
6. Verifieer de resultaten en combineer ze tot één oplevering. Maak gedeeltelijke mislukkingen en onbewezen claims zichtbaar. Sla uitsluitend duurzame, geverifieerde kennis op via de bestaande geheugenregels van de eigenaar. Geen opslag van ruwe agentgesprekken of vertrouwelijke context van een ander team.
