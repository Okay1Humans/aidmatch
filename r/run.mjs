// Runs check.R with webR, a build of R that works inside Node, so R does not need to be installed.
import { WebR } from 'webr';
import { readFileSync, writeFileSync } from 'node:fs';
const root = process.argv[2] ?? '..';
const webR = new WebR();
await webR.init();
for (const [from, to] of [['for_r_county', 'county'], ['for_r_links', 'links']])
  await webR.FS.writeFile(`/home/web_user/${to}.csv`, readFileSync(`${root}/data/cost/${from}.csv`));
const text = await webR.evalRString(readFileSync(`${root}/r/check.R`, 'utf8'));
const version = await webR.evalRString('R.version.string');
writeFileSync(`${root}/data/cost/r_check.txt`, `${version}\n${text}\n`);
console.log(version + '\n' + text);
webR.close();
process.exit(0);
