/** Loads a page from scratch, so nothing of the person who was signed in before stays in memory. */
export const openPage = (path: string) => window.location.assign(path);
