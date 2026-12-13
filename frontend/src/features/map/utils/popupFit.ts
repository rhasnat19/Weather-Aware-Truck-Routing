export interface Box {
  left: number
  top: number
  right: number
  bottom: number
}

function along(start: number, end: number, min: number, max: number, margin: number): number {
  if (start < min + margin) return min + margin - start
  if (end > max - margin) return max - margin - end
  return 0
}

/** How far to move `inner` (x, y in pixels) so it sits inside `outer` with a margin; zero when it does. */
export function shiftInside(inner: Box, outer: Box, margin = 8): [number, number] {
  return [
    along(inner.left, inner.right, outer.left, outer.right, margin),
    along(inner.top, inner.bottom, outer.top, outer.bottom, margin),
  ]
}
