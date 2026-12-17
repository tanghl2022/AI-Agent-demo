import {it,expect} from 'vitest'
import {windowMs,stamp,tokenText} from './activity'
it('uses Beijing calendar days independently of browser timezone',()=>{
  const now=Date.parse('2026-12-16T16:01:00Z')
  expect(stamp(windowMs(2,'','',now)[0])).toBe('2026-12-17 00:00:00.000')
  expect(windowMs(3,'','',now)).toEqual(windowMs(6,'2026-12-16T00:00','2026-12-17T00:00'))
})
it('distinguishes unavailable usage from zero token usage',()=>{
  const r={calls:1,input:0,output:0,missing:0}
  expect(tokenText(r)).toBe('0')
  expect(tokenText({...r,missing:1})).toBe('未知')
  expect(tokenText({...r,calls:0})).toBe('—')
})
