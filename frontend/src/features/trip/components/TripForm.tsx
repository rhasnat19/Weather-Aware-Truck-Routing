import { useEffect, useId, useRef, useState, type SubmitEvent } from 'react'
import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import FormHelperText from '@mui/material/FormHelperText'
import InputAdornment from '@mui/material/InputAdornment'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import ToggleButton from '@mui/material/ToggleButton'
import ToggleButtonGroup from '@mui/material/ToggleButtonGroup'
import Typography from '@mui/material/Typography'
import type { ApiFieldErrors } from '../../../api/errors'
import { CHECKPOINT_INTERVALS, type Trip } from '../../../utils/trip'
import {
  departureBounds,
  formErrorsFromApi,
  initialDraft,
  toTrip,
  TRIP_FIELDS,
  validateDraft,
  validateField,
  type FormErrors,
  type TripDraft,
  type TripField,
} from '../utils/tripDraft'
import { PlaceField } from './PlaceField'
import { TripIcon } from './TripIcon'

export interface TripFormProps {
  /** The trip to edit when coming back from the planner; null for a fresh form. */
  initialTrip: Trip | null
  /** The API's 400 field errors from the last plan, shown beside the fields. */
  serverErrors: ApiFieldErrors | null
  onSubmit: (trip: Trip) => void
}

const twoColumns = {
  display: 'grid',
  gridTemplateColumns: 'repeat(auto-fit, minmax(min(200px, 100%), 1fr))',
  gap: 2,
} as const

// A 12-hour departure (about 20 characters) plus the picker icon needs about 200 px of text room.
const departureAndLoad = { display: 'flex', flexWrap: 'wrap', gap: 2 } as const
const departureField = { flex: '3 1 256px', minWidth: 0, '& input': { fontSize: '1rem', px: 1.75 } }
const loadField = { flex: '2 1 160px', minWidth: 0 }

