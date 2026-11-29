import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { globSync } from 'glob'
import { describe, expect, it } from 'vitest'

const ROOT = resolve(__dirname, '..')
const NUMERIC_ARRAY_RE = /\[\s*\d+(\.\d+)?\s*,\s*\d+(\.\d+)?\s*,\s*\d+/

describe('No hardcoded numeric data arrays in UI components or pages', () => {
  const files = globSync('src/{components,pages}/**/*.{ts,tsx}', { cwd: ROOT })

  it('discovers UI source files to scan', () => {
    expect(files.length).toBeGreaterThan(0)
  })

  for (const file of files) {
    it(`${file} contains no hardcoded numeric data array literals`, () => {
      const content = readFileSync(resolve(ROOT, file), 'utf-8')
      expect(NUMERIC_ARRAY_RE.test(content)).toBe(false)
    })
  }
})
