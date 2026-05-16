import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0f172a",
        paper: "#f8fafc",
        mist: "#dbeafe",
        accent: "#0f766e",
        warning: "#b45309",
        rose: "#be123c",
      },
      boxShadow: {
        card: "0 24px 80px rgba(15, 23, 42, 0.12)",
      },
      fontFamily: {
        display: ["Georgia", "serif"],
        body: ["'Trebuchet MS'", "'Segoe UI'", "sans-serif"],
      },
      backgroundImage: {
        grid: "radial-gradient(circle at 1px 1px, rgba(15, 23, 42, 0.08) 1px, transparent 0)",
      },
    },
  },
  plugins: [],
};

export default config;
