/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "var(--color-paper)",
        surface: "var(--color-surface)",
        "surface-muted": "var(--color-surface-muted)",
        ink: "var(--color-ink)",
        "ink-muted": "var(--color-ink-muted)",
        border: "var(--color-border)",
        primary: "var(--color-primary)",
        "primary-hover": "var(--color-primary-hover)",
        "primary-tint": "var(--color-primary-tint)",
        accent: "var(--color-accent)",
        "amber-bg": "var(--color-amber-bg)",
        "amber-border": "var(--color-amber-border)",
        "amber-ink": "var(--color-amber-ink)",
        "error-bg": "var(--color-error-bg)",
        "error-border": "var(--color-error-border)",
        "error-ink": "var(--color-error-ink)",
      },
      fontFamily: {
        serif: ["'Source Serif 4'", "'Noto Sans Kannada'", "Georgia", "serif"],
        sans: ["'Inter'", "'Noto Sans Kannada'", "system-ui", "sans-serif"],
      },
      borderRadius: {
        civic: "var(--radius-sm)",
        sheet: "var(--radius-md)",
      },
    },
  },
  plugins: [],
};
