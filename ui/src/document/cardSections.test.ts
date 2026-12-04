import { ALL_CARD_FIELDS, CARD_SECTIONS, unfilledFields } from './cardSections'
import { makeCard } from '@/test/fixtures/cards'

test('the sections hold every card field exactly once', () => {
  const listed = CARD_SECTIONS.flatMap((section) => section.fields)

  expect([...listed].sort()).toEqual(Object.keys(ALL_CARD_FIELDS).sort())
  expect(new Set(listed).size).toBe(listed.length)
})

test('unfilled fields come in the template order, unknown names dropped', () => {
  const card = makeCard('upload-000000000001', {
    fields: { unfilled: ['review_date', 'not_a_field', 'author'] },
  })

  expect(unfilledFields(card)).toEqual(['author', 'review_date'])
})
