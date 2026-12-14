import type { CSSProperties } from 'react'
import type {} from '@mui/material/themeCssVarsAugmentation'
import { alpha, createTheme } from '@mui/material/styles'
import { autocompleteClasses } from '@mui/material/Autocomplete'
import { buttonClasses } from '@mui/material/Button'
import { formHelperTextClasses } from '@mui/material/FormHelperText'
import { inputLabelClasses } from '@mui/material/InputLabel'
import { outlinedInputClasses } from '@mui/material/OutlinedInput'
import { toggleButtonClasses } from '@mui/material/ToggleButton'
import { toggleButtonGroupClasses } from '@mui/material/ToggleButtonGroup'

export interface RiskLevelTokens {
  fill: string
  onFill: string
  heatOpacity: number
}

export interface RiskTokens {
  low: RiskLevelTokens
  moderate: RiskLevelTokens
  high: RiskLevelTokens
  severe: RiskLevelTokens
  no_travel: RiskLevelTokens
  noForecast: { strip: string; line: string; border: string; text: string; heatOpacity: number }
  zeroDot: string
}

interface SurfaceTokens {
  main: string
  border: string
  inner: string
  innerRule: string
  selected: string
  raised: string
}

interface FieldTokens {
  bg: string
  border: string
  borderHover: string
}

interface OutlineTokens {
  subtle: string
  dashed: string
  noForecast: string
}

interface TripBarTokens {
  bg: string
  border: string
  text: string
  chipBorder: string
}

interface MapTokens {
  canvas: string
  border: string
  panel: string
  scrim: string
  shadow: string
  truckCab: string
}

interface VerdictTokens {
  recommendedBg: string
  recommendedGlow: string
  provisionalBorder: string
  warningBg: string
  warningBorder: string
  warningAccent: string
}

declare module '@mui/material/styles' {
  interface TypeText {
    heading: string
    label: string
    muted: string
    lead: string
    body: string
  }
  interface Palette {
    surface: SurfaceTokens
    field: FieldTokens
    outline: OutlineTokens
    tripBar: TripBarTokens
    map: MapTokens
    verdict: VerdictTokens
    hero: { main: string }
  }
  interface PaletteOptions {
    surface?: SurfaceTokens
    field?: FieldTokens
    outline?: OutlineTokens
    tripBar?: TripBarTokens
    map?: MapTokens
    verdict?: VerdictTokens
    hero?: { main: string }
  }
  interface TypographyVariants {
    display: CSSProperties
    hero: CSSProperties
    figure: CSSProperties
    metric: CSSProperties
    title: CSSProperties
    cardTitle: CSSProperties
    brand: CSSProperties
    note: CSSProperties
  }
  interface TypographyVariantsOptions {
    display?: CSSProperties
    hero?: CSSProperties
    figure?: CSSProperties
    metric?: CSSProperties
    title?: CSSProperties
    cardTitle?: CSSProperties
    brand?: CSSProperties
    note?: CSSProperties
  }
  interface Theme {
    risk: RiskTokens
  }
  interface ThemeOptions {
    risk?: RiskTokens
  }
}

declare module '@mui/material/Typography' {
  interface TypographyPropsVariantOverrides {
    display: true
    hero: true
    figure: true
    metric: true
    title: true
    cardTitle: true
    brand: true
    note: true
  }
}

const BODY_FONT = '"Inter Variable", "Inter", system-ui, -apple-system, "Segoe UI", sans-serif'
const DISPLAY_FONT = '"Oswald Variable", "Oswald", "Arial Narrow", sans-serif'

const ink = {
  page: '#0A0F0D',
  text: '#EAF0EC',
  heading: '#F2F5F3',
  secondary: '#A3B1AA',
  label: '#C9D4CE',
  muted: '#8FA099',
  disabled: '#6F7D76',
  lead: '#A9B6AF',
  body: '#B9C6BF',
  accent: '#34C38F',
  accentHover: '#4BD19F',
  onAccent: '#04140D',
  error: '#F28B82',
}

const surface: SurfaceTokens = {
  main: '#111816',
  border: '#22302A',
  inner: '#17211D',
  innerRule: '#2A3832',
  selected: '#13241D',
  raised: '#1E2925',
}

