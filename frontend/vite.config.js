import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "./", // relative asset URLs: the app is served under /<app>/ behind the approuter
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": process.env.VITE_API_URL || "http://127.0.0.1:8000" } },
});
