import { useId } from 'react'
import Box from '@mui/material/Box'
import Stack from '@mui/material/Stack'
import type { Theme } from '@mui/material/styles'
import Table from '@mui/material/Table'
import TableBody from '@mui/material/TableBody'
import TableCell from '@mui/material/TableCell'
import TableContainer from '@mui/material/TableContainer'
import TableHead from '@mui/material/TableHead'
import TableRow from '@mui/material/TableRow'
import Typography from '@mui/material/Typography'
import useMediaQuery from '@mui/material/useMediaQuery'
import type { components } from '../../../api/schema'
import {
  formatDateTime,
  formatMile,
  formatRainInHr,
  formatSnowInHr,
  formatWindMph,
} from '../../../utils/format'
import { RISK_LEGEND, riskDisplay } from '../../../utils/riskDisplay'
import { visuallyHidden } from '../../../utils/visuallyHidden'
import { nearbyPlaceLabel } from '../../../utils/placeLabels'

type RouteOption = components['schemas']['RouteOption']
type Checkpoint = components['schemas']['Checkpoint']
type Weather = components['schemas']['Weather']
type CheckpointInterval = components['schemas']['CheckpointInterval']

export interface CheckpointTableProps {
  route: RouteOption
  intervalMiles: CheckpointInterval
}

const MISSING = '–'

const COLUMNS = [
  { key: 'mile', label: 'Mile', width: '7%' },
  { key: 'arrives', label: 'Arrives', width: '18%' },
  { key: 'location', label: 'Location', width: '20%' },
  { key: 'wind', label: 'Wind mph', width: '12%' },
  { key: 'rain', label: 'Rain in/hr', width: '9%' },
  { key: 'snow', label: 'Snow in/hr', width: '9%' },
  { key: 'risk', label: 'Risk', width: '25%' },
] as const

type ColumnKey = (typeof COLUMNS)[number]['key']

function labelOf(key: ColumnKey): string {
  return COLUMNS.find((column) => column.key === key)?.label ?? ''
}

// One rule per level on the container, keyed by data-risk, instead of an sx object per row.
const pillColours = Object.fromEntries(
  RISK_LEGEND.map((display) => [
    `& [data-risk="${display.level ?? 'none'}"]`,
    {
      bgcolor: display.fill,
      color: display.onFill,
      borderColor: display.borderColor,
      borderStyle: display.borderStyle,
    },
  ]),
)

const tableFrame = (theme: Theme) => ({
  position: 'relative',
  maxHeight: 520,
  overflow: 'auto',
  '&:focus-visible': theme.applyFocusVisible('outset'),
  '& tbody th': { ...theme.typography.h5, fontSize: '1.0625rem', color: 'text.heading' },
  '& tbody tr:last-of-type > *': { borderBottom: 0 },
  // A time or a wind reading never breaks in the middle.
  '& [data-col="arrives"], & [data-col="wind"]': { whiteSpace: 'nowrap' },
  '& [data-risk]': {
    display: 'inline-block',
    ...theme.typography.caption,
    fontWeight: 600,
    whiteSpace: 'nowrap',
    borderRadius: '999px',
    borderWidth: 1,
    py: 0.375,
    px: 1.375,
  },
  ...pillColours,
  '& [data-part="reason"]': {
    display: 'block',
    mt: 0.5,
    ...theme.typography.caption,
    color: 'text.secondary',
  },
  // Below md the seven columns stop fitting, so each checkpoint stacks; the explicit roles keep it a table.
  [theme.breakpoints.down('md')]: {
    // No scroll box inside the scrolling page: the stacked list, the page's last section, flows with it.
    maxHeight: 'none',
    overflow: 'visible',
    '& table, & tbody': { display: 'block' },
    '& thead': visuallyHidden,
    '& tbody tr': {
      display: 'flex',
      flexWrap: 'wrap',
      alignItems: 'baseline',
      columnGap: 1.5,
      rowGap: 0.75,
      px: 1.75,
      py: 1.5,
      borderBottom: 1,
      borderColor: 'outline.subtle',
    },
    '& tbody tr:last-of-type': { borderBottom: 0 },
    '& tbody th, & tbody td': { display: 'block', p: 0, border: 0 },
    // An empty full-width item between location and the weather, so the readings always start a new line.
    '& tbody tr::after': { content: '""', order: 1, flexBasis: '100%' },
    '& [data-col="wind"], & [data-col="rain"], & [data-col="snow"], & [data-col="risk"]': {
      order: 2,
    },
    '& [data-col="arrives"]': { flex: 'none' },
    '& [data-col="location"]': { flex: '1 1 auto' },
    // Risk sits beside the readings when there is room and wraps below them on a phone.
    '& [data-col="risk"]': { flex: `1 1 ${theme.spacing(28)}` },
    '& [data-col="wind"], & [data-col="rain"], & [data-col="snow"]': {
      flex: '1 1 0',
      minWidth: 'max-content',
    },
    '& [data-label]::before': {
      content: 'attr(data-label)',
      ...theme.typography.caption,
      color: 'text.secondary',
    },
    '& th[data-label]::before': { mr: 0.75 },
    '& td[data-label]::before': { display: 'block' },
    // The column headers already name each cell, so the on-screen labels stay silent where supported.
    '@supports (content: "x" / "")': {
      '& [data-label]::before': { content: 'attr(data-label) / ""' },
    },
  },
})

