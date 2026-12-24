import { filterDemoLocations } from './demo'

export function getVisibleDemoLocations<T extends { region: string }>(locations: readonly T[], enabled: boolean, region: string): T[] {
  return enabled ? filterDemoLocations(locations, region) : []
}
