import type { Config } from 'tailwindcss';
const config: Config = { content: ['./app/**/*.{js,ts,jsx,tsx}', './components/**/*.{js,ts,jsx,tsx}'], theme: { extend: { colors: { ink: '#10131d', panel: '#171b28', line: '#292f40', muted: '#8992a8', accent: '#8b7cff' } } }, plugins: [] };
export default config;
