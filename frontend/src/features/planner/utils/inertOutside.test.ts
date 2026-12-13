import { afterEach, describe, expect, it } from 'vitest'
import { inertOutside } from './inertOutside'

function element(tag: string, id: string, ...children: HTMLElement[]): HTMLElement {
  const node = document.createElement(tag)
  node.id = id
  node.append(...children)
  return node
}

// body > header, main > section > (column > dialog), aside, scrim; plus an element already inert.
function page() {
  const dialog = element('div', 'dialog', element('button', 'close'))
  const scrim = element('div', 'scrim')
  const already = element('div', 'already')
  already.setAttribute('inert', '')
  document.body.append(
    element('header', 'header', element('button', 'edit')),
    element(
      'main',
      'main',
      element(
        'section',
        'section',
        element('div', 'column', dialog),
        element('aside', 'aside'),
        scrim,
      ),
    ),
    already,
  )
  return (id: string) => {
    const found = document.getElementById(id)
    if (!found) throw new Error(`No #${id}`)
    return found
  }
}

describe('inertOutside', () => {
  afterEach(() => {
    document.body.replaceChildren()
  })

  it('makes every branch outside the root inert, but not the root, its ancestors or kept elements', () => {
    const byId = page()

    inertOutside(byId('dialog'), [byId('scrim')])

    expect(byId('header')).toHaveAttribute('inert')
    expect(byId('aside')).toHaveAttribute('inert')
    for (const id of ['dialog', 'column', 'section', 'main', 'scrim']) {
      expect(byId(id)).not.toHaveAttribute('inert')
    }
  })

  it('undoes only what it changed', () => {
    const byId = page()

    inertOutside(byId('dialog'))()

    expect(byId('header')).not.toHaveAttribute('inert')
    expect(byId('aside')).not.toHaveAttribute('inert')
    expect(byId('already')).toHaveAttribute('inert')
  })
})
