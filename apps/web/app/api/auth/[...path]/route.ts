import { auth } from "@/lib/auth/server";

// Passes sign-in requests from the browser on to Neon.
export const { GET, POST, PUT, DELETE, PATCH } = auth.handler();
