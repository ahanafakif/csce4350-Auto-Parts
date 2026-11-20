
import { useEffect, useRef, useState } from "react";
import DeliveryEditor from "./DeliveryEditor";
import { csrfFetch as fetch } from "../api/csrfFetch";

const STATUSES = [
  "Placed",
  "Paid",
  "Shipped",
  "Delivered",
  "Cancelled",
  "Returned",
];

export default function ManageOrders({ user }) {
  const isAdmin = user.role === "Admin";
  const [storeId, setStoreId] = useState("");
  const [status, setStatus] = useState("");
  const [stores, setStores] = useState([]);
  const [storeError, setStoreError] = useState("");
  const [result, setResult] = useState(null);
  const [refresh, setRefresh] = useState(0);
  const [cancellingId, setCancellingId] = useState(null);
  const [actionMessage, setActionMessage] = useState("");
  const cancelBusy = useRef(false);
  const [deliveryOrderId, setDeliveryOrderId] = useState(null);

  const params = new URLSearchParams();

  if (isAdmin && storeId) params.set("store_id", storeId);
  if (status) params.set("status", status);

  const query = params.toString();
  const requestKey = `${query}|${refresh}`;

  useEffect(() => {
    if (!isAdmin) return;

    const controller = new AbortController();

    async function loadStores() {
      try {
        const response = await fetch("/api/stores", {
          signal: controller.signal,
        });
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load store choices.");
        }

        setStores(data);
        setStoreError("");
      } catch (error) {
        if (error.name !== "AbortError") {
          setStoreError(error.message);
        }
      }
    }

    loadStores();
    return () => controller.abort();
  }, [isAdmin, refresh]);

  useEffect(() => {
    const controller = new AbortController();

    async function loadOrders() {
      try {
        const response = await fetch(
          `/api/admin/orders${query ? `?${query}` : ""}`,
          { signal: controller.signal },
        );
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load customer orders.");
        }

        setResult({ key: requestKey, orders: data, error: "" });
      } catch (error) {
        if (error.name !== "AbortError") {
          setResult({
            key: requestKey,
            orders: [],
            error: error.message,
          });
        }
      }
    }

    loadOrders();
    return () => controller.abort();
  }, [query, requestKey]);

  const ready = result?.key === requestKey;

  async function cancelOrder(order) {
    if (cancelBusy.current) return;

    const confirmed = window.confirm(
      `Cancel order #${order.order_id} for $${order.order_total}?\n\n` +
        "This will restore its stock and mark the simulated payment as refunded.",
    );

    if (!confirmed) return;

    cancelBusy.current = true;
    setCancellingId(order.order_id);
    setActionMessage("");

    try {
      const response = await fetch(
        `/api/admin/orders/${order.order_id}/cancel`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({}),
        },
      );

      const data = await response.json();

      if (!response.ok) {
        setActionMessage(data.error || "Unable to cancel this order.");
        return;
      }

      setActionMessage(`Order #${order.order_id}: ${data.message}`);
    } catch {
      setActionMessage(
        "Could not confirm the cancellation result. Check the refreshed " +
          "order status before retrying. Repeating cancellation will not " +
          "restore stock twice.",
      );
    } finally {
      // Refresh even after an error because the server may have completed
      // the cancellation before the connection was interrupted.
      setRefresh((value) => value + 1);
      setCancellingId(null);
      cancelBusy.current = false;
    }
  }

  return (
    <main className="container">
      <h1>Customer orders</h1>

      <p className="muted">
        {isAdmin
          ? "View orders across stores or filter by an active store."
          : `Showing orders for your assigned store (ID ${user.store_id}).`}
      </p>

      <section className="panel">
        <div
          style={{
            display: "flex",
            gap: 20,
            flexWrap: "wrap",
            alignItems: "end",
          }}
        >
          {isAdmin && (
            <label>
              Store
              <select
                value={storeId}
                onChange={(event) => setStoreId(event.target.value)}
                style={{ display: "block", padding: 10, marginTop: 6 }}
              >
                <option value="">All stores</option>
                {stores.map((store) => (
                  <option key={store.store_id} value={store.store_id}>
                    {store.store_name}
                  </option>
                ))}
              </select>
            </label>
          )}

          <label>
            Order status
            <select
              value={status}
              onChange={(event) => setStatus(event.target.value)}
              style={{ display: "block", padding: 10, marginTop: 6 }}
            >
              <option value="">All statuses</option>
              {STATUSES.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </label>

          <button onClick={() => setRefresh((value) => value + 1)}>
            Refresh
          </button>
        </div>

        {storeError && <p role="alert">{storeError}</p>}
      </section>

      {actionMessage && (
        <p className="notice" role="status">
          {actionMessage}
        </p>
      )}

      {/* Delivery editor popup */}
      {deliveryOrderId !== null && (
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
          <div
            role="dialog"
            aria-modal="true"
            aria-label={`Manage delivery for order #${deliveryOrderId}`}
            style={{
              background: "white",
              color: "#182230",
              borderRadius: 8,
              width: "100%",
              maxWidth: 650,
              maxHeight: "90vh",
              overflowY: "auto",
              padding: 24,
            }}
          >
            <h2 style={{ marginTop: 0 }}>
              Manage Delivery — Order #{deliveryOrderId}
            </h2>

            <DeliveryEditor
              key={deliveryOrderId}
              orderId={deliveryOrderId}
              onSaved={(message) => {
                setActionMessage(message);
                setDeliveryOrderId(null);
                setRefresh((value) => value + 1);
              }}
              onClose={() => {
                setDeliveryOrderId(null);
                setRefresh((value) => value + 1);
              }}
            />
          </div>
        </div>
      )}

      {!ready ? (
        <p role="status">Loading orders…</p>
      ) : result.error ? (
        <p role="alert">{result.error}</p>
      ) : result.orders.length === 0 ? (
        <p>No orders match these filters.</p>
      ) : (
        <>
          <p>{result.orders.length} matching orders</p>

          {result.orders.map((order) => (
            <article
              key={order.order_id}
              className="panel"
              style={{ marginTop: 16 }}
            >
              <h2>Order #{order.order_id}</h2>
              <p>
                <strong>Customer:</strong> {order.customer_name}
              </p>
              <p>
                <strong>Store:</strong> {order.store_name}
              </p>
              <p>
                <strong>Date:</strong>{" "}
                {new Date(order.order_date).toLocaleString()}
              </p>
              <p>
                <strong>Order status:</strong> {order.order_status}
              </p>
              <p>
                <strong>Payment:</strong>{" "}
                {order.payment_status ?? "No payment recorded"}
              </p>
              <p>
                <strong>Total:</strong> ${order.order_total}
              </p>

              {order.order_status === "Paid" &&
                order.payment_status === "Captured" && (
                  <button
                    type="button"
                    disabled={cancellingId !== null || deliveryOrderId !== null}
                    onClick={() => cancelOrder(order)}
                  >
                    {cancellingId === order.order_id
                      ? "Cancelling…"
                      : "Cancel order"}
                  </button>
                )}

              {["Paid", "Shipped", "Delivered"].includes(
                order.order_status,
              ) && (
                <button
                  type="button"
                  disabled={cancellingId !== null || deliveryOrderId !== null}
                  onClick={() => setDeliveryOrderId(order.order_id)}
                  style={{ marginLeft: 8 }}
                >
                  Manage delivery
                </button>
              )}
            </article>
          ))}
        </>
      )}
    </main>
  );
}
