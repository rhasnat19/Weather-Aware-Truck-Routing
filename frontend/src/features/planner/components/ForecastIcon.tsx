import SvgIcon from '@mui/material/SvgIcon'

export interface ForecastIconProps {
  kind: 'play' | 'pause' | 'expand' | 'close' | 'previous' | 'next'
}

const stroke = {
  fill: 'none',
  stroke: 'currentColor',
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
} as const

/** The forecast section's controls, drawn as in the design, in currentColor. */
export function ForecastIcon({ kind }: ForecastIconProps) {
  if (kind === 'play' || kind === 'pause') {
    return (
      <SvgIcon viewBox="0 0 14 14" sx={{ fontSize: 16 }}>
        {kind === 'play' ? (
          <path d="M4 1.5v11l9.5-5.5z" fill="currentColor" />
        ) : (
          <>
            <rect x="2" y="1.5" width="3.6" height="11" rx="1" fill="currentColor" />
            <rect x="8.4" y="1.5" width="3.6" height="11" rx="1" fill="currentColor" />
          </>
        )}
      </SvgIcon>
    )
  }
  return (
    <SvgIcon viewBox="0 0 16 16" sx={{ fontSize: 16 }}>
      {kind === 'expand' && (
        <path
          d="M9.5 2.5h4v4M13.5 2.5L9 7M6.5 13.5h-4v-4M2.5 13.5L7 9"
          {...stroke}
          strokeWidth={1.8}
        />
      )}
      {kind === 'close' && <path d="M3 3l10 10M13 3L3 13" {...stroke} strokeWidth={2} />}
      {kind === 'previous' && <path d="M10 3L5 8l5 5" {...stroke} strokeWidth={2.2} />}
      {kind === 'next' && <path d="M6 3l5 5-5 5" {...stroke} strokeWidth={2.2} />}
    </SvgIcon>
  )
}
