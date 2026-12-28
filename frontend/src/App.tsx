import DemoOne from "@/components/ui/demo"

export default function App() {
  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <main id="main-content">
        <DemoOne />
      </main>
    </>
  )
}
