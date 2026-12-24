import { describe, expect, it } from 'vitest'
import { getVisibleDemoLocations } from './mapState'

const locations = [
  { region: 'Riau', id: 'a' },
  { region: 'West Kalimantan', id: 'b' },
]

describe('map demo visibility', () => {
  it('shows only matching demo locations when the demo layer is enabled', () => {
    expect(getVisibleDemoLocations(locations, true, 'Riau')).toEqual([{ region: 'Riau', id: 'a' }])
  })

  it('returns an empty collection when the demo layer is disabled', () => {
    expect(getVisibleDemoLocations(locations, false, 'All Indonesia')).toEqual([])
  })

  it('restores all demo locations for the reset region', () => {
    expect(getVisibleDemoLocations(locations, true, 'All Indonesia')).toEqual(locations)
  })
})
