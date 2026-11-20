
import { useEffect, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

const emptyCard = {
  card_brand: "Visa",
  card_last_four: "",
  exp_month: 12,
  exp_year: 2028,
  billing_postal_code: "",
  is_default: false,
};

export default function PaymentMethods() {
  const [methods, setMethods] = useState([]);
  const [form, setForm] = useState({ ...emptyCard });
  const [editingId, setEditingId] = useState(null);
  const [popupOpen, setPopupOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [formError, setFormError] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadMethods() {
    try {
      const response = await fetch("/api/payment-methods");
      const data = await response.json();

      if (response.ok) {
        setMethods(data);
      } else {
        setMessage(data.error || "Unable to load cards.");
      }
    } catch {
      setMessage("Unable to connect to the server.");
    }
  }

  useEffect(() => {
    const controller = new AbortController();

    async function loadInitialMethods() {
      try {
        const response = await fetch("/api/payment-methods", {
          signal: controller.signal,
        });
        const data = await response.json();

        if (controller.signal.aborted) return;

        if (!response.ok) {
          throw new Error(data.error || "Unable to load cards.");
        }

        setMethods(data);
      } catch (err) {
        if (!controller.signal.aborted) {
          setMessage(err.message || "Unable to load cards.");
        }
      }
    }

    loadInitialMethods();
    return () => controller.abort();
  }, []);

  function handleChange(event) {
    const { name, value, type, checked } = event.target;

    setForm({
      ...form,
      [name]: type === "checkbox" ? checked : value,
    });
  }

  function openAdd() {
    setForm({ ...emptyCard });
    setEditingId(null);
    setFormError("");
    setPopupOpen(true);
  }

  function openEdit(card) {
    setForm({
      card_brand: card.card_brand,
      card_last_four: card.card_last_four,
      exp_month: card.exp_month,
      exp_year: card.exp_year,
      billing_postal_code: card.billing_postal_code,
      is_default: card.is_default,
    });

    setEditingId(card.payment_method_id);
    setFormError("");
    setPopupOpen(true);
  }

  function closePopup() {
    if (loading) return;
    setPopupOpen(false);
    setEditingId(null);
    setForm({ ...emptyCard });
    setFormError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setFormError("");
    setLoading(true);

    const url = editingId !== null
      ? `/api/payment-methods/${editingId}`
      : "/api/payment-methods";

    try {
      const response = await fetch(url, {
        method: editingId !== null ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          exp_month: Number(form.exp_month),
          exp_year: Number(form.exp_year),
        }),
      });

      const data = await response.json();

      if (response.ok) {
        setMessage(data.message);
        setPopupOpen(false);
        setEditingId(null);
        setForm({ ...emptyCard });
        await loadMethods();
      } else {
        setFormError(data.error || "Unable to save card.");
      }
    } catch {
      setFormError("Unable to connect to the server.");
    } finally {
      setLoading(false);
    }
  }

  async function deleteCard(id) {
    if (!window.confirm("Delete this saved payment method?")) {
      return;
    }

    setMessage("");

    try {
      const response = await fetch(`/api/payment-methods/${id}`, {
        method: "DELETE",
      });

      const data = await response.json();

      if (response.ok) {
        setMessage(data.message);
        await loadMethods();
      } else {
        setMessage(data.error || "Unable to delete card.");
      }
    } catch {
      setMessage("Unable to connect to the server.");
    }
  }

  return (
    <main className="container">
      <h1>Saved Payment Methods</h1>
      <p>Manage your simulated payment methods.</p>

      <button type="button" onClick={openAdd}>
        Add Payment Method
      </button>

      <h2>Your Saved Cards</h2>

      {methods.length === 0 && (
        <p>No saved payment methods found.</p>
      )}

      {methods.map((card) => (
        <div
          key={card.payment_method_id}
          style={{
            border: "1px solid #aaa",
            padding: 15,
            marginBottom: 12,
            borderRadius: 6,
          }}
        >
          <strong>
            {card.card_brand} ending in {card.card_last_four}
          </strong>

          {card.is_default && <span> (Default)</span>}

          <p>
            Expires: {card.exp_month}/{card.exp_year}
          </p>

          <p>Billing ZIP: {card.billing_postal_code}</p>

          <button type="button" onClick={() => openEdit(card)}>
            Edit
          </button>{" "}

          <button
            type="button"
            onClick={() => deleteCard(card.payment_method_id)}
          >
            Delete
          </button>
        </div>
      ))}

      {message && <p role="status">{message}</p>}

      <p>Demo only. Do not enter real payment card information.</p>

      {popupOpen && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 1000,
            background: "rgba(0, 0, 0, 0.5)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: 20,
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-label={
              editingId !== null
                ? "Edit Payment Method"
                : "Add Payment Method"
            }
            style={{
              background: "white",
              color: "#182230",
              borderRadius: 8,
              width: "100%",
              maxWidth: 500,
              maxHeight: "90vh",
              overflowY: "auto",
              padding: 24,
            }}
          >
            <h2 style={{ marginTop: 0 }}>
              {editingId !== null
                ? "Edit Payment Method"
                : "Add Payment Method"}
            </h2>

            {formError && (
              <p role="alert" style={{ color: "#a32323" }}>
                {formError}
              </p>
            )}

            <form
              onSubmit={handleSubmit}
              style={{ display: "grid", gap: 12 }}
            >
              <label style={{ display: "grid", gap: 6 }}>
                Card Brand
                <select
                  name="card_brand"
                  value={form.card_brand}
                  onChange={handleChange}
                >
                  {["Visa", "Mastercard", "Amex", "Discover"].map(
                    (brand) => (
                      <option key={brand} value={brand}>
                        {brand}
                      </option>
                    )
                  )}
                </select>
              </label>

              {[
                ["card_last_four", "Last Four Digits"],
                ["exp_month", "Expiration Month"],
                ["exp_year", "Expiration Year"],
                ["billing_postal_code", "Billing ZIP Code"],
              ].map(([name, label]) => (
                <label
                  key={name}
                  style={{ display: "grid", gap: 6 }}
                >
                  {label}
                  <input
                    name={name}
                    type={
                      name.startsWith("exp_") ? "number" : "text"
                    }
                    value={form[name]}
                    onChange={handleChange}
                    required
                  />
                </label>
              ))}

              <label>
                <input
                  type="checkbox"
                  name="is_default"
                  checked={form.is_default}
                  onChange={handleChange}
                />
                {" "}Set as default payment method
              </label>

              <div
                style={{
                  display: "flex",
                  gap: 10,
                  marginTop: 10,
                }}
              >
                <button type="submit" disabled={loading}>
                  {loading
                    ? "Saving..."
                    : editingId !== null
                      ? "Save Changes"
                      : "Add Payment Method"}
                </button>

                <button
                  type="button"
                  onClick={closePopup}
                  disabled={loading}
                >
                  Cancel
                </button>
              </div>
            </form>

            <p className="muted">
              Demo only. Do not enter real card information.
            </p>
          </section>
        </div>
      )}
    </main>
  );
}
