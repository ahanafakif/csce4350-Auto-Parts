import { useEffect, useRef, useState } from "react";
import { csrfFetch as fetch } from "../api/csrfFetch";

export default function DeliveryEditor({ orderId, onSaved, onClose }) {
  const [record, setRecord] = useState(null);
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [needsReload, setNeedsReload] = useState(false);
  const busy = useRef(false);

  useEffect(() => {
    const controller = new AbortController();

    async function loadDelivery() {
      try {
        const response = await fetch(`/api/admin/orders/${orderId}/delivery`, {
          signal: controller.signal,
        });
        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.error || "Unable to load delivery.");
        }

        setRecord(data);
        setForm({
          delivery_method: data.delivery?.delivery_method ?? "Ship",
          delivery_status: data.delivery?.delivery_status ?? "Pending",
          promised_date: data.delivery?.promised_date ?? "",
          delivery_date: data.delivery?.delivery_date ?? "",
          carrier: data.delivery?.carrier ?? "",
          tracking_number: data.delivery?.tracking_number ?? "",
        });
      } catch (err) {
        if (err.name !== "AbortError") setError(err.message);
      }
    }

    loadDelivery();
    return () => controller.abort();
  }, [orderId]);

  function changeField(event) {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  }

  async function saveDelivery(event) {
    event.preventDefault();
    if (busy.current || needsReload) return;

    busy.current = true;
    setSaving(true);
    setError("");

    try {
      const response = await fetch(`/api/admin/orders/${orderId}/delivery`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          promised_date: form.promised_date || null,
          delivery_date:
            form.delivery_status === "Delivered"
              ? form.delivery_date || null
              : null,
          carrier: form.delivery_method === "Ship" ? form.carrier : "",
          tracking_number:
            form.delivery_method === "Ship" ? form.tracking_number : "",
        }),
      });
      const data = await response.json();

      if (!response.ok) {
        if (response.status >= 500 || response.status === 409) {
          setNeedsReload(true);
        }
        throw new Error(data.error || "Unable to save delivery.");
      }

      onSaved(`Order #${orderId}: ${data.message}`);
    } catch (err) {
      setError(err.message || "Unable to confirm the update.");
      // Reload before retrying if the connection failed.
      if (err instanceof TypeError || err instanceof SyntaxError) {
        setNeedsReload(true);
      }
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  const editable =
    record && ["Paid", "Shipped", "Delivered"].includes(record.order_status);

  const oldStatus = record?.delivery?.delivery_status ?? "Pending";
  const methodLocked = oldStatus !== "Pending";

  let statusOptions = ["Pending"];
  if (oldStatus === "Pending") {
    statusOptions =
      form?.delivery_method === "Store Pickup"
        ? ["Pending", "Delivered"]
        : ["Pending", "In Transit"];
  } else if (oldStatus === "In Transit") {
    statusOptions = ["In Transit", "Delivered"];
  } else if (oldStatus === "Delivered") {
    statusOptions = ["Delivered"];
  }

  return (
    <section className="panel" style={{ marginTop: 16 }}>
      <h2>Delivery for order #{orderId}</h2>

      {error && <p role="alert">{error}</p>}
      {needsReload && (
        <p>Close and reopen this form to check the latest saved information.</p>
      )}

      {!form && !error && <p role="status">Loading delivery…</p>}

      {form && !editable && (
        <p>This order’s current status does not allow delivery updates.</p>
      )}

      {form && editable && (
        <form onSubmit={saveDelivery}>
          <fieldset disabled={saving || needsReload}>
            <p>
              <label>
                Delivery method{" "}
                <select
                  value={form.delivery_method}
                  disabled={methodLocked}
                  onChange={(event) =>
                    setForm((current) => ({
                      ...current,
                      delivery_method: event.target.value,
                      delivery_status: "Pending",
                      delivery_date: "",
                      carrier: "",
                      tracking_number: "",
                    }))
                  }
                >
                  <option value="Ship">Ship</option>
                  <option value="Store Pickup">Store Pickup</option>
                </select>
              </label>
            </p>

            <p>
              <label>
                Delivery status{" "}
                <select
                  name="delivery_status"
                  value={form.delivery_status}
                  onChange={changeField}
                >
                  {statusOptions.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </label>
            </p>

            <p>
              <label>
                Promised date{" "}
                <input
                  type="date"
                  name="promised_date"
                  value={form.promised_date}
                  min={record.order_date.slice(0, 10)}
                  onChange={changeField}
                />
              </label>
            </p>

            {form.delivery_status === "Delivered" && (
              <p>
                <label>
                  Actual delivery / pickup date{" "}
                  <input
                    type="date"
                    name="delivery_date"
                    value={form.delivery_date}
                    min={record.order_date.slice(0, 10)}
                    onChange={changeField}
                    required
                  />
                </label>
              </p>
            )}

            {form.delivery_method === "Ship" && (
              <>
                <p>
                  <label>
                    Carrier{" "}
                    <input
                      name="carrier"
                      value={form.carrier}
                      maxLength={50}
                      onChange={changeField}
                    />
                  </label>
                </p>
                <p>
                  <label>
                    Tracking number{" "}
                    <input
                      name="tracking_number"
                      value={form.tracking_number}
                      maxLength={50}
                      onChange={changeField}
                    />
                  </label>
                </p>
              </>
            )}

            <button type="submit">
              {saving ? "Saving…" : "Save delivery"}
            </button>
          </fieldset>
        </form>
      )}

      <button
        type="button"
        disabled={saving}
        onClick={onClose}
        style={{ marginTop: 12 }}
      >
        Close
      </button>
    </section>
  );
}
