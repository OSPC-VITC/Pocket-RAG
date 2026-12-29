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

  it("renders no extra navigation or section links beyond the Get Started CTA", () => {
    render(<PrismaHero />)

    expect(screen.queryByRole("navigation")).not.toBeInTheDocument()
    const links = screen.getAllByRole("link")
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveTextContent(/get started/i)
    expect(screen.queryByRole("link", { name: /overview|features/i })).not.toBeInTheDocument()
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
