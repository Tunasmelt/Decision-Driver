import Markdown, { type Components } from "react-markdown";

// Notes may hold text from anywhere. react-markdown shows no raw HTML and drops links such as javascript:.
const components: Components = {
  // Loading an image would tell its server that, and from where, the notes were read.
  img: ({ alt }) => alt,
  a: ({ href, title, children }) => (
    <a href={href} title={title} target="_blank" rel="noopener noreferrer nofollow">
      {children}
    </a>
  ),
  // The page has its own title and section headings, so those in notes come below them.
  h1: ({ children }) => <h3 className="text-lg">{children}</h3>,
  h2: ({ children }) => <h4>{children}</h4>,
  h3: ({ children }) => <h5>{children}</h5>,
  h4: ({ children }) => <h6>{children}</h6>,
  h5: ({ children }) => <h6>{children}</h6>,
  h6: ({ children }) => <h6>{children}</h6>,
};

const look = [
  "flex flex-col gap-3 wrap-anywhere",
  "[&_:is(h3,h4,h5,h6)]:font-semibold",
  "[&_a]:text-accent [&_a]:underline [&_a]:underline-offset-2",
  "[&_ul]:list-disc [&_ol]:list-decimal [&_:is(ul,ol)]:pl-6 [&_li]:my-1",
  "[&_blockquote]:border-l-2 [&_blockquote]:border-line [&_blockquote]:pl-4 [&_blockquote]:text-muted",
  "[&_code]:font-mono [&_code]:text-sm",
  "[&_pre]:overflow-x-auto [&_pre]:rounded-lg [&_pre]:border [&_pre]:border-line [&_pre]:bg-surface [&_pre]:p-3",
  "[&_hr]:border-line",
].join(" ");

export function Notes({ children }: { children: string }) {
  return (
    <div className={look}>
      <Markdown components={components}>{children}</Markdown>
    </div>
  );
}
