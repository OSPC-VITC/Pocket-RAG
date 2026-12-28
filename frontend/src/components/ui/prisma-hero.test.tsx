import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { PrismaHero } from "@/components/ui/prisma-hero"

const REPO_URL = "https://github.com/OSPC-VITC/Pocket-RAG"

describe("PrismaHero", () => {
  it("renders the Pocket-RAG headline and primary call to action", () => {
    render(<PrismaHero />)

    expect(
      screen.getByRole("heading", { level: 1, name: "Pocket-RAG" }),
    ).toBeInTheDocument()

    const cta = screen.getByRole("link", { name: /set up pocket-rag/i })
    expect(cta).toHaveAttribute("href", `${REPO_URL}#local-setup`)
  })

  it("links primary navigation to the project documentation", () => {
    render(<PrismaHero />)

    const nav = screen.getByRole("navigation", { name: "Primary" })
    expect(nav).toBeInTheDocument()

    for (const label of [
      "Overview",
      "Features",
      "Architecture",
      "Setup",
      "GitHub",
    ]) {
      expect(screen.getByRole("link", { name: label })).toBeInTheDocument()
    }

    expect(screen.getByRole("link", { name: "GitHub" })).toHaveAttribute(
      "href",
      REPO_URL,
    )
    expect(screen.getByRole("link", { name: "Setup" })).toHaveAttribute(
      "href",
      `${REPO_URL}#local-setup`,
    )
  })

  it("accepts custom copy and CTA props", () => {
    render(
      <PrismaHero
        description="Custom pitch for a test."
        ctaLabel="Open the guide"
        ctaHref="https://example.com/guide"
      />,
    )

    expect(screen.getByText("Custom pitch for a test.")).toBeInTheDocument()
    expect(
      screen.getByRole("link", { name: /open the guide/i }),
    ).toHaveAttribute("href", "https://example.com/guide")
  })

  it("keeps the ambient video off for reduced-motion or mobile visitors", () => {
    const { container } = render(<PrismaHero />)

    expect(container.querySelector("video")).not.toBeInTheDocument()
  })
})
