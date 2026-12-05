/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["../ook_htmx/templates/*.html"],
  theme: {
    extend: {},
  },
  plugins: [require("daisyui")],
  daisyui: {
    themes: ["dark","dracula","dim","forest","light","nord","autumn","garden","emerald","valentine","luxury","sunset"],
  },
}

