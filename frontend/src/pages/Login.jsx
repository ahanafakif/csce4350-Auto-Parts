
import { useState } from "react";

// Customer login form
export default function Login() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [accountType, setAccountType] = useState("customer");
  const [message, setMessage] = useState("");

  async function handleSubmit(event) {
    event.preventDefault();
    setMessage("");

    
    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            username,
            password,
            account_type: accountType
        })
      });

      const data = await response.json();

      if (response.ok) {
        setMessage(`Welcome, ${data.username}!`);

        // Verify that the user's login session is active
        const check = await fetch("/api/auth/me");
        const user = await check.json();

        console.log("Logged in user:", user);
      } else {
        setMessage(data.error || "Login failed.");
      }
    } catch {
      setMessage("Unable to connect to the server.");
    }
  }


  // Logs out the current user and clears their session
  async function handleLogout() {
    try {
      const response = await fetch("/api/auth/logout", {
        method: "POST"
      });

      if (response.ok) {
        setMessage("Logged out successfully!");
        setPassword("");
      } else {
        setMessage("Logout failed.");
      }
    } catch {
      setMessage("Unable to connect to the server.");
    }
  }




  return (
    <main className="container">
      <h1>{accountType === "customer" ? "Customer Login" : "Employee Login"}</h1>

      <form onSubmit={handleSubmit}
        style={{ display: "grid", gap: "12px", maxWidth: "450px" }}>



        <label>
          Account Type
          <select
              value={accountType}
              onChange={(event) => setAccountType(event.target.value)}
          >
              <option value="customer">Customer</option>
              <option value="employee">Employee</option>
          </select>
        </label>


        <label>
          Username
          <input
            style={{ display: "block", width: "100%", padding: "10px" }}
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
          />
        </label>

        <label>
          Password
          <input
            style={{ display: "block", width: "100%", padding: "10px" }}
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </label>

        <button type="submit">Login</button>
      </form>
      <button type="button" onClick={handleLogout}>
        Logout
      </button>

      {message && <p role="status">{message}</p>}
    </main>
  );
}
