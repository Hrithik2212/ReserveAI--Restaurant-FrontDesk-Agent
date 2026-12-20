import React from 'react';
import ReactMarkdown, { Components } from 'react-markdown';
import remarkBreaks from 'remark-breaks';
import remarkGfm from 'remark-gfm';

type MarkdownTextProps = {
  content: string;
};

const components: Components = {
  p: ({ children }) => (
    <p className="mb-2 last:mb-0 break-words leading-[1.48]">{children}</p>
  ),
  h1: ({ children }) => (
    <h1 className="text-[15.5px] font-semibold text-charcoal mt-3 first:mt-0 mb-1.5 leading-snug">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="text-[14.5px] font-semibold text-charcoal mt-2.5 first:mt-0 mb-1.5 leading-snug">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="text-[14px] font-semibold text-charcoal mt-2.5 first:mt-0 mb-1 leading-snug">
      {children}
    </h3>
  ),
  h4: ({ children }) => (
    <h4 className="text-[13.5px] font-semibold text-charcoal mt-2 first:mt-0 mb-1 leading-snug">
      {children}
    </h4>
  ),
  h5: ({ children }) => (
    <h5 className="text-[13px] font-semibold text-charcoal mt-2 first:mt-0 mb-1 leading-snug">
      {children}
    </h5>
  ),
  h6: ({ children }) => (
    <h6 className="text-[12.5px] font-semibold text-muted uppercase tracking-wide mt-2 first:mt-0 mb-1 leading-snug">
      {children}
    </h6>
  ),
  strong: ({ children }) => (
    <strong className="font-semibold text-charcoal">{children}</strong>
  ),
  em: ({ children }) => <em className="italic">{children}</em>,
  del: ({ children }) => (
    <del className="line-through text-muted">{children}</del>
  ),
  ul: ({ children }) => (
    <ul className="list-disc pl-5 my-1.5 first:mt-0 last:mb-0 space-y-1">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal pl-5 my-1.5 first:mt-0 last:mb-0 space-y-1">
      {children}
    </ol>
  ),
  li: ({ children }) => (
    <li className="pl-0.5 leading-[1.48] break-words [&>p]:mb-0.5 [&>p:last-child]:mb-0">
      {children}
    </li>
  ),
  input: ({ type, checked }) => {
    if (type === 'checkbox') {
      return (
        <input
          type="checkbox"
          checked={Boolean(checked)}
          readOnly
          className="mr-1.5 align-middle accent-brick rounded"
        />
      );
    }
    return null;
  },
  a: ({ href, children }) => (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="text-brick font-medium underline decoration-brick/40 underline-offset-2 hover:decoration-brick break-words"
    >
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-2 first:mt-0 last:mb-0 pl-3 border-l-2 border-brick/45 text-muted italic [&>p]:mb-1 [&>p:last-child]:mb-0">
      {children}
    </blockquote>
  ),
  code: ({ children }) => (
    <code className="font-mono text-[12.5px] bg-white/80 border border-charcoal/10 text-charcoal px-1.5 py-0.5 rounded-md break-words">
      {children}
    </code>
  ),
  pre: ({ children }) => (
    <pre className="my-2 first:mt-0 last:mb-0 overflow-x-auto thin-scroll rounded-xl bg-oven-dark text-[#FAF6F2] p-3 text-[12.5px] leading-[1.5] font-mono [&_code]:bg-transparent [&_code]:border-0 [&_code]:p-0 [&_code]:text-inherit [&_code]:rounded-none [&_code]:text-[inherit]">
      {children}
    </pre>
  ),
  hr: () => <hr className="my-2.5 border-charcoal/10" />,
  table: ({ children }) => (
    <div className="my-2 first:mt-0 last:mb-0 overflow-x-auto thin-scroll rounded-xl border border-charcoal/10 bg-white/80">
      <table className="w-full border-collapse text-left text-[12.5px] leading-snug">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => (
    <thead className="bg-surface-alt/90 border-b border-charcoal/10">
      {children}
    </thead>
  ),
  tbody: ({ children }) => (
    <tbody className="divide-y divide-charcoal/[0.06]">{children}</tbody>
  ),
  th: ({ children }) => (
    <th className="px-2.5 py-1.5 font-semibold text-charcoal whitespace-nowrap">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="px-2.5 py-1.5 text-charcoal/90 align-top">{children}</td>
  ),
  img: ({ src, alt }) => (
    <img
      src={src}
      alt={alt ?? ''}
      loading="lazy"
      className="my-2 max-w-full rounded-xl border border-charcoal/8 object-cover"
    />
  ),
};

export const MarkdownText: React.FC<MarkdownTextProps> = ({ content }) => {
  return (
    <div className="min-w-0 break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks]}
        components={components}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
};
