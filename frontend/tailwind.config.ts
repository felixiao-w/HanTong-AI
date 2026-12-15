import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: [
    "variant",
    ["&:is(.dark, .dark *)", '&:is([data-theme="dark"], [data-theme="dark"] *)'],
  ],
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-sans)",
          "var(--font-hanzi-sans)",
          "system-ui",
          "sans-serif",
        ],
        mono: [
          "var(--font-mono)",
          "ui-monospace",
          "SFMono-Regular",
          "monospace",
        ],
        "hanzi-display": [
          "var(--font-hanzi-serif)",
          "var(--font-hanzi-sans)",
          "serif",
        ],
        "hanzi-body": [
          "var(--font-hanzi-sans)",
          "var(--font-sans)",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};

export default config;
