import { useEffect, useState } from "react";

import Login from "./pages/Login";
import Register from "./pages/Register";
import Cart from "./pages/Cart";
import Profile from "./pages/Profile";
import PaymentMethods from "./pages/PaymentMethods";
import Employees from "./pages/Employees";
import Catalog from "./pages/Catalog";
import PartEditor from "./pages/PartEditor";
import Inventory from "./pages/Inventory";
import SupplierOrders from "./pages/SupplierOrders";
import OrderHistory from "./pages/OrderHistory";
import ManageOrders from "./pages/ManageOrders";
import Returns from "./pages/Returns";
import OrdersReport from "./pages/OrdersReport";
import { csrfFetch as fetch } from "./api/csrfFetch";

export default function App() {
  const [user, setUser] = useState(null);
  const [page, setPage] = useState("login");
  const [checkingSession, setCheckingSession] = useState(true);
  const [message, setMessage] = useState("");

  // Restore an existing Flask login session
  useEffect(() => {
    async function checkSession() {
      try {
        const response = await fetch("/api/auth/me");

        if (response.ok) {
          const data = await response.json();
          setUser(data);
          setPage("home");
        }
      } catch {
        setMessage("Unable to connect to the backend.");
      } finally {
        setCheckingSession(false);
      }
    }

    checkSession();
  }, []);

  // Called after a successful login
  function handleLogin(userData) {
    setUser(userData);
    setPage("home");
    setMessage("");
  }

  // End the Flask session
  async function handleLogout() {
    try {
      const response = await fetch("/api/auth/logout", {
        method: "POST",
      });

      if (!response.ok) {
        setMessage("Unable to log out.");
        return;
      }

      setUser(null);
      setPage("login");
      setMessage("");
    } catch {
      setMessage("Unable to connect to the server.");
    }
  }

  if (checkingSession) {
    return <p>Checking login session...</p>;
  }

  const isCustomer = user?.account_type === "customer";
  const isEmployee = user?.account_type === "employee";

  const isManager = isEmployee && ["Manager", "Admin"].includes(user.role);

  function renderPage() {
    // Public pages: Login and customer registration only
    if (!user) {
      if (page === "catalog") {
        return <Catalog user={null} />;
      }

      if (page === "register") {
        return <Register onRegistered={() => setPage("login")} />;
      }

      return <Login onLogin={handleLogin} />;
    }

    // Customer workspace
    if (isCustomer) {
      switch (page) {
        case "profile":
          return <Profile />;

        case "payment-methods":
          return <PaymentMethods />;

        case "catalog":
          return <Catalog user={user} />;

        case "cart":
          return <Cart />;

        case "orders":
          return <OrderHistory />;

        default:
          return (
            <main className="container">
              <h1>Customer Dashboard</h1>
              <p>Welcome to Retail Auto Parts!</p>
              <p>Use the navigation above to manage your account or shop.</p>
            </main>
          );
      }
    }

    // Employee workspace
    if (isEmployee) {
      if (page === "employees" && isManager) {
        return <Employees user={user} />;
      }

      if (page === "catalog") return <Catalog user={user} />;
      if (page === "inventory") return <Inventory user={user} />;
      if (page === "supplier-orders") return <SupplierOrders user={user} />;
      if (page === "part-editor" && isManager) return <PartEditor />;

      if (page === "customer-orders") {
        return <ManageOrders user={user} />;
      }

      if (page === "returns") {
        return <Returns />;
      }

      if (page === "order-reports") {
        return <OrdersReport user={user} />;
      }

      return (
        <main className="container">
          <h1>Employee Dashboard</h1>
          <p>Welcome to the store management system.</p>
          <p>Role: {user.role}</p>
          <p>Store ID: {user.store_id}</p>
        </main>
      );
    }

    return <p>Unknown account type.</p>;
  }

  return (
    <>
      <header style={{ padding: "15px" }}>
        <h2>Retail Auto Parts System</h2>

        <nav
          style={{
            display: "flex",
            gap: "10px",
            flexWrap: "wrap",
          }}
        >
          {!user && (
            <>
              <button onClick={() => setPage("login")}>Login</button>

              <button onClick={() => setPage("register")}>Register</button>

              <button onClick={() => setPage("catalog")}>Browse Catalog</button>
            </>
          )}

          {isCustomer && (
            <>
              <button onClick={() => setPage("home")}>Home</button>

              <button onClick={() => setPage("catalog")}>Catalog</button>

              <button onClick={() => setPage("cart")}>Cart / Checkout</button>

              <button onClick={() => setPage("orders")}>My Orders</button>

              <button onClick={() => setPage("profile")}>My Profile</button>

              <button onClick={() => setPage("payment-methods")}>
                Payment Methods
              </button>
            </>
          )}

          {isEmployee && (
            <>
              <button onClick={() => setPage("home")}>Home</button>

              <button onClick={() => setPage("catalog")}>Catalog</button>

              <button onClick={() => setPage("inventory")}>Inventory</button>

              <button onClick={() => setPage("supplier-orders")}>
                Supplier Orders
              </button>

              <button onClick={() => setPage("customer-orders")}>
                Customer Orders
              </button>

              <button onClick={() => setPage("returns")}>Returns</button>

              <button onClick={() => setPage("order-reports")}>
                Order Reports
              </button>

              {isManager && (
                <button onClick={() => setPage("part-editor")}>
                  Part Maintenance
                </button>
              )}

              {isManager && (
                <button onClick={() => setPage("employees")}>
                  Employee Management
                </button>
              )}
            </>
          )}

          {user && <button onClick={handleLogout}>Logout</button>}
        </nav>
      </header>

      {message && <p role="alert">{message}</p>}

      {renderPage()}
    </>
  );
}
