import { useEffect, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

export default function OrderHistory() {
  const [selectedId, setSelectedId] = useState(null);
  const [result, setResult] = useState(null);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const url =
          selectedId === null
            ? "/api/orders/mine"
            : `/api/orders/${selectedId}`;

        const response = await fetch(url, {
          signal: controller.signal,
        });
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load orders.");
        }

        setResult({ selectedId, data, error: "" });
      } catch (error) {
        if (error.name !== "AbortError") {
          setResult({ selectedId, data: null, error: error.message });
        }
      }
    }

    load();
    return () => controller.abort();
  }, [selectedId]);

  const ready = result && result.selectedId === selectedId;

  function goTo(id) {
    setResult(null);
    setSelectedId(id);
  }

  return (
    <main className="container">
      <h1>{selectedId === null ? "My orders" : `Order #${selectedId}`}</h1>

      {selectedId !== null && (
        <button onClick={() => goTo(null)}>← Back to orders</button>
      )}

      {!ready ? (
        <p>Loading…</p>
      ) : result.error ? (
        <p role="alert">{result.error}</p>
      ) : selectedId === null ? (
        <>
          {result.data.length === 0 && <p>You have no orders yet.</p>}

          {result.data.map((order) => (
            <article
              className="panel"
              key={order.order_id}
              style={{ marginTop: 16 }}
            >
              <h2>Order #{order.order_id}</h2>
              <p>{order.store_name}</p>
              <p>{new Date(order.order_date).toLocaleString()}</p>
              <p>Status: {order.order_status}</p>
              <p>Total: ${order.order_total}</p>
              <button onClick={() => goTo(order.order_id)}>View details</button>
            </article>
          ))}
        </>
      ) : (
        <OrderDetails order={result.data} />
      )}
    </main>
  );
}

function OrderDetails({ order }) {
  return (
    <section className="panel" style={{ marginTop: 20 }}>
      <p>
        <strong>Store:</strong> {order.store_name}
      </p>
      <p>
        <strong>Date:</strong> {new Date(order.order_date).toLocaleString()}
      </p>
      <p>
        <strong>Status:</strong> {order.order_status}
      </p>

      <h2>Purchased items</h2>
      {order.items.map((item) => (
        <article className="cart-item" key={item.part_id}>
          <div className="item-info">
            <h3>{item.name}</h3>
            <p>
              {item.quantity} × ${item.unit_price}
            </p>
            <p className="muted">Line discount: ${item.discount}</p>
          </div>
          <strong>${item.line_total}</strong>
        </article>
      ))}

      <h2>Total: ${order.order_total}</h2>

      <h2>Shipping address</h2>
      <p>
        {order.shipping.street}
        <br />
        {order.shipping.city}, {order.shipping.state} {order.shipping.postal}
      </p>

      <h2>Payment</h2>
      {order.payment ? (
        <p>
          {order.payment.type} — {order.payment.status} — $
          {order.payment.amount}
        </p>
      ) : (
        <p>No payment recorded.</p>
      )}
      <p className="muted">
        This class project uses simulated payments; no real money is charged.
      </p>

      <h2>Delivery</h2>
      {order.delivery ? (
        <>
          <p>
            {order.delivery.method} — {order.delivery.status}
          </p>
          <p>Promised date: {order.delivery.promised_date ?? "Not set"}</p>
          <p>Actual date: {order.delivery.delivery_date ?? "Not delivered"}</p>
          <p>Carrier: {order.delivery.carrier ?? "Not assigned"}</p>
          <p>Tracking: {order.delivery.tracking_number ?? "Not available"}</p>
        </>
      ) : (
        <p>No delivery record yet.</p>
      )}
    </section>
  );
}
