import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { PrismaHero } from "@/components/ui/prisma-hero"

describe("PrismaHero", () => {
  it("renders the Pocket-RAG headline and primary call to action", () => {
    render(<PrismaHero />)

    expect(
      screen.getByRole("heading", { level: 1, name: "Pocket-RAG" }),
    ).toBeInTheDocument()

    const cta = screen.getByRole("link", { name: /get started/i })
    expect(cta).toHaveAttribute("href", "#/app")
  })

  it("limits primary navigation to Overview and Features anchors", () => {
    render(<PrismaHero />)

    const nav = screen.getByRole("navigation", { name: "Primary" })
    expect(nav).toBeInTheDocument()

    const links = screen.getAllByRole("link")
    const navLabels = Array.from(
      nav.querySelectorAll("a"),
      (link) => link.textContent,
    )
    expect(navLabels).toEqual(["Overview", "Features"])
    expect(links.filter((link) => link.closest("nav"))).toHaveLength(2)

    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute(
      "href",
      "#overview",
    )
    expect(screen.getByRole("link", { name: "Features" })).toHaveAttribute(
      "href",
      "#features",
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
