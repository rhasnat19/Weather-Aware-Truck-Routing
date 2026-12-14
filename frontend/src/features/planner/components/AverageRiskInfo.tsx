import { useState } from 'react'
import Box from '@mui/material/Box'
import ClickAwayListener from '@mui/material/ClickAwayListener'
import IconButton from '@mui/material/IconButton'
import Stack from '@mui/material/Stack'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'
import { RISK_LEVELS, riskDisplay } from '../../../utils/riskDisplay'
import { InfoIcon } from './InfoIcon'

/** The drawn button's width and height in px; the card widens its tap area to 44 px. */
export const INFO_BUTTON_SIZE = 28
/** The clear space in px between the button's edge and its icon. */
export const INFO_BUTTON_INSET = 5

// A risk level's index is its value on the 0–4 scale.
const SCALE = RISK_LEVELS.map((level) => riskDisplay(level))

export interface AverageRiskInfoProps {
  /** The route's letter, so each card's ⓘ has its own name. */
  routeId: string
}

/** The ⓘ beside a card's average risk: hover, keyboard focus or a tap explains the 0–4 scale. */
export function AverageRiskInfo({ routeId }: AverageRiskInfoProps) {
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  return (
    <ClickAwayListener onClickAway={close}>
      <Box component="span" sx={{ display: 'inline-flex' }}>
        <Tooltip
          describeChild
          open={open}
          onOpen={() => setOpen(true)}
          onClose={close}
          // A tap toggles it instead; MUI's touch listener would close it 1.5 s after the finger lifts.
          disableTouchListener
          placement="top-end"
          title={<AverageRiskScale />}
          slotProps={{ tooltip: { sx: { p: 1.5 } } }}
        >
          <IconButton
            aria-label={`What average risk means for Route ${routeId}`}
            onClick={() => setOpen((wasOpen) => !wasOpen)}
            sx={{
              width: INFO_BUTTON_SIZE,
              height: INFO_BUTTON_SIZE,
              p: 0,
              fontSize: INFO_BUTTON_SIZE - 2 * INFO_BUTTON_INSET,
              color: 'text.secondary',
              '@media (hover: hover)': { '&:hover': { color: 'text.heading' } },
            }}
          >
            <InfoIcon />
          </IconButton>
        </Tooltip>
      </Box>
    </ClickAwayListener>
  )
}

function AverageRiskScale() {
  return (
    <Stack sx={{ gap: 1 }}>
      <Typography variant="subtitle2" component="p" sx={{ color: 'text.heading' }}>
        Average risk, 0 to 4
      </Typography>
      <Stack component="ul" sx={{ listStyle: 'none', m: 0, p: 0, gap: 0.5 }}>
        {SCALE.map((display) => (
          <Box
            component="li"
            key={display.label}
            sx={{ display: 'flex', alignItems: 'center', gap: 1 }}
          >
            <Box
              component="span"
              aria-hidden="true"
              sx={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                flex: 'none',
                bgcolor: display.fill,
              }}
            />
            <Box component="span" sx={{ fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>
              {display.index}
            </Box>{' '}
            {display.label}
          </Box>
        ))}
      </Stack>
      <Typography variant="caption" component="p">
        Each mile counts its checkpoint’s level; this is the average over the route’s miles that
        have a forecast, so 0.06 means almost every forecast mile is Low.
      </Typography>
      <Typography variant="caption" component="p" sx={{ color: 'text.secondary' }}>
        It only decides between routes that tie on No Travel, Severe and High miles.
      </Typography>
    </Stack>
  )
}
