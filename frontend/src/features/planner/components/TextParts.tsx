import Box from '@mui/material/Box'
import type { TextPart } from '../utils/textParts'

export interface TextPartsProps {
  parts: readonly TextPart[]
}

const keep = { whiteSpace: 'nowrap' } as const

/** Renders text whose times, distances and durations never break in the middle. */
export function TextParts({ parts }: TextPartsProps) {
  return parts.map((part) =>
    typeof part === 'string' ? (
      part
    ) : (
      <Box component="span" key={part.keep} sx={keep}>
        {part.keep}
      </Box>
    ),
  )
}