function windLabel({ wind_mph: wind, gust_mph: gust }: Weather): string {
  const sustained = formatWindMph(wind)
  return gust === null ? sustained : `${sustained} (gust ${formatWindMph(gust)})`
}

/** The selected route's checkpoints: arrival, place, weather and the API's level and reason. */
export function CheckpointTable({ route, intervalMiles }: CheckpointTableProps) {
  const headingId = useId()
  // Only the md-and-up box scrolls (the stacked list flows with the page), so only it is a tab stop.
  const scrolls = useMediaQuery((theme: Theme) => theme.breakpoints.up('md'), { noSsr: true })
  return (
    <Stack
      component="section"
      aria-labelledby={headingId}
      sx={{
        bgcolor: 'surface.main',
        border: 1,
        borderColor: 'surface.border',
        borderRadius: 1.8,
        p: { xs: 2, sm: 3.25 },
        gap: 2,
      }}
    >
      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'baseline',
          justifyContent: 'space-between',
          rowGap: 1,
          columnGap: 2,
        }}
      >
        <Typography id={headingId} variant="h2" sx={{ color: 'text.heading' }}>
          {`Checkpoints on Route ${route.id}, every ${intervalMiles} mi`}
        </Typography>
        <Typography variant="note" sx={{ color: 'text.secondary' }}>
          Pick a route card to switch
        </Typography>
      </Box>
      {/* Focusable where it scrolls, so the table can be read from the keyboard. */}
      <TableContainer
        role={scrolls ? 'group' : undefined}
        tabIndex={scrolls ? 0 : undefined}
        aria-labelledby={scrolls ? headingId : undefined}
        sx={tableFrame}
      >
        <Table stickyHeader role="table" aria-labelledby={headingId}>
          <TableHead role="rowgroup">
            <TableRow role="row">
              {COLUMNS.map((column) => (
                <TableCell key={column.key} role="columnheader" sx={{ width: column.width }}>
                  {column.label}
                </TableCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody role="rowgroup">
            {route.checkpoints.length === 0 ? (
              <TableRow role="row">
                <TableCell role="cell" colSpan={COLUMNS.length}>
                  No checkpoints came back for this route.
                </TableCell>
              </TableRow>
            ) : (
              route.checkpoints.map((checkpoint) => (
                <CheckpointRow key={checkpoint.mile} checkpoint={checkpoint} />
              ))
            )}
          </TableBody>
        </Table>
      </TableContainer>
    </Stack>
  )
}

function CheckpointRow({ checkpoint }: { checkpoint: Checkpoint }) {
  const { weather } = checkpoint
  return (
    <TableRow role="row">
      <TableCell
        component="th"
        scope="row"
        role="rowheader"
        data-col="mile"
        data-label={labelOf('mile')}
      >
        {formatMile(checkpoint.mile)}
      </TableCell>
      <TableCell role="cell" data-col="arrives">
        {formatDateTime(checkpoint.eta)}
      </TableCell>
      <TableCell role="cell" data-col="location">
        {checkpoint.place ? nearbyPlaceLabel(checkpoint.place) : MISSING}
      </TableCell>
      <TableCell role="cell" data-col="wind" data-label={labelOf('wind')}>
        {weather ? windLabel(weather) : MISSING}
      </TableCell>
      <TableCell role="cell" data-col="rain" data-label={labelOf('rain')}>
        {weather ? formatRainInHr(weather.rain_in_hr) : MISSING}
      </TableCell>
      <TableCell role="cell" data-col="snow" data-label={labelOf('snow')}>
        {weather ? formatSnowInHr(weather.snow_in_hr) : MISSING}
      </TableCell>
      <TableCell role="cell" data-col="risk">
        <span data-risk={checkpoint.risk_level ?? 'none'}>
          {riskDisplay(checkpoint.risk_level).label}
        </span>
        <span data-part="reason">{checkpoint.reason}</span>
      </TableCell>
    </TableRow>
  )
}