export function TripForm({ initialTrip, serverErrors, onSubmit }: TripFormProps) {
  const baseId = useId()
  const fieldId = (field: TripField | 'name') => `${baseId}-${field}`
  const legendId = `${baseId}-interval-legend`
  const headingRef = useRef<HTMLHeadingElement>(null)

  const [draft, setDraft] = useState<TripDraft>(() => initialDraft(initialTrip, new Date()))
  const [errors, setErrors] = useState<FormErrors>(() =>
    serverErrors ? formErrorsFromApi(serverErrors) : {},
  )
  const [edited, setEdited] = useState<ReadonlySet<TripField>>(() => new Set())
  const [bounds] = useState(() => departureBounds(new Date()))

  // Coming back from the planner: move focus to the form instead of leaving it on the removed screen.
  useEffect(() => {
    if (initialTrip) headingRef.current?.focus()
  }, [initialTrip])

  function revalidate(fields: TripField[], next: TripDraft) {
    const now = new Date()
    setErrors((previous) => {
      const updated = { ...previous }
      for (const field of fields) updated[field] = validateField(field, next, now)
      return updated
    })
  }

  function markEdited(field: TripField) {
    if (!edited.has(field)) setEdited((previous) => new Set(previous).add(field))
  }

  function change(field: TripField | null, patch: Partial<TripDraft>) {
    const next = { ...draft, ...patch }
    setDraft(next)
    if (field === null) return
    markEdited(field)
    // Clear a shown message as soon as the value is fixed; new messages wait for blur or submit.
    const stale = [field, ...(field === 'origin' ? (['destination'] as const) : [])].filter(
      (name) => errors[name],
    )
    if (stale.length > 0) revalidate(stale, next)
    if (errors.form) setErrors((previous) => ({ ...previous, form: undefined }))
  }

  function blur(field: TripField) {
    if (edited.has(field) || errors[field]) revalidate([field], draft)
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const found = validateDraft(draft, new Date())
    setErrors(found)
    const firstInvalid = TRIP_FIELDS.find((field) => found[field])
    if (firstInvalid) {
      document.getElementById(fieldId(firstInvalid))?.focus()
      return
    }
    const trip = toTrip(draft)
    if (trip) onSubmit(trip)
  }

  return (
    <Stack
      component="form"
      noValidate
      onSubmit={handleSubmit}
      aria-labelledby={`${baseId}-heading`}
      sx={{ width: '100%', maxWidth: 520, gap: 2.75 }}
    >
      <Stack sx={{ gap: 1.5 }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Box aria-hidden="true" sx={{ display: 'flex', gap: 0.75 }}>
            <Box sx={{ width: 44, height: 6, borderRadius: '3px', bgcolor: 'primary.main' }} />
            <Box sx={{ width: 44, height: 6, borderRadius: '3px', bgcolor: 'field.border' }} />
          </Box>
          <Typography variant="h6" component="p" sx={{ color: 'primary.main' }}>
            Step 1 of 2 · Your trip
          </Typography>
        </Box>
        <Typography
          id={`${baseId}-heading`}
          ref={headingRef}
          tabIndex={-1}
          variant="h1"
          sx={{ '&:focus': { outline: 'none' } }}
        >
          Where are you headed?
        </Typography>
        <Typography sx={{ color: 'text.lead' }}>
          We check three routes against the forecast for the hour you reach each stretch, then tell
          you which one to take and why.
        </Typography>
      </Stack>

      <TextField
        id={fieldId('name')}
        label={
          <>
            Your name{' '}
            <Box component="span" sx={{ color: 'text.muted', fontWeight: 400 }}>
              (optional)
            </Box>
          </>
        }
        value={draft.driverName}
        onChange={(event) => change(null, { driverName: event.target.value })}
        autoComplete="name"
        fullWidth
        slotProps={{
          htmlInput: { maxLength: 60 },
          input: {
            startAdornment: (
              <InputAdornment position="start">
                <TripIcon kind="person" />
              </InputAdornment>
            ),
          },
        }}
      />

      <Box sx={twoColumns}>
        <PlaceField
          id={fieldId('origin')}
          label="From"
          icon="origin"
          value={draft.origin}
          onChange={(origin) => change('origin', { origin })}
          onType={() => markEdited('origin')}
          onBlur={() => blur('origin')}
          error={errors.origin}
        />
        <PlaceField
          id={fieldId('destination')}
          label="To"
          icon="destination"
          value={draft.destination}
          onChange={(destination) => change('destination', { destination })}
          onType={() => markEdited('destination')}
          onBlur={() => blur('destination')}
          error={errors.destination}
        />
      </Box>

      <Box sx={departureAndLoad}>
        <TextField
          id={fieldId('departure')}
          label="Departure"
          type="datetime-local"
          required
          fullWidth
          value={draft.departure}
          onChange={(event) => change('departure', { departure: event.target.value })}
          onBlur={() => blur('departure')}
          error={Boolean(errors.departure)}
          helperText={errors.departure}
          slotProps={{ htmlInput: { min: bounds.min, max: bounds.max, step: 60 } }}
          sx={departureField}
        />
        <TextField
          id={fieldId('load')}
          label="Load weight (lb)"
          required
          fullWidth
          value={draft.load}
          onChange={(event) => change('load', { load: event.target.value })}
          onBlur={() => blur('load')}
          error={Boolean(errors.load)}
          helperText={errors.load}
          autoComplete="off"
          sx={loadField}
          slotProps={{
            htmlInput: { inputMode: 'numeric' },
            input: {
              startAdornment: (
                <InputAdornment position="start">
                  <TripIcon kind="load" />
                </InputAdornment>
              ),
            },
          }}
        />
      </Box>

      <Box component="fieldset" sx={{ m: 0, p: 0, border: 0, minWidth: 0 }}>
        <Typography
          component="legend"
          id={legendId}
          variant="subtitle2"
          sx={{ p: 0, mb: 1, color: 'text.label' }}
        >
          Check the weather every
        </Typography>
        <ToggleButtonGroup
          id={fieldId('interval')}
          exclusive
          fullWidth
          value={draft.interval}
          onChange={(_event, interval: unknown) => {
            const picked = CHECKPOINT_INTERVALS.find((option) => option === interval)
            if (picked !== undefined) change('interval', { interval: picked })
          }}
          aria-labelledby={legendId}
          aria-describedby={errors.interval ? `${baseId}-interval-error` : undefined}
        >
          {CHECKPOINT_INTERVALS.map((miles) => (
            <ToggleButton key={miles} value={miles}>
              {`${miles} mi`}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        {errors.interval && (
          <FormHelperText id={`${baseId}-interval-error`} error>
            {errors.interval}
          </FormHelperText>
        )}
      </Box>

      {errors.form && (
        <Alert severity="error" role="alert">
          {errors.form}
        </Alert>
      )}

      <Button
        type="submit"
        variant="contained"
        size="large"
        fullWidth
        endIcon={<TripIcon kind="arrow" fontSize="medium" />}
      >
        Find my safest route
      </Button>

      <Typography variant="note" sx={{ color: 'text.muted' }}>
        Your name is only used to greet you.
      </Typography>
    </Stack>
  )
}
