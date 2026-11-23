/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F4F1EA",
        ink: "#1B2430",
        muted: "#5C6570",
        line: "#DDD7CC",
        teal: {
          DEFAULT: "#1F4E46",
          soft: "#2F6B5E",
        },
        status: {
          pass: "#2F6B4F",
          warn: "#8A6A1F",
          fail: "#8B3A32",
        },
      },
      fontFamily: {
        sans: ["IBM Plex Sans", "system-ui", "sans-serif"],
        serif: ["Source Serif 4", "Georgia", "serif"],
      },
    },
  },
  plugins: [],
};
