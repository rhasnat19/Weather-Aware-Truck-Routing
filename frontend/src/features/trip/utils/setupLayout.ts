// Hero (620 px basis) and form (480 px basis) sit side by side from this width, as drawn.
export const SIDE_BY_SIDE_MIN_WIDTH = 1100

// Stacked strip in artwork units: below the moon halo (y 474) and sign panel (y 490), past the road.
export const HERO_BAND = { y: 500, width: 800, height: 320 } as const

// Strip height is 40% of the hero's width, capped at 45 spacing units (360 px).
export const HERO_BAND_MAX_SPACING = 45
