import Box from '@mui/material/Box'
import { HERO_BAND } from '../utils/setupLayout'

// An illustration asset: it keeps its own colours, as drawn in the design.
const SIGN_FONT = "'Oswald Variable', 'Oswald', 'Arial Narrow', sans-serif"

export interface HeroIllustrationProps {
  /** `full`: the tall scene behind the text. `band`: the truck and road only, for a strip below the text. */
  variant: 'full' | 'band'
}

export function HeroIllustration({ variant }: HeroIllustrationProps) {
  const full = variant === 'full'
  return (
    <Box
      component="svg"
      viewBox={full ? '0 0 800 900' : `0 ${HERO_BAND.y} ${HERO_BAND.width} ${HERO_BAND.height}`}
      preserveAspectRatio="xMidYMax slice"
      aria-hidden="true"
      sx={{ width: '100%', height: '100%', display: 'block' }}
    >
      <rect x="0" y="0" width="800" height="900" fill="#0D1A22" />
      <rect x="0" y="380" width="800" height="240" fill="#132630" />
      <rect x="0" y="470" width="800" height="150" fill="#183039" />
      {full && (
        <>
          <g fill="#D8E6E0">
            <circle cx="70" cy="330" r="1.6" opacity="0.7" />
            <circle cx="150" cy="420" r="1.2" opacity="0.5" />
            <circle cx="240" cy="300" r="1.4" opacity="0.6" />
            <circle cx="410" cy="420" r="1.2" opacity="0.5" />
            <circle cx="120" cy="470" r="1.4" opacity="0.6" />
            <circle cx="440" cy="300" r="1.6" opacity="0.6" />
          </g>
          <circle cx="330" cy="400" r="74" fill="#E9E4CF" opacity="0.10" />
          <circle cx="330" cy="400" r="38" fill="#E9E4CF" />
          <circle cx="346" cy="390" r="34" fill="#0D1A22" opacity="0.92" />
          <g>
            <circle cx="610" cy="230" r="90" fill="#24333D" />
            <circle cx="700" cy="200" r="110" fill="#1E2C35" />
            <circle cx="530" cy="270" r="66" fill="#2A3944" />
            <circle cx="800" cy="250" r="100" fill="#1B2830" />
            <rect x="460" y="260" width="370" height="80" fill="#1A262E" />
            <path
              d="M480 350 L460 400 M520 350 L500 412 M560 350 L540 400 M600 350 L580 416 M640 350 L620 404 M680 350 L660 418 M720 350 L700 402 M760 350 L740 414 M800 350 L780 406"
              stroke="#3A4D59"
              strokeWidth="4"
              strokeLinecap="round"
            />
            <path
              d="M660 340 L644 378 L660 378 L640 424"
              stroke="#E8C547"
              strokeWidth="4"
              fill="none"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </g>
        </>
      )}
      <path
        d="M0 540 C120 500 220 520 330 495 C450 468 560 500 680 480 C740 470 780 478 800 474 L800 900 L0 900 Z"
        fill="#16282A"
      />
      <path
        d="M0 600 C140 570 260 590 390 568 C520 546 640 580 800 556 L800 900 L0 900 Z"
        fill="#122220"
      />
      <rect x="0" y="650" width="800" height="250" fill="#0F1C19" />
      {full && (
        <g>
          <rect x="586" y="470" width="10" height="236" fill="#3A4449" />
          <rect x="664" y="470" width="10" height="236" fill="#3A4449" />
          <rect x="548" y="368" width="164" height="122" rx="12" fill="#0E6B4A" />
          <rect
            x="556"
            y="376"
            width="148"
            height="106"
            rx="8"
            fill="none"
            stroke="#F2F5F3"
            strokeWidth="3"
          />
          <text
            x="630"
            y="410"
            textAnchor="middle"
            fill="#F2F5F3"
            fontFamily={SIGN_FONT}
            fontSize="19"
            fontWeight="500"
            letterSpacing="1"
          >
            ROUTE B
          </text>
          <text
            x="630"
            y="452"
            textAnchor="middle"
            fill="#F2F5F3"
            fontFamily={SIGN_FONT}
            fontSize="36"
            fontWeight="600"
          >
            Chicago
          </text>
          <path
            d="M630 474 L630 462 M624 468 L630 461 L636 468"
            stroke="#F2F5F3"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      )}
      <rect x="0" y="700" width="800" height="100" fill="#15191B" />
      <rect x="0" y="700" width="800" height="4" fill="#22282B" />
      <rect x="0" y="710" width="800" height="3" fill="#7E8984" />
      <path d="M0 751 L800 751" stroke="#C9A73E" strokeWidth="4" strokeDasharray="44 30" />
      <rect x="0" y="789" width="800" height="3" fill="#7E8984" />
      <rect x="0" y="800" width="800" height="100" fill="#0D1916" />
      <path d="M588 700 L800 652 L800 772 L588 728 Z" fill="#F2E6C4" opacity="0.16" />
      <ellipse cx="330" cy="787" rx="250" ry="8" fill="#000000" opacity="0.5" />
      <g>
        <rect x="86" y="596" width="318" height="146" rx="6" fill="#DDE3DF" />
        <rect x="86" y="596" width="318" height="4" fill="#F2F5F3" />
        <rect x="86" y="724" width="318" height="18" fill="#B9C2BD" />
        <rect x="86" y="686" width="318" height="14" fill="#0E6B4A" />
        <rect x="116" y="622" width="38" height="38" rx="8" fill="#0E6B4A" />
        <path
          d="M125 652 L132 630 M145 652 L138 630"
          stroke="#FFFFFF"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <text
          x="166"
          y="652"
          fill="#0E6B4A"
          fontFamily={SIGN_FONT}
          fontSize="30"
          fontWeight="600"
          letterSpacing="0.5"
        >
          WEATHER-AWARE
        </text>
        <g fill="#E8A33A">
          <circle cx="96" cy="603" r="3" />
          <circle cx="245" cy="603" r="3" />
          <circle cx="394" cy="603" r="3" />
        </g>
        <rect x="404" y="726" width="20" height="8" fill="#3A4449" />
        <rect x="462" y="572" width="7" height="62" rx="3" fill="#7E8984" />
        <rect x="420" y="608" width="56" height="134" rx="8" fill="#0A4F37" />
        <path
          d="M472 622 L530 622 Q540 622 543 632 L552 678 L578 682 Q586 684 586 694 L586 742 L472 742 Z"
          fill="#0E6B4A"
        />
        <path d="M484 632 L528 632 L538 676 L484 676 Z" fill="#26404A" />
        <path d="M484 632 L528 632 L531 646 L484 646 Z" fill="#3B5A66" />
        <rect x="580" y="692" width="8" height="40" rx="2" fill="#0A4F37" />
        <rect x="574" y="696" width="12" height="8" rx="2" fill="#FFF4CC" />
        <rect x="566" y="734" width="26" height="10" rx="3" fill="#7E8984" />
        <rect x="488" y="736" width="46" height="18" rx="5" fill="#A5AFAA" />
        <path d="M472 690 L520 690" stroke="#0A4F37" strokeWidth="2" />
      </g>
      <g fill="#0B0E10">
        <circle cx="128" cy="764" r="23" />
        <circle cx="180" cy="764" r="23" />
        <circle cx="436" cy="764" r="23" />
        <circle cx="486" cy="764" r="23" />
        <circle cx="556" cy="764" r="23" />
      </g>
      <g fill="#6F7A76">
        <circle cx="128" cy="764" r="9" />
        <circle cx="180" cy="764" r="9" />
        <circle cx="436" cy="764" r="9" />
        <circle cx="486" cy="764" r="9" />
        <circle cx="556" cy="764" r="9" />
      </g>
    </Box>
  )
}
