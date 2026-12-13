import { Fragment } from 'react'
import Box from '@mui/material/Box'
import Link from '@mui/material/Link'
import Typography from '@mui/material/Typography'
import type { components } from '../../../api/schema'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import { safeExternalUrl } from '../utils/externalLink'

type Attribution = components['schemas']['Attribution']

export interface MapAttributionProps {
  attributions: Attribution[]
}

/** The data sources behind the plan, under the map (the basemap credits sit on the map itself). */
export function MapAttribution({ attributions }: MapAttributionProps) {
  if (attributions.length === 0) return null
  return (
    <Typography
      variant="caption"
      component="p"
      sx={{ color: 'text.secondary', width: '100%', maxWidth: 'var(--map-max, 100%)', mx: 'auto' }}
    >
      {attributions.map((attribution, index) => {
        const href = safeExternalUrl(attribution.url)
        return (
          <Fragment key={`${attribution.label}|${attribution.url}`}>
            {index > 0 && ' · '}
            {href ? (
              <Link
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                sx={{ color: 'text.label' }}
              >
                {attribution.label}
                <Box component="span" sx={visuallyHidden}>
                  {' (opens in a new tab)'}
                </Box>
              </Link>
            ) : (
              attribution.label
            )}
          </Fragment>
        )
      })}
    </Typography>
  )
}
