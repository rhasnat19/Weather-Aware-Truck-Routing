/** A run of text; a `keep` part (a time, a distance, a duration) never breaks across lines. */
export type TextPart = string | { keep: string }

/** `Mon · 293 mi · 4 h 39 m`, breaking only after a dot, so no line starts with one. */
export function dotted(values: readonly string[]): TextPart[] {
  return values.flatMap((value, index) => {
    const last = index === values.length - 1
    return last ? [{ keep: value }] : [{ keep: `${value} ·` }, ' ']
  })
}
