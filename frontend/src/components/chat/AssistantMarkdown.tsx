import type { ComponentProps } from "react";
import ReactMarkdown from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";

import scrollbarStyles from "@/shared/styles/scrollbar.module.css";

interface AssistantMarkdownProps {
  content: string;
}

const getScrollbarClassName = (className?: string) =>
  [scrollbarStyles.scrollbar, className].filter(Boolean).join(" ");

const markdownComponents = {
  pre: ({
    node: _node,
    className,
    ...props
  }: ComponentProps<"pre"> & { node?: unknown }) => (
    <pre
      {...props}
      className={getScrollbarClassName(className)}
    />
  ),
  table: ({
    node: _node,
    className,
    ...props
  }: ComponentProps<"table"> & { node?: unknown }) => (
    <table
      {...props}
      className={getScrollbarClassName(className)}
    />
  ),
};

const AssistantMarkdown = ({ content }: AssistantMarkdownProps) => (
  <ReactMarkdown
    remarkPlugins={[remarkGfm, remarkBreaks]}
    components={markdownComponents}
  >
    {content}
  </ReactMarkdown>
);

export default AssistantMarkdown;
