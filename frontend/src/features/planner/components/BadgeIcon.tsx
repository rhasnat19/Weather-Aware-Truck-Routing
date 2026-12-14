import SvgIcon from '@mui/material/SvgIcon'

export interface BadgeIconProps {
  kind: 'check' | 'warning'
}

const stroke = {
  fill: 'none',
  stroke: 'currentColor',
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
} as const

/** The route chip's tick and warning marks from the design, in currentColor. */
export function BadgeIcon({ kind }: BadgeIconProps) {
  return (
    <SvgIcon viewBox="0 0 14 14" fontSize="inherit" data-testid={`badge-${kind}`}>
      {kind === 'check' ? (
        <path d="M2.5 7.5l3 3 6-7" {...stroke} strokeWidth={2.2} />
      ) : (
        <>
          <path d="M7 1.8L13 12.2H1z" {...stroke} strokeWidth={1.8} />
          <path d="M7 5.6v3M7 10.4v.2" {...stroke} strokeWidth={1.8} />
        </>
      )}
    </SvgIcon>
  )
}
