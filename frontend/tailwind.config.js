/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,jsx}",
    "./components/**/*.{js,jsx}",
  ],
  theme: {
    extend: {
      colors: {
        bg: "#fbfbf8",
        surface: "#ffffff",
        ink: "#161816",
        "ink-soft": "#6b6f66",
        "ink-faint": "#a3a69c",
        line: "#eceae2",
        navy: "#2c3654",
        "navy-soft": "#eef0f5",
        clay: "#c1793f",
        "clay-soft": "#f6e8da",
        sage: "#4a6b52",
        "sage-soft": "#e6ede7",
        rust: "#b23b28",
        "rust-soft": "#f6e2dd",
      },
      fontFamily: {
        display: ["Newsreader", "Georgia", "serif"],
        body: ["Work Sans", "sans-serif"],
        mono: ["IBM Plex Mono", "ui-monospace", "monospace"],
      },
      keyframes: {
        rise: {
          "0%": { opacity: "0", transform: "translateY(4px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        rise: "rise 0.3s ease-out both",
      },
    },
  },
  plugins: [],
};
