# Interactive boards for SynthPulse

The WebUI serves the compiled assets under `static/vendor/synthpulse-visuals`. A regular installation needs no Node process to draw boards. The browser only loads the renderer when a board comes into view or a Studio section is expanded.

## Using boards

Use a `genui` JSON fence for a board. The chat accepts a title and an array of typed blocks. A `visualize` fence takes a title and steps with titles and optional text. An `archify` fence takes a workflow v2 document. The chat keeps checkbox indices in the current tab for the same signed-in account, session, location and content. Selecting a follow-up offers a draft for review.

Studio displays quick scan solutions, bottlenecks, current and proposed process steps, backlog priorities and roadmap periods from the visible projection. Search and sorting in the viewer leave the source data unchanged.

## Runtime boundaries

The renderer runs in a scripts-only iframe. It uses the local Hermes GenUI block reader and React components, Archify workflow validator, Mostra Flow and Visualize timeline. The build adapts UTF-8 length checks to the browser and checklist changes to tab storage. The frame receives JSON and cannot read the parent document or make network requests for data.

The separate Mostra MCP server can run over stdio with `mostra mcp --embedded`. A local-only installation needs an offline runtime, a dedicated workspace and loopback access. The browser renderer works independently of the MCP server. Access to the VPS's loopback address is required to open standalone Mostra links. Do not copy capability links into public pages.

## Rebuilding

Use Node 24 and run `npm ci --ignore-scripts` in this directory. The input directory should contain clean clones of [Hermes GenUI](https://github.com/sagarmainkar/hermes-genui) in `hermes-genui`, [Archify](https://github.com/tt-a1i/archify) in `archify`, [Visualize](https://github.com/Aaryan1524/Visualize) in `Visualize` and [Mostra](https://github.com/mostra-dev/mostra) in `mostra`. Check out the exact revisions listed in `build.mjs`.

Run `node build.mjs /path/to/inputs` and check the bundled notices. From the repository root run `node tests/visual_boards_behavior.cjs` with Playwright, then `./scripts/test.sh tests/test_interactive_ui.py tests/test_interactive_kits.py tests/test_studio.py tests/test_studio_library.py`.
