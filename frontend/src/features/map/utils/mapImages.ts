/** Raw RGBA pixels in the shape `map.addImage` accepts. */
export interface PixelImage {
  width: number
  height: number
  data: Uint8Array
}

/** Stands in for sprite images the basemap asks for but does not ship, such as `circle-11`. */
export function transparentPixel(): PixelImage {
  return { width: 1, height: 1, data: new Uint8Array(4) }
}

function rgb(hex: string): [number, number, number] {
  const match = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex)
  if (!match) throw new Error(`Expected a #rrggbb colour, got ${hex}`)
  return [
    Number.parseInt(match[1] ?? '0', 16),
    Number.parseInt(match[2] ?? '0', 16),
    Number.parseInt(match[3] ?? '0', 16),
  ]
}

const clamp01 = (value: number) => Math.min(1, Math.max(0, value))

export interface DashedRingOptions {
  /** Outer diameter in CSS pixels. */
  diameter: number
  /** Ring width in CSS pixels. */
  stroke: number
  dashes: number
  ringColor: string
  fillColor: string
  pixelRatio: number
}

/** A disc with a dashed ring, drawn pixel by pixel: circle layers cannot dash a stroke. */
export function dashedRingImage({
  diameter,
  stroke,
  dashes,
  ringColor,
  fillColor,
  pixelRatio,
}: DashedRingOptions): PixelImage {
  const size = Math.ceil(diameter * pixelRatio)
  const outer = size / 2
  const inner = outer - stroke * pixelRatio
  const ring = rgb(ringColor)
  const fill = rgb(fillColor)
  const data = new Uint8Array(size * size * 4)

  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const dx = x + 0.5 - outer
      const dy = y + 0.5 - outer
      const distance = Math.hypot(dx, dy)
      const coverage = clamp01(outer - distance + 0.5)
      if (coverage === 0) continue
      const turn = (Math.atan2(dy, dx) + Math.PI) / (2 * Math.PI)
      const dashOn = Math.floor(turn * dashes * 2) % 2 === 0
      const ringShare = dashOn ? clamp01(distance - inner + 0.5) : 0
      const offset = (y * size + x) * 4
      for (let channel = 0; channel < 3; channel += 1) {
        const ringValue = ring[channel] ?? 0
        const fillValue = fill[channel] ?? 0
        data[offset + channel] = Math.round(ringValue * ringShare + fillValue * (1 - ringShare))
      }
      data[offset + 3] = Math.round(coverage * 255)
    }
  }
  return { width: size, height: size, data }
}
