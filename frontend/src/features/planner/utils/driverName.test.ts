import { describe, expect, it } from 'vitest'
import { firstName, initials } from './driverName'

describe('driver name', () => {
  it('takes the first name and up to two initials', () => {
    expect(firstName('  Jordan   Rivera ')).toBe('Jordan')
    expect(initials('jordan rivera lee')).toBe('JR')
  })

  it('gives empty strings when no name was given', () => {
    expect(firstName('   ')).toBe('')
    expect(initials('')).toBe('')
  })
})
