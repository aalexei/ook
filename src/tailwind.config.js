/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["../ook_htmx/templates/*.html"],
  theme: {
    extend: {},
  },
  plugins: [require("daisyui")],
  daisyui: {
    themes: false,
  },
}

