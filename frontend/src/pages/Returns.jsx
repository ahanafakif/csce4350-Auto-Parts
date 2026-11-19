import { useRef, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

async function readJson(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();

  if (!response.ok) {
    throw new Error(data.error || "The request could not be completed.");
  }

  return data;
}

export default function Returns() {
  const [orderInput, setOrderInput] = useState("");
  const [view, setView] = useState(null);
  const [partId, setPartId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [reason, setReason] = useState("");
  const [restock, setRestock] = useState(true);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  function begin() {
    if (busyRef.current) return false;
    busyRef.current = true;
    setBusy(true);
    setError("");
    setMessage("");
    return true;
  }

  function finish() {
    busyRef.current = false;
    setBusy(false);
  }

  async function loadView(orderId) {
    if (orderId === null) {
      const rows = await readJson("/api/admin/returns");
      setView({ order: null, rows });
    } else {
      const [order, rows] = await Promise.all([
        readJson(`/api/admin/orders/${orderId}/return-items`),
        readJson(`/api/admin/returns?order_id=${orderId}`),
      ]);
      setView({ order, rows });
    }

    setPartId("");
    setQuantity("1");
    setReason("");
    setRestock(true);
  }

  async function lookup(event) {
    event.preventDefault();

    const orderId = Number(orderInput);
    if (!Number.isSafeInteger(orderId) || orderId <= 0) {
      setError("Enter a positive whole-number order ID.");
      return;
    }

    if (!begin()) return;
    setView(null);

    try {
      await loadView(orderId);
    } catch (err) {
      setError(err.message);
    } finally {
      finish();
    }
  }

  async function showAll() {
    if (!begin()) return;
    setView(null);

    try {
      await loadView(null);
    } catch (err) {
      setError(err.message);
    } finally {
      finish();
    }
  }

  async function mutate(url, method, payload) {
    if (!begin()) return;

    const currentOrderId = view?.order?.order_id ?? null;

    try {
      const data = await readJson(url, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setMessage(data.message || "Return updated.");
    } catch (err) {
      setError(
        `${err.message} Review the refreshed requests before trying again.`,
      );
    } finally {
      // Refresh even after an error: the server may have saved the action.
      setView(null);
      try {
        await loadView(currentOrderId);
      } catch {
        setError(
          "Unable to refresh the return records. Look up the order again " +
            "and check existing requests before submitting another action.",
        );
      }
      finish();
    }
  }

  const order = view?.order;
  const selectedItem = order?.items.find(
    (item) => item.part_id === Number(partId),
  );

  function submitReturn(event) {
    event.preventDefault();
    const amount = Number(quantity);

    if (
      !order?.eligible ||
      !selectedItem ||
      !Number.isSafeInteger(amount) ||
      amount <= 0 ||
      amount > selectedItem.returnable_quantity
    ) {
      setError("Choose a purchased item and a valid return quantity.");
      return;
    }

    if (!reason.trim()) {
      setError("Enter a reason for the return.");
      return;
    }

    void mutate(`/api/admin/orders/${order.order_id}/returns`, "POST", {
      part_id: selectedItem.part_id,
      quantity_returned: amount,
      expected_committed_quantity: selectedItem.committed_return_quantity,
      reason: reason.trim(),
      restock,
    });
  }

  function changeStatus(row, target) {
    const detail =
      target === "Refunded"
        ? `Issue a simulated refund for ${row.quantity_returned} item(s)? ` +
          (row.restock
            ? "Inventory will be restored."
            : "Inventory will not be restored.")
        : `Mark return #${row.return_id} as ${target}?`;

    if (!window.confirm(detail)) return;

    void mutate(`/api/admin/returns/${row.return_id}/status`, "PATCH", {
      return_status: target,
    });
  }

  return (
    <main className="container">
      <h1>Customer returns</h1>
      <p>
        Refunds are simulated. No money is transferred. Stock changes only when
        a restockable return is refunded.
      </p>

      <section className="panel">
        <form onSubmit={lookup}>
          <label>
            Order ID{" "}
            <input
              type="number"
              min="1"
              step="1"
              value={orderInput}
              onChange={(event) => setOrderInput(event.target.value)}
              disabled={busy}
              required
            />
          </label>{" "}
          <button type="submit" disabled={busy}>
            Look up order
          </button>{" "}
          <button type="button" disabled={busy} onClick={showAll}>
            Show all accessible returns
          </button>
        </form>
      </section>

      {busy && <p role="status">Working…</p>}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}

      {order && (
        <section className="panel" style={{ marginTop: 16 }}>
          <h2>Order #{order.order_id}</h2>
          <p>
            Store: {order.store_id} | Order status: {order.order_status}
            {" | "}Payment: {order.payment_status ?? "No payment"}
          </p>
          <p>{order.eligibility_message}</p>

          {order.eligible && (
            <form onSubmit={submitReturn}>
              <fieldset disabled={busy}>
                <legend>Request a return</legend>

                <p>
                  <label>
                    Purchased item{" "}
                    <select
                      value={partId}
                      onChange={(event) => {
                        setPartId(event.target.value);
                        setQuantity("1");
                      }}
                      required
                    >
                      <option value="">Choose an item</option>
                      {order.items.map((item) => (
                        <option
                          key={item.part_id}
                          value={item.part_id}
                          disabled={item.returnable_quantity === 0}
                        >
                          {item.part_name} — {item.returnable_quantity}{" "}
                          available
                        </option>
                      ))}
                    </select>
                  </label>
                </p>

                {selectedItem && (
                  <p>
                    Purchased: {selectedItem.quantity_purchased}. Already
                    requested, approved, or refunded:{" "}
                    {selectedItem.committed_return_quantity}. Original line
                    total: ${selectedItem.line_total}.
                  </p>
                )}

                <p>
                  <label>
                    Quantity{" "}
                    <input
                      type="number"
                      min="1"
                      step="1"
                      max={selectedItem?.returnable_quantity ?? 1}
                      value={quantity}
                      onChange={(event) => setQuantity(event.target.value)}
                      required
                    />
                  </label>
                </p>

                <p>
                  <label>
                    Reason{" "}
                    <input
                      value={reason}
                      maxLength={100}
                      onChange={(event) => setReason(event.target.value)}
                      required
                    />
                  </label>
                </p>

                <p>
                  <label>
                    <input
                      type="checkbox"
                      checked={restock}
                      onChange={(event) => setRestock(event.target.checked)}
                    />{" "}
                    Restore stock when refunded
                  </label>
                </p>

                <button
                  type="submit"
                  disabled={!selectedItem || !selectedItem.returnable_quantity}
                >
                  Request return
                </button>
              </fieldset>
            </form>
          )}
        </section>
      )}

      {view && (
        <section style={{ marginTop: 16 }}>
          <h2>
            {order
              ? `Returns for order #${order.order_id}`
              : "Accessible returns"}
          </h2>

          {view.rows.length === 0 && <p>No return requests found.</p>}

          {view.rows.map((row) => (
            <article
              className="panel"
              key={row.return_id}
              style={{ marginTop: 12 }}
            >
              <h3>
                Return #{row.return_id} — {row.part_name}
              </h3>
              <p>
                Order #{row.order_id} | {row.store_name} | {row.customer_name}
              </p>
              <p>Quantity: {row.quantity_returned}</p>
              <p>Reason: {row.reason}</p>
              <p>Status: {row.return_status}</p>
              <p>Restock when refunded: {row.restock ? "Yes" : "No"}</p>
              <p>Recorded simulated refund: ${row.refund_amount}</p>
              {row.return_status === "Requested" && (
                <button
                  disabled={busy}
                  onClick={() => changeStatus(row, "Approved")}
                >
                  Approve
                </button>
              )}{" "}
              {["Requested", "Approved"].includes(row.return_status) && (
                <button
                  disabled={busy}
                  onClick={() => changeStatus(row, "Rejected")}
                >
                  Reject
                </button>
              )}{" "}
              {row.return_status === "Approved" && (
                <button
                  disabled={busy}
                  onClick={() => changeStatus(row, "Refunded")}
                >
                  Simulate refund
                </button>
              )}
            </article>
          ))}
        </section>
      )}
    </main>
  );
}
