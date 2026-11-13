import { useState } from "react";

export default function Checkout({ items, onBack }) {
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const subtotal = items.reduce(
    (sum, item) => sum + item.priceCents * item.quantity,
    0,
  );

  async function previewCheckout(event) {
    event.preventDefault();

    if (submitting) return;

    const fields = new FormData(event.currentTarget);
    const shipping = Object.fromEntries(
      ["name", "street", "city", "state", "postal"].map((field) => [
        field,
        String(fields.get(field) ?? "").trim(),
      ]),
    );

    setSubmitting(true);
    setMessage("");

    try {
      const response = await fetch("/api/demo/checkout-preview", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          shipping,
          items: items.map((item) => ({
            part_id: item.part_id,
            quantity: item.quantity,
          })),
          payment: fields.get("payment"),
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        setMessage(data.error || "Please check your checkout information.");
        return;
      }

      setMessage(data.message);
    } catch {
      setMessage(
        "Could not reach the checkout service. Check that Flask is running and try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="container">
      <button type="button" onClick={onBack}>
        ← Back to cart
      </button>

      <h1>Checkout</h1>

      <p className="notice">
        Demo only. Use fictional shipping information. Payment options simulate
        results; no real card details are needed.
      </p>

      <div className="cart-layout">
        <section className="panel">
          <h2>Shipping information</h2>
          <p className="muted">Fulfilling store: Denton (sample store)</p>

          <form
            className="checkout-form"
            onSubmit={previewCheckout}
            onChange={() => setMessage("")}
          >
            <label>
              Full name
              <input name="name" autoComplete="name" required />
            </label>

            <label>
              Street address
              <input name="street" autoComplete="address-line1" required />
            </label>

            <label>
              City
              <input name="city" autoComplete="address-level2" required />
            </label>

            <label>
              State
              <input
                name="state"
                autoComplete="address-level1"
                placeholder="TX"
                required
              />
            </label>

            <label>
              ZIP code
              <input
                name="postal"
                autoComplete="postal-code"
                inputMode="numeric"
                pattern="[0-9]{5}(-[0-9]{4})?"
                title="Enter a five-digit ZIP code or ZIP+4."
                required
              />
            </label>

            <label>
              Simulated payment result
              <select name="payment" defaultValue="success">
                <option value="success">Demo approval</option>
                <option value="decline">Demo decline</option>
              </select>
            </label>

            <button
              className="preview-button"
              type="submit"
              disabled={items.length === 0 || submitting}
            >
              {submitting ? "Checking…" : "Preview checkout"}
            </button>

            {message && <p role="status">{message}</p>}
          </form>
        </section>

        <aside className="panel summary">
          <h2>Order summary</h2>

          {items.map((item) => (
            <div className="summary-row" key={item.part_id}>
              <span>
                {item.name} × {item.quantity}
              </span>
              <span>
                ${((item.priceCents * item.quantity) / 100).toFixed(2)}
              </span>
            </div>
          ))}

          <div className="summary-row subtotal">
            <strong>Subtotal</strong>
            <strong>${(subtotal / 100).toFixed(2)}</strong>
          </div>

          <p className="muted">
            Taxes and delivery charges are not included. Final prices and
            availability will be checked by the server when real checkout is
            connected.
          </p>
        </aside>
      </div>
    </main>
  );
}
