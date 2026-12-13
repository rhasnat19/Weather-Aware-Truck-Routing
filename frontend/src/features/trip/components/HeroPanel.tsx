import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import type { Theme } from '@mui/material/styles'
import { Brand } from '../../../components/Brand'
import { HERO_BAND, HERO_BAND_MAX_SPACING, SIDE_BY_SIDE_MIN_WIDTH } from '../utils/setupLayout'
import { HeroIllustration } from './HeroIllustration'

const sideBySide = (theme: Theme) => theme.breakpoints.up(SIDE_BY_SIDE_MIN_WIDTH)
const bandPercent = (HERO_BAND.height / HERO_BAND.width) * 100

/** Side by side: the tall scene behind the text. Stacked: the text on plain sky, the truck in a strip below. */
export function HeroPanel() {
  return (
    <Box
      component="section"
      aria-label="Weather-Aware Truck Routing"
      sx={(theme) => ({
        flex: 'none',
        minWidth: 0,
        position: 'relative',
        overflow: 'hidden',
        bgcolor: 'hero.main',
        display: 'flex',
        flexDirection: 'column',
        [sideBySide(theme)]: { flex: '1 1 620px', minHeight: 560 },
      })}
    >
      <Box
        sx={(theme) => ({
          display: 'none',
          [sideBySide(theme)]: { display: 'block', position: 'absolute', inset: 0 },
        })}
      >
        <HeroIllustration variant="full" />
      </Box>
      <Stack
        sx={{
          position: 'relative',
          px: { xs: 3, sm: 6 },
          py: { xs: 4, sm: 5 },
          gap: 4,
          maxWidth: 560,
        }}
      >
        <Brand size="large" />
        <Typography
          variant="hero"
          sx={{ color: 'text.heading', maxWidth: '9.5em', textWrap: 'balance' }}
        >
          Every mile, checked against the weather you will actually drive into.
        </Typography>
      </Stack>
      <Box
        sx={(theme) => ({
          height: `min(${bandPercent}vw, ${theme.spacing(HERO_BAND_MAX_SPACING)})`,
          [sideBySide(theme)]: { display: 'none' },
        })}
      >
        <HeroIllustration variant="band" />
      </Box>
    </Box>
  )
}
