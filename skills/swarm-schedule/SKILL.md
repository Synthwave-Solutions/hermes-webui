---
name: swarm-schedule
description: Schedule or update a recurring SynthPulse swarm from chat, for example “plan elke ochtend een swarm”, “scheduled swarm job” or /swarm-schedule. Use for scheduling, not immediate execution.
---
# Een swarm plannen

Controleer eerst of de gebruiker een planning wil maken of wijzigen. Geef bij een voorbeeldvraag alleen uitleg. Gebruik cronjob_manage met action="now" en action="list" vóór het plannen. Controleer het actieve profiel apart. De lijst bewijst geen boteigenaarschap. Controleer bestaande jobs op hetzelfde doel, eigenaar en tijdstip om duplicaten te voorkomen. Wijzig alleen de bedoelde job.

Leg het gevraagde doel, eindresultaat, planning, tijdzone, machtigingen en bestemming vast. Vraag alleen ontbrekende essentiële informatie. Gebruik bij ontbrekende verzendopdracht expliciet deliver="local". Bij een achtergrondmissie, geneste teams, live bijsturing, goedkeuringsstand, limiet, OpenCode of DeerFlow gebruik je de skill `swarm-mission` met de volledige specificatie, inclusief de gekozen limieten, approval_mode en rechten voor elke uitvoering. Bij Bypass en Eerst het plan wacht elke geplande missie op startakkoord in Swarms. Controleer de skill en het profiel. Gebruik voor zo’n missie uitsluitend deze missieroute. Voor een gewone korte swarm controleer je dat swarm-start en delegatie beschikbaar zijn voor het gekozen profiel. Maak een agentjob met skills ["swarm-start"] plus eventuele aangevraagde domeinskills. Gebruik een zelfstandige prompt die begint met "Start een swarm met dit doel" en de deeltaakgrenzen, bronnen en vereiste controles bevat. Geen sleutels of privéchatgeschiedenis kopiëren. Gebruik de bestaande planning en identiteitscontroles. Geen tweede planner in een andere engine aanmaken.

Lees de opgeslagen job terug. Controleer job-ID, skills, volgende start, bot en bestemming. Meld bij weigering of ontbrekende skills de concrete beperking. Onderscheid een opgeslagen planning van een geslaagde uitvoering. Voer geen extra proefrun uit tenzij gevraagd.
