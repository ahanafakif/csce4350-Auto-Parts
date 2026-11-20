
import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";

const emptyCreate = {
  part_id: "",
  quantity_on_hand: 0,
  reorder_level: 5,
  shelf_location: "",
};

export default function Inventory({ user }) {
  const isAdmin = user.role === "Admin";
  const canManage = ["Manager", "Admin"].includes(user.role);

  const [stores, setStores] = useState([]);
  const [storeId, setStoreId] = useState(String(user.store_id));
  const [rows, setRows] = useState([]);
  const [lowStock, setLowStock] = useState([]);
  const [parts, setParts] = useState([]);
  const [popup, setPopup] = useState("");
  const [adjust, setAdjust] = useState({ part_id: "", delta: "" });
  const [create, setCreate] = useState({ ...emptyCreate });
  const [edit, setEdit] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const storeName =
    stores.find((s) => String(s.store_id) === storeId)?.store_name ||
    `Store ${storeId}`;

  const availableParts = parts.filter(
    (p) =>
      !p.is_discontinued &&
      !rows.some((r) => r.part_id === p.part_id)
  );

  async function load() {
    const [inv, low] = await Promise.all([
      api(`/api/inventory?store_id=${storeId}`),
      api(`/api/reports/low-stock?store_id=${storeId}`),
    ]);
    if (inv.ok) setRows(inv.data);
    else setMessage(errorText(inv, "Unable to load inventory."));
    if (low.ok) setLowStock(low.data.items);
    else setMessage(errorText(low, "Unable to load low-stock report."));
  }

  useEffect(() => {
    async function init() {
      const [s, p] = await Promise.all([
        api("/api/stores"),
        api("/api/parts?include_discontinued=1"),
      ]);
      if (s.ok) setStores(s.data);
      if (p.ok) setParts(p.data);
      else setMessage(errorText(p, "Unable to load catalog parts."));
    }
    init();
  }, []);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storeId]);

  function closePopup() {
    if (saving) return;
    setPopup("");
    setError("");
    setEdit(null);
  }

  function openPopup(type, row = null) {
    setError("");
    setAdjust({ part_id: "", delta: "" });
    setCreate({ ...emptyCreate });
    setEdit(row ? { ...row } : null);
    setPopup(type);
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setSaving(true);

    let result;
    try {
      if (popup === "adjust") {
        if (!Number.isInteger(Number(adjust.delta)) || Number(adjust.delta) === 0) {
          setError("Enter a nonzero whole number.");
          return;
        }
        result = await api("/api/inventory/adjustments", {
          method: "POST",
          body: {
            store_id: Number(storeId),
            part_id: Number(adjust.part_id),
            delta: Number(adjust.delta),
          },
        });
      } else if (popup === "create") {
        result = await api("/api/inventory", {
          method: "POST",
          body: {
            store_id: Number(storeId),
            part_id: Number(create.part_id),
            quantity_on_hand: Number(create.quantity_on_hand),
            reorder_level: Number(create.reorder_level),
            shelf_location: create.shelf_location,
          },
        });
      } else {
        result = await api(
          `/api/inventory/${edit.store_id}/${edit.part_id}`,
          {
            method: "PATCH",
            body: {
              reorder_level: Number(edit.reorder_level),
              shelf_location: edit.shelf_location,
            },
          }
        );
      }

      if (result.ok) {
        setMessage(
          popup === "adjust"
            ? `New quantity: ${result.data.quantity_on_hand}`
            : popup === "create"
              ? "Part added to inventory."
              : "Inventory updated."
        );
        setPopup("");
        setEdit(null);
        await load();
      } else {
        setError(errorText(result, "Unable to save changes."));
      }
    } catch {
      setError("Unable to connect to server.");
    } finally {
      setSaving(false);
    }
  }

  const labelStyle = { display: "grid", gap: 6, marginBottom: 14 };
  const fieldStyle = { width: "100%" };

  return (
    <main className="container">
      <h1>Store Inventory</h1>

      {isAdmin ? (
        <label style={labelStyle}>
          Viewing Store (Admin)
          <select value={storeId} onChange={(e) => setStoreId(e.target.value)}>
            {stores.map((s) => (
              <option key={s.store_id} value={s.store_id}>
                {s.store_name}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <p>
          <strong>Assigned Store: {storeName}</strong>
          <br />
          <span className="muted">
            You can only view inventory for your assigned store.
          </span>
        </p>
      )}

      {message && <p className="notice" role="status">{message}</p>}

      <h2>Parts Needing Reorder ({lowStock.length})</h2>
      <p className="muted">
        Parts appear here when their quantity reaches or falls below
        the reorder level.
      </p>

      {lowStock.length === 0 ? (
        <p>Nothing needs reordering.</p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>Part</th><th>On Hand</th><th>Reorder Level</th>
                <th>On Order</th><th>Supplier</th>
              </tr>
            </thead>
            <tbody>
              {lowStock.map((i) => (
                <tr key={i.part_id}>
                  <td>{i.part_number} - {i.part_name}</td>
                  <td>{i.quantity_on_hand}</td>
                  <td>{i.reorder_level}</td>
                  <td>{i.on_order}</td>
                  <td>{i.supplier_name || "None"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h2 style={{ marginTop: 30 }}>Inventory Management</h2>
      <p className="muted">
        Adjust existing stock or add catalog parts to this store.
      </p>

      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        <button onClick={() => openPopup("adjust")}>
          Adjust Stock
        </button>
        {canManage && (
          <button onClick={() => openPopup("create")}>
            Add Part to Store Inventory
          </button>
        )}
      </div>

      <h2 style={{ marginTop: 30 }}>Current Inventory</h2>
      <div style={{ overflowX: "auto" }}>
        <table>
          <thead>
            <tr>
              <th>Part #</th><th>Name</th><th>Qty</th>
              <th>Reorder</th><th>Shelf</th><th>Last Counted</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.part_id}>
                <td>{r.part_number}</td>
                <td>{r.part_name}</td>
                <td>{r.quantity_on_hand}</td>
                <td>{r.reorder_level}</td>
                <td>{r.shelf_location || "—"}</td>
                <td>{r.last_counted_date || "—"}</td>
                <td>
                  {canManage && (
                    <button onClick={() => openPopup("edit", r)}>
                      Edit
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {popup && (
        <div
          onClick={closePopup}
          style={{
            position: "fixed", inset: 0, zIndex: 1000,
            background: "rgba(0,0,0,0.5)", display: "flex",
            alignItems: "center", justifyContent: "center", padding: 20,
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-label={popup === "adjust" ? "Adjust Stock" : popup === "create" ? "Add Part" : "Edit Inventory"}
            onClick={(e) => e.stopPropagation()}
            style={{
              background: "white", color: "#182230",
              padding: 24, borderRadius: 8, width: "100%",
              maxWidth: 480, maxHeight: "85vh", overflowY: "auto",
            }}
          >
            <h2 style={{ marginTop: 0 }}>
              {popup === "adjust" ? "Manual Stock Adjustment"
                : popup === "create" ? "Add Part to Store Inventory"
                : "Edit Inventory Details"}
            </h2>

            {error && <p role="alert" style={{ color: "#a32323" }}>{error}</p>}

            <form onSubmit={submit}>
              {popup === "adjust" && (
                <>
                  <p className="muted">
                    Use positive numbers to add stock and negative numbers
                    to remove stock (for corrections or damaged items).
                  </p>
                  <label style={labelStyle}>
                    Part
                    <select style={fieldStyle} required value={adjust.part_id}
                      onChange={(e) => setAdjust({ ...adjust, part_id: e.target.value })}>
                      <option value="">Select a part</option>
                      {rows.map((r) => (
                        <option key={r.part_id} value={r.part_id}>
                          {r.part_number} - {r.part_name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label style={labelStyle}>
                    Quantity Adjustment
                    <input style={fieldStyle} type="number" step="1"
                      placeholder="e.g., 10 or -3" required value={adjust.delta}
                      onChange={(e) => setAdjust({ ...adjust, delta: e.target.value })} />
                  </label>
                </>
              )}

              {popup === "create" && (
                <>
                  <p className="muted">
                    Choose an existing catalog part not yet stocked at {storeName}.
                  </p>
                  <label style={labelStyle}>
                    Part
                    <select style={fieldStyle} required value={create.part_id}
                      onChange={(e) => setCreate({ ...create, part_id: e.target.value })}>
                      <option value="">Select a part</option>
                      {availableParts.map((p) => (
                        <option key={p.part_id} value={p.part_id}>
                          {p.part_number} - {p.part_name}
                        </option>
                      ))}
                    </select>
                  </label>
                  {availableParts.length === 0 && (
                    <p>No additional catalog parts are available.</p>
                  )}
                  <label style={labelStyle}>
                    Initial Quantity
                    <input style={fieldStyle} type="number" min="0" step="1"
                      required value={create.quantity_on_hand}
                      onChange={(e) => setCreate({ ...create, quantity_on_hand: e.target.value })} />
                  </label>
                  <label style={labelStyle}>
                    Reorder Level
                    <input style={fieldStyle} type="number" min="0" step="1"
                      required value={create.reorder_level}
                      onChange={(e) => setCreate({ ...create, reorder_level: e.target.value })} />
                  </label>
                  <p className="muted">
                    Stock at or below this quantity is flagged for reordering.
                  </p>
                  <label style={labelStyle}>
                    Shelf Location
                    <input style={fieldStyle} maxLength={20}
                      placeholder="e.g., A-12" value={create.shelf_location}
                      onChange={(e) => setCreate({ ...create, shelf_location: e.target.value })} />
                  </label>
                </>
              )}

              {popup === "edit" && edit && (
                <>
                  <p><strong>{edit.part_number} - {edit.part_name}</strong></p>
                  <p className="muted">
                    To change quantity, use Manual Stock Adjustment.
                  </p>
                  <label style={labelStyle}>
                    Reorder Level
                    <input style={fieldStyle} type="number" min="0" step="1"
                      required value={edit.reorder_level}
                      onChange={(e) => setEdit({ ...edit, reorder_level: e.target.value })} />
                  </label>
                  <label style={labelStyle}>
                    Shelf Location
                    <input style={fieldStyle} maxLength={20}
                      value={edit.shelf_location || ""}
                      onChange={(e) => setEdit({ ...edit, shelf_location: e.target.value })} />
                  </label>
                </>
              )}

              <div style={{ display: "flex", gap: 10, marginTop: 16 }}>
                <button type="submit" disabled={saving ||
                  (popup === "create" && availableParts.length === 0)}>
                  {saving ? "Saving..." : popup === "adjust" ? "Apply Adjustment"
                    : popup === "create" ? "Add to Inventory" : "Save Changes"}
                </button>
                <button type="button" disabled={saving} onClick={closePopup}>
                  Cancel
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </main>
  );
}
