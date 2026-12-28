import createClient from "openapi-fetch";
import type { paths } from "./schema";

export type { components, paths } from "./schema";

export const createApiClient = (options?: Parameters<typeof createClient<paths>>[0]) =>
  createClient<paths>({ baseUrl: "/api", ...options });
