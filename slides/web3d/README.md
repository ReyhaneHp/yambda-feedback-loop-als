# 3D web deck (HTML + Three.js)

Open `Yambda_3D_Presentation.html` in Chrome or Edge. It is one self-contained file: no internet, server or install needed.

13 main slides (same order as `../Yambda_Final_Presentation_FA.pptx`) and 18 backup slides for Q&A.
47,800 beads stay on stage for the whole talk (on slide 7 each one is ~1,000 events): green = organic, pink = rec.
Palette: `#011627` `#FF3366` `#2EC4B6` `#F6F7F8` `#20A4F3`, set in `src/style.css` (`:root`) and `src/engine.js` (`COL`).
The bar at the bottom has buttons for previous, next, index, notes, sound, calm motion and full screen.

| Key | Action |
|---|---|
| `→` `Space` `PageDown` | next slide or step |
| `←` `PageUp` | previous |
| `S` | presenter window: compact teleprompter notes, 5m/10m timer, font size (`+`/`-`), compact mode |
| `D` | toggle per-slide deep-dive & Q&A drawer inside the presenter window (slides 8–13) |
| `G` | index, including the backup slides |
| `F` | full screen |
| number + `Enter` | jump to a slide |
| `R` | replay the Spark race (slide 11) |
| `M` | calm the background motion |
| `A` | sound on / off (off at start) |
| mouse drag | rotate the scene |

Things to click: the question mark (2), the tip of the arrow, by dragging (3), any column (4), the four stations (5),
the three shapes (6), λ buttons and chart points (10), the chip (11). Hovering shows details on most slides.

## Editing

Text and notes: `src/slides.js`. 3D scenes: `src/scenes.js`. Bead shapes: `src/icons.js`. Sound: `src/audio.js`. Numbers of slide 10: `src/data.js`. Look: `src/style.css`.

```bash
npm install
npm run build
```
