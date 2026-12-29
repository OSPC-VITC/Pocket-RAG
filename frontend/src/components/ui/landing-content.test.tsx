import { render, screen, within } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { LandingFeatures, LandingFooter } from "@/components/ui/landing-content"

describe("LandingFeatures", () => {
  it("continues the landing page with overview, status, features and tech stack", () => {
    render(<LandingFeatures />)

    expect(
      screen.getByRole("heading", { level: 2, name: /lightweight retrieval/i }),
    ).toBeInTheDocument()
    expect(screen.getByText("Current status")).toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 3, name: "Features" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 3, name: "Tech stack" })).toBeInTheDocument()

    for (const feature of [
      "Backend RAG service",
      "Provider abstraction",
      "Evaluation",
      "Safe by default",
      "Frontend workspace",
      "CI and automation",
      "Pinned dependencies",
      "Schema validation",
    ]) {
      expect(screen.getByRole("heading", { level: 4, name: feature })).toBeInTheDocument()
    }

    const table = screen.getByRole("table")
    expect(within(table).getByRole("columnheader", { name: "Layer" })).toBeInTheDocument()
    expect(within(table).getByRole("rowheader", { name: "Backend runtime" })).toBeInTheDocument()
    expect(within(table).getByRole("rowheader", { name: "CI/CD and deps" })).toBeInTheDocument()
  })
})

describe("LandingFooter", () => {
  it("closes the landing page with project context and workspace links", () => {
    render(<LandingFooter />)

    expect(screen.getByText("A lightweight, stateless RAG workspace. Bring your documents, ask in plain language, and trace every answer back to the sources it came from.")).toBeInTheDocument()

    const footerNav = screen.getByRole("navigation", { name: "Footer" })
    expect(within(footerNav).getByRole("link", { name: "Overview" })).toHaveAttribute("href", "#overview")
    expect(within(footerNav).getByRole("link", { name: "Features" })).toHaveAttribute("href", "#features")
    expect(within(footerNav).getByRole("link", { name: "Open workspace" })).toHaveAttribute("href", "#/app")
  })
})
