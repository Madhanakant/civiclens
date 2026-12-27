import { describe, expect, it } from 'vitest'
import { CATEGORIES, pretty } from './api'

describe('labels', () => {
  it('formats categories and statuses', () => {
    expect(pretty('water_leakage')).toBe('Water leakage')
    expect(pretty('in_progress')).toBe('In progress')
  })
  it('gives every category a distinct marker letter', () => {
    const codes = Object.values(CATEGORIES).map((c) => c.code)
    expect(new Set(codes).size).toBe(codes.length)
  })
})
