/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        powder: {
          DEFAULT: '#8DB9F0',
          50: '#F2F7FD',
          100: '#E3EFFC',
          200: '#C8DFF8',
          300: '#A9CCF4',
          400: '#8DB9F0',
          500: '#5D97E3',
          600: '#3974C6',
          700: '#275599',
        },
        lavender: {
          DEFAULT: '#E9E8F8',
          50: '#F8F8FD',
          100: '#E9E8F8',
          200: '#D4D2F0',
          300: '#B8B5E3',
        },
        peach: {
          DEFAULT: '#F5B69E',
          50: '#FEF5F1',
          100: '#FCE8DF',
          200: '#F9CFC0',
          300: '#F5B69E',
          400: '#EC9372',
          500: '#D96D47',
          700: '#943F22',
        },
        ink: {
          DEFAULT: '#121C2D',
          muted: '#4A5973',
          subtle: '#64748B',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        soft: '0 4px 20px -2px rgba(18, 28, 45, 0.08), 0 1px 3px rgba(18, 28, 45, 0.05)',
        'soft-lg': '0 12px 32px -4px rgba(18, 28, 45, 0.12), 0 2px 6px rgba(18, 28, 45, 0.06)',
        peach: '0 6px 20px -4px rgba(245, 182, 158, 0.55)',
      },
    },
  },
  plugins: [],
};
