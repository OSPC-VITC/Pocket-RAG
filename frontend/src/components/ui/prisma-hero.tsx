import { motion, useInView, useReducedMotion } from "framer-motion"
import { ArrowRight } from "lucide-react"
import { useRef } from "react"

import { LandingBackdrop } from "@/components/ui/landing-backdrop"
import { cn } from "@/lib/utils"

/* ---------------- WordsPullUp ---------------- */
interface WordsPullUpProps {
  text: string
  className?: string
  showAsterisk?: boolean
}

export const WordsPullUp = ({
  text,
  className = "",
  showAsterisk = false,
}: WordsPullUpProps) => {
  const ref = useRef<HTMLDivElement>(null)
  const isInView = useInView(ref, { once: true })
  const shouldReduceMotion = useReducedMotion()
  const words = text.split(" ")

  return (
    <div ref={ref} className={cn("flex flex-wrap", className)}>
      {words.map((word, i) => {
        const isLast = i === words.length - 1
        return (
          <motion.span
            key={`${word}-${i}`}
            initial={shouldReduceMotion ? false : { y: 20, opacity: 0 }}
            animate={
              shouldReduceMotion || isInView
                ? { y: 0, opacity: 1 }
                : { y: 20, opacity: 0 }
            }
            transition={{
              duration: 0.6,
              delay: shouldReduceMotion ? 0 : i * 0.08,
              ease: [0.16, 1, 0.3, 1],
            }}
            className="relative inline-block"
            style={{ marginRight: isLast ? 0 : "0.25em" }}
          >
            {word}
            {showAsterisk && isLast && (
              <span
                aria-hidden="true"
                className="absolute top-[0.18em] -right-[0.28em] font-display text-[0.32em] text-amber"
              >
                *
              </span>
            )}
          </motion.span>
        )
      })}
    </div>
  )
}

/* ---------------- WordsPullUpMultiStyle ---------------- */
interface Segment {
  text: string
  className?: string
}

interface WordsPullUpMultiStyleProps {
  segments: Segment[]
  className?: string
}

export const WordsPullUpMultiStyle = ({
  segments,
  className = "",
}: WordsPullUpMultiStyleProps) => {
  const ref = useRef<HTMLDivElement>(null)
  const isInView = useInView(ref, { once: true })
  const shouldReduceMotion = useReducedMotion()

  const words: { word: string; className?: string }[] = []
  segments.forEach((seg) => {
    seg.text.split(" ").forEach((w) => {
      if (w) words.push({ word: w, className: seg.className })
    })
  })

  return (
    <div
      ref={ref}
      className={cn("flex flex-wrap justify-center", className)}
    >
      {words.map((w, i) => (
        <motion.span
          key={`${w.word}-${i}`}
          initial={shouldReduceMotion ? false : { y: 20, opacity: 0 }}
          animate={
            shouldReduceMotion || isInView
              ? { y: 0, opacity: 1 }
              : { y: 20, opacity: 0 }
          }
          transition={{
            duration: 0.6,
            delay: shouldReduceMotion ? 0 : i * 0.08,
            ease: [0.16, 1, 0.3, 1],
          }}
          className={cn("inline-block", w.className)}
          style={{ marginRight: i === words.length - 1 ? 0 : "0.25em" }}
        >
          {w.word}
        </motion.span>
      ))}
    </div>
  )
}

/* ---------------- Hero ---------------- */
const navItems = [
  { label: "Overview", href: "#overview" },
  { label: "Features", href: "#features" },
] as const

export interface PrismaHeroProps {
  /** Short product pitch shown beside the headline. */
  description?: string
  /** Label for the primary call to action. */
  ctaLabel?: string
  /** Destination for the primary call to action. */
  ctaHref?: string
}

