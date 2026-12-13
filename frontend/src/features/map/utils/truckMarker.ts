const SVG_NS = 'http://www.w3.org/2000/svg'

export const TRUCK_MARKER_CLASS = 'truck-marker'

/** The design's white disc with the truck glyph; colours come from the map container's styles. */
export function createTruckElement(): HTMLElement {
  const element = document.createElement('div')
  element.className = TRUCK_MARKER_CLASS
  // The conditions card says where the truck is; the marker itself is decoration.
  element.setAttribute('aria-hidden', 'true')

  const svg = document.createElementNS(SVG_NS, 'svg')
  svg.setAttribute('width', '16')
  svg.setAttribute('height', '12')
  svg.setAttribute('viewBox', '0 0 16 12')

  const box = document.createElementNS(SVG_NS, 'rect')
  for (const [name, value] of Object.entries({
    x: '0',
    y: '1',
    width: '9',
    height: '8',
    rx: '1',
  })) {
    box.setAttribute(name, value)
  }
  box.dataset.part = 'box'

  const cab = document.createElementNS(SVG_NS, 'path')
  cab.setAttribute('d', 'M10 3h3l3 3v3h-6z')
  cab.dataset.part = 'cab'

  svg.append(box, cab)
  element.append(svg)
  return element
}
