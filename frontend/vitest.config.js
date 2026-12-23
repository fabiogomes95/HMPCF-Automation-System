import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// Testes das telas: `npm test`. Servidor e BPA são sempre de mentira.
export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    include: ["testes/**/*.test.{js,jsx}"],
    setupFiles: ["testes/preparo.js"],
    css: false,
    // um processo só: o servidor do hospital tem pouca memória sobrando
    pool: "forks",
    poolOptions: { forks: { singleFork: true } },
  },
});
