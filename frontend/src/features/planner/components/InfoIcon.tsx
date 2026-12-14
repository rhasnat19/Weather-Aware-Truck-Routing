import SvgIcon from '@mui/material/SvgIcon'

/** A circled "i" for info buttons, in currentColor. */
export function InfoIcon() {
  return (
    <SvgIcon viewBox="0 0 16 16" fontSize="inherit">
      <circle cx="8" cy="8" r="6.7" fill="none" stroke="currentColor" strokeWidth={1.4} />
      <path
        d="M8 7.3v4"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinecap="round"
      />
      <circle cx="8" cy="4.9" r="1" fill="currentColor" />
    </SvgIcon>
  )
}
