function words(name: string): string[] {
  return name.trim().split(/\s+/).filter(Boolean)
}

/** `Jordan` from `Jordan Rivera`; '' when no name was given. */
export function firstName(name: string): string {
  return words(name)[0] ?? ''
}

/** `JR` from `Jordan Rivera`; '' when no name was given. */
export function initials(name: string): string {
  return words(name)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
}
