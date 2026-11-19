import { useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

// Customer registration form
export default function Register({ onRegistered }) {
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    username: "",
    email: "",
    password: "",
    phone: "",
    street_address: "",
    city: "",
    state: "",
    postal_code: "",
  });

  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  function handleChange(event) {
    setForm({
      ...form,
      [event.target.name]: event.target.value,
    });
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setMessage("");
    setLoading(true);

    try {
      const response = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });

      const data = await response.json();

      if (response.ok) {
        onRegistered();
      } else {
        setMessage(data.error || "Registration failed.");
      }
    } catch {
      setMessage("Unable to connect to the server.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="container">
      <h1>Customer Registration</h1>
      <p>Create an account to order auto parts.</p>

      <form
        onSubmit={handleSubmit}
        style={{ display: "grid", gap: "12px", maxWidth: "450px" }}
      >
        {[
          ["first_name", "First Name"],
          ["last_name", "Last Name"],
          ["username", "Username"],
          ["email", "Email"],
          ["password", "Password"],
          ["phone", "Phone Number"],
          ["street_address", "Street Address"],
          ["city", "City"],
          ["state", "State (TX)"],
          ["postal_code", "ZIP Code"],
        ].map(([name, label]) => (
          <label key={name}>
            {label}
            <input
              style={{ display: "block", width: "100%", padding: "10px" }}
              name={name}
              type={
                name === "password"
                  ? "password"
                  : name === "email"
                    ? "email"
                    : "text"
              }
              value={form[name]}
              onChange={handleChange}
              required
            />
          </label>
        ))}

        <button type="submit" disabled={loading}>
          {loading ? "Creating Account..." : "Register"}
        </button>
      </form>

      {message && <p role="status">{message}</p>}
    </main>
  );
}
