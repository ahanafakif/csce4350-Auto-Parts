import { useState } from "react";
import Checkout from "./Checkout";

const sampleItems = [
  { part_id: 1, name: "Brake Pad Set", priceCents: 4599, quantity: 1 },
  { part_id: 2, name: "Oil Filter", priceCents: 1299, quantity: 2 },
  { part_id: 3, name: "Air Filter", priceCents: 1899, quantity: 1 },
];

const CART_KEY = "autoparts-demo-cart-v1";

function loadCart() {
  try {
    const saved = localStorage.getItem(CART_KEY);

    if (saved === null) {
      return sampleItems;
    }

    const parsed = JSON.parse(saved);

    const valid =
      Array.isArray(parsed) &&
      parsed.every(
        (item) =>
          item !== null &&
          Number.isSafeInteger(item.part_id) &&
          item.part_id > 0 &&
          typeof item.name === "string" &&
          Number.isSafeInteger(item.priceCents) &&
          item.priceCents >= 0 &&
          Number.isSafeInteger(item.quantity) &&
          item.quantity > 0 &&
          item.quantity <= 999,
      ) &&
      new Set(parsed.map((item) => item.part_id)).size === parsed.length;

    return valid ? parsed : sampleItems;
  } catch {
    return sampleItems;
  }
}

function money(cents) {
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
  });
}

export default function Cart() {
  const [items, setItems] = useState(loadCart);
  const [storageError, setStorageError] = useState("");
  const [showCheckout, setShowCheckout] = useState(false);
  function saveCart(nextItems) {
    setItems(nextItems);

    try {
      localStorage.setItem(CART_KEY, JSON.stringify(nextItems));
      setStorageError("");
    } catch {
      setStorageError(
        "Your browser could not save this cart. Refreshing may reset your changes.",
      );
    }
  }

  function changeQuantity(partId, change) {
    const nextItems = items.map((item) =>
      item.part_id === partId
        ? {
            ...item,
            quantity: Math.min(999, Math.max(1, item.quantity + change)),
          }
        : item,
    );

    saveCart(nextItems);
  }

  function removeItem(partId) {
    saveCart(items.filter((item) => item.part_id !== partId));
  }

  const itemCount = items.reduce((sum, item) => sum + item.quantity, 0);
  const subtotal = items.reduce(
    (sum, item) => sum + item.priceCents * item.quantity,
    0,
  );

  if (showCheckout && items.length > 0) {
    return <Checkout items={items} onBack={() => setShowCheckout(false)} />;
  }

  return (
    <main className="container">
      <header>
        <p className="brand">AUTO PARTS</p>
        <h1>Your cart</h1>
        <p className="muted">Review your items before checkout.</p>
      </header>

      <p className="notice">
        Demo only — sample parts and prices. No orders are submitted.
      </p>

      {storageError && (
        <p className="notice" role="alert">
          {storageError}
        </p>
      )}

      <div className="cart-layout">
        <section className="panel" aria-label="Cart items">
          <div className="section-heading">
            <h2>Items ({itemCount})</h2>
            <span className="muted">Sample store: Denton</span>
          </div>

          {items.length === 0 ? (
            <div className="empty-cart">
              <h3>Your cart is empty</h3>
              <p>Add the sample items again to try the cart.</p>
              <button onClick={() => saveCart(sampleItems)}>
                Load sample items
              </button>
            </div>
          ) : (
            items.map((item) => (
              <article className="cart-item" key={item.part_id}>
                <div className="item-info">
                  <h3>{item.name}</h3>
                  <p className="muted">{money(item.priceCents)} each</p>
                  <button
                    className="remove-button"
                    aria-label={`Remove ${item.name}`}
                    onClick={() => removeItem(item.part_id)}
                  >
                    Remove
                  </button>
                </div>

                <div className="quantity-controls">
                  <button
                    aria-label={`Decrease ${item.name} quantity`}
                    disabled={item.quantity === 1}
                    onClick={() => changeQuantity(item.part_id, -1)}
                  >
                    −
                  </button>
                  <span aria-label={`Quantity: ${item.quantity}`}>
                    {item.quantity}
                  </span>
                  <button
                    aria-label={`Increase ${item.name} quantity`}
                    onClick={() => changeQuantity(item.part_id, 1)}
                  >
                    +
                  </button>
                </div>

                <strong>{money(item.priceCents * item.quantity)}</strong>
              </article>
            ))
          )}
        </section>

        <aside className="panel summary">
          <h2>Order summary</h2>

          <div className="summary-row">
            <span>Items</span>
            <span>{itemCount}</span>
          </div>

          <div className="summary-row subtotal" aria-live="polite">
            <strong>Subtotal</strong>
            <strong>{money(subtotal)}</strong>
          </div>

          <p className="muted">Taxes and delivery charges are not included.</p>

          <button
            className="checkout-button"
            disabled={items.length === 0}
            onClick={() => setShowCheckout(true)}
          >
            Continue to checkout
          </button>
          <p className="muted">Demo checkout — no order will be submitted.</p>
        </aside>
      </div>
    </main>
  );
}
