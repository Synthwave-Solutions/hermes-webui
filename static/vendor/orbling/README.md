These local transparent PNGs were rendered from [Orbling by Timotej Kochjar](https://github.com/kochjar/orbling/tree/12efbab1db39218ce1d3d7187b4373bed6dbe9c0) at size 104, using the light theme and idle state. Each filename specifies kind and shape. See LICENSE.txt for MIT and Commons Clause terms.

The profile avatar endpoint uses api/orbling.py for bot profiles without an uploaded image. Each profile ID selects a stable render and hue. Keep the slot order in api/orbling.py fixed. Slots 5–7 use small-eyed variants with the original silhouettes. A custom upload takes precedence.

Personal assistants use the same generated avatar fallback as bots. Directory photos use a separate endpoint. The active speaker uses the original Orbling WebGL stage, actor and mood sequences in the live turn and bot strip. The PNG stays visible while shaders load, with reduced motion, and when rendering is unavailable. The adapter in static/orbling-live.js uses the form and hue supplied by api/orbling.py via the profile catalog. No network service is needed.

To rebuild engine.js from the revision above, copy src/orbling into engine-src, omit bubble, cloud, flat, glow, googly and snowball from engine/webgl/generated/index.ts, then bundle this entry with esbuild --bundle --format=esm --minify. Keep the license notice and copy orbling.css to engine.css.

```ts
export {mountCanvas} from './engine-src/engine/stage'
export {tintAt, tintHex} from './engine-src/engine/tint'
export {MOODS} from './engine-src/moods'
export {formOf,FRAME} from './engine-src/kinds'
```
