import { useEffect, useState } from "react";

export default function Checkout({ items, store, onBack }) {
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [paymentMethods, setPaymentMethods] = useState([]);
  const [paymentMethodId, setPaymentMethodId] = useState("");
  const [loadingMethods, setLoadingMethods] = useState(true);
  const [paymentError, setPaymentError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    async function loadPaymentMethods() {
      try {
        const response = await fetch("/api/payment-methods", {
          signal: controller.signal,
        });

        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load payment methods.");
        }

        setPaymentMethods(data);

        const defaultMethod = data.find((method) => method.is_default);
        const selectedMethod = defaultMethod ?? data[0];

        setPaymentMethodId(
          selectedMethod ? String(selectedMethod.payment_method_id) : "",
        );
      } catch (error) {
        if (error.name !== "AbortError") {
          setPaymentError(error.message);
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoadingMethods(false);
        }
      }
    }

    loadPaymentMethods();
    return () => controller.abort();
  }, []);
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
          store_id: store.store_id,
          payment_method_id: Number(paymentMethodId),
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
          <p className="muted">Fulfilling store: {store.store_name}</p>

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

            {loadingMethods ? (
              <p>Loading saved payment methods…</p>
            ) : paymentError ? (
              <p role="alert">{paymentError}</p>
            ) : paymentMethods.length === 0 ? (
              <p role="alert">
                No saved payment methods. Open Payment Methods in the
                navigation, add a simulated card, then return to checkout.
              </p>
            ) : (
              <label>
                Saved simulated card
                <select
                  name="payment_method_id"
                  value={paymentMethodId}
                  onChange={(event) => setPaymentMethodId(event.target.value)}
                  required
                >
                  {paymentMethods.map((method) => (
                    <option
                      key={method.payment_method_id}
                      value={method.payment_method_id}
                    >
                      {method.card_brand} ending in {method.card_last_four}
                      {method.is_default ? " — Default" : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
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
              disabled={
                items.length === 0 ||
                submitting ||
                loadingMethods ||
                Boolean(paymentError) ||
                !paymentMethodId
              }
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
