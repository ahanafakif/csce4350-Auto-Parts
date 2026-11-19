import { useEffect, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

// Customer profile viewing and editing
export default function Profile() {
  const [form, setForm] = useState(null);
  const [stores, setStores] = useState([]);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  // Load customer information and available stores
  useEffect(() => {
    async function loadProfile() {
      try {
        const response = await fetch("/api/customers/me");
        const data = await response.json();

        if (!response.ok) {
          setMessage(data.error || "Unable to load profile.");
          return;
        }

        setForm(data);

        const storeResponse = await fetch("/api/stores");
        if (storeResponse.ok) {
          setStores(await storeResponse.json());
        } else {
          setMessage("Unable to load available stores.");
        }
      } catch {
        setMessage("Unable to connect to the server.");
      }
    }

    loadProfile();
  }, []);

  // Update form values when the user types
  function handleChange(event) {
    setForm({
      ...form,
      [event.target.name]: event.target.value,
    });
  }

  // Save profile changes to PostgreSQL
  async function handleSubmit(event) {
    event.preventDefault();
    setMessage("");
    setLoading(true);

    try {
      const response = await fetch("/api/customers/me", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          preferred_store_id: form.preferred_store_id
            ? Number(form.preferred_store_id)
            : null,
        }),
      });

      const data = await response.json();

      if (response.ok) {
        setMessage("Profile updated successfully!");
      } else {
        setMessage(data.error || "Unable to update profile.");
      }
    } catch {
      setMessage("Unable to connect to the server.");
    } finally {
      setLoading(false);
    }
  }

  if (!form) {
    return (
      <main className="container">
        <h1>Customer Profile</h1>
        <p>{message || "Loading profile..."}</p>
      </main>
    );
  }

  const fields = [
    ["first_name", "First Name"],
    ["last_name", "Last Name"],
    ["email", "Email"],
    ["phone", "Phone Number"],
    ["street_address", "Street Address"],
    ["city", "City"],
    ["state", "State"],
    ["postal_code", "ZIP Code"],
  ];

  return (
    <main className="container">
      <h1>Customer Profile</h1>
      <p>Username: {form.username}</p>

      <form
        onSubmit={handleSubmit}
        style={{ display: "grid", gap: "12px", maxWidth: "450px" }}
      >
        {fields.map(([name, label]) => (
          <label key={name}>
            {label}
            <input
              name={name}
              type={name === "email" ? "email" : "text"}
              value={form[name] || ""}
              onChange={handleChange}
              required
              style={{
                display: "block",
                width: "100%",
                padding: "10px",
              }}
            />
          </label>
        ))}

        <label>
          Preferred Store
          <select
            name="preferred_store_id"
            value={form.preferred_store_id ?? ""}
            onChange={handleChange}
            style={{
              display: "block",
              width: "100%",
              padding: "10px",
            }}
          >
            <option value="">No preference</option>
            {stores.map((store) => (
              <option key={store.store_id} value={store.store_id}>
                {store.store_name} - {store.city}
              </option>
            ))}
          </select>
        </label>

        <button type="submit" disabled={loading}>
          {loading ? "Saving..." : "Save Changes"}
        </button>
      </form>

      {message && <p role="status">{message}</p>}
    </main>
  );
}
