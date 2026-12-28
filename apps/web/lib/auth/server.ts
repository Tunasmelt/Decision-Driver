import { createNeonAuth } from "@neon/auth/next/server";

// Both values come from the environment. See apps/web/.env.example.
export const auth = createNeonAuth({
  baseUrl: process.env.NEON_AUTH_BASE_URL!,
  cookies: { secret: process.env.NEON_AUTH_COOKIE_SECRET! },
});
