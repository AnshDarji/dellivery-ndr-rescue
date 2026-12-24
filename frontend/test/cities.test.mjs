// The filter and the sorting of the Cities page.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { cityChoices, matching, sampleWeek, sortCities } from '../src/cities.ts'

const slots = (asked, missed) => ({ morning: [asked, missed], afternoon: [0, 0], evening: [0, 0] })
const city = (name, pincode, orders, need, s) => ({ name, pincode, orders, second: 0, need, silent: 0, rescued: orders / 10, broken: 0, reasons: {}, slots: s })
const patna = city('Patna', '800001', 50, 2, slots(10, 8)), pune = city('Pune', '411001', 90, 0, slots(10, 1)), agra = city('Agra', '282001', 20, 1, slots(2, 0)), mumbai = city('Mumbai', '400001', 70, 0, slots(10, 2))
const all = [patna, pune, agra, mumbai], names = list => list.map(c => c.name).join(' ')

test('sorting, with the cities we cannot judge at the end', () => {
  assert.equal(names(sortCities(all, 'failed')), 'Pune Mumbai Patna Agra')
  assert.equal(names(sortCities(all, 'weak')), 'Patna Mumbai Pune Agra')
  assert.equal(names(sortCities(all, 'name')), 'Agra Mumbai Patna Pune')
  assert.equal(names(sortCities(all, 'something else')), names(all))
  assert.equal(names(all), 'Patna Pune Agra Mumbai')  // the list itself is not changed
})

test('several choices in one group mean "or", two groups mean "and"', () => {
  assert.equal(names(matching(all, {})), names(all))
  assert.equal(names(matching(all, { going: ['need'] })), 'Patna Agra')
  assert.equal(names(matching(all, { state: ['Maharashtra', 'Bihar'] })), 'Patna Pune Mumbai')
  assert.equal(names(matching(all, { going: ['need', 'reached'], state: ['Maharashtra', 'Bihar'] })), 'Patna Pune Mumbai')
  assert.equal(names(matching(all, { going: ['few'], state: ['Bihar'] })), '')
})

test('the number next to a choice is what it shows', () => {
  const { cities } = sampleWeek(), picked = { state: ['Bihar', 'Rajasthan'], going: [] }
  for (const group of cityChoices(cities, picked)) for (const choice of group.choices) assert.equal(matching(cities, { ...picked, [group.key]: [choice.value] }).length, choice.n, choice.label)
})
