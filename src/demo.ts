export function filterDemoLocations<T extends { region: string }>(locations: readonly T[], region: string): T[] {
  if (region === 'All Indonesia') return [...locations]
  return locations.filter((location) => location.region === region)
}
