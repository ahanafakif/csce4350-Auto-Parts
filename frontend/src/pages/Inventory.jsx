import { useEffect, useState } from "react";
import { api, errorText } from "../api/client";

// Store inventory dashboard, stock adjustments and low-stock report (A3, A5)
export default function Inventory({ user }) {
  const isAdmin = user.role === "Admin";
  const canManage = ["Manager", "Admin"].includes(user.role);
  const [stores, setStores] = useState([]);
  const [storeId, setStoreId] = useState(String(user.store_id));
  const [rows, setRows] = useState([]);
  const [lowStock, setLowStock] = useState([]);
  const [adjust, setAdjust] = useState({ part_id: "", delta: "" });
  const [create, setCreate] = useState({ part_id: "", quantity_on_hand: 0, reorder_level: 5, shelf_location: "" });
  const [message, setMessage] = useState("");

  async function load() {
    const [inv, low] = await Promise.all([
      api(`/api/inventory?store_id=${storeId}`),
      api(`/api/reports/low-stock?store_id=${storeId}`),
    ]);
    if (inv.ok) setRows(inv.data);
    else setMessage(errorText(inv, "Unable to load inventory."));
    if (low.ok) setLowStock(low.data.items);
  }

  useEffect(() => {
    async function loadStores() {
      const result = await api("/api/stores");
      if (result.ok) setStores(result.data);
    }
    loadStores();
  }, []);

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storeId]);

  async function submitAdjust(event) {
    event.preventDefault();
    const result = await api("/api/inventory/adjustments", {
      method: "POST",
      body: {
        store_id: Number(storeId),
        part_id: Number(adjust.part_id),
        delta: Number(adjust.delta),
      },
    });
    if (result.ok) {
      setMessage(`New quantity: ${result.data.quantity_on_hand}`);
      setAdjust({ part_id: "", delta: "" });
      load();
    } else {
      setMessage(errorText(result, "Unable to adjust stock."));
    }
  }

  async function submitCreate(event) {
    event.preventDefault();
    const result = await api("/api/inventory", {
      method: "POST",
      body: {
        store_id: Number(storeId),
        part_id: Number(create.part_id),
        quantity_on_hand: Number(create.quantity_on_hand),
        reorder_level: Number(create.reorder_level),
        shelf_location: create.shelf_location,
      },
    });
    if (result.ok) {
      setMessage("Inventory record created.");
      setCreate({ part_id: "", quantity_on_hand: 0, reorder_level: 5, shelf_location: "" });
      load();
    } else {
      setMessage(errorText(result, "Unable to create record."));
    }
  }

  async function editDetails(row) {
    const level = window.prompt("Reorder level", row.reorder_level);
    if (level === null) return;
    const shelf = window.prompt("Shelf location", row.shelf_location || "");
    if (shelf === null) return;
    const result = await api(`/api/inventory/${row.store_id}/${row.part_id}`, {
      method: "PATCH",
      body: { reorder_level: Number(level), shelf_location: shelf },
    });
    setMessage(result.ok ? "Inventory updated." : errorText(result, "Unable to update."));
    if (result.ok) load();
  }

  return (
    <main className="container">
      <h1>Store Inventory</h1>
      {message && <p role="alert">{message}</p>}

      {isAdmin && (
        <select value={storeId} onChange={(e) => setStoreId(e.target.value)}>
          {stores.map((s) => (
            <option key={s.store_id} value={s.store_id}>{s.store_name}</option>
          ))}
        </select>
      )}

      <h3>Low stock ({lowStock.length})</h3>
      {lowStock.length === 0 ? <p>Nothing needs reordering.</p> : (
        <table>
          <thead>
            <tr><th>Part</th><th>On hand</th><th>Reorder level</th><th>On order</th><th>Supplier</th></tr>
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
      )}

      <h3>Adjust stock</h3>
      <form onSubmit={submitAdjust} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <select value={adjust.part_id} onChange={(e) => setAdjust({ ...adjust, part_id: e.target.value })} required>
          <option value="">Select part</option>
          {rows.map((r) => (
            <option key={r.part_id} value={r.part_id}>{r.part_number} - {r.part_name}</option>
          ))}
        </select>
        <input type="number" step="1" placeholder="+/- quantity" value={adjust.delta}
          onChange={(e) => setAdjust({ ...adjust, delta: e.target.value })} required />
        <button type="submit">Apply</button>
      </form>

      {canManage && (
        <>
          <h3>Stock a new part at this store</h3>
          <form onSubmit={submitCreate} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <input type="number" min="1" placeholder="Part ID" value={create.part_id}
              onChange={(e) => setCreate({ ...create, part_id: e.target.value })} required />
            <input type="number" min="0" placeholder="Quantity" value={create.quantity_on_hand}
              onChange={(e) => setCreate({ ...create, quantity_on_hand: e.target.value })} />
            <input type="number" min="0" placeholder="Reorder level" value={create.reorder_level}
              onChange={(e) => setCreate({ ...create, reorder_level: e.target.value })} />
            <input placeholder="Shelf" value={create.shelf_location}
              onChange={(e) => setCreate({ ...create, shelf_location: e.target.value })} />
            <button type="submit">Create record</button>
          </form>
        </>
      )}

      <h3>Inventory</h3>
      <table>
        <thead>
          <tr><th>Part #</th><th>Name</th><th>Qty</th><th>Reorder</th><th>Shelf</th><th>Last counted</th><th /></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.part_id}>
              <td>{r.part_number}</td>
              <td>{r.part_name}</td>
              <td>{r.quantity_on_hand}</td>
              <td>{r.reorder_level}</td>
              <td>{r.shelf_location}</td>
              <td>{r.last_counted_date}</td>
              <td>{canManage && <button onClick={() => editDetails(r)}>Edit</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
