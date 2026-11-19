import { useEffect, useRef, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

export default function Checkout({ items, store, onBack, onOrderCreated }) {
  const [methods, setMethods] = useState([]);
  const [methodId, setMethodId] = useState("");
  const [customerId, setCustomerId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [pending, setPending] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const busy = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadCheckout() {
      try {
        const options = { signal: controller.signal };
        const userResponse = await fetch("/api/auth/me", options);
        const user = await userResponse.json();

        if (!userResponse.ok || user.account_type !== "customer") {
          throw new Error("Please log in as a customer.");
        }

        const response = await fetch("/api/payment-methods", options);
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load payment methods.");
        }

        const key = `autoparts-pending-order-${user.customer_id}`;
        const saved = sessionStorage.getItem(key);

        setCustomerId(user.customer_id);
        setMethods(data);

        const preferred = data.find((method) => method.is_default) ?? data[0];
        setMethodId(preferred ? String(preferred.payment_method_id) : "");

        if (saved) {
          const attempt = JSON.parse(saved);

          if (!attempt || typeof attempt.request_id !== "string") {
            throw new Error("Saved checkout information is invalid.");
          }

          setPending(attempt);
        }
      } catch (error) {
        if (error.name !== "AbortError") {
          setLoadError(error.message);
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    loadCheckout();
    return () => controller.abort();
  }, []);

  const subtotal = items.reduce(
    (sum, item) => sum + item.priceCents * item.quantity,
    0,
  );

  async function sendOrder(payload) {
    if (busy.current) return;

    busy.current = true;
    setSubmitting(true);
    setMessage("");

    const key = `autoparts-pending-order-${customerId}`;

    try {
      // Check the session again in case another tab changed accounts.
      const userResponse = await fetch("/api/auth/me");
      const user = await userResponse.json();

      if (
        !userResponse.ok ||
        user.account_type !== "customer" ||
        user.customer_id !== customerId
      ) {
        setMessage("Your login changed. Sign in again and reopen checkout.");
        return;
      }

      // Save BEFORE sending. A network failure must not lose the request ID.
      sessionStorage.setItem(key, JSON.stringify(payload));
      setPending(payload);

      let response;
      let data;

      try {
        response = await fetch("/api/orders", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });

        data = await response.json();
      } catch {
        setMessage(
          "The result is unknown. Use Retry saved checkout below. " +
            "It reuses the same request ID to avoid a duplicate order.",
        );
        return;
      }

      if (!response.ok) {
        // Keep uncertain results and request-ID conflicts for safe retries.
        const requestConflict =
          response.status === 409 &&
          /request ID|completed result/i.test(data.error ?? "");

        if (
          [400, 404, 409, 415].includes(response.status) &&
          !requestConflict
        ) {
          sessionStorage.removeItem(key);
          setPending(null);
        }

        setMessage(data.error || "Checkout failed. Please try again.");
        return;
      }

      if (
        !Number.isInteger(data.order_id) ||
        typeof data.order_total !== "string"
      ) {
        setMessage("Unexpected response. Retry the saved checkout.");
        return;
      }

      // Clear persistent cart data before removing the recovery request.
      localStorage.removeItem("autoparts-store-cart-v2");
      sessionStorage.removeItem(key);
      setPending(null);
      setConfirmation(data);
      onOrderCreated();
    } catch {
      setMessage(
        "Checkout could not finish. Browser storage may be unavailable. " +
          "Keep this page open; any saved request can be retried safely.",
      );
    } finally {
      busy.current = false;
      setSubmitting(false);
    }
  }

  function submitOrder(event) {
    event.preventDefault();

    if (busy.current || pending || !customerId || !methodId) return;

    const fields = new FormData(event.currentTarget);

    const payload = {
      request_id: crypto.randomUUID(),
      store_id: store.store_id,
      payment_method_id: Number(methodId),
      payment: fields.get("payment"),
      shipping: Object.fromEntries(
        ["name", "street", "city", "state", "postal"].map((field) => [
          field,
          String(fields.get(field) ?? "").trim(),
        ]),
      ),
      items: items.map((item) => ({
        part_id: item.part_id,
        quantity: item.quantity,
      })),
    };

    sendOrder(payload);
  }

  if (confirmation) {
    return (
      <main className="container">
        <h1>Order confirmed</h1>
        <section className="panel">
          <p>
            <strong>Order number:</strong> {confirmation.order_id}
          </p>
          <p>
            <strong>Total:</strong> ${confirmation.order_total}
          </p>
          <p>
            <strong>Status:</strong> {confirmation.order_status}
          </p>
          <p>
            <strong>Payment:</strong> {confirmation.payment_status}
          </p>
          <p className="notice">
            Payment was simulated. No real card was charged.
          </p>
          <button onClick={() => window.location.reload()}>
            Return to dashboard
          </button>
        </section>
      </main>
    );
  }

  if (loading) return <main className="container">Loading checkout…</main>;

  if (loadError) {
    return (
      <main className="container">
        <p role="alert">{loadError}</p>
        <button onClick={onBack}>Back to cart</button>
      </main>
    );
  }

  if (pending) {
    return (
      <main className="container">
        <h1>Resolve saved checkout</h1>
        <p>
          A checkout attempt is awaiting confirmation. Retry that exact request
          before starting another purchase.
        </p>
        <p>Store ID: {pending.store_id}</p>
        <p>The saved request uses its original items and shipping details.</p>
        <button disabled={submitting} onClick={() => sendOrder(pending)}>
          {submitting ? "Checking…" : "Retry saved checkout"}
        </button>
        {message && <p role="status">{message}</p>}
      </main>
    );
  }

  return (
    <main className="container">
      <button disabled={submitting} onClick={onBack}>
        ← Back to cart
      </button>

      <h1>Checkout</h1>
      <p className="notice">
        This creates an order and deducts inventory. Payment is simulated; no
        real card is charged. Use fictional shipping details.
      </p>

      <div className="cart-layout">
        <section className="panel">
          <h2>Shipping and payment</h2>
          <p>Fulfilling store: {store.store_name}</p>

          <form className="checkout-form" onSubmit={submitOrder}>
            {[
              ["name", "Full name", "name", 100],
              ["street", "Street address", "address-line1", 150],
              ["city", "City", "address-level2", 60],
              ["state", "State abbreviation", "address-level1", 2],
              ["postal", "ZIP code", "postal-code", 10],
            ].map(([name, label, autoComplete, maxLength]) => (
              <label key={name}>
                {label}
                <input
                  name={name}
                  autoComplete={autoComplete}
                  maxLength={maxLength}
                  pattern={
                    name === "state"
                      ? "[A-Za-z]{2}"
                      : name === "postal"
                        ? "[0-9]{5}(-[0-9]{4})?"
                        : undefined
                  }
                  required
                />
              </label>
            ))}

            {methods.length === 0 ? (
              <p role="alert">
                Add a simulated card under Payment Methods, then reopen
                checkout.
              </p>
            ) : (
              <label>
                Saved simulated card
                <select
                  value={methodId}
                  onChange={(event) => setMethodId(event.target.value)}
                  required
                >
                  {methods.map((method) => (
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
                <option value="success">Approve</option>
                <option value="decline">Decline</option>
              </select>
            </label>

            <button
              className="preview-button"
              disabled={submitting || !methodId || items.length === 0}
              type="submit"
            >
              {submitting
                ? "Placing order…"
                : "Place order — simulated payment"}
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
            <strong>Estimated total</strong>
            <strong>${(subtotal / 100).toFixed(2)}</strong>
          </div>
          <p className="muted">
            The server uses current database prices. This class-project version
            does not add tax or delivery charges.
          </p>
        </aside>
      </div>
    </main>
  );
}
