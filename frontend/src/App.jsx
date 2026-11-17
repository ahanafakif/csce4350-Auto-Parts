import { useEffect, useState } from "react";
import Register from "./pages/Register";
import Login from "./pages/Login";
import Profile from "./pages/Profile";
import PaymentMethods from "./pages/PaymentMethods";
import Employees from "./pages/Employees";
import Cart from "./pages/Cart";

export default function App() {
  const [connection, setConnection] = useState("Checking backend…");
  const [page, setPage] = useState("cart");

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
      
<nav style={{ display: "flex", gap: "10px", padding: "15px" }}>
  <button onClick={() => setPage("cart")}>Cart</button>
  <button onClick={() => setPage("register")}>Register</button>
  <button onClick={() => setPage("login")}>Login</button>
  <button onClick={() => setPage("profile")}>Profile</button>
  <button onClick={() => setPage("payment-methods")}>
     Payment Methods
  </button>
  <button onClick={() => setPage("employees")}>
     Employee Management
  </button>
</nav>

{page === "register" ? (
  <Register />
) : page === "login" ? (
  <Login />
) : page === "profile" ? (
  <Profile />
) : page === "payment-methods" ? (
  <PaymentMethods />
) : page === "employees" ? (
  <Employees />
) : (
  <Cart />
)}

    </>
  );
}
