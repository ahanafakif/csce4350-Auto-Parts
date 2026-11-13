import { useEffect, useState } from "react";
import Cart from "./pages/Cart";

export default function App() {
  const [connection, setConnection] = useState("Checking backend…");

  useEffect(() => {
    const controller = new AbortController();

    async function checkBackend() {
      try {
        const response = await fetch("/api/health", {
          signal: controller.signal,
        });

        if (!response.ok) {
          throw new Error("Backend request failed");
        }

        const data = await response.json();

        if (data.status !== "ok") {
          throw new Error("Unexpected backend response");
        }

        setConnection("Backend connected — Flask is running");
      } catch (error) {
        if (error.name !== "AbortError") {
          setConnection("Backend unavailable — check the Flask terminal");
        }
      }
    }

    checkBackend();

    return () => controller.abort();
  }, []);

  return (
    <>
      <p className="connection-status" role="status">
        {connection}
      </p>
      <Cart />
    </>
  );
}
