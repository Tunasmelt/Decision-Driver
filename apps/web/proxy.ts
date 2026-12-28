import { NextResponse, type NextRequest } from "next/server";
import { auth } from "@/lib/auth/server";

// The only sign-in calls that the app and its emailed links use. Neon offers more, and its delete-user would
// remove the sign-in but leave the user's data and Google token behind, so every other call is not found.
const SIGN_IN_CALLS =
  /^\/api\/auth\/(get-session|token|sign-in\/email|sign-up\/email|sign-out|request-password-reset|reset-password(\/[\w-]+)?|verify-email)$/;

// Sends a signed-out visitor to the sign-in page. Every page that is not in the matcher is public.
const signedInOnly = auth.middleware({ loginUrl: "/auth/sign-in" });

export default async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (!/^\/api\/auth(\/|$)/.test(decoded(pathname))) return signedInOnly(request);
  return SIGN_IN_CALLS.test(pathname) ? NextResponse.next() : new NextResponse(null, { status: 404 });
}

/** Next finds the route by the decoded path, so /%61pi/auth is /api/auth too. */
function decoded(pathname: string) {
  try {
    return decodeURIComponent(pathname);
  } catch {
    return pathname;
  }
}

export const config = {
  matcher: [
    "/api/auth/:path*",
    "/today/:path*",
    "/tasks/:path*",
    "/decisions/:path*",
    "/ledger/:path*",
    "/settings/:path*",
  ],
};
