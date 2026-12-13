import SvgIcon, { type SvgIconProps } from '@mui/material/SvgIcon'

export interface TripIconProps {
  kind: 'person' | 'origin' | 'destination' | 'load' | 'arrow'
  fontSize?: SvgIconProps['fontSize']
}

const stroke = {
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.8,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
} as const

/** The design's line icons, drawn in currentColor. */
export function TripIcon({ kind, fontSize = 'small' }: TripIconProps) {
  return (
    <SvgIcon viewBox="0 0 20 20" fontSize={fontSize}>
      {kind === 'person' && (
        <>
          <circle cx="10" cy="7" r="3.5" {...stroke} />
          <path d="M3.5 17c1-3.4 3.6-5 6.5-5s5.5 1.6 6.5 5" {...stroke} />
        </>
      )}
      {kind === 'origin' && (
        <>
          <circle cx="10" cy="10" r="6.5" {...stroke} />
          <circle cx="10" cy="10" r="2.5" fill="currentColor" />
        </>
      )}
      {kind === 'destination' && (
        <>
          <path d="M10 18s-5.5-5.2-5.5-9.5a5.5 5.5 0 0 1 11 0C15.5 12.8 10 18 10 18z" {...stroke} />
          <circle cx="10" cy="8.5" r="2" fill="currentColor" />
        </>
      )}
      {kind === 'load' && (
        <>
          <path d="M6 7h8l2.5 10h-13z" {...stroke} />
          <circle cx="10" cy="4.5" r="2" {...stroke} />
        </>
      )}
      {kind === 'arrow' && <path d="M4 10h12M11 5l5 5-5 5" {...stroke} strokeWidth={2.4} />}
    </SvgIcon>
  )
}
