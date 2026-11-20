
import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";

const emptyLine = { part_id: "", quantity_ordered: 1, unit_cost: "" };

// Supplier purchase orders: create, list, status actions and receiving (A4, A5)
export default function SupplierOrders({ user }) {
  const canManage = ["Manager", "Admin"].includes(user.role);
  const [orders, setOrders] = useState([]);
  const [suppliers, setSuppliers] = useState([]);
  const [parts, setParts] = useState([]);
  const [selected, setSelected] = useState(null);
  const [receiveQty, setReceiveQty] = useState({});
  const [supplierId, setSupplierId] = useState("");
  const [expected, setExpected] = useState("");
  const [lines, setLines] = useState([{ ...emptyLine }]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function loadOrders() {
    const result = await api("/api/store-orders");
    if (result.ok) setOrders(result.data);
    else setMessage(errorText(result, "Unable to load orders."));
  }

  async function open(orderId) {
    const result = await api(`/api/store-orders/${orderId}`);
    if (result.ok) {
      setSelected(result.data);
      setReceiveQty({});
    } else {
      setMessage(errorText(result, "Unable to load order."));
    }
  }

  useEffect(() => {
    async function init() {
      const [sup, prt] = await Promise.all([
        api("/api/suppliers"),
        api("/api/parts"),
      ]);
      if (sup.ok) setSuppliers(sup.data);
      if (prt.ok) setParts(prt.data);
      loadOrders();
    }
    init();
  }, []);

  const supplierParts = parts.filter(
    (p) => String(p.supplier_id) === supplierId
  );

  function updateLine(index, field, value) {
    setLines(
      lines.map((l, i) => (i === index ? { ...l, [field]: value } : l))
    );
  }

  async function createOrder(event) {
    event.preventDefault();
    const result = await api("/api/store-orders", {
      method: "POST",
      body: {
        store_id: user.store_id,
        supplier_id: Number(supplierId),
        expected_date: expected || null,
        lines: lines.map((l) => ({
          part_id: Number(l.part_id),
          quantity_ordered: Number(l.quantity_ordered),
          unit_cost: l.unit_cost,
        })),
      },
    });

    if (result.ok) {
      setMessage(`Order #${result.data.store_order_id} created.`);
      setLines([{ ...emptyLine }]);
      setExpected("");
      loadOrders();
    } else {
      setMessage(errorText(result, "Unable to create order."));
    }
  }

  async function changeStatus(status) {
    if (status === "Cancelled" && !window.confirm("Cancel this order?")) return;

    const result = await api(
      `/api/store-orders/${selected.store_order_id}/status`,
      {
        method: "PATCH",
        body: { status },
      }
    );

    setMessage(
      result.ok
        ? `Order is now ${result.data.store_order_status}.`
        : errorText(result, "Unable to change status.")
    );

    open(selected.store_order_id);
    loadOrders();
  }

  async function receive(event) {
    event.preventDefault();
    if (busy) return;

    const body = selected.lines
      .filter((l) => Number(receiveQty[l.part_id]) > 0)
      .map((l) => ({
        part_id: l.part_id,
        quantity_received_now: Number(receiveQty[l.part_id]),
        expected_received_so_far: l.quantity_received,
      }));

    if (!body.length) {
      setMessage("Enter a quantity for at least one line.");
      return;
    }

    setBusy(true);
    const result = await api(
      `/api/store-orders/${selected.store_order_id}/receive`,
      {
        method: "POST",
        body: { lines: body },
      }
    );

    setBusy(false);
    setMessage(
      result.ok
        ? `Received. Order is now ${result.data.store_order_status}.`
        : errorText(result, "Unable to receive stock.")
    );

    open(selected.store_order_id);
    loadOrders();
  }

  const canReceive =
    selected &&
    ["Submitted", "Partially Received"].includes(
      selected.store_order_status
    );

  const nextActions = {
    Open: ["Submitted", "Cancelled"],
    Submitted: ["Stopped", "Cancelled"],
    "Partially Received": ["Stopped"],
    Stopped: ["Submitted"],
  };

  const labelStyle = {
    display: "grid",
    gap: 6,
    fontSize: 14,
    fontWeight: "bold",
  };

  return (
    <main className="container">
      <h1>Supplier Orders</h1>
      {message && <p role="alert">{message}</p>}

      {selected ? (
        <section>
          <button onClick={() => setSelected(null)}>
            ← All orders
          </button>

          <h2>
            Order #{selected.store_order_id} — {selected.supplier_name}
          </h2>

          <p>
            Status: <strong>{selected.store_order_status}</strong>
            {" | "}Ordered {selected.order_date}
            {selected.expected_date &&
              ` | Expected ${selected.expected_date}`}
          </p>

          {canManage &&
            (nextActions[selected.store_order_status] || []).map((s) => (
              <button
                key={s}
                onClick={() => changeStatus(s)}
                style={{ marginRight: 8 }}
              >
                {s === "Submitted" &&
                selected.store_order_status === "Stopped"
                  ? "Resume"
                  : s === "Submitted"
                    ? "Submit"
                    : s === "Stopped"
                      ? "Stop order"
                      : "Cancel order"}
              </button>
            ))}

          <form onSubmit={receive}>
            <table>
              <thead>
                <tr>
                  <th>Part</th>
                  <th>Ordered</th>
                  <th>Received</th>
                  <th>Unit Cost</th>
                  {canReceive && <th>Receive Now</th>}
                </tr>
              </thead>

              <tbody>
                {selected.lines.map((l) => (
                  <tr key={l.part_id}>
                    <td>{l.part_number} - {l.part_name}</td>
                    <td>{l.quantity_ordered}</td>
                    <td>{l.quantity_received}</td>
                    <td>${l.unit_cost}</td>

                    {canReceive && (
                      <td>
                        <input
                          type="number"
                          min="0"
                          max={l.quantity_ordered - l.quantity_received}
                          disabled={
                            l.quantity_received >= l.quantity_ordered
                          }
                          value={receiveQty[l.part_id] || ""}
                          onChange={(e) =>
                            setReceiveQty({
                              ...receiveQty,
                              [l.part_id]: e.target.value,
                            })
                          }
                          aria-label={`Receive quantity for ${l.part_name}`}
                        />
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>

            {canReceive && (
              <button type="submit" disabled={busy}>
                Receive Stock
              </button>
            )}
          </form>
        </section>
      ) : (
        <>
          {canManage && (
            <form
              onSubmit={createOrder}
              style={{
                display: "grid",
                gap: 16,
                maxWidth: 650,
                marginBottom: 30,
              }}
            >
              <h2>New Purchase Order (Your Store)</h2>

              <label style={labelStyle}>
                Supplier
                <select
                  value={supplierId}
                  onChange={(e) => {
                    setSupplierId(e.target.value);
                    setLines([{ ...emptyLine }]);
                  }}
                  required
                >
                  <option value="">Select supplier</option>
                  {suppliers.map((s) => (
                    <option
                      key={s.supplier_id}
                      value={s.supplier_id}
                    >
                      {s.supplier_name}
                    </option>
                  ))}
                </select>
              </label>

              <label style={labelStyle}>
                Expected Delivery Date
                <input
                  type="date"
                  value={expected}
                  onChange={(e) => setExpected(e.target.value)}
                />
              </label>

              <h3>Order Items</h3>

              {lines.map((line, i) => (
                <div
                  key={i}
                  style={{
                    display: "grid",
                    gridTemplateColumns:
                      "minmax(0, 2fr) minmax(90px, 1fr) minmax(110px, 1fr)",
                    gap: 12,
                    alignItems: "end",
                    paddingBottom: 12,
                    borderBottom: "1px solid #ddd",
                  }}
                >
                  <label style={labelStyle}>
                    Part
                    <select
                      value={line.part_id}
                      onChange={(e) =>
                        updateLine(i, "part_id", e.target.value)
                      }
                      required
                      style={{ width: "100%" }}
                    >
                      <option value="">Select part</option>
                      {supplierParts.map((p) => (
                        <option
                          key={p.part_id}
                          value={p.part_id}
                        >
                          {p.part_number} - {p.part_name}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label style={labelStyle}>
                    Quantity
                    <input
                      type="number"
                      min="1"
                      value={line.quantity_ordered}
                      onChange={(e) =>
                        updateLine(i, "quantity_ordered", e.target.value)
                      }
                      style={{ width: "100%" }}
                    />
                  </label>

                  <label style={labelStyle}>
                    Unit Cost ($)
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      value={line.unit_cost}
                      onChange={(e) =>
                        updateLine(i, "unit_cost", e.target.value)
                      }
                      required
                      style={{ width: "100%" }}
                    />
                  </label>

                  {lines.length > 1 && (
                    <button
                      type="button"
                      onClick={() =>
                        setLines(lines.filter((_, j) => j !== i))
                      }
                      style={{ justifySelf: "start" }}
                    >
                      Remove Item
                    </button>
                  )}
                </div>
              ))}

              <div style={{ display: "flex", gap: 10 }}>
                <button
                  type="button"
                  onClick={() =>
                    setLines([...lines, { ...emptyLine }])
                  }
                >
                  Add Item
                </button>

                <button type="submit">Create Order</button>
              </div>
            </form>
          )}

          <h2>Existing Orders</h2>

          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Supplier</th>
                <th>Ordered</th>
                <th>Expected</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>

            <tbody>
              {orders.map((o) => (
                <tr key={o.store_order_id}>
                  <td>{o.store_order_id}</td>
                  <td>{o.supplier_name}</td>
                  <td>{o.order_date}</td>
                  <td>{o.expected_date || "—"}</td>
                  <td>{o.store_order_status}</td>
                  <td>
                    <button onClick={() => open(o.store_order_id)}>
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </main>
  );
}
