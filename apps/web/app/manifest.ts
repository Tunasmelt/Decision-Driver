import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "HowSure",
    short_name: "HowSure",
    description: "Choose what to do next, make decisions, and learn how good your judgement is.",
    id: "/",
    start_url: "/today",
    display: "standalone",
    // The same colour as --page in globals.css, which can't be used here.
    background_color: "#f4f6f8",
    theme_color: "#f4f6f8",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
