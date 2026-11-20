
import { useEffect, useRef, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

const STATUSES = [
  "Placed",
  "Paid",
  "Shipped",
  "Delivered",
  "Cancelled",
  "Returned",
];

export default function OrdersReport({ user }) {
  const isAdmin = user.role === "Admin";
  const [stores, setStores] = useState([]);
  const [storeError, setStoreError] = useState("");
  const [storeId, setStoreId] = useState("");
  const [status, setStatus] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const busy = useRef(false);

  const assignedStoreName =
    stores.find(
      (store) => String(store.store_id) === String(user.store_id)
    )?.store_name || `Store ${user.store_id}`;

  useEffect(() => {
    const controller = new AbortController();

    async function loadStores() {
      try {
        const response = await fetch("/api/stores", {
          signal: controller.signal,
        });
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load stores.");
        }

        setStores(data);
        setStoreError("");
      } catch (err) {
        if (err.name !== "AbortError") {
          setStoreError(err.message);
        }
      }
    }

    loadStores();
    return () => controller.abort();
  }, []);

  async function generateReport(event) {
    event.preventDefault();
    if (busy.current) return;

    setError("");
    setReport(null);

    if (start && end && start > end) {
      setError("Start date cannot be after end date.");
      return;
    }

    const params = new URLSearchParams();
    if (isAdmin && storeId) params.set("store_id", storeId);
    if (status) params.set("status", status);
    if (start) params.set("start", start);
    if (end) params.set("end", end);

    busy.current = true;
    setLoading(true);

    try {
      const response = await fetch(`/api/reports/orders?${params}`);
      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.error || "Unable to generate report.");
      }

      setReport(data);
    } catch (err) {
      setError(err.message);
    } finally {
      busy.current = false;
      setLoading(false);
    }
  }

  const metrics = report
    ? [
        ["Orders", report.summary.order_count],
        ["Original order totals", `$${report.summary.order_total}`],
        ["Gross simulated payments", `$${report.summary.gross_payments}`],
        ["Simulated refunds", `$${report.summary.refunds}`],
        ["Net simulated payments", `$${report.summary.net_payments}`],
      ]
    : [];

  return (
    <main className="container">
      <h1>Order reports</h1>
      <p>
        Payments and refunds are simulated. Date filters select orders by their
        creation date, including the entire end date.
      </p>

      <section className="panel">
        <form onSubmit={generateReport}>
          <fieldset disabled={loading}>
            <legend>Report filters</legend>

            {isAdmin ? (
              <p>
                <label>
                  Store{" "}
                  <select
                    value={storeId}
                    onChange={(event) => setStoreId(event.target.value)}
                  >
                    <option value="">All stores</option>
                    {stores.map((store) => (
                      <option key={store.store_id} value={store.store_id}>
                        {store.store_name}
                      </option>
                    ))}
                  </select>
                </label>
              </p>
            ) : (
              <p>
                <strong>
                  Assigned Store: {assignedStoreName}
                  {assignedStoreName !== `Store ${user.store_id}` &&
                    ` (Store ${user.store_id})`}
                </strong>
                <br />
                <span className="muted">
                  Reports are limited to your assigned store.
                </span>
              </p>
            )}

            <p>
              <label>
                Order status{" "}
                <select
                  value={status}
                  onChange={(event) => setStatus(event.target.value)}
                >
                  <option value="">All statuses</option>
                  {STATUSES.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </label>
            </p>

            <p>
              <label>
                Start date{" "}
                <input
                  type="date"
                  value={start}
                  onChange={(event) => setStart(event.target.value)}
                />
              </label>{" "}
              <label>
                End date{" "}
                <input
                  type="date"
                  value={end}
                  min={start || undefined}
                  onChange={(event) => setEnd(event.target.value)}
                />
              </label>
            </p>

            <button type="submit">
              {loading ? "Generating…" : "Generate report"}
            </button>
          </fieldset>
        </form>

        {storeError && <p role="alert">{storeError}</p>}
      </section>

      {error && <p role="alert">{error}</p>}
      {loading && <p role="status">Loading report…</p>}

      {report && (
        <>
          <section className="panel" style={{ marginTop: 16 }}>
            <h2>Report results</h2>

            <p>
              Applied filters: Store {report.filters.store_id ?? "All"}
              {" | "}Status {report.filters.status ?? "All"}
              {" | "}From {report.filters.start ?? "Any date"}
              {" | "}Through {report.filters.end ?? "Any date"}
            </p>

            <p>
              Changing the fields above does not update these results until you
              click Generate report.
            </p>

            <dl
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
                gap: 16,
                margin: "24px 0",
              }}
            >
              {metrics.map(([label, value]) => (
                <div
                  key={label}
                  style={{
                    padding: 16,
                    border: "1px solid #dbe1e8",
                    borderRadius: 8,
                  }}
                >
                  <dt className="muted" style={{ marginBottom: 8 }}>
                    {label}
                  </dt>
                  <dd
                    style={{
                      margin: 0,
                      fontSize: 22,
                      fontWeight: 700,
                    }}
                  >
                    {value}
                  </dd>
                </div>
              ))}
            </dl>

            <p>
              Original order totals include unpaid and cancelled orders. Net
              payments equal gross payments minus recorded refunds.
            </p>

            <p>{report.refund_basis}</p>

            <h3>Orders by status</h3>
            <div
              style={{
                display: "grid",
                gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))",
                gap: 12,
                marginTop: 16,
              }}
            >
              {Object.entries(report.summary.status_counts).map(
                ([label, count]) => (
                  <div
                    key={label}
                    style={{
                      padding: "10px 14px",
                      border: "1px solid #dbe1e8",
                      borderRadius: 8,
                    }}
                  >
                    <span className="muted">{label}</span>
                    <strong style={{ display: "block", marginTop: 4 }}>
                      {count}
                    </strong>
                  </div>
                )
              )}
            </div>
          </section>

          <section className="panel" style={{ marginTop: 16 }}>
            <h2>Matching orders</h2>

            {report.orders.length === 0 ? (
              <p>No orders match these filters.</p>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table style={{ width: "100%", textAlign: "left" }}>
                  <thead>
                    <tr>
                      <th scope="col">Order</th>
                      <th scope="col">Date</th>
                      <th scope="col">Store</th>
                      <th scope="col">Status</th>
                      <th scope="col">Order total</th>
                      <th scope="col">Gross payments</th>
                      <th scope="col">Refunds</th>
                      <th scope="col">Net payments</th>
                    </tr>
                  </thead>

                  <tbody>
                    {report.orders.map((order) => (
                      <tr key={order.order_id}>
                        <td>#{order.order_id}</td>
                        <td>{order.order_date.slice(0, 10)}</td>
                        <td>{order.store_name}</td>
                        <td>{order.order_status}</td>
                        <td>${order.order_total}</td>
                        <td>${order.gross_payments}</td>
                        <td>${order.refunds}</td>
                        <td>${order.net_payments}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
