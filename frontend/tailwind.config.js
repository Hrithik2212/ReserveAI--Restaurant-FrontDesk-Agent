/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        dough: '#FAFAFA',
        'surface-alt': '#F3EFEA',
        'surface-agent': '#F1EEEA',
        'surface-user': '#F4E6DF',
        'user-border': '#E6CFC4',
        charcoal: '#232323',
        brick: '#823419',
        'brick-bg': '#843B1E',
        muted: '#5A5B5D',
        'oven-dark': '#2A1D17',
      },
      fontFamily: {
        display: ['"Space Grotesk"', '"Helvetica Neue"', 'Arial', 'sans-serif'],
        serif: ['"Alice"', 'Georgia', '"Times New Roman"', 'serif'],
        sans: ['"Inter"', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        float: '0 8px 30px rgba(35, 35, 35, 0.06), 0 1px 3px rgba(35, 35, 35, 0.04)',
        pill: '0 4px 16px rgba(35, 35, 35, 0.05), 0 1px 2px rgba(35, 35, 35, 0.04)',
        card: '0 2px 10px rgba(35, 35, 35, 0.04)',
      },
    },
  },
  plugins: [],
};
