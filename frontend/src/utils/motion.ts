import { keyframes } from '@mui/material/styles'
import { theme } from '../theme'

const { duration, easing } = theme.transitions

/** The gap between items that enter one after another. */
export const STAGGER_MS = 60

// `from` only, so each ends on the resting look; the global reduced-motion rule then shows that at once.
const fadeRise = keyframes`
  from {
    opacity: 0;
    transform: translateY(8px);
  }
`
// Opacity only, for whole screens: a transform there would add scrollable overflow and flash a scrollbar.
const fade = keyframes`
  from {
    opacity: 0;
  }
`

interface EnterOptions {
  motion?: 'rise' | 'fade'
  delayMs?: number
  speed?: 'shorter' | 'short'
}

/** `sx` that brings an element in once, on mount; `backwards` holds it hidden through the delay and nothing after. */
export function enter({ motion = 'rise', delayMs = 0, speed = 'short' }: EnterOptions = {}): {
  animation: string
} {
  const name = motion === 'rise' ? fadeRise : fade
  return { animation: `${name} ${duration[speed]}ms ${easing.easeOut} ${delayMs}ms backwards` }
}
