import { auth } from "@/lib/auth/server";

// Sends a signed-out visitor to the sign-in page. Every page not listed here is public.
export default auth.middleware({ loginUrl: "/auth/sign-in" });

export const config = {
  matcher: ["/today/:path*", "/tasks/:path*", "/decisions/:path*", "/ledger/:path*", "/settings/:path*"],
};
