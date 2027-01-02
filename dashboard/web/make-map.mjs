// Builds src/world.json from Natural Earth shapes. Run `npm run map` only to change the map.
import { createRequire } from 'node:module'
import { writeFileSync } from 'node:fs'
import { geoArea, geoContains, geoNaturalEarth1, geoPath } from 'd3-geo'
import { feature, merge } from 'topojson-client'

const require = createRequire(import.meta.url)
const iso = require('i18n-iso-countries')
const coarse = require('world-atlas/countries-110m.json')
const fine = require('world-atlas/countries-50m.json')
const ANTARCTICA = '010'
// Where the map draws the sensor, as longitude and latitude. This is AWS us-east-1, in Virginia.
const SENSOR = [-77.5, 39]

const width = 960
const shapes = coarse.objects.countries.geometries.filter(g => g.id !== ANTARCTICA)
const land = merge(coarse, shapes)
const projection = geoNaturalEarth1().fitWidth(width, land)
const path = geoPath(projection).digits(1)
const height = Math.ceil(path.bounds(land)[1][1])

// The land is a grid of hexagons. Each string is one row, and each 1 in it is land.
const cell = 9
const rowHeight = cell / Math.sqrt(3) * 1.5
const rows = []
for (let y = 5, odd = false; y < height; y += rowHeight, odd = !odd) {
  let row = ''
  for (let x = odd ? cell : cell / 2; x < width; x += cell) {
    const place = projection.invert([x, y])
    row += Math.abs(place[0]) <= 180 && geoContains(land, place) ? 1 : 0
  }
  rows.push(row)
}

const points = {}
for (const f of feature(fine, fine.objects.countries).features) {
  const code = iso.numericToAlpha2(f.id) ?? (f.properties.name === 'Kosovo' ? 'XK' : null)
  if (!code || f.id === ANTARCTICA) continue
  // Use the largest landmass, so France isn't pulled toward French Guiana.
  const parts = f.geometry.type === 'MultiPolygon' ? f.geometry.coordinates : [f.geometry.coordinates]
  const biggest = parts.map(coordinates => ({ type: 'Polygon', coordinates })).sort((a, b) => geoArea(b) - geoArea(a))[0]
  points[code] = path.centroid(biggest).map(n => Math.round(n))
}
writeFileSync('src/world.json', JSON.stringify({ width, height, cell, rows, sensor: projection(SENSOR).map(Math.round), points }))
console.log(`${Object.keys(points).length} countries, height ${height}`)
