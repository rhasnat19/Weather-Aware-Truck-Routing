import { useState } from 'react'
import Autocomplete from '@mui/material/Autocomplete'
import InputAdornment from '@mui/material/InputAdornment'
import TextField from '@mui/material/TextField'
import { useQuery } from '@tanstack/react-query'
import { describeError } from '../../../api/errors'
import type { PlaceSuggestion } from '../../../utils/trip'
import { placeSearchOptions } from '../api/placeSearch'
import { useDebouncedValue } from '../hooks/useDebouncedValue'
import { samePlace } from '../utils/tripDraft'
import { TripIcon } from './TripIcon'

export const MIN_SEARCH_LENGTH = 3
export const SEARCH_DEBOUNCE_MS = 300

export interface PlaceFieldProps {
  id: string
  label: string
  icon: 'origin' | 'destination'
  value: PlaceSuggestion | null
  onChange: (place: PlaceSuggestion | null) => void
  /** The driver typed in the field (picked or not), so a blur should check it. */
  onType: () => void
  onBlur: () => void
  error?: string
}

// The server already ranks and filters suggestions.
const keepAll = (options: PlaceSuggestion[]) => options
const optionLabel = (option: PlaceSuggestion) => option.label
const optionKey = (option: PlaceSuggestion) => `${option.label}|${option.lat}|${option.lon}`

/** A place search over GET /api/v1/places/; the driver must pick a suggestion. */
export function PlaceField({
  id,
  label,
  icon,
  value,
  onChange,
  onType,
  onBlur,
  error,
}: PlaceFieldProps) {
  const [inputValue, setInputValue] = useState(value?.label ?? '')
  const typed = inputValue.trim()
  const debounced = useDebouncedValue(typed, SEARCH_DEBOUNCE_MS)
  const term =
    debounced.length >= MIN_SEARCH_LENGTH && debounced !== value?.label ? debounced : null
  const search = useQuery(placeSearchOptions(term))

  const searching = typed.length >= MIN_SEARCH_LENGTH && typed !== value?.label
  // Placeholder data keeps the last results on screen while the next request is pending.
  const results = searching && term !== null ? (search.data?.results ?? []) : []
  const options = value ? [value, ...results.filter((place) => !samePlace(place, value))] : results
  const settled =
    term === typed && search.isSuccess && !search.isFetching && !search.isPlaceholderData

  let noOptionsText = 'Type at least 3 characters to search.'
  if (searching && search.isError) {
    const message = describeError(search.error)
    noOptionsText = message.fieldMessages[0]?.message ?? `${message.title}. ${message.detail}`
  } else if (searching && settled) {
    noOptionsText = `No places match “${typed}”.`
  }
  const loading = searching && !search.isError && !settled && results.length === 0

  return (
    <Autocomplete
      id={id}
      options={options}
      value={value}
      onChange={(_event, place) => onChange(place)}
      inputValue={inputValue}
      onInputChange={(_event, text, reason) => {
        setInputValue(text)
        if (reason === 'input') onType()
        // Editing the text un-picks the place, so the field never shows one place and holds another.
        if (reason === 'input' && value !== null && text !== value.label) onChange(null)
      }}
      filterOptions={keepAll}
      getOptionLabel={optionLabel}
      getOptionKey={optionKey}
      isOptionEqualToValue={samePlace}
      autoHighlight
      clearOnBlur={false}
      forcePopupIcon={false}
      loading={loading}
      loadingText="Searching…"
      noOptionsText={noOptionsText}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          required
          fullWidth
          error={Boolean(error)}
          helperText={error}
          onBlur={onBlur}
          slotProps={{
            ...params.slotProps,
            input: {
              ...params.slotProps.input,
              startAdornment: (
                <InputAdornment position="start">
                  <TripIcon kind={icon} />
                </InputAdornment>
              ),
            },
          }}
        />
      )}
    />
  )
}
