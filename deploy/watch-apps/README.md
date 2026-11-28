# Horlogeweergave voor eigen apps

De installatie werkt op de bestaande HTML, JavaScript of CSS van de geselecteerde app. Op een rond of klein vierkant aanraakscherm geeft het menu toegang tot de oorspronkelijke navigatie, invoervelden en secties. De knoppen voor transacties en goedkeuringen blijven in de app. Een beheerder kan de weergave met `?watch=1` testen en met `?watch=0` de gewone pagina openen.

Zet `native.py`, `watch.css` en `watch.js` naast het lokale `native.json` in `~/.local/share/synthpulse-watch-apps`. Het manifest is een lijst van expliciete appbestanden. Elke regel bevat `name`, `kind` en `file`. Gebruik voor HTML zo nodig `assets` en `url` voor de bestaande statische map en het publieke scriptpad. Voor een bestaand script of stylesheet gebruik je `mode` met `js` of `css`. De optionele waarde `container` wijst naar de lokale appcontainer. Gebruik bij een alleen-lezen image de bestaande deployprocedure met een alleen-lezen frontendmount.

Met `python3 native.py native.json` worden alleen gewijzigde bestanden geschreven. De bijgeleverde systemd-gebruikertimer kan de aanpassingen na een update herstellen. Een app die zijn HTML bij het opstarten in geheugen houdt heeft een herstart nodig nadat de HTML is bijgewerkt.
