import { Check, Copy } from "lucide-react"
import {
  Children,
  cloneElement,
  isValidElement,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react"
import ReactMarkdown, { type Components } from "react-markdown"
import remarkGfm from "remark-gfm"

import { copyToClipboard } from "@/lib/clipboard"
import type { Citation } from "@/types/chat"

const CITATIONS_DONE = "data-citations-done"

function splitCitations(text: string, citations: Citation[]): ReactNode {
  if (citations.length === 0 || !text.includes("[")) return text
  const parts: ReactNode[] = []
  const pattern = /\[(\d+)\]/g
  let lastIndex = 0
  let match = pattern.exec(text)
  while (match !== null) {
    const marker = match[0]
    const index = Number(match[1])
    const start = match.index
    if (index >= 1 && index <= citations.length) {
      if (start > lastIndex) parts.push(text.slice(lastIndex, start))
      parts.push(
        <sup
          key={`cite-${start}`}
          className="citation-marker"
          aria-label={`Source ${index}`}
        >
          {marker}
        </sup>,
      )
      lastIndex = start + marker.length
    }
    match = pattern.exec(text)
  }
  if (parts.length === 0) return text
  if (lastIndex < text.length) parts.push(text.slice(lastIndex))
  return parts
}

/**
 * Wrap explicit inline markers such as [1] only when the answer actually
 * carries numbered citations. Plain bracketed text stays untouched.
 */
function withCitations(children: ReactNode, citations: Citation[]): ReactNode {
  if (citations.length === 0) return children
  return Children.map(children, (child) => {
    if (typeof child === "string") return splitCitations(child, citations)
    if (isValidElement<Record<string, unknown>>(child)) {
      if (child.props[CITATIONS_DONE] === true) return child
      if (child.type === InlineCode) return child
      const nested = child.props.children as ReactNode
      if (nested === undefined) {
        return cloneElement(child, { [CITATIONS_DONE]: true })
      }
      return cloneElement(child, { [CITATIONS_DONE]: true }, withCitations(nested, citations))
    }
    return child
  })
}

function InlineCode({ children }: { children?: ReactNode }) {
  return <code className="inline-code">{children}</code>
}

function CodeBlock({ language, code }: { language: string; code: string }) {
  const [copied, setCopied] = useState<"idle" | "copied" | "failed">("idle")
  const timer = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      if (timer.current !== null) window.clearTimeout(timer.current)
    }
  }, [])

  const onCopy = async () => {
    const ok = await copyToClipboard(code)
    setCopied(ok ? "copied" : "failed")
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => setCopied("idle"), 1800)
  }

  return (
    <div className="code-block">
      <div className="code-block__bar">
        <span className="code-block__lang">{language === "text" ? "code" : language}</span>
        <button type="button" className="code-block__copy" onClick={() => void onCopy()}>
          {copied === "copied" ? (
            <Check className="size-3.5" aria-hidden="true" />
          ) : (
            <Copy className="size-3.5" aria-hidden="true" />
          )}
          {copied === "copied" ? "Copied" : copied === "failed" ? "Copy failed" : "Copy"}
        </button>
      </div>
      <pre className="code-block__pre">
        <code>{code}</code>
      </pre>
    </div>
  )
}

export interface MarkdownContentProps {
  content: string
  citations?: Citation[]
}

/** Markdown renderer for assistant answers: GFM tables, code blocks, citations. */
export function MarkdownContent({ content, citations = [] }: MarkdownContentProps) {
  const components = useMemo<Components>(() => {
    const cite = (children: ReactNode) => withCitations(children, citations)

    return {
      p: ({ children }) => <p>{cite(children)}</p>,
      li: ({ children }) => <li>{cite(children)}</li>,
      td: ({ children }) => <td>{cite(children)}</td>,
      th: ({ children }) => <th>{cite(children)}</th>,
      blockquote: ({ children }) => <blockquote>{cite(children)}</blockquote>,
      h1: ({ children }) => <h1>{cite(children)}</h1>,
      h2: ({ children }) => <h2>{cite(children)}</h2>,
      h3: ({ children }) => <h3>{cite(children)}</h3>,
      h4: ({ children }) => <h4>{cite(children)}</h4>,
      a: ({ href, children }) => (
        <a href={href} target="_blank" rel="noopener noreferrer">
          {cite(children)}
        </a>
      ),
      img: ({ src, alt }) =>
        typeof src === "string" && /^(https?:|mailto:)/i.test(src) ? (
          <a href={src} target="_blank" rel="noopener noreferrer">
            {alt || "Linked image"}
          </a>
        ) : (
          <span>{alt || "Image"}</span>
        ),
      code: InlineCode,
      pre: ({ children }) => {
        const child = Children.toArray(children)[0]
        if (isValidElement<{ className?: string; children?: ReactNode }>(child)) {
          const className = child.props.className ?? ""
          const match = /language-([\w-]+)/.exec(className)
          const raw = child.props.children
          const code =
            typeof raw === "string"
              ? raw.replace(/\n$/, "")
              : Array.isArray(raw)
                ? raw.map(String).join("").replace(/\n$/, "")
                : String(raw ?? "")
          return <CodeBlock language={match?.[1] ?? "text"} code={code} />
        }
        return <pre>{children}</pre>
      },
      table: ({ children }) => (
        <div className="table-scroll">
          <table>{children}</table>
        </div>
      ),
    }
  }, [citations])

  return (
    <div className="prose-chat">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  )
}
