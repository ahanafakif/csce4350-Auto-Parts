import { useEffect, useState } from "react";
import Checkout from "./Checkout";
import { csrfFetch as fetch } from "../api/csrfFetch";

const CART_KEY = "autoparts-store-cart-v2";

function loadCart() {
  try {
    const saved = JSON.parse(localStorage.getItem(CART_KEY));

    if (
      saved &&
      Number.isSafeInteger(saved.storeId) &&
      saved.storeId > 0 &&
      Array.isArray(saved.lines) &&
      saved.lines.every(
        (line) =>
          line &&
          Number.isSafeInteger(line.part_id) &&
          line.part_id > 0 &&
          Number.isSafeInteger(line.quantity) &&
          line.quantity >= 1 &&
          line.quantity <= 999,
      ) &&
      new Set(saved.lines.map((line) => line.part_id)).size ===
        saved.lines.length
    ) {
      return saved;
    }
  } catch {
    // Start empty if browser storage is unavailable or invalid.
  }

  return { storeId: null, lines: [] };
}

function money(cents) {
  return (cents / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
  });
}

export default function Cart() {
  const [cart, setCart] = useState(loadCart);
  const [stores, setStores] = useState([]);
  const [catalog, setCatalog] = useState(null);
  const [error, setError] = useState("");
  const [storageError, setStorageError] = useState("");
  const [showCheckout, setShowCheckout] = useState(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadStores() {
      try {
        const response = await fetch("/api/stores", {
          signal: controller.signal,
        });

        if (!response.ok) throw new Error("Unable to load stores.");

        setStores(await response.json());
      } catch (err) {
        if (err.name !== "AbortError") setError(err.message);
      }
    }

    loadStores();
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!cart.storeId) return;

    const controller = new AbortController();

    async function loadParts() {
      try {
        const response = await fetch(
          `/api/checkout/parts?store_id=${cart.storeId}`,
          { signal: controller.signal },
        );
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load parts.");
        }

        setCatalog(data);
        setError("");
      } catch (err) {
        if (err.name !== "AbortError") setError(err.message);
      }
    }

    loadParts();
    return () => controller.abort();
  }, [cart.storeId]);

  function saveCart(nextCart) {
    setCart(nextCart);

    try {
      localStorage.setItem(CART_KEY, JSON.stringify(nextCart));
      setStorageError("");
    } catch {
      setStorageError("Your cart could not be saved for the next visit.");
    }
  }

  function changeStore(event) {
    const nextStoreId = Number(event.target.value);

    if (nextStoreId === cart.storeId) return;

    if (
      cart.lines.length > 0 &&
      !window.confirm("Changing stores will clear your cart. Continue?")
    ) {
      return;
    }

    setCatalog(null);
    setError("");
    setShowCheckout(false);
    saveCart({ storeId: nextStoreId, lines: [] });
  }

  const ready = catalog !== null && catalog.store_id === cart.storeId;

  const parts = ready ? catalog.parts : [];

  const items = cart.lines.map((line) => {
    const part = parts.find((entry) => entry.part_id === line.part_id);

    return {
      ...line,
      name: part?.name ?? "Unavailable part",
      priceCents: part?.priceCents ?? 0,
      stock: part?.stock ?? 0,
      available: Boolean(part?.stocked && part.stock > 0),
    };
  });

  function setQuantity(partId, quantity) {
    const part = parts.find((entry) => entry.part_id === partId);

    if (
      !part?.stocked ||
      !Number.isSafeInteger(quantity) ||
      quantity < 1 ||
      quantity > Math.min(part.stock, 999)
    ) {
      return;
    }

    const exists = cart.lines.some((line) => line.part_id === partId);

    const lines = exists
      ? cart.lines.map((line) =>
          line.part_id === partId ? { ...line, quantity } : line,
        )
      : [...cart.lines, { part_id: partId, quantity }];

    saveCart({ ...cart, lines });
  }

  function removeItem(partId) {
    saveCart({
      ...cart,
      lines: cart.lines.filter((line) => line.part_id !== partId),
    });
  }

  const invalidCart = items.some(
    (item) => !item.available || item.quantity > item.stock,
  );

  const subtotal = items.reduce(
    (sum, item) => sum + item.priceCents * item.quantity,
    0,
  );

  const itemCount = items.reduce((sum, item) => sum + item.quantity, 0);

  if (showCheckout && ready) {
    return (
      <Checkout
        items={items}
        store={{
          store_id: catalog.store_id,
          store_name: catalog.store_name,
        }}
        onBack={() => setShowCheckout(false)}
        onOrderCreated={() => setCart((current) => ({ ...current, lines: [] }))}
      />
    );
  }

  return (
    <main className="container">
      <p className="brand">AUTO PARTS</p>
      <h1>Parts and cart</h1>

      <p className="notice">
        Parts and availability come from the database. Checkout is still a
        preview; no stock is reserved and no orders are created.
      </p>

      <label>
        <strong>Choose your store </strong>
        <select value={cart.storeId ?? ""} onChange={changeStore}>
          <option value="" disabled>
            Select a store
          </option>
          {stores.map((store) => (
            <option key={store.store_id} value={store.store_id}>
              {store.store_name}
            </option>
          ))}
        </select>
      </label>

      {error && <p role="alert">{error} Try refreshing the page.</p>}
      {storageError && <p role="alert">{storageError}</p>}

      {!cart.storeId && <p>Select a store to browse its parts.</p>}
      {cart.storeId && !ready && !error && <p>Loading parts…</p>}

      {ready && (
        <>
          <section className="panel" style={{ marginTop: 24 }}>
            <h2>Parts at {catalog.store_name}</h2>

            {parts.length === 0 && <p>No parts are available.</p>}

            {parts.map((part) => {
              const quantity =
                cart.lines.find((line) => line.part_id === part.part_id)
                  ?.quantity ?? 0;

              const canAdd =
                part.stocked && quantity < Math.min(part.stock, 999);

              return (
                <article className="cart-item" key={part.part_id}>
                  <div className="item-info">
                    <h3>{part.name}</h3>
                    <p className="muted">{part.part_number}</p>
                    <p>{money(part.priceCents)}</p>
                    <p className="muted">
                      {!part.stocked
                        ? "Not stocked at this store"
                        : part.stock === 0
                          ? "Out of stock"
                          : `${part.stock} available`}
                    </p>
                  </div>

                  <button
                    disabled={!canAdd}
                    onClick={() => setQuantity(part.part_id, quantity + 1)}
                  >
                    Add to cart
                  </button>
                </article>
              );
            })}
          </section>

          <div className="cart-layout" style={{ marginTop: 24 }}>
            <section className="panel">
              <h2>Your cart ({itemCount})</h2>

              {items.length === 0 && <p>Your cart is empty.</p>}

              {items.map((item) => (
                <article className="cart-item" key={item.part_id}>
                  <div className="item-info">
                    <h3>{item.name}</h3>
                    <p>{money(item.priceCents)} each</p>

                    {(!item.available || item.quantity > item.stock) && (
                      <p role="alert">
                        Availability changed. Remove this item or reduce its
                        quantity to the available amount.
                      </p>
                    )}

                    <button
                      className="remove-button"
                      onClick={() => removeItem(item.part_id)}
                    >
                      Remove
                    </button>
                  </div>

                  <div className="quantity-controls">
                    <button
                      aria-label={`Decrease ${item.name} quantity`}
                      disabled={item.quantity <= 1 || !item.available}
                      onClick={() =>
                        setQuantity(
                          item.part_id,
                          Math.min(item.quantity - 1, item.stock),
                        )
                      }
                    >
                      −
                    </button>
                    <span>{item.quantity}</span>
                    <button
                      aria-label={`Increase ${item.name} quantity`}
                      disabled={
                        !item.available ||
                        item.quantity >= Math.min(item.stock, 999)
                      }
                      onClick={() =>
                        setQuantity(item.part_id, item.quantity + 1)
                      }
                    >
                      +
                    </button>
                  </div>

                  <strong>{money(item.priceCents * item.quantity)}</strong>
                </article>
              ))}
            </section>

            <aside className="panel summary">
              <h2>Order summary</h2>
              <p>{catalog.store_name}</p>

              <div className="summary-row">
                <span>Subtotal</span>
                <strong>{money(subtotal)}</strong>
              </div>

              <p className="muted">
                Taxes and delivery are not included. Prices and stock must be
                checked again when an order is placed.
              </p>

              <button
                className="checkout-button"
                disabled={items.length === 0 || invalidCart}
                onClick={() => setShowCheckout(true)}
              >
                Continue to checkout
              </button>
            </aside>
          </div>
        </>
      )}
    </main>
  );
}
