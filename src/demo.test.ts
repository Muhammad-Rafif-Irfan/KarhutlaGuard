import { describe, expect, it } from 'vitest'
import { filterDemoLocations } from './demo'

const locations = [
  { region: 'Riau', id: 'a' },
  { region: 'West Kalimantan', id: 'b' },
]

describe('demo location filter', () => {
  it('keeps every fixture location for the national view', () => {
    expect(filterDemoLocations(locations, 'All Indonesia')).toEqual(locations)
  })

  it('returns only the selected region', () => {
    expect(filterDemoLocations(locations, 'Riau')).toEqual([{ region: 'Riau', id: 'a' }])
  })
})
