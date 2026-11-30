import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        // Palette dal logo NerdNostalgia (pastello, kawaii)
        cream: "#fff7ed",
        ink: {
          DEFAULT: "#3d2a5c",
          soft: "#6b5b8a",
          mute: "#9b8db8",
        },
        pink: {
          DEFAULT: "#f8a8c8",
          deep: "#e879a8",
          // Per il TESTO: #e879a8 sullo sfondo chiaro non arriva a 4,5:1 (WCAG AA).
          ink: "#c32166",
          soft: "#fce4ee",
        },
        mint: {
          DEFAULT: "#a8e6d4",
          deep: "#7dd1b8",
          // Per il TESTO: #7dd1b8 sullo sfondo chiaro non arriva a 4,5:1 (WCAG AA).
          ink: "#29735d",
          soft: "#e0f5ec",
        },
        sky: {
          DEFAULT: "#b8e0e8",
          deep: "#8ec5d8",
          // Per il TESTO: #8ec5d8 sullo sfondo chiaro non arriva a 4,5:1 (WCAG AA).
          ink: "#2e6f85",
          soft: "#e6f3f7",
        },
        lilac: {
          DEFAULT: "#d4c4f0",
          deep: "#a890d8",
          // Per il TESTO: #a890d8 sullo sfondo chiaro non arriva a 4,5:1 (WCAG AA).
          ink: "#7752c2",
          soft: "#efe9fa",
        },
        // DEFAULT resta il giallo pallido gia' in uso; "deep" serve alle
        // stelle delle recensioni, che sul bianco devono leggersi.
        star: {
          DEFAULT: "#fff4a8",
          deep: "#e8a317",
          // Stelle delle recensioni (grafica, serve 3:1): #e8a317 si ferma a 2,2:1.
          strong: "#b7790a",
        },
      },
      fontFamily: {
        display: ['"Fredoka"', "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ['"Manrope"', "ui-sans-serif", "system-ui", "sans-serif"],
      },
      borderRadius: {
        chonk: "32px",
        big: "24px",
      },
      boxShadow: {
        soft: "0 14px 32px -14px rgba(61, 42, 92, 0.14)",
        glow: "0 18px 40px -16px rgba(168, 144, 216, 0.4)",
        hover: "0 24px 50px -20px rgba(61, 42, 92, 0.18)",
      },
      backgroundImage: {
        "gradient-primary":
          "linear-gradient(135deg, #f8a8c8 0%, #a890d8 100%)",
        "gradient-soft":
          "linear-gradient(135deg, #f6effd 0%, #ecf5f7 50%, #ecf7f1 100%)",
      },
    },
  },
  plugins: [],
};

export default config;
