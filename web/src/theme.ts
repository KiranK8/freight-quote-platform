import { createTheme, type CSSVariablesResolver, type MantineColorsTuple } from '@mantine/core';

// Design tokens (docs/design.md). Every palette has its main colour at index 6, the shade
// Mantine uses for filled buttons, badges and text; the index-6 colours pass 4.5:1 on white.
// prettier-ignore
const brand: MantineColorsTuple = [
  '#e8f0fa', '#d1e0f4', '#a6c2e8', '#78a2db', '#4f84cc', '#3470bd', '#1f5fad', '#194e8f',
  '#133d70', '#0f2a44',
];
// prettier-ignore
const navy: MantineColorsTuple = [
  '#e7ecf2', '#c9d6e5', '#a0b3c9', '#7790ad', '#4f6d91', '#2e4f75', '#0f2a44', '#0c2238',
  '#09192b', '#06111e',
];
// prettier-ignore
const teal: MantineColorsTuple = [
  '#eef9f9', '#cdefef', '#9edede', '#6ccccc', '#3fb9b9', '#14a3a3', '#0e7c7c', '#0b6767',
  '#085353', '#064343',
];
// prettier-ignore
const green: MantineColorsTuple = [
  '#e6f4ec', '#c8e7d3', '#9dd3b2', '#6fbe8e', '#48ac70', '#2e9e5b', '#237a46', '#1d673b',
  '#175330', '#114026',
];
// prettier-ignore
const orange: MantineColorsTuple = [
  '#fbf1e2', '#f6e0bd', '#efc98b', '#e6b05a', '#cf9333', '#b7791f', '#8f5e14', '#7a5011',
  '#65420e', '#50340b',
];
// prettier-ignore
const red: MantineColorsTuple = [
  '#fbefee', '#f6d6d4', '#ebaeaa', '#e0857f', '#d4615a', '#cb4d46', '#c2413b', '#a43631',
  '#862c28', '#68221f',
];
// prettier-ignore
const amber: MantineColorsTuple = [
  '#fef6ea', '#fdebd0', '#fad9a5', '#f7c779', '#f4b45a', '#f2a541', '#d98d2a', '#b47220',
  '#8f5a18', '#6b4312',
];

export const theme = createTheme({
  colors: { brand, navy, teal, green, orange, red, amber },
  primaryColor: 'brand',
  primaryShade: 6,
  black: '#1b2430',
  fontFamily: 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  headings: {
    fontFamily: 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
    sizes: {
      h1: { fontSize: '2rem', fontWeight: '700', lineHeight: '1.2' },
      h2: { fontSize: '1.5rem', fontWeight: '600', lineHeight: '1.25' },
      h3: { fontSize: '1.25rem', fontWeight: '600', lineHeight: '1.3' },
      h4: { fontSize: '1.0625rem', fontWeight: '600', lineHeight: '1.35' },
    },
  },
  fontSizes: { xs: '0.8125rem', sm: '0.875rem', md: '1rem', lg: '1.125rem', xl: '1.25rem' },
  lineHeights: { md: '1.55' },
  spacing: { xs: '0.5rem', sm: '1rem', md: '1.5rem', lg: '2rem', xl: '3rem' },
  radius: { xs: '4px', sm: '8px', md: '12px', lg: '12px', xl: '16px' },
  defaultRadius: 'sm',
  shadows: { xs: 'var(--fq-shadow-1)', sm: 'var(--fq-shadow-1)', md: 'var(--fq-shadow-2)' },
  respectReducedMotion: true,
  autoContrast: true, // dark text on light fills (amber badge), white on dark ones
  focusRing: 'auto',
  components: {
    Paper: { defaultProps: { radius: 'md' } },
    Card: { defaultProps: { radius: 'md', withBorder: true, shadow: 'xs' } },
    Modal: { defaultProps: { radius: 'md' } },
  },
});

// Light variants (badges, light buttons, alerts): the token background with its text colour,
// every pair at least 4.5:1 (docs/design.md); muted text and error red from the tokens.
export const cssVariables: CSSVariablesResolver = () => ({
  variables: {},
  light: {
    '--mantine-color-dimmed': '#5b6776',
    '--mantine-color-error': '#c2413b',
    '--mantine-color-text': '#1b2430',
    '--mantine-color-default-border': '#e3e8ef',
    '--mantine-color-brand-light': '#e8f0fa',
    '--mantine-color-brand-light-color': '#1f5fad',
    '--mantine-color-teal-light': '#eef9f9',
    '--mantine-color-teal-light-color': '#0e7c7c',
    '--mantine-color-green-light': '#e6f4ec',
    '--mantine-color-green-light-color': '#237a46',
    '--mantine-color-orange-light': '#fbf1e2',
    '--mantine-color-orange-light-color': '#8f5e14',
    '--mantine-color-red-light': '#fbefee',
    '--mantine-color-red-light-color': '#c2413b',
    '--mantine-color-navy-light': '#e7ecf2',
    '--mantine-color-navy-light-color': '#0f2a44',
    '--mantine-color-gray-light': '#e3e8ef',
    '--mantine-color-gray-light-color': '#1b2430',
    '--mantine-color-amber-light': '#fef6ea',
    '--mantine-color-amber-light-color': '#1b2430',
  },
  dark: {},
});
