import {readFileSync} from 'node:fs'
import {parseRobots, isAllowed, mentionsAgent} from './open-seo/robots.ts'

const {raw, agents, paths} = JSON.parse(readFileSync(0, 'utf8'))
const parsed = parseRobots(raw)
const directives = parsed.groups.flatMap(g => g.rules)
const out = {
    runtime: process.version,
    groups: parsed.groups.map(g => g.agents),
    sitemaps: parsed.sitemaps,
    rules: directives.length,
    uniqueRules: new Set(directives.map(x => JSON.stringify(x))).size,
    mentions: Object.fromEntries(agents.map(a => [a, mentionsAgent(parsed,a)])),
    allowed: paths.map(p => Object.fromEntries(agents.map(a => [a, isAllowed(parsed,a,p)])))
}
process.stdout.write(JSON.stringify(out))
