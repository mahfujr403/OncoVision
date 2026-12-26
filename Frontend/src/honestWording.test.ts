import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8')

const pages = [...readdirSync(new URL('.', import.meta.url), { recursive: true, encoding: 'utf8' })]
  .filter((name) => /\.tsx?$/.test(name) && !name.includes('.test.'))

const BANNED: [string, RegExp][] = [
  ['speed that was not measured', /sub-second|milliseconds|high-throughput/i],
  ['models running at the same time (they run one after another)', /in parallel|parallel runtime|synchronized/i],
  ['six models (there are three)', /\bsix\b|\b6 models/i],
  ['whole slide images (only JPEG, PNG and TIFF tiles work)', /\bWSI\b|whole.slide/i],
  ['calibrated confidence (nothing is calibrated)', /calibrated/i],
  ['clinical use', /decision.support|oncological (practice|screening)/i],
  ['a protocol or evidence that does not exist', /protocol \d|reproducible evidence/i],
  ['peer review of the chat texts', /peer-reviewed/i],
  ['a clinical tool (it is a research prototype)', /clinical (intelligence|knowledge|assistant|summary|findings|interpretation|inference|cases|inquiry)|tumor board|patient EHR/i],
]

for (const [claim, words] of BANNED) {
  test(`the site does not claim ${claim}`, () => {
    assert.deepEqual(pages.filter((name) => words.test(read(`./${name}`))), [])
  })
}

test('the limits shown on the upload page are the limits of the server', () => {
  const settings = read('../../backend/app/core/settings.py')
  const limit = Number(settings.match(/MAX_UPLOAD_SIZE: int = (\d+) \* 1024 \* 1024/)?.[1])
  const smallest = settings.match(/IMAGE_MIN_RESOLUTION: int = (\d+)/)?.[1]
  const largest = settings.match(/IMAGE_MAX_RESOLUTION: int = (\d+)/)?.[1]

  assert.match(read('./constants/app.ts'), new RegExp(`MAX_IMAGE_SIZE_MB = ${limit}\\b`))
  const shown = read('./features/prediction/constants.ts')
  assert.match(shown, /value: `\$\{MAX_IMAGE_SIZE_MB\} MB`/)
  assert.match(shown, new RegExp(`'${smallest} × ${smallest} px'`))
  assert.match(shown, new RegExp(`'${largest} × ${largest} px'`))
})

test('the chat box shows no fixed label about the state of the server', () => {
  assert.doesNotMatch(read('./features/chat/components/ChatInput.tsx'), /Active|bg-success/)
})

for (const file of ['README.md', 'backend/README.md', 'Frontend/README.md']) {
  test(`${file} gives no accuracy figure and does not sell the project as a clinical product`, () => {
    const text = read(`../../${file}`)
    assert.doesNotMatch(text, /\b99\.\d+ ?%|\b100% (test )?accuracy/i)
    assert.doesNotMatch(text, /enterprise|medical-grade|clinical (assistant|knowledge|summar|intelligence|report)|for clinicians|lets clinicians/i)
    assert.match(text, /not clinically validated/i)
  })
}