const field: FieldTokens = { bg: '#121A17', border: '#2C3A33', borderHover: '#3A4842' }
const outline: OutlineTokens = { subtle: '#1F2A25', dashed: '#3A4842', noForecast: '#A3B1AA' }

const risk: RiskTokens = {
  low: { fill: '#5B9BD5', onFill: '#0B2238', heatOpacity: 0 },
  moderate: { fill: '#F2C230', onFill: '#3A2C00', heatOpacity: 0.5 },
  high: { fill: '#EE8A2A', onFill: '#3A1E00', heatOpacity: 0.62 },
  severe: { fill: '#E5483B', onFill: '#2A0703', heatOpacity: 0.72 },
  no_travel: { fill: '#9B5DE5', onFill: '#160827', heatOpacity: 0.82 },
  noForecast: {
    strip: '#3A4842',
    line: '#4A5650',
    border: '#A3B1AA',
    text: '#C9D4CE',
    heatOpacity: 0.6,
  },
  zeroDot: '#2E3A35',
}

// sx borderRadius numbers multiply shape.borderRadius (10 px): 1.2 = 12, 1.4 = 14, 1.6 = 16, 1.8 = 18.
export const theme = createTheme({
  cssVariables: true,
  focusVisible: true,
  motion: { reducedMotion: 'system' },
  palette: {
    mode: 'dark',
    primary: { main: ink.accent, contrastText: ink.onAccent },
    error: { main: ink.error, contrastText: ink.page },
    warning: { main: '#E8B04B', contrastText: ink.page },
    info: { main: '#7FB2E5', contrastText: ink.page },
    success: { main: ink.accent, contrastText: ink.onAccent },
    background: { default: ink.page, paper: surface.main },
    text: {
      primary: ink.text,
      secondary: ink.secondary,
      disabled: ink.disabled,
      heading: ink.heading,
      label: ink.label,
      muted: ink.muted,
      lead: ink.lead,
      body: ink.body,
    },
    divider: outline.subtle,
    surface,
    field,
    outline,
    tripBar: { bg: '#0F2A21', border: '#1B3D31', text: '#A9C9BB', chipBorder: '#4E6A5E' },
    map: {
      canvas: '#0F1613',
      border: outline.subtle,
      panel: '#0D1311',
      scrim: 'rgba(2, 6, 4, 0.62)',
      shadow: 'rgba(0, 0, 0, 0.55)',
      truckCab: '#0E6B4A',
    },
    verdict: {
      recommendedBg: `linear-gradient(135deg, ${alpha(ink.accent, 0.14)} 0%, ${surface.main} 62%)`,
      recommendedGlow: alpha(ink.accent, 0.3),
      provisionalBorder: ink.disabled,
      warningBg: '#1B1426',
      warningBorder: risk.no_travel.fill,
      warningAccent: '#C4A2F0',
    },
    hero: { main: '#0D1A22' },
  },
  shape: { borderRadius: 10 },
  risk,
  typography: {
    fontFamily: BODY_FONT,
    h1: {
      fontFamily: DISPLAY_FONT,
      fontWeight: 600,
      fontSize: 'clamp(2.375rem, 1.6rem + 2.6vw, 3.125rem)',
      lineHeight: 1.04,
      letterSpacing: '0.2px',
      color: ink.heading,
    },
    h2: { fontFamily: DISPLAY_FONT, fontWeight: 500, fontSize: '1.625rem', lineHeight: 1.2 },
    h3: { fontFamily: DISPLAY_FONT, fontWeight: 500, fontSize: '1.3125rem', lineHeight: 1.25 },
    h4: { fontFamily: DISPLAY_FONT, fontWeight: 500, fontSize: '1.1875rem', lineHeight: 1.3 },
    h5: { fontFamily: DISPLAY_FONT, fontWeight: 500, fontSize: '1.125rem', lineHeight: 1.3 },
    h6: { fontFamily: DISPLAY_FONT, fontWeight: 500, fontSize: '1rem', lineHeight: 1.35 },
    subtitle1: { fontSize: '0.9375rem', fontWeight: 600, lineHeight: 1.45 },
    subtitle2: { fontSize: '0.875rem', fontWeight: 600, lineHeight: 1.45 },
    body1: { fontSize: '1.0625rem', lineHeight: 1.55 },
    body2: { fontSize: '0.9375rem', lineHeight: 1.5 },
    caption: { fontSize: '0.8125rem', lineHeight: 1.45 },
    button: { fontFamily: DISPLAY_FONT, fontWeight: 500, textTransform: 'none' },
    display: {
      fontFamily: DISPLAY_FONT,
      fontWeight: 600,
      fontSize: 'clamp(2.5rem, 1.75rem + 2.6vw, 3.5rem)',
      lineHeight: 1,
      letterSpacing: '0.2px',
    },
    hero: {
      fontFamily: DISPLAY_FONT,
      fontWeight: 600,
      fontSize: 'clamp(2.125rem, 1.25rem + 3.2vw, 2.875rem)',
      lineHeight: 1.04,
      letterSpacing: '0.3px',
      textTransform: 'uppercase',
    },
    figure: { fontFamily: DISPLAY_FONT, fontWeight: 600, fontSize: '2.375rem', lineHeight: 1.05 },
    metric: { fontFamily: DISPLAY_FONT, fontWeight: 600, fontSize: '2rem', lineHeight: 1.05 },
    title: {
      fontFamily: DISPLAY_FONT,
      fontWeight: 500,
      fontSize: '1.6875rem',
      lineHeight: 1.15,
      letterSpacing: '0.2px',
    },
    cardTitle: {
      fontFamily: DISPLAY_FONT,
      fontWeight: 500,
      fontSize: '1.4375rem',
      lineHeight: 1.15,
    },
    brand: {
      fontFamily: DISPLAY_FONT,
      fontWeight: 600,
      fontSize: '1.375rem',
      lineHeight: 1.2,
      letterSpacing: '0.3px',
    },
    note: { fontSize: '0.875rem', lineHeight: 1.5 },
  },
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: { WebkitFontSmoothing: 'antialiased' },
        '@media (prefers-reduced-motion: reduce)': {
          '*, *::before, *::after': {
            animationDuration: '0.01ms !important',
            // A staggered entrance would otherwise sit hidden for its delay, then pop in.
            animationDelay: '0s !important',
            animationIterationCount: '1 !important',
            transitionDuration: '0.01ms !important',
            scrollBehavior: 'auto !important',
          },
        },
      },
    },
    MuiTypography: {
      defaultProps: {
        variantMapping: {
          display: 'h1',
          hero: 'p',
          figure: 'p',
          metric: 'p',
          title: 'p',
          cardTitle: 'p',
          brand: 'span',
          note: 'p',
        },
      },
    },
    MuiButtonBase: { defaultProps: { disableRipple: true } },
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: {
          fontSize: '1.0625rem',
          letterSpacing: '0.3px',
          borderRadius: 10,
          minHeight: 44,
          paddingInline: 18,
          [`& .${buttonClasses.endIcon}`]: { marginLeft: 12 },
        },
      },
      variants: [
        {
          props: { variant: 'contained' },
          style: {
            backgroundColor: ink.accent,
            color: ink.onAccent,
            '&:hover': { backgroundColor: ink.accentHover },
          },
        },
        {
          props: { variant: 'contained', size: 'large' },
          style: {
            minHeight: 60,
            borderRadius: 12,
            fontSize: '1.3125rem',
            fontWeight: 600,
            letterSpacing: '0.6px',
            textTransform: 'uppercase',
          },
        },
        {
          props: { variant: 'outlined' },
          style: {
            border: `1.5px solid ${ink.accent}`,
            color: ink.accent,
            '&:hover': { border: `1.5px solid ${ink.accent}`, backgroundColor: surface.selected },
          },
        },
        {
          props: { variant: 'outlined', size: 'large' },
          style: {
            minHeight: 46,
            paddingInline: 20,
            fontSize: '1.125rem',
            fontWeight: 600,
            letterSpacing: '0.4px',
            textTransform: 'uppercase',
          },
        },
        {
          props: { variant: 'outlined', color: 'inherit' },
          style: {
            border: `1px solid ${outline.dashed}`,
            backgroundColor: surface.inner,
            color: ink.text,
            '&:hover': { border: `1px solid ${ink.muted}`, backgroundColor: surface.raised },
          },
        },
      ],
    },
    MuiToggleButtonGroup: {
      styleOverrides: {
        root: {
          gap: 8,
          [`& .${toggleButtonGroupClasses.grouped}`]: {
            marginLeft: 0,
            borderRadius: 10,
            border: `1.5px solid ${field.border}`,
          },
          [`& .${toggleButtonGroupClasses.grouped}.${toggleButtonClasses.selected}`]: {
            borderColor: ink.accent,
          },
        },
      },
    },
    MuiToggleButton: {
      styleOverrides: {
        root: {
          minHeight: 50,
          borderRadius: 10,
          border: `1.5px solid ${field.border}`,
          backgroundColor: field.bg,
          color: ink.text,
          fontFamily: DISPLAY_FONT,
          fontSize: '1.125rem',
          fontWeight: 500,
          textTransform: 'none',
          '&:hover': { backgroundColor: surface.raised },
          [`&.${toggleButtonClasses.selected}`]: {
            backgroundColor: ink.accent,
            borderColor: ink.accent,
            color: ink.onAccent,
            '&:hover': { backgroundColor: ink.accentHover },
          },
        },
      },
    },
    MuiInputLabel: {
      defaultProps: { shrink: true },
      styleOverrides: {
        root: {
          position: 'static',
          transform: 'none',
          maxWidth: '100%',
          whiteSpace: 'normal',
          overflow: 'visible',
          pointerEvents: 'auto',
          marginBottom: 8,
          fontSize: '0.875rem',
          fontWeight: 600,
          lineHeight: 1.45,
          color: ink.label,
          [`&.${inputLabelClasses.focused}, &.${inputLabelClasses.error}`]: { color: ink.label },
        },
      },
    },
    MuiFormLabel: {
      styleOverrides: {
        // Required fields are the norm here; the one optional field says so in its label.
        asterisk: { display: 'none' },
      },
    },
    MuiOutlinedInput: {
      defaultProps: { notched: false },
      styleOverrides: {
        root: {
          height: 54,
          borderRadius: 10,
          backgroundColor: field.bg,
          fontSize: '1.0625rem',
          color: ink.text,
          [`& .${outlinedInputClasses.notchedOutline}`]: {
            top: 0,
            borderWidth: 1.5,
            borderColor: field.border,
          },
          [`&:hover .${outlinedInputClasses.notchedOutline}`]: { borderColor: field.borderHover },
          [`&.${outlinedInputClasses.focused} .${outlinedInputClasses.notchedOutline}`]: {
            borderWidth: 2,
            borderColor: ink.accent,
          },
          [`&.${outlinedInputClasses.error} .${outlinedInputClasses.notchedOutline}`]: {
            borderColor: ink.error,
          },
          // The icon sits in the root's padding, so the text starts right after it.
          [`&.${outlinedInputClasses.adornedStart} .${outlinedInputClasses.input}`]: {
            paddingLeft: 0,
          },
        },
        input: {
          paddingTop: 0,
          paddingBottom: 0,
          paddingLeft: 16,
          paddingRight: 16,
          colorScheme: 'dark',
          '&::placeholder': { color: ink.muted, opacity: 1 },
          // Browser autofill would otherwise paint its own light or blue box on the dark field.
          '&:-webkit-autofill': {
            WebkitBoxShadow: `0 0 0 100px ${field.bg} inset`,
            WebkitTextFillColor: ink.text,
            caretColor: ink.text,
          },
        },
        adornedStart: { paddingLeft: 15 },
        notchedOutline: { '& legend': { display: 'none' } },
      },
    },
    MuiInputAdornment: {
      styleOverrides: {
        root: { color: ink.muted },
        positionStart: { marginRight: 11 },
      },
    },
    MuiFormHelperText: {
      styleOverrides: {
        root: {
          marginInline: 0,
          marginTop: 6,
          fontSize: '0.875rem',
          lineHeight: 1.45,
          color: ink.secondary,
          [`&.${formHelperTextClasses.error}`]: { color: ink.error },
        },
      },
    },
    MuiAutocomplete: {
      styleOverrides: {
        root: {
          [`& .${outlinedInputClasses.root}`]: { paddingTop: 0, paddingBottom: 0, paddingLeft: 15 },
          [`& .${outlinedInputClasses.root} .${autocompleteClasses.input}`]: { padding: 0 },
        },
        paper: {
          marginTop: 4,
          backgroundColor: surface.inner,
          border: `1px solid ${surface.border}`,
          borderRadius: 10,
        },
        listbox: { paddingBlock: 4 },
        option: {
          fontSize: '1rem',
          minHeight: 44,
          [`&.${autocompleteClasses.focused}`]: { backgroundColor: surface.raised },
        },
        noOptions: { fontSize: '0.9375rem', color: ink.secondary },
        loading: { fontSize: '0.9375rem', color: ink.secondary },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: {
          height: 'auto',
          borderRadius: 999,
          paddingBlock: 5,
          paddingInline: 11,
          fontSize: '0.8125rem',
          fontWeight: 600,
          lineHeight: 1.35,
        },
        sizeSmall: { paddingBlock: 3 },
        label: { paddingInline: 0 },
        icon: { marginLeft: 0, marginRight: 6, fontSize: 14 },
      },
    },
    MuiPaper: { styleOverrides: { root: { backgroundImage: 'none' } } },
    MuiCard: {
      defaultProps: { variant: 'outlined' },
      styleOverrides: {
        root: { backgroundColor: surface.main, borderColor: surface.border, borderRadius: 16 },
      },
    },
    MuiAlert: {
      styleOverrides: {
        root: {
          borderRadius: 14,
          border: `1px solid ${surface.border}`,
          backgroundColor: surface.inner,
          color: ink.text,
          fontSize: '0.9375rem',
          alignItems: 'flex-start',
        },
        message: { paddingBlock: 6 },
      },
      variants: [
        { props: { severity: 'error' }, style: { borderColor: ink.error } },
        { props: { severity: 'warning' }, style: { borderColor: '#E8B04B' } },
        { props: { severity: 'info' }, style: { borderColor: outline.dashed } },
      ],
    },
    MuiAlertTitle: {
      styleOverrides: {
        root: {
          fontFamily: DISPLAY_FONT,
          fontWeight: 500,
          fontSize: '1.1875rem',
          lineHeight: 1.3,
          color: ink.heading,
        },
      },
    },
    MuiSkeleton: {
      defaultProps: { animation: 'wave' },
      styleOverrides: {
        root: { backgroundColor: surface.inner },
        rounded: { borderRadius: 14 },
      },
    },
    MuiLinearProgress: {
      styleOverrides: {
        root: { backgroundColor: outline.subtle, borderRadius: 999, height: 4 },
        bar: { backgroundColor: ink.accent, borderRadius: 999 },
      },
    },
    MuiSlider: {
      styleOverrides: {
        root: { color: ink.accent, height: 6 },
        rail: { backgroundColor: outline.dashed, opacity: 1 },
        thumb: { width: 22, height: 22, border: `3px solid ${ink.page}` },
        mark: { backgroundColor: outline.dashed, width: 2, height: 10 },
        markLabel: { fontSize: '0.8125rem', color: ink.secondary },
        valueLabel: {
          backgroundColor: surface.inner,
          border: `1px solid ${surface.border}`,
          color: ink.text,
          fontSize: '0.8125rem',
          borderRadius: 8,
        },
      },
    },
    MuiTableContainer: {
      styleOverrides: {
        root: { border: `1px solid ${surface.border}`, borderRadius: 12 },
      },
    },
    MuiTableCell: {
      styleOverrides: {
        root: {
          paddingBlock: 11,
          paddingInline: 14,
          borderBottom: `1px solid ${outline.subtle}`,
          fontSize: '0.9375rem',
          color: ink.text,
        },
        head: {
          paddingBlock: 12,
          backgroundColor: surface.inner,
          borderBottom: `1px solid ${surface.innerRule}`,
          fontFamily: DISPLAY_FONT,
          fontSize: '1rem',
          fontWeight: 500,
          color: ink.label,
        },
        stickyHeader: { backgroundColor: surface.inner },
      },
    },
    MuiTooltip: {
      styleOverrides: {
        tooltip: {
          backgroundColor: surface.inner,
          border: `1px solid ${surface.border}`,
          color: ink.text,
          fontSize: '0.8125rem',
        },
      },
    },
    MuiAvatar: {
      styleOverrides: {
        root: {
          width: 40,
          height: 40,
          backgroundColor: surface.raised,
          color: ink.accent,
          border: `1.5px solid ${ink.accent}`,
          fontFamily: DISPLAY_FONT,
          fontWeight: 600,
          fontSize: '1.0625rem',
        },
      },
    },
    MuiLink: {
      defaultProps: { underline: 'always' },
      styleOverrides: { root: { color: ink.accent } },
    },
  },
})
