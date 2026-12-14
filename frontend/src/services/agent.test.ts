import { afterEach, expect, it } from 'vitest'
import { apiHeaders, setCredential } from './agent'

afterEach(() => setCredential(''))

it('sends bearer credentials only during an authenticated session', () => {
  expect(apiHeaders().Authorization).toBeUndefined()
  setCredential(' test ')
  expect(apiHeaders().Authorization).toBe('Bearer test')
  setCredential('')
  expect(apiHeaders().Authorization).toBeUndefined()
})
