import type { Config } from 'tailwindcss'

/**
 * Reference design-token manifest mirrored in src/index.css (@theme for Tailwind v4).
 */
export const designTokens = {
  colors: {
    primary: { DEFAULT: '#F59E0B', light: '#FDE68A', dark: '#D97706' },
    teal: { DEFAULT: '#0D9488', light: '#CCFBF1' },
    danger: { DEFAULT: '#F87171', light: '#FEE2E2' },
    warning: '#FBBF24',
    bg: { app: '#FAF9F7', card: '#FFFFFF' },
    border: '#E5E3DF',
    text: { primary: '#1C1917', secondary: '#78716C', muted: '#A8A29E' },
    rail: { DEFAULT: '#1C1917', hover: '#292524' },
  },
} as const

const config: Config = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: designTokens.colors,
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
    },
  },
}

export default config