const PrismaHero = ({
  description = "Pocket-RAG is a small, local-first retrieval workspace. Add your documents, ask in plain language, and check every answer against the sources it came from.",
  ctaLabel = "Get Started",
  ctaHref = "#/app",
}: PrismaHeroProps) => {
  const shouldReduceMotion = useReducedMotion()

  const entrance = (delay: number) => ({
    initial: shouldReduceMotion ? false : ({ y: 20, opacity: 0 } as const),
    animate: { y: 0, opacity: 1 },
    transition: {
      duration: shouldReduceMotion ? 0 : 0.8,
      delay: shouldReduceMotion ? 0 : delay,
      ease: [0.16, 1, 0.3, 1] as const,
    },
  })

  return (
    <section
      id="overview"
      aria-labelledby="hero-heading"
      className="min-h-svh w-full bg-ink p-2 sm:p-3"
    >
      <div className="relative flex min-h-[calc(100svh-1rem)] w-full flex-col overflow-hidden rounded-2xl bg-ink-raised sm:min-h-[calc(100svh-1.5rem)] md:rounded-hero">
        <LandingBackdrop />

        {/* Navbar */}
        <nav
          aria-label="Primary"
          className="absolute left-1/2 top-0 z-20 -translate-x-1/2"
        >
          <div className="flex items-center gap-3 rounded-b-2xl bg-ink px-4 sm:gap-6 md:gap-10 md:rounded-b-3xl md:px-8">
            {navItems.map((item) => (
              <a
                key={item.label}
                href={item.href}
                className="inline-flex min-h-12 items-center whitespace-nowrap text-xs text-paper/80 transition-colors duration-150 hover:text-paper focus-visible:text-paper focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-focus sm:text-sm"
              >
                {item.label}
              </a>
            ))}
          </div>
        </nav>

        {/* Hero content */}
        <div className="relative z-10 flex flex-1 flex-col justify-end px-4 pb-4 pt-24 sm:px-6 sm:pb-6 md:px-10 md:pb-8">
          <div className="grid grid-cols-12 items-end gap-x-4 gap-y-6">
            <div className="col-span-12 lg:col-span-8">
              <h1
                id="hero-heading"
                aria-label="Pocket-RAG"
                className="font-display text-[clamp(6rem,21vw,23rem)] font-normal leading-[0.78] tracking-[-0.045em] text-paper"
              >
                <span aria-hidden="true" className="block">
                  <WordsPullUp text="Pocket" showAsterisk />
                  <motion.span
                    initial={
                      shouldReduceMotion ? false : { y: 20, opacity: 0 }
                    }
                    animate={{ y: 0, opacity: 1 }}
                    transition={{
                      duration: shouldReduceMotion ? 0 : 0.7,
                      delay: shouldReduceMotion ? 0 : 0.24,
                      ease: [0.16, 1, 0.3, 1],
                    }}
                    className="block pl-[0.34em] italic"
                  >
                    RAG
                  </motion.span>
                </span>
              </h1>
            </div>

            <div className="col-span-12 flex flex-col gap-5 pb-2 lg:col-span-4 lg:pb-8">
              <motion.p
                {...entrance(0.5)}
                className="max-w-[42ch] text-base leading-relaxed text-paper/90 sm:text-[1.0625rem]"
              >
                {description}
              </motion.p>

              <motion.a
                {...entrance(0.68)}
                href={ctaHref}
                className="group inline-flex min-h-12 items-center gap-3 self-start rounded-full bg-paper pl-5 pr-1.5 text-base font-medium tracking-[-0.01em] text-ink transition-colors duration-200 hover:bg-amber focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-focus active:scale-[0.98] motion-reduce:transform-none"
              >
                {ctaLabel}
                <span
                  aria-hidden="true"
                  className="flex size-9 items-center justify-center rounded-full bg-ink text-paper transition-transform duration-200 group-hover:scale-105 group-active:scale-95 motion-reduce:transform-none"
                >
                  <ArrowRight className="size-4" strokeWidth={1.75} />
                </span>
              </motion.a>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

export { PrismaHero }
export default PrismaHero
