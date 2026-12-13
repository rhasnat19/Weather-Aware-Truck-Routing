import { useId } from 'react'
import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { formatLoad } from '../../../utils/format'
import { RISK_LEGEND, type RiskDisplay } from '../../../utils/riskDisplay'

export interface RiskLegendProps {
  loadWeightLb: number
  /** `list` beside the map; `inline` in the side panel. */
  variant?: 'list' | 'inline'
}

function swatchSx(display: RiskDisplay, size: number) {
  return {
    width: size,
    height: size,
    flex: 'none',
    borderRadius: size > 14 ? '5px' : '4px',
    bgcolor: display.fill,
    border: `${display.borderStyle === 'dashed' ? 1.5 : 1}px ${display.borderStyle} ${display.borderColor}`,
  }
}

/** The five levels plus "No forecast", each with its label, and what the heat cells mean. */
export function RiskLegend({ loadWeightLb, variant = 'list' }: RiskLegendProps) {
  const titleId = useId()
  if (variant === 'inline') {
    return (
      <Box
        component="ul"
        aria-label="Risk levels"
        sx={{
          listStyle: 'none',
          m: 0,
          mx: 'auto',
          p: 0,
          width: '100%',
          maxWidth: 'var(--map-max, 100%)',
          display: 'flex',
          flexWrap: 'wrap',
          rowGap: 1,
          columnGap: 2,
        }}
      >
        {RISK_LEGEND.map((display) => (
          <Box
            component="li"
            key={display.label}
            sx={{
              display: 'flex',
              alignItems: 'center',
              gap: 1,
              typography: 'note',
              color: 'text.label',
            }}
          >
            <Box aria-hidden="true" sx={swatchSx(display, 14)} />
            {display.label}
          </Box>
        ))}
      </Box>
    )
  }
  return (
    <Stack sx={{ gap: 1.25 }}>
      <Typography id={titleId} variant="h4" component="h3" sx={{ color: 'text.heading' }}>
        Risk level
      </Typography>
      <Stack
        component="ul"
        aria-labelledby={titleId}
        sx={{ listStyle: 'none', m: 0, p: 0, gap: 1.25 }}
      >
        {RISK_LEGEND.map((display) => (
          <Box
            component="li"
            key={display.label}
            sx={{ display: 'flex', alignItems: 'center', gap: 1.25, typography: 'body2' }}
          >
            <Box aria-hidden="true" sx={swatchSx(display, 18)} />
            {display.label}
          </Box>
        ))}
      </Stack>
      <Typography variant="note" sx={{ color: 'text.secondary' }}>
        {`Shaded cells are the forecast at the hour shown, judged for a ${formatLoad(loadWeightLb)} lb load. Low is left clear; grey means no forecast.`}
      </Typography>
    </Stack>
  )
}
