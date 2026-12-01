/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0b0d12",
        surface: "#12151e",
        elevated: "#181c28",
        border: "#252b3b",
      },
    },
  },
  plugins: [],
};
