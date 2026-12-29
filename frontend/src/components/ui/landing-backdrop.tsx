import { useEffect, useState } from "react"

/**
 * Shared cinematic backdrop for the landing hero and the workspace shell.
 * Both screens render the exact same poster, ambient video, scrim and noise
 * layers so the app feels like a continuation of the landing page.
 */

const VIDEO_URL =
  "https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260405_170732_8a9ccda6-5cff-4628-b164-059c500a2b41.mp4"

// Unsplash photo by Lukasz Szmigiel (Scottish Highlands) — verified reachable.
// imgix's auto=format negotiates AVIF/WebP from the browser's Accept header.
const POSTER_ENDPOINT =
  "https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?auto=format&fit=crop&q=78&w="
const POSTER_URL = `${POSTER_ENDPOINT}1920`
const POSTER_SRCSET = [640, 1280, 1920]
  .map((width) => `${POSTER_ENDPOINT}${width} ${width}w`)
  .join(", ")

const AMBIENT_VIDEO_QUERY =
  "(min-width: 768px) and (prefers-reduced-motion: no-preference)"

export function LandingBackdrop() {
  const [showVideo, setShowVideo] = useState(false)

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return
    const query = window.matchMedia(AMBIENT_VIDEO_QUERY)
    const sync = () => setShowVideo(query.matches)
    sync()
    query.addEventListener("change", sync)
    return () => query.removeEventListener("change", sync)
  }, [])

  return (
    <>
      {/* Poster still: responsive, eager LCP asset under the video */}
      <img
        src={POSTER_URL}
        srcSet={POSTER_SRCSET}
        sizes="100vw"
        width={1920}
        height={1080}
        alt=""
        fetchPriority="high"
        decoding="async"
        className="absolute inset-0 h-full w-full object-cover object-center"
      />

      {/* Ambient video: desktop + no reduced-motion preference only */}
      {showVideo && (
        <video
          className="absolute inset-0 h-full w-full object-cover object-center"
          autoPlay
          loop
          muted
          playsInline
          preload="metadata"
          aria-hidden="true"
          tabIndex={-1}
          poster={POSTER_URL}
          src={VIDEO_URL}
        />
      )}

      {/* Scrim + noise texture */}
      <div
        aria-hidden="true"
        className="hero-scrim pointer-events-none absolute inset-0"
      />
      <div
        aria-hidden="true"
        className="noise-overlay pointer-events-none absolute inset-0"
      />
    </>
  )
}
