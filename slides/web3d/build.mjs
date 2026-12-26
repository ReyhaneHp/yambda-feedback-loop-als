// Bundles src/ into one self-contained HTML file (Three.js, fonts and data included; works offline from file://).
import { build } from 'esbuild';
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), src = join(here, 'src');
const nodePaths = process.env.NODE_PATH ? [process.env.NODE_PATH] : [];
const opt = { bundle: true, minify: true, write: false, charset: 'utf8', nodePaths, legalComments: 'none' };

const js = await build({ ...opt, entryPoints: [join(src, 'main.js')], format: 'iife', target: 'es2022' });
const css = await build({
  ...opt, entryPoints: [join(src, 'style.css')], loader: { '.woff2': 'dataurl', '.woff': 'empty' },
});
const html = readFileSync(join(src, 'index.html'), 'utf8')
  .replace('/*CSS*/', () => css.outputFiles[0].text)
  .replace('/*JS*/', () => js.outputFiles[0].text.replaceAll('</script', '<\\/script'));
const out = join(here, 'Yambda_3D_Presentation.html');
writeFileSync(out, html);
console.log(`wrote ${out} (${(html.length / 1024).toFixed(0)} KB)`);
