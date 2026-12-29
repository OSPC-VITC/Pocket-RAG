import { AppLayout } from "@/components/layout/AppLayout"
import { LandingFeatures, LandingFooter } from "@/components/ui/landing-content"
import { PrismaHero } from "@/components/ui/prisma-hero"
import { BackendProvider } from "@/context/BackendProvider"
import { ChatProvider } from "@/context/ChatProvider"
import { DocumentsProvider } from "@/context/DocumentsProvider"
import { SessionProvider } from "@/context/SessionProvider"
import { ToastProvider } from "@/context/ToastProvider"
import { useHashRoute, type WorkspaceRoute } from "@/lib/router"

function Landing() {
  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <main id="main-content">
        <PrismaHero />
        <LandingFeatures />
      </main>
      <LandingFooter />
    </>
  )
}

function Workspace({ route }: { route: WorkspaceRoute }) {
  return (
    <BackendProvider>
      <SessionProvider>
        <DocumentsProvider>
          <ChatProvider>
            <AppLayout route={route} />
          </ChatProvider>
        </DocumentsProvider>
      </SessionProvider>
    </BackendProvider>
  )
}

export default function App() {
  const route = useHashRoute()

  return (
    <ToastProvider>
      {route === "landing" ? <Landing /> : <Workspace route={route} />}
    </ToastProvider>
  )
}
