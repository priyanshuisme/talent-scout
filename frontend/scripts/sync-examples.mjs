/**
 * Copy the sample briefs from ../samples (the repo's required deliverable) into src/examples,
 * where the UI serves them as pre-loaded "example results" (no API call, works while the server sleeps).
 * Only generated briefs are shipped, never raw job-board responses.
 *
 * Runs before `dev` and `build`. If ../samples is not available (e.g. a build that only sees
 * frontend/), the committed copies in src/examples are used as they are.
 */
import { copyFileSync, existsSync, mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const samples = join(root, '..', 'samples')
const out = join(root, 'src', 'examples')

if (!existsSync(samples)) {
  console.log('sync-examples: ../samples not found, keeping committed copies')
  process.exit(0)
}
mkdirSync(out, { recursive: true })
for (const run of ['clear_run', 'ambiguous_run']) {
  for (const file of ['brief.json', 'brief.md']) {
    copyFileSync(join(samples, run, file), join(out, `${run}.${file}`))
  }
}
console.log('sync-examples: copied samples/{clear_run,ambiguous_run}/brief.{json,md} -> src/examples/')
